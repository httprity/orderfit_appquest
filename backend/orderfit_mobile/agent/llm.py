"""The ONLY place in the mobile backend that calls an AI model.

The model proposes a ``ModelIntent`` (typed what-if changes, a clarifying question, or
"unsupported"). It never computes figures. Every proposal is validated afterwards by the
caller; this module only decides where the proposal comes from and labels it honestly:

- ``live``: a real provider answered and the answer parsed.
- ``recorded``: a genuine captured provider answer was replayed.
- ``template``: the deterministic grammar answered (mode ``template``, or any fallback).
- ``mock``: a simulated provider (tests and the developer CLI only; never production).

A failed live or recorded call never produces ``live`` or ``recorded``.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from orderfit_mobile.agent import templates
from orderfit_mobile.agent.changes import ModelIntent
from orderfit_mobile.agent.guards import safe_clarification
from orderfit_mobile.agent.provider import OpenAICompatibleProvider, Provider, ProviderFailure
from orderfit_mobile.agent.settings import AgentSettings
from orderfit_mobile.sectors import context as sector_context

PROMPT_VERSION = "whatif.mobile.v2"
PROMPTS = Path(__file__).parent / "prompts"
Provenance = Literal["live", "recorded", "template", "mock"]


@dataclass(frozen=True)
class Proposal:
    intent: Any  # ModelIntent (what-if v1) or AskIntent (Ask OrderFit v2)
    provenance: Provenance
    fallback_code: str | None = None  # why template answered when another mode was asked
    model: str | None = None
    response_id: str | None = None


@dataclass(frozen=True)
class PromptSpec:
    """One prompt: its version (part of every recording key), system prompt file, the check
    that turns a provider's JSON into a valid intent (or None), and the template fallback."""

    version: str
    file: str
    check: Callable[[Any], Any]
    template: Callable[[str], Any]


def system_prompt(spec: PromptSpec | None = None, sector: str | None = None) -> str:
    """The spec's prompt file, plus the business sector's cost heads when one is given.

    The sector text comes from the server's catalog, never from the user or the model."""
    prompt = (PROMPTS / (spec or WHATIF).file).read_text(encoding="utf-8")
    return prompt + "\nBusiness sector: " + sector_context(sector) if sector else prompt


def question_key(question: str, version: str = PROMPT_VERSION) -> str:
    return hashlib.sha256(f"{version}\n{question.strip().lower()}".encode()).hexdigest()


def recording_path(directory: Path, question: str, version: str = PROMPT_VERSION) -> Path:
    return directory / f"{version}__{question_key(question, version)}.json"


def _template(question: str, code: str | None, spec: PromptSpec | None = None) -> Proposal:
    return Proposal(intent=(spec or WHATIF).template(question), provenance="template",
                    fallback_code=code)


def _checked(data: dict) -> ModelIntent | None:
    """Schema-valid and self-consistent, with a safe clarification, or None."""
    try:
        intent = ModelIntent.model_validate(data)
    except (ValidationError, TypeError, ValueError):
        return None
    if intent.status == "changes" and (not intent.changes or intent.clarification):
        return None
    if intent.status != "changes" and intent.changes:
        return None
    if intent.status == "clarify":
        safe = safe_clarification(intent.clarification)
        if safe is None:
            return None
        intent = intent.model_copy(update={"clarification": safe})
    if intent.status == "unsupported" and intent.unsupported_reason is None:
        return None
    return intent


WHATIF = PromptSpec(PROMPT_VERSION, "whatif.system.md", _checked, templates.parse)


def propose(
    question: str,
    settings: AgentSettings,
    provider: Provider | None = None,
    spec: PromptSpec = WHATIF,
    context: dict | None = None,
    *,
    sector: str | None = None,
) -> Proposal:
    """Where the proposal comes from depends on mode; failures fall back to template.

    ``context``: extra JSON fields sent to the model with the question (never figures from
    the order: only what the question itself contains and the supported change kinds).
    ``sector``: a catalog sector whose cost heads are appended to the system prompt."""
    if provider is None and settings.mode == "template":
        return _template(question, None, spec)
    if provider is None and settings.mode == "recorded":
        return _recorded(question, settings, spec)
    if provider is None:
        if not settings.live_ready:
            return _template(question, "NOT_CONFIGURED", spec)
        provider = OpenAICompatibleProvider(
            api_key=settings.api_key.get_secret_value(),  # type: ignore[union-attr]
            base_url=settings.base_url,  # type: ignore[arg-type]
            model=settings.model,  # type: ignore[arg-type]
            timeout_seconds=settings.timeout_seconds,
            max_attempts=settings.max_attempts,
            max_output_tokens=settings.max_output_tokens,
        )
    user = json.dumps({"question": question} | (context or {}), ensure_ascii=False)
    reply = provider.complete_json(system_prompt(spec, sector), user)
    if isinstance(reply, ProviderFailure):
        return _template(question, reply.code, spec)
    intent = spec.check(reply.data)
    if intent is None:
        return _template(question, "INVALID_OUTPUT", spec)
    if provider.provenance == "live" and settings.capture_dir is not None:
        _capture(settings.capture_dir, question, reply.data, reply.model, reply.response_id,
                 spec.version)
    return Proposal(
        intent=intent,
        provenance=provider.provenance,
        model=reply.model,
        response_id=reply.response_id,
    )


def _capture(
    directory: Path, question: str, data: dict, model: str, response_id: str,
    version: str = PROMPT_VERSION,
) -> None:
    """Store a genuine provider answer for later replay. The question itself is not stored."""
    directory.mkdir(parents=True, exist_ok=True)
    record = {
        "origin": "provider_capture",
        "prompt_version": version,
        "question_sha256": question_key(question, version),
        "model": model,
        "response_id": response_id,
        "captured_at": datetime.now(UTC).isoformat(),
        "intent": data,
    }
    recording_path(directory, question, version).write_text(
        json.dumps(record, indent=1), encoding="utf-8"
    )


def _recorded(question: str, settings: AgentSettings, spec: PromptSpec = WHATIF) -> Proposal:
    if settings.recordings_dir is None:
        return _template(question, "RECORDING_NOT_FOUND", spec)
    path = recording_path(settings.recordings_dir, question, spec.version)
    if not path.is_file():  # never fall through to live
        return _template(question, "RECORDING_NOT_FOUND", spec)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError):
        return _template(question, "INVALID_RECORDING", spec)
    if (
        not isinstance(record, dict)
        or record.get("origin") != "provider_capture"
        or record.get("question_sha256") != question_key(question, spec.version)
    ):
        # Hand-written or mismatched files are never presented as recorded AI output.
        return _template(question, "RECORDING_NOT_GENUINE", spec)
    intent = spec.check(record.get("intent"))
    if intent is None:
        return _template(question, "INVALID_RECORDING", spec)
    return Proposal(
        intent=intent,
        provenance="recorded",
        model=record.get("model"),
        response_id=record.get("response_id"),
    )
