import json

from app.ai.schemas import Finding
from app.core.errors import AppError


def message_text(body: dict) -> str:
    try:
        return str(body["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError) as exc:
        raise AppError(502, "agnes_malformed", "Agnes response did not include a message.") from exc


def usage(body: dict) -> tuple[int | None, int | None, str | None]:
    block = body.get("usage") if isinstance(body, dict) else None
    if not isinstance(block, dict):
        return None, None, body.get("id") if isinstance(body, dict) else None
    prompt = block.get("prompt_tokens")
    completion = block.get("completion_tokens")
    return (
        int(prompt) if isinstance(prompt, int) else None,
        int(completion) if isinstance(completion, int) else None,
        body.get("id") if isinstance(body.get("id"), str) else None,
    )


def parse_analysis(text: str) -> tuple[str, list[Finding]]:
    try:
        payload = json.loads(_json_object(text))
        summary = str(payload["summary"])
        findings = [Finding.model_validate(item) for item in payload.get("findings", [])]
    except (ValueError, KeyError, TypeError) as exc:
        raise AppError(502, "agnes_malformed", "Agnes analysis was not valid JSON.") from exc
    cleaned = []
    for finding in findings:
        if finding.measured:
            cleaned.append(finding.model_copy(update={"measured": False, "evidence": finding.evidence + " Claim of a measurement was removed because no profiler samples were sent."}))
        else:
            cleaned.append(finding)
    return summary, cleaned


def parse_source(text: str) -> str:
    try:
        payload = json.loads(_json_object(text))
        source = str(payload["source"])
    except (ValueError, KeyError, TypeError) as exc:
        raise AppError(502, "agnes_malformed", "Agnes suggestion was not valid JSON.") from exc
    if "def sparse_gemm" not in source:
        raise AppError(502, "agnes_malformed", "Agnes suggestion did not define sparse_gemm.")
    return source


def _json_object(text: str) -> str:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        return text
    return text[start : end + 1]
