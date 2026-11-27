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
