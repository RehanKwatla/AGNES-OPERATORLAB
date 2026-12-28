import random
import time

import httpx

from app.core.errors import AppError


def call_with_retries(request, *, attempts: int = 3):
    delay = 0.4
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            response = request()
        except httpx.TimeoutException as exc:
            last = exc
            if attempt == attempts - 1:
                break
            time.sleep(delay + random.random() * 0.05)
            delay *= 2
            continue
        if response.status_code == 401:
            raise AppError(502, "agnes_unauthorized", "Agnes rejected the server API key.", {"retry_count": attempt})
        if response.status_code == 429 or response.status_code >= 500:
            last = AppError(503, "agnes_unavailable", "Agnes is unavailable.", {"retry_count": attempt})
            if attempt == attempts - 1:
                break
            time.sleep(delay + random.random() * 0.05)
            delay *= 2
            continue
        if response.status_code >= 400:
            raise AppError(502, "agnes_error", "Agnes returned an error response.", {"retry_count": attempt})
        return response, attempt
    if isinstance(last, AppError):
        raise last
    raise AppError(504, "agnes_timeout", "Agnes did not respond before the timeout.", {"retry_count": attempts - 1})
