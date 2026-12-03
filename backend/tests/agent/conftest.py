import copy
import json
from pathlib import Path

import pytest

from orderfit_mobile.agent.settings import AgentSettings

SAMPLE = Path(__file__).resolve().parents[2] / "orderfit_mobile/agent/samples/of01_snapshot.json"


@pytest.fixture
def snapshot():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


@pytest.fixture
def frozen(snapshot):
    """A copy to prove the snapshot given to the agent is never modified."""
    return copy.deepcopy(snapshot)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in list(__import__("os").environ):
        if key.startswith("ORDERFIT_MOBILE_AI_"):
            monkeypatch.delenv(key)


@pytest.fixture
def template_settings():
    return AgentSettings(mode="template")


@pytest.fixture
def live_settings():
    return AgentSettings(
        mode="live",
        api_key="sk-test-not-real",
        base_url="https://ai.example.test/v1",
        model="test-model",
        timeout_seconds=1,
        max_attempts=2,
    )


def intent(*changes, status="changes", **extra):
    return {
        "status": status,
        "changes": list(changes),
        "clarification": None,
        "unsupported_reason": None,
    } | extra


@pytest.fixture
def records_confirmed(monkeypatch):
    """Simulates the mandatory P-06 backend change (integration guide, M1): the mapper passes
    the business's confirmed-records date as ``baseline_coverage``. Until Pantha's mapper does
    this, every real evaluation without a coverage statement is withheld (``NEEDS_INPUT``);
    ``test_coverage_boundaries.py`` pins that.
    Only the coverage statement is added; nothing else in the mapped input changes."""
    from orderfit_mobile.services import evaluations

    original = evaluations._to_engine_input

    def mapped(snapshot):
        ei = original(snapshot)
        raw = ei.model_dump(mode="python")
        raw["baseline_coverage"] = {"complete_through": "2027-03-31"}
        return type(ei).model_validate(raw)

    monkeypatch.setattr(evaluations, "_to_engine_input", mapped)
