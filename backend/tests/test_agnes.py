import httpx
import pytest

from app.ai import agnes_client
from app.ai.error_handler import call_with_retries
from app.ai.response_parser import parse_analysis
from app.config import get_settings
from app.core.errors import AppError


def test_missing_key_does_not_call_the_network(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "")
    with pytest.raises(AppError) as caught:
        agnes_client.chat([{"role": "user", "content": "hi"}])
    assert caught.value.code == "agnes_unconfigured"


def test_unauthorized_is_not_retried(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "server-key")
    monkeypatch.setattr("app.ai.error_handler.time.sleep", lambda *_args, **_kwargs: None)
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(401, json={"error": "no"})

    with pytest.raises(AppError) as caught:
        agnes_client.chat([{"role": "user", "content": "hi"}], transport=httpx.MockTransport(handler))
    assert caught.value.code == "agnes_unauthorized"
    assert calls["count"] == 1


def test_rate_limit_then_success(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "server-key")
    monkeypatch.setattr("app.ai.error_handler.time.sleep", lambda *_args, **_kwargs: None)
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(429, json={})
        return httpx.Response(
            200,
            json={
                "id": "resp-1",
                "model": "agnes-2.5-flash",
                "choices": [{"message": {"content": '{"summary":"No measured timing.","findings":[{"severity":"info","title":"Python loops","evidence":"The source uses nested loops.","action":"Try a library product.","measured":true}]}'}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 7},
            },
        )

    body, retries = agnes_client.chat([{"role": "user", "content": "hi"}], transport=httpx.MockTransport(handler))
    summary, findings = parse_analysis(body["choices"][0]["message"]["content"])
    assert retries == 1
    assert summary == "No measured timing."
    assert findings[0].measured is False
    assert body["usage"]["prompt_tokens"] == 11


def test_malformed_and_timeout(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "server-key")
    monkeypatch.setattr("app.ai.error_handler.time.sleep", lambda *_args, **_kwargs: None)

    def malformed(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not-json")

    with pytest.raises(AppError) as caught:
        agnes_client.chat([{"role": "user", "content": "hi"}], transport=httpx.MockTransport(malformed))
    assert caught.value.code == "agnes_malformed"

    def explode():
        raise httpx.TimeoutException("timed out")

    with pytest.raises(AppError) as timed:
        call_with_retries(explode, attempts=2)
    assert timed.value.code == "agnes_timeout"
