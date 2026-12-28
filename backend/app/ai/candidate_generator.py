import hashlib
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx

from app.ai.agnes_client import generate_completions
from app.ai.prompt_builder import (
    BLOCKED_GEMM_PROMPT_VERSION,
    DOT_PRODUCT_PROMPT_VERSION,
    FINITE_DIFFERENCE_PROMPT_VERSION,
    FIR_CONVOLUTION_PROMPT_VERSION,
    GENERATION_PROMPT_VERSION,
    LAYER_NORM_PROMPT_VERSION,
    PREFIX_SCAN_PROMPT_VERSION,
    TREE_REDUCTION_PROMPT_VERSION,
    blocked_gemm_generation_messages,
    candidate_generation_messages,
    dot_product_generation_messages,
    finite_difference_generation_messages,
    fir_convolution_generation_messages,
    layer_norm_generation_messages,
    prefix_scan_generation_messages,
    tree_reduction_generation_messages,
)
from app.ai.response_parser import (
    choice_text,
    extract_candidate_payload,
    normalize_and_hash_source,
    validate_candidate_ast,
)
from app.ai.schemas import (
    CandidateBatch,
    CandidateGenerationRequest,
    CandidateGenerationResult,
    GeneratedCandidate,
    ProviderUsageRequest,
)
from app.config import get_settings
from app.core.capabilities import get_capability
from app.core.errors import AppError


def generate_candidates(
    request: CandidateGenerationRequest,
    *,
    operator: str = "sparse-gemm",
    rows: int | None = None,
    cols: int | None = None,
    inner_dim: int | None = None,
    density: float | None = None,
    dtype: str = "float64",
    batch_id: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> CandidateGenerationResult:
    """Generate, validate, and deduplicate candidates via Nucleus Sampling."""
    capability = get_capability(operator)
    if not capability.candidate_generation_supported:
        raise AppError(
            422,
            "unsupported_operator",
            f"Candidate generation is not enabled for '{operator}'.",
        )
    started = datetime.now(timezone.utc)
    resolved_batch_id = batch_id or str(uuid.uuid4())
    parent_sha256 = hashlib.sha256(request.source_code.encode("utf-8")).hexdigest()
    if operator == "dot-product":
        prompt_version = DOT_PRODUCT_PROMPT_VERSION
        messages = dot_product_generation_messages(
            source=request.source_code,
            instructions=request.instructions,
            rows=rows,
            dtype=dtype,
        )
    elif operator == "layer-normalization":
        prompt_version = LAYER_NORM_PROMPT_VERSION
        messages = layer_norm_generation_messages(
            source=request.source_code,
            instructions=request.instructions,
            rows=rows,
            dtype=dtype,
        )
    elif operator == "blocked-gemm":
        prompt_version = BLOCKED_GEMM_PROMPT_VERSION
        messages = blocked_gemm_generation_messages(
            source=request.source_code,
            instructions=request.instructions,
            rows=rows,
            cols=cols,
            inner_dim=inner_dim,
            dtype=dtype,
        )
    elif operator == "tree-reduction":
        prompt_version = TREE_REDUCTION_PROMPT_VERSION
        messages = tree_reduction_generation_messages(
            source=request.source_code,
            instructions=request.instructions,
            rows=rows,
            dtype=dtype,
        )
    elif operator == "prefix-scan":
        prompt_version = PREFIX_SCAN_PROMPT_VERSION
        messages = prefix_scan_generation_messages(
            source=request.source_code,
            instructions=request.instructions,
            rows=rows,
            dtype=dtype,
        )
    elif operator == "fir-convolution":
        prompt_version = FIR_CONVOLUTION_PROMPT_VERSION
        messages = fir_convolution_generation_messages(
            source=request.source_code,
            instructions=request.instructions,
            rows=rows,
            dtype=dtype,
        )
    elif operator == "finite-difference":
        prompt_version = FINITE_DIFFERENCE_PROMPT_VERSION
        messages = finite_difference_generation_messages(
            source=request.source_code,
            instructions=request.instructions,
            rows=rows,
            dtype=dtype,
        )
    else:
        prompt_version = GENERATION_PROMPT_VERSION
        messages = candidate_generation_messages(
            source=request.source_code,
            instructions=request.instructions,
            rows=rows,
            cols=cols,
            inner_dim=inner_dim,
            density=density,
            dtype=dtype,
        )

    multi = generate_completions(
        messages,
        temperature=request.temperature,
        top_p=request.top_p,
        max_tokens=request.max_tokens,
        n=request.num_candidates,
        transport=transport,
    )

    settings = get_settings()
    candidates: list[GeneratedCandidate] = []
    candidate_ids_by_record: dict[int, list[str]] = {}
    seen_norm_hashes: dict[str, str] = {}

    for record in multi.records:
        associated_ids = candidate_ids_by_record.setdefault(id(record), [])
        if record.error_code is not None or not record.choices:
            failed_candidate_id = str(uuid.uuid4())
            candidates.append(
                GeneratedCandidate(
                    candidate_id=failed_candidate_id,
                    source_code="",
                    content_sha256="",
                    normalized_sha256=None,
                    is_duplicate=False,
                    duplicate_of_candidate_id=None,
                    generation_status="failed",
                    validation_status="not_validated",
                    validation_error=None,
                    model=record.model or settings.agnes_model,
                    response_id=record.response_id,
                    prompt_tokens=None,
                    completion_tokens=None,
                    temperature=request.temperature,
                    top_p=request.top_p,
                    max_tokens=request.max_tokens,
                    error_code=record.error_code or "empty_choices",
                    error_message=record.error_message or "Provider returned no completion choices.",
                )
            )
            associated_ids.append(failed_candidate_id)
            continue

        # When provider returns N choices in a single response, split usage metadata only on the first
        # or retain per-record response_id accurately without fabricating per-choice token counts.
        for idx, choice in enumerate(record.choices):
            cand_id = str(uuid.uuid4())
            # Candidate fields are populated only when this request returned exactly one choice.
            # A shared prompt or multi-choice completion total is not allocated to one candidate.
            prompt_tokens = record.prompt_tokens if len(record.choices) == 1 else None
            completion_tokens = record.completion_tokens if len(record.choices) == 1 else None
            try:
                raw_text = choice_text(choice)
                if not raw_text.strip():
                    finish_reason = choice.get("finish_reason") if isinstance(choice, dict) else None
                    msg = choice.get("message") if isinstance(choice, dict) else None
                    has_reasoning = isinstance(msg, dict) and bool(msg.get("reasoning_content"))
                    if finish_reason == "length" and has_reasoning:
                        raise ValueError(
                            f"Completion truncated (finish_reason='length') after exhausting max_tokens={request.max_tokens} "
                            "on reasoning_content; no text output returned."
                        )
                    if finish_reason == "length":
                        raise ValueError(
                            f"Completion truncated (finish_reason='length', max_tokens={request.max_tokens}) with empty content."
                        )
                source_code, strategy = extract_candidate_payload(raw_text)
            except Exception as exc:
                candidates.append(
                    GeneratedCandidate(
                        candidate_id=cand_id,
                        source_code="",
                        content_sha256="",
                        normalized_sha256=None,
                        is_duplicate=False,
                        duplicate_of_candidate_id=None,
                        generation_status="failed",
                        validation_status="malformed",
                        validation_error=str(exc),
                        model=record.model,
                        response_id=record.response_id,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        temperature=request.temperature,
                        top_p=request.top_p,
                        max_tokens=request.max_tokens,
                        error_code="agnes_malformed",
                        error_message=str(exc),
                    )
                )
                associated_ids.append(cand_id)
                continue

            raw_sha, norm_sha = normalize_and_hash_source(source_code)
            validation = validate_candidate_ast(
                source_code,
                expected_name=capability.entry_point,
                expected_args=capability.expected_args,
            )
            duplicate_of: str | None = None
            is_duplicate = False
            if validation.valid:
                if norm_sha in seen_norm_hashes:
                    is_duplicate = True
                    duplicate_of = seen_norm_hashes[norm_sha]
                else:
                    seen_norm_hashes[norm_sha] = cand_id

            candidates.append(
                GeneratedCandidate(
                    candidate_id=cand_id,
                    source_code=source_code,
                    content_sha256=raw_sha,
                    normalized_sha256=norm_sha,
                    is_duplicate=is_duplicate,
                    duplicate_of_candidate_id=duplicate_of,
                    generation_status="succeeded",
                    validation_status=validation.status,
                    validation_error=validation.error,
                    model=record.model,
                    response_id=record.response_id,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    temperature=request.temperature,
                    top_p=request.top_p,
                    max_tokens=request.max_tokens,
                    strategy_note=strategy,
                )
            )
            associated_ids.append(cand_id)

    generated_count = sum(1 for c in candidates if c.generation_status == "succeeded")
    failed_count = request.num_candidates - generated_count
    unique_count = sum(
        1 for c in candidates
        if c.generation_status == "succeeded" and c.validation_status == "valid" and not c.is_duplicate
    )

    if generated_count == 0:
        batch_status = "failed"
    elif generated_count < request.num_candidates:
        batch_status = "partial"
    else:
        batch_status = "succeeded"

    batch = CandidateBatch(
        batch_id=resolved_batch_id,
        operator=operator,  # type: ignore[arg-type]
        function_name=capability.entry_point,  # type: ignore[arg-type]
        prompt_version=prompt_version,
        parent_source_sha256=parent_sha256,
        requested_candidates=request.num_candidates,
        generated_candidates=generated_count,
        unique_candidates=unique_count,
        failed_candidates=max(failed_count, 0),
        generation_status=batch_status,
        fallback_used=multi.fallback_used,
        fallback_reason=multi.unsupported_n_reason,
        sampling_configuration={
            "top_p": request.top_p,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "num_candidates": request.num_candidates,
            "model": settings.agnes_model,
        },
        candidates=candidates,
    )
    elapsed_ms = max(int((datetime.now(timezone.utc) - started).total_seconds() * 1000), 0)
    provider_host = urlsplit(settings.agnes_base_url).hostname or "unknown"
    provider_usage: list[ProviderUsageRequest] = []
    for request_index, record in enumerate(multi.telemetry_records or multi.records):
        reported = any(value is not None for value in (record.prompt_tokens, record.completion_tokens, record.total_tokens, record.cached_tokens))
        complete_primary = record.prompt_tokens is not None and record.completion_tokens is not None
        usage_state = "reported" if complete_primary and record.retry_count == 0 else "partial" if reported or record.retry_count is None or record.retry_count > 0 else "usage_unavailable"
        provider_usage.append(
            ProviderUsageRequest(
                request_index=request_index,
                provider_name=provider_host,
                model_name=record.model,
                response_id=record.response_id,
                candidate_ids=candidate_ids_by_record.get(id(record), []),
                request_status="failed" if record.error_code else "succeeded",
                usage_status=usage_state,
                input_tokens=record.prompt_tokens,
                output_tokens=record.completion_tokens,
                total_tokens=record.total_tokens,
                cached_tokens=record.cached_tokens,
                retry_count=record.retry_count,
                error_code=record.error_code,
            )
        )
    return CandidateGenerationResult(
        batch=batch,
        duration_ms=elapsed_ms,
        created_at=started.isoformat(),
        provider_usage=provider_usage,
    )
