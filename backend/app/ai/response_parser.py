import ast
import hashlib
import json

from app.ai.schemas import CandidateValidationResult, Finding
from app.core.errors import AppError


def message_text(body: dict) -> str:
    try:
        return str(body["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError) as exc:
        raise AppError(502, "agnes_malformed", "Agnes response did not include a message.") from exc


def choice_text(choice: dict) -> str:
    try:
        return str(choice["message"]["content"])
    except (KeyError, TypeError) as exc:
        raise AppError(502, "agnes_malformed", "Agnes choice did not include message content.") from exc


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


def extract_candidate_payload(text: str) -> tuple[str, str | None]:
    """Extract (source_code, strategy_note) from a single LLM completion text."""
    stripped = text.strip()
    if not stripped:
        raise ValueError("Empty completion text.")
    try:
        payload = json.loads(_json_object(stripped))
        if not isinstance(payload, dict) or "source" not in payload:
            raise ValueError("Completion JSON missing 'source' key.")
        source = str(payload["source"])
        strategy = str(payload["strategy"]).strip() if payload.get("strategy") else None
        return source, strategy
    except (ValueError, KeyError, TypeError) as exc:
        # Also support fenced python blocks if JSON wrapper was omitted
        if "```python" in stripped:
            start = stripped.find("```python") + len("```python")
            end = stripped.find("```", start)
            if end > start:
                return stripped[start:end].strip(), None
        raise ValueError("Candidate completion was not valid JSON with 'source'.") from exc


def validate_candidate_ast(source: str, expected_name: str = "sparse_gemm", expected_args: int = 2) -> CandidateValidationResult:
    """Validate Python syntax and function signature via AST without executing code."""
    if not source or not source.strip():
        return CandidateValidationResult(valid=False, status="empty", error="Candidate source is empty.")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return CandidateValidationResult(
            valid=False,
            status="invalid_syntax",
            error=f"SyntaxError at line {exc.lineno}: {exc.msg}",
        )
    matching_funcs = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == expected_name
    ]
    if not matching_funcs:
        return CandidateValidationResult(
            valid=False,
            status="invalid_signature",
            error=f"Top-level function `{expected_name}` was not found.",
        )
    fn = matching_funcs[-1]
    pos_args = len(fn.args.posonlyargs) + len(fn.args.args)
    required_args = pos_args - len(fn.args.defaults)
    has_vararg = fn.args.vararg is not None
    if not (required_args <= expected_args <= pos_args or (has_vararg and required_args <= expected_args)):
        return CandidateValidationResult(
            valid=False,
            status="invalid_signature",
            error=f"Function `{expected_name}` must accept {expected_args} positional arguments.",
        )
    return CandidateValidationResult(valid=True, status="valid", error=None)


def normalize_and_hash_source(source: str) -> tuple[str, str]:
    """Return (raw_sha256, normalized_ast_sha256) for deduplication."""
    raw_sha = hashlib.sha256(source.encode("utf-8")).hexdigest()
    try:
        tree = ast.parse(source)
        normalized = ast.dump(tree, annotate_fields=True, include_attributes=False)
    except SyntaxError:
        normalized = "\n".join(line.strip() for line in source.splitlines() if line.strip())
    norm_sha = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return raw_sha, norm_sha


def _json_object(text: str) -> str:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        return text
    return text[start : end + 1]
