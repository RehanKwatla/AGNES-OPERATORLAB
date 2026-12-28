import math
from dataclasses import dataclass, field

import httpx

from app.ai.error_handler import call_with_retries
from app.config import get_settings
from app.core.errors import AppError

MIN_TEMPERATURE = 0.0
MAX_TEMPERATURE = 2.0
MIN_TOP_P = 0.0
MAX_TOP_P = 1.0
MIN_MAX_TOKENS = 1
MAX_MAX_TOKENS = 8192
MIN_CANDIDATES = 1
MAX_CANDIDATES = 10


@dataclass
class ProviderCompletionRecord:
    response_id: str | None
    model: str
    choices: list[dict]
    prompt_tokens: int | None
    completion_tokens: int | None
    retry_count: int | None
    error_code: str | None = None
    error_message: str | None = None
    total_tokens: int | None = None
    cached_tokens: int | None = None


@dataclass
class MultiCompletionResponse:
    records: list[ProviderCompletionRecord] = field(default_factory=list)
    telemetry_records: list[ProviderCompletionRecord] = field(default_factory=list)
    fallback_used: bool = False
    unsupported_n_reason: str | None = None


def validate_sampling_params(
    *,
    temperature: float,
    top_p: float,
    max_tokens: int,
    n: int,
) -> None:
    if (
        isinstance(temperature, bool)
        or not isinstance(temperature, (int, float))
        or not math.isfinite(float(temperature))
        or not (MIN_TEMPERATURE <= float(temperature) <= MAX_TEMPERATURE)
    ):
        raise AppError(422, "invalid_sampling_params", f"temperature must be between {MIN_TEMPERATURE} and {MAX_TEMPERATURE}.")
    if (
        isinstance(top_p, bool)
        or not isinstance(top_p, (int, float))
        or not math.isfinite(float(top_p))
        or not (MIN_TOP_P < float(top_p) <= MAX_TOP_P)
    ):
        raise AppError(422, "invalid_sampling_params", f"top_p must be in ({MIN_TOP_P}, {MAX_TOP_P}].")
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not (MIN_MAX_TOKENS <= max_tokens <= MAX_MAX_TOKENS):
        raise AppError(422, "invalid_sampling_params", f"max_tokens must be an integer between {MIN_MAX_TOKENS} and {MAX_MAX_TOKENS}.")
    if isinstance(n, bool) or not isinstance(n, int) or not (MIN_CANDIDATES <= n <= MAX_CANDIDATES):
        raise AppError(422, "invalid_sampling_params", f"n must be an integer between {MIN_CANDIDATES} and {MAX_CANDIDATES}.")


def _is_unsupported_param_error(response: httpx.Response, param_name: str) -> tuple[bool, str]:
    if response.status_code not in {400, 404, 422}:
        return False, ""
    text = response.text.lower()
    if param_name.lower() in text and any(
        hint in text for hint in ("unsupported", "not supported", "unknown", "invalid", "unrecognized", "extra", "multiple")
    ):
        return True, response.text[:300]
    return False, ""


def _post_chat_completion(
    payload: dict,
    *,
    transport: httpx.BaseTransport | None = None,
) -> tuple[dict, int]:
    settings = get_settings()
    if not settings.agnes_api_key:
        raise AppError(503, "agnes_unconfigured", "AGNES_API_KEY is not configured on the server.")
    url = settings.agnes_base_url.rstrip("/") + "/chat/completions"

    def request():
        with httpx.Client(transport=transport, timeout=settings.agnes_timeout_seconds) as client:
            return client.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {settings.agnes_api_key}"},
            )

    response, retries = call_with_retries(request)
    try:
        body = response.json()
    except ValueError as exc:
        raise AppError(502, "agnes_malformed", "Agnes returned a response that was not JSON.", {"retry_count": retries}) from exc
    return body, retries


def chat(
    messages: list[dict],
    *,
    temperature: float = 0.2,
    top_p: float | None = None,
    max_tokens: int | None = None,
    n: int | None = None,
    transport: httpx.BaseTransport | None = None,
) -> tuple[dict, int]:
    settings = get_settings()
    validate_sampling_params(
        temperature=temperature,
        top_p=1.0 if top_p is None else top_p,
        max_tokens=1024 if max_tokens is None else max_tokens,
        n=1 if n is None else n,
    )
    payload: dict = {
        "model": settings.agnes_model,
        "messages": messages,
        "temperature": float(temperature),
    }
    if top_p is not None:
        payload["top_p"] = float(top_p)
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if n is not None:
        payload["n"] = n
    return _post_chat_completion(payload, transport=transport)


def _extract_usage(body: dict, default_model: str) -> tuple[str | None, str, int | None, int | None, int | None, int | None]:
    usage = body.get("usage") if isinstance(body, dict) else None
    def token_count(value) -> int | None:
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None

    prompt_tokens = token_count(usage.get("prompt_tokens")) if isinstance(usage, dict) else None
    completion_tokens = token_count(usage.get("completion_tokens")) if isinstance(usage, dict) else None
    total_tokens = token_count(usage.get("total_tokens")) if isinstance(usage, dict) else None
    prompt_details = usage.get("prompt_tokens_details") if isinstance(usage, dict) else None
    cached_tokens = token_count(prompt_details.get("cached_tokens")) if isinstance(prompt_details, dict) else None
    response_id = body.get("id") if isinstance(body.get("id"), str) else None
    model = body.get("model") if isinstance(body.get("model"), str) else default_model
    return response_id, model, prompt_tokens, completion_tokens, total_tokens, cached_tokens


def generate_completions(
    messages: list[dict],
    *,
    temperature: float = 0.7,
    top_p: float = 0.9,
    max_tokens: int = 4096,
    n: int = 5,
    transport: httpx.BaseTransport | None = None,
) -> MultiCompletionResponse:
    """Request `n` completions using Nucleus Sampling, with controlled fallback if `n` is unsupported."""
    settings = get_settings()
    validate_sampling_params(temperature=temperature, top_p=top_p, max_tokens=max_tokens, n=n)
    if not settings.agnes_api_key:
        raise AppError(503, "agnes_unconfigured", "AGNES_API_KEY is not configured on the server.")

    url = settings.agnes_base_url.rstrip("/") + "/chat/completions"
    base_payload: dict = {
        "model": settings.agnes_model,
        "messages": messages,
        "temperature": float(temperature),
        "top_p": float(top_p),
        "max_tokens": max_tokens,
    }

    if n == 1:
        body, retries = _post_chat_completion(base_payload, transport=transport)
        resp_id, model, pt, ct, tt, cached = _extract_usage(body, settings.agnes_model)
        choices = body.get("choices") if isinstance(body.get("choices"), list) else []
        record = ProviderCompletionRecord(resp_id, model, choices, pt, ct, retries, total_tokens=tt, cached_tokens=cached)
        return MultiCompletionResponse(
            records=[record],
            telemetry_records=[record],
            fallback_used=False,
        )

    # Probe provider-supported `n` in a single request first.
    probe_payload = {**base_payload, "n": n}
    last_probe_response: list[httpx.Response] = []
    probe_retry_count: int | None = None

    def probe_request():
        with httpx.Client(transport=transport, timeout=settings.agnes_timeout_seconds) as client:
            resp = client.post(
                url,
                json=probe_payload,
                headers={"Authorization": f"Bearer {settings.agnes_api_key}"},
            )
            last_probe_response.clear()
            last_probe_response.append(resp)
            return resp

    try:
        response, retries = call_with_retries(probe_request)
        try:
            body = response.json()
        except ValueError as exc:
            raise AppError(502, "agnes_malformed", "Agnes returned a response that was not JSON.", {"retry_count": retries}) from exc
        choices = body.get("choices") if isinstance(body.get("choices"), list) else []
        resp_id, model, pt, ct, tt, cached = _extract_usage(body, settings.agnes_model)
        if len(choices) >= n:
            record = ProviderCompletionRecord(resp_id, model, choices[:n], pt, ct, retries, total_tokens=tt, cached_tokens=cached)
            return MultiCompletionResponse(
                records=[record],
                telemetry_records=[record],
                fallback_used=False,
            )
        # Provider accepted request without error, but returned fewer than `n` choices (e.g. ignored or capped `n`).
        if 0 < len(choices) < n:
            records = [ProviderCompletionRecord(resp_id, model, choices, pt, ct, retries, total_tokens=tt, cached_tokens=cached)]
            remaining = n - len(choices)
            for _ in range(remaining):
                try:
                    fb_body, fb_retries = _post_chat_completion(base_payload, transport=transport)
                    fb_id, fb_model, fb_pt, fb_ct, fb_tt, fb_cached = _extract_usage(fb_body, settings.agnes_model)
                    fb_choices = fb_body.get("choices") if isinstance(fb_body.get("choices"), list) else []
                    records.append(ProviderCompletionRecord(fb_id, fb_model, fb_choices[:1], fb_pt, fb_ct, fb_retries, total_tokens=fb_tt, cached_tokens=fb_cached))
                except AppError as fb_exc:
                    records.append(
                        ProviderCompletionRecord(
                            None, settings.agnes_model, [], None, None, fb_exc.details.get("retry_count"),
                            error_code=fb_exc.code, error_message=fb_exc.message,
                        )
                    )
            return MultiCompletionResponse(
                records=records,
                telemetry_records=records,
                fallback_used=True,
                unsupported_n_reason=f"Provider returned {len(choices)} choice(s) for n={n}; completed via controlled fallback.",
            )
        record = ProviderCompletionRecord(resp_id, model, choices, pt, ct, retries, total_tokens=tt, cached_tokens=cached)
        return MultiCompletionResponse(
            records=[record],
            telemetry_records=[record],
            fallback_used=False,
        )
    except AppError as exc:
        if exc.code != "agnes_error":
            raise
        if not last_probe_response:
            raise
        probe_retry_count = exc.details.get("retry_count")
        unsupported, reason = _is_unsupported_param_error(last_probe_response[0], "n")
        if not unsupported:
            raise

    # Controlled fallback: `n` is unsupported -> execute `n` separate requests.
    probe_record = ProviderCompletionRecord(
        None,
        settings.agnes_model,
        [],
        None,
        None,
        probe_retry_count,
        error_code="agnes_unsupported_n",
        error_message="Provider rejected multi-choice request parameter.",
    )
    records: list[ProviderCompletionRecord] = []
    for _ in range(n):
        try:
            fb_body, fb_retries = _post_chat_completion(base_payload, transport=transport)
            fb_id, fb_model, fb_pt, fb_ct, fb_tt, fb_cached = _extract_usage(fb_body, settings.agnes_model)
            fb_choices = fb_body.get("choices") if isinstance(fb_body.get("choices"), list) else []
            records.append(ProviderCompletionRecord(fb_id, fb_model, fb_choices[:1], fb_pt, fb_ct, fb_retries, total_tokens=fb_tt, cached_tokens=fb_cached))
        except AppError as fb_exc:
            records.append(
                ProviderCompletionRecord(
                    None, settings.agnes_model, [], None, None, fb_exc.details.get("retry_count"),
                    error_code=fb_exc.code, error_message=fb_exc.message,
                )
            )
    return MultiCompletionResponse(
        records=records,
        telemetry_records=[probe_record, *records],
        fallback_used=True,
        unsupported_n_reason=reason or "Provider rejected parameter 'n'; executed controlled repeated requests.",
    )
