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


def test_sampling_parameters_validation_and_provider_n(monkeypatch):
    import json

    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "server-key")

    with pytest.raises(AppError) as bad_p:
        agnes_client.generate_completions([{"role": "user", "content": "hi"}], top_p=1.5)
    assert bad_p.value.code == "invalid_sampling_params"

    captured_payloads = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_payloads.append(body)
        return httpx.Response(
            200,
            json={
                "id": "resp-multi",
                "model": "agnes-2.5-flash",
                "choices": [
                    {"index": i, "message": {"content": f'{{"source": "def sparse_gemm(A, B):\\n    return A @ B  # {i}"}}'}}
                    for i in range(5)
                ],
                "usage": {"prompt_tokens": 20, "completion_tokens": 50},
            },
        )

    res = agnes_client.generate_completions(
        [{"role": "user", "content": "optimize"}],
        temperature=0.7,
        top_p=0.9,
        max_tokens=1024,
        n=5,
        transport=httpx.MockTransport(handler),
    )
    assert res.fallback_used is False
    assert len(res.records) == 1
    assert len(res.records[0].choices) == 5
    assert captured_payloads[0]["top_p"] == 0.9
    assert captured_payloads[0]["temperature"] == 0.7
    assert captured_payloads[0]["max_tokens"] == 1024
    assert captured_payloads[0]["n"] == 5


def test_unsupported_n_triggers_controlled_fallback_with_partial_failure(monkeypatch):
    import json

    settings = get_settings()
    monkeypatch.setattr(settings, "agnes_api_key", "server-key")
    monkeypatch.setattr("app.ai.error_handler.time.sleep", lambda *_args, **_kwargs: None)
    calls = {"probe": 0, "fallback": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if "n" in body:
            calls["probe"] += 1
            return httpx.Response(400, json={"error": {"message": "Unsupported parameter: n"}})
        calls["fallback"] += 1
        if calls["fallback"] == 3:
            return httpx.Response(400, json={"error": "bad request on candidate 3"})
        return httpx.Response(
            200,
            json={
                "id": f"resp-{calls['fallback']}",
                "model": "agnes-2.5-flash",
                "choices": [{"message": {"content": '{"source": "def sparse_gemm(A, B):\\n    return A @ B"}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 12},
            },
        )

    res = agnes_client.generate_completions(
        [{"role": "user", "content": "optimize"}],
        n=5,
        transport=httpx.MockTransport(handler),
    )
    assert calls["probe"] == 1
    assert calls["fallback"] == 5
    assert res.fallback_used is True
    assert len(res.records) == 5
    succeeded = [r for r in res.records if r.error_code is None]
    failed = [r for r in res.records if r.error_code is not None]
    assert len(succeeded) == 4
    assert len(failed) == 1
