import hashlib
from datetime import datetime, timezone

from app.ai.agnes_client import chat
from app.ai.prompt_builder import PROMPT_VERSION, analysis_messages
from app.ai.response_parser import message_text, parse_analysis, usage
from app.ai.schemas import AnalysisResult


def analyze_source(*, operator: str, source: str, rows: int, cols: int, density: float | None) -> AnalysisResult:
    started = datetime.now(timezone.utc)
    messages = analysis_messages(operator=operator, source=source, rows=rows, cols=cols, density=density)
    body, retries = chat(messages)
    summary, findings = parse_analysis(message_text(body))
    prompt_tokens, completion_tokens, response_id = usage(body)
    elapsed = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
    return AnalysisResult(
        summary=summary,
        findings=findings,
        prompt_version=PROMPT_VERSION,
        model=body.get("model") if isinstance(body.get("model"), str) else "agnes-2.5-flash",
        input_hash=hashlib.sha256(source.encode("utf-8")).hexdigest(),
        response_id=response_id,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        duration_ms=max(elapsed, 0),
        retry_count=retries,
        created_at=started.isoformat(),
    )
