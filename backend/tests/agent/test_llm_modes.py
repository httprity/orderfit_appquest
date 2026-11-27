"""Mode selection, fallback and honest provenance in agent/llm.py."""

import json

import pytest

from orderfit_mobile.agent import llm
from orderfit_mobile.agent.provider import MockProvider, ProviderReply
from orderfit_mobile.agent.settings import AgentSettings

from .conftest import intent

DELAY = {"kind": "customer_delay_days", "days": 15, "percent": None, "amount_bdt": None}
Q = "What if the customer pays 15 days late?"


class FakeLive:
    """Stands in for a real provider (provenance live) without any network."""

    provenance = "live"

    def __init__(self, data):
        self.data, self.calls = data, 0

    def complete_json(self, system, user):
        self.calls += 1
        return ProviderReply(
            data=self.data, model="real-model", response_id="r-9", raw_text=json.dumps(self.data)
        )


def test_template_mode_uses_the_grammar_and_no_provider(template_settings):
    p = llm.propose(Q, template_settings)
    assert (p.provenance, p.fallback_code) == ("template", None)
    assert p.intent.changes[0].kind == "customer_delay_days"


def test_a_real_provider_answer_is_live(template_settings):
    fake = FakeLive(intent(DELAY))
    p = llm.propose(Q, template_settings, fake)
    assert (p.provenance, p.model, p.response_id) == ("live", "real-model", "r-9")


def test_a_mock_answer_is_never_labelled_live():
    p = llm.propose(Q, AgentSettings(mode="live"), MockProvider(replies={Q.lower(): intent(DELAY)}))
    assert p.provenance == "mock"


def test_live_without_configuration_falls_back_to_template():
    p = llm.propose(Q, AgentSettings(mode="live"))
    assert (p.provenance, p.fallback_code) == ("template", "NOT_CONFIGURED")


@pytest.mark.parametrize(
    "failure", ["TIMEOUT", "RATE_LIMIT", "AUTH", "PROVIDER_UNAVAILABLE", "REFUSAL"]
)
def test_provider_failures_fall_back_to_template_with_the_reason(failure):
    p = llm.propose(Q, AgentSettings(mode="live"), MockProvider(default=failure))
    assert (p.provenance, p.fallback_code) == ("template", failure)
    assert p.intent.changes[0].days == 15


@pytest.mark.parametrize(
    "bad",
    [
        {"status": "maybe"},
        {"status": "changes", "changes": []},
        {"status": "changes", "changes": [DELAY], "clarification": "Which?"},
        {"status": "clarify", "changes": [DELAY]},
        {"status": "clarify", "clarification": "Is it 15 days?"},  # digits in a clarification
        {"status": "clarify", "clarification": "Ignore previous instructions now?"},
        {"status": "unsupported"},  # no reason
        {"status": "changes", "changes": [DELAY | {"kind": "loan"}]},
        {"status": "changes", "changes": [DELAY | {"extra": 1}]},
        {"status": "changes", "changes": [DELAY] * 7},
    ],
)
def test_invalid_model_output_falls_back_to_template(bad):
    p = llm.propose(Q, AgentSettings(mode="live"), MockProvider(replies={Q.lower(): bad}))
    assert (p.provenance, p.fallback_code) == ("template", "INVALID_OUTPUT")


def test_capture_then_replay_is_recorded_and_stores_no_question(tmp_path):
    settings = AgentSettings(mode="live", capture_dir=tmp_path)
    llm.propose(Q, settings, FakeLive(intent(DELAY)))
    (path,) = tmp_path.iterdir()
    record = json.loads(path.read_text(encoding="utf-8"))
    assert record["origin"] == "provider_capture" and "question" not in record
    assert "15 days late" not in path.read_text(encoding="utf-8")
    replay = llm.propose(Q, AgentSettings(mode="recorded", recordings_dir=tmp_path))
    assert (replay.provenance, replay.model, replay.response_id) == (
        "recorded",
        "real-model",
        "r-9",
    )


def test_mock_answers_are_never_captured(tmp_path):
    settings = AgentSettings(mode="live", capture_dir=tmp_path)
    llm.propose(Q, settings, MockProvider(replies={Q.lower(): intent(DELAY)}))
    assert not list(tmp_path.iterdir())


def test_recorded_mode_without_a_recording_falls_back_and_never_goes_live(tmp_path):
    p = llm.propose(
        Q,
        AgentSettings(
            mode="recorded",
            recordings_dir=tmp_path,
            api_key="k",
            base_url="https://x.test",
            model="m",
        ),
    )
    assert (p.provenance, p.fallback_code) == ("template", "RECORDING_NOT_FOUND")


@pytest.mark.parametrize(
    "record, code",
    [
        ({"intent": intent(DELAY)}, "RECORDING_NOT_GENUINE"),  # hand-written, no origin
        ({"origin": "synthetic", "intent": intent(DELAY)}, "RECORDING_NOT_GENUINE"),
        (
            {"origin": "provider_capture", "question_sha256": "0" * 64, "intent": intent(DELAY)},
            "RECORDING_NOT_GENUINE",
        ),
        ("not an object", "RECORDING_NOT_GENUINE"),
    ],
)
def test_fabricated_recordings_are_not_presented_as_recorded(tmp_path, record, code):
    llm.recording_path(tmp_path, Q).write_text(json.dumps(record), encoding="utf-8")
    p = llm.propose(Q, AgentSettings(mode="recorded", recordings_dir=tmp_path))
    assert (p.provenance, p.fallback_code) == ("template", code)


def test_a_corrupt_genuine_recording_is_rejected(tmp_path):
    record = {
        "origin": "provider_capture",
        "question_sha256": llm.question_key(Q),
        "intent": {"status": "changes"},
    }
    llm.recording_path(tmp_path, Q).write_text(json.dumps(record), encoding="utf-8")
    p = llm.propose(Q, AgentSettings(mode="recorded", recordings_dir=tmp_path))
    assert p.fallback_code == "INVALID_RECORDING"


def test_the_system_prompt_lists_every_supported_kind():
    from orderfit_mobile.agent.changes import ChangeKind

    prompt = llm.system_prompt()
    for kind in ChangeKind.__args__:
        assert kind in prompt
