"""Provider adapter and configuration, with a fake HTTP opener (no network)."""

import io
import json
import urllib.error

import pytest
from pydantic import ValidationError

from orderfit_mobile.agent.provider import (
    MockProvider,
    OpenAICompatibleProvider,
    ProviderFailure,
    ProviderReply,
)
from orderfit_mobile.agent.settings import AgentSettings


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def chat(content, finish="stop", refusal=None):
    message = {"content": content if isinstance(content, str) else json.dumps(content)}
    if refusal:
        message["refusal"] = refusal
    return FakeResponse(
        json.dumps(
            {
                "id": "resp-1",
                "model": "m-1",
                "choices": [{"message": message, "finish_reason": finish}],
            }
        ).encode()
    )


def http_error(code, retry_after=None):
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else {}
    return urllib.error.HTTPError("https://ai.example.test", code, "x", headers, None)


def provider(outcomes, sleeps=None):
    calls = []

    def opener(request, timeout):
        calls.append((request, timeout))
        outcome = outcomes[len(calls) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    p = OpenAICompatibleProvider(
        api_key="sk-secret",
        base_url="https://ai.example.test/v1",
        model="m",
        timeout_seconds=3,
        max_attempts=2,
        opener=opener,
        sleep=(sleeps.append if sleeps is not None else lambda s: None),
    )
    return p, calls


def test_success_parses_json_and_sends_bearer_key_to_the_configured_url():
    p, calls = provider([chat({"status": "clarify"})])
    reply = p.complete_json("sys", json.dumps({"question": "q"}))
    assert isinstance(reply, ProviderReply)
    assert (reply.data, reply.model, reply.response_id) == ({"status": "clarify"}, "m-1", "resp-1")
    request, timeout = calls[0]
    assert request.full_url == "https://ai.example.test/v1/chat/completions"
    assert request.get_header("Authorization") == "Bearer sk-secret"
    assert timeout == 3
    assert json.loads(request.data)["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize(
    "outcome, code",
    [
        (http_error(401), "AUTH"),
        (http_error(403), "AUTH"),
        (http_error(400), "BAD_REQUEST"),
    ],
)
def test_caller_errors_are_not_retried(outcome, code):
    p, calls = provider([outcome, chat({})])
    assert p.complete_json("s", '{"question":"q"}').code == code
    assert len(calls) == 1


def test_rate_limit_is_retried_once_honouring_retry_after():
    sleeps = []
    p, calls = provider([http_error(429, retry_after=1), chat({"status": "clarify"})], sleeps)
    assert isinstance(p.complete_json("s", '{"question":"q"}'), ProviderReply)
    assert len(calls) == 2 and 1 <= sleeps[0] <= 1.25


def test_rate_limit_that_persists_returns_rate_limit():
    p, calls = provider([http_error(429), http_error(429)])
    assert p.complete_json("s", '{"question":"q"}').code == "RATE_LIMIT"
    assert len(calls) == 2


def test_a_long_retry_after_is_not_waited_for():
    p, calls = provider([http_error(429, retry_after=60), chat({})])
    assert p.complete_json("s", '{"question":"q"}').code == "RATE_LIMIT"
    assert len(calls) == 1


@pytest.mark.parametrize(
    "outcome, code",
    [
        (TimeoutError(), "TIMEOUT"),
        (TimeoutError(), "TIMEOUT"),
        (urllib.error.URLError(TimeoutError()), "TIMEOUT"),
        (urllib.error.URLError("refused"), "PROVIDER_UNAVAILABLE"),
        (http_error(503), "PROVIDER_UNAVAILABLE"),
    ],
)
def test_outages_and_timeouts_are_retried_then_reported(outcome, code):
    p, calls = provider([outcome, outcome])
    assert p.complete_json("s", '{"question":"q"}').code == code
    assert len(calls) == 2


@pytest.mark.parametrize(
    "response, code",
    [
        (chat("not json"), "INVALID_OUTPUT"),
        (chat("[1, 2]"), "INVALID_OUTPUT"),
        (chat({}, finish="length"), "INVALID_OUTPUT"),
        (chat({}, refusal="no"), "REFUSAL"),
        (FakeResponse(b"<html>"), "INVALID_OUTPUT"),
        (FakeResponse(b'{"choices": []}'), "INVALID_OUTPUT"),
    ],
)
def test_malformed_provider_output_is_typed(response, code):
    p, _ = provider([response])
    assert p.complete_json("s", '{"question":"q"}').code == code


def test_failures_never_carry_the_api_key():
    p, _ = provider([http_error(401)])
    assert "sk-secret" not in repr(p.complete_json("s", '{"question":"q"}'))


def test_mock_provider_is_labelled_mock_and_scripted():
    mock = MockProvider(replies={"hello": {"status": "clarify"}}, default="TIMEOUT")
    assert mock.provenance == "mock"
    assert isinstance(mock.complete_json("s", '{"question": " Hello "}'), ProviderReply)
    assert mock.complete_json("s", '{"question": "other"}') == ProviderFailure("TIMEOUT")


def test_settings_default_to_template_and_read_the_environment(monkeypatch):
    assert AgentSettings().mode == "template"
    monkeypatch.setenv("ORDERFIT_MOBILE_AI_MODE", "live")
    monkeypatch.setenv("ORDERFIT_MOBILE_AI_API_KEY", "sk-env")
    monkeypatch.setenv("ORDERFIT_MOBILE_AI_BASE_URL", "https://ai.example.test/v1")
    monkeypatch.setenv("ORDERFIT_MOBILE_AI_MODEL", "m")
    s = AgentSettings()
    assert s.mode == "live" and s.live_ready
    assert "sk-env" not in json.dumps(s.public_summary()) and "sk-env" not in repr(s)


def test_settings_reject_mock_mode_and_plain_http(monkeypatch):
    with pytest.raises(ValidationError):
        AgentSettings(mode="mock")
    with pytest.raises(ValidationError):
        AgentSettings(base_url="http://ai.example.test/v1")
    assert AgentSettings(base_url="http://localhost:9000/v1").base_url


def test_live_is_not_ready_without_key_url_and_model():
    assert not AgentSettings(mode="live").live_ready
    assert not AgentSettings(mode="live", api_key="k", base_url="https://x.test").live_ready
