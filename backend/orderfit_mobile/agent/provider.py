"""Provider adapters. Only ``agent/llm.py`` uses these.

One real adapter (OpenAI-compatible Chat Completions over HTTPS, standard library only, so
no SDK dependency) and one mock adapter for tests and the developer CLI. Each adapter
returns a parsed JSON object or a typed ``ProviderFailure``; it never raises for provider
problems and never interprets business meaning.
"""

from __future__ import annotations

import json
import random
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, Protocol

from orderfit_mobile.http_transport import RefuseRedirects

FailureCode = Literal[
    "NOT_CONFIGURED",
    "TIMEOUT",
    "RATE_LIMIT",
    "AUTH",
    "PROVIDER_UNAVAILABLE",
    "INVALID_OUTPUT",
    "REFUSAL",
    "BAD_REQUEST",
]
RETRYABLE = {"TIMEOUT", "RATE_LIMIT", "PROVIDER_UNAVAILABLE"}


@dataclass(frozen=True)
class ProviderReply:
    data: dict
    model: str
    response_id: str
    raw_text: str


@dataclass(frozen=True)
class ProviderFailure:
    code: FailureCode
    detail: str = ""


class Provider(Protocol):
    # "live" for a real provider; "mock" for simulated responses (never shown as live).
    provenance: Literal["live", "mock"]

    def complete_json(self, system: str, user: str) -> ProviderReply | ProviderFailure: ...


@dataclass
class OpenAICompatibleProvider:
    """POST {base_url}/chat/completions with ``response_format = json_object``."""

    api_key: str
    base_url: str
    model: str
    timeout_seconds: float = 20
    max_attempts: int = 2
    max_output_tokens: int = 800
    sleep: Callable[[float], None] = time.sleep
    opener: Callable = field(
        default_factory=lambda: urllib.request.build_opener(RefuseRedirects()).open
    )
    provenance: Literal["live", "mock"] = "live"

    def complete_json(self, system: str, user: str) -> ProviderReply | ProviderFailure:
        body = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0,
                "max_tokens": self.max_output_tokens,
            }
        ).encode()
        last: ProviderFailure = ProviderFailure("PROVIDER_UNAVAILABLE")
        for attempt in range(1, self.max_attempts + 1):
            result, retry_after = self._once(body)
            if isinstance(result, ProviderReply) or result.code not in RETRYABLE:
                return result
            last = result
            if attempt == self.max_attempts:
                break
            delay = retry_after if retry_after is not None else 0.5 * 2 ** (attempt - 1)
            if delay > 5:  # the provider asked for longer than a request should wait
                break
            self.sleep(delay + random.uniform(0, delay / 4))
        return last

    def _once(self, body: bytes):
        request = urllib.request.Request(
            self.base_url.rstrip("/") + "/chat/completions",
            data=body,
            method="POST",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
        )
        try:
            with self.opener(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            retry_after = _retry_after(exc)
            if exc.code in (401, 403):
                return ProviderFailure("AUTH", f"HTTP {exc.code}"), None
            if exc.code == 429:
                return ProviderFailure("RATE_LIMIT", "HTTP 429"), retry_after
            if exc.code >= 500 or exc.code == 408:
                return ProviderFailure("PROVIDER_UNAVAILABLE", f"HTTP {exc.code}"), retry_after
            return ProviderFailure("BAD_REQUEST", f"HTTP {exc.code}"), None
        except TimeoutError:
            return ProviderFailure("TIMEOUT"), None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                return ProviderFailure("TIMEOUT"), None
            return ProviderFailure("PROVIDER_UNAVAILABLE", "connection failed"), None
        except (ValueError, UnicodeDecodeError):
            return ProviderFailure("INVALID_OUTPUT", "response is not JSON"), None
        return _parse_chat(payload, self.model), None


def _retry_after(exc) -> float | None:
    try:
        value = float(exc.headers.get("Retry-After"))
    except (AttributeError, TypeError, ValueError):
        return None
    return value if value >= 0 else None


def _parse_chat(payload, model: str) -> ProviderReply | ProviderFailure:
    try:
        choice = payload["choices"][0]
        message = choice["message"]
        if message.get("refusal"):
            return ProviderFailure("REFUSAL")
        if choice.get("finish_reason") not in (None, "stop"):
            return ProviderFailure("INVALID_OUTPUT", f"finish_reason={choice.get('finish_reason')}")
        text = message["content"]
        data = json.loads(text)
        if not isinstance(data, dict):
            return ProviderFailure("INVALID_OUTPUT", "not a JSON object")
        return ProviderReply(
            data=data,
            model=str(payload.get("model") or model),
            response_id=str(payload.get("id") or ""),
            raw_text=text,
        )
    except (KeyError, IndexError, TypeError, ValueError):
        return ProviderFailure("INVALID_OUTPUT", "unexpected response shape")


@dataclass
class MockProvider:
    """Deterministic simulated provider for tests and the CLI. Results are labelled mock.

    ``replies`` maps a question (exact, stripped, lower-cased) to either a JSON object the
    simulated model returns or a failure code. ``default`` applies to anything else.
    """

    replies: dict[str, dict | str] = field(default_factory=dict)
    default: dict | str = "PROVIDER_UNAVAILABLE"
    calls: list[str] = field(default_factory=list)
    provenance: Literal["live", "mock"] = "mock"

    def complete_json(self, system: str, user: str) -> ProviderReply | ProviderFailure:
        question = json.loads(user)["question"].strip().lower()
        self.calls.append(question)
        reply = self.replies.get(question, self.default)
        if isinstance(reply, str):
            return ProviderFailure(reply)  # type: ignore[arg-type]
        return ProviderReply(
            data=reply,
            model="mock",
            response_id=f"mock-{len(self.calls)}",
            raw_text=json.dumps(reply),
        )
