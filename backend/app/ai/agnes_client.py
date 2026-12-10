import httpx

from app.ai.error_handler import call_with_retries
from app.config import get_settings
from app.core.errors import AppError


def chat(messages: list[dict], *, transport: httpx.BaseTransport | None = None) -> tuple[dict, int]:
    settings = get_settings()
    if not settings.agnes_api_key:
        raise AppError(503, "agnes_unconfigured", "AGNES_API_KEY is not configured on the server.")
    url = settings.agnes_base_url.rstrip("/") + "/chat/completions"
    payload = {"model": settings.agnes_model, "messages": messages, "temperature": 0.2}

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
        raise AppError(502, "agnes_malformed", "Agnes returned a response that was not JSON.") from exc
    return body, retries
