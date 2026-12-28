import hashlib
import os
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.candidate_generator import generate_candidates
from app.ai.prompt_builder import (
    BLOCKED_GEMM_PROMPT_VERSION,
    DOT_PRODUCT_PROMPT_VERSION,
    FINITE_DIFFERENCE_PROMPT_VERSION,
    FIR_CONVOLUTION_PROMPT_VERSION,
    GENERATION_PROMPT_VERSION,
    LAYER_NORM_PROMPT_VERSION,
    PREFIX_SCAN_PROMPT_VERSION,
    TREE_REDUCTION_PROMPT_VERSION,
)
from app.ai.schemas import CandidateGenerationRequest
from app.config import get_settings
from app.core.capabilities import generation_supported_operators, get_capability
from app.core.errors import AppError
from app.engine.benchmarking.provenance import has_trusted_case_measurements, measurement_status
from app.models import CandidateArtifact, CandidateBatch, CandidateEvaluation, Experiment, ProviderRequestUsage, User
from app.models.base import utcnow
from app.repositories.access import latest_source, operator_by_id, owned_experiment, owned_project
from app.repositories.activity import log_activity


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class CandidateEvaluationResponse(BaseModel):
    execution_status: str
    verification_status: str
    rejection_reason: str | None = None
    oracle: str | None = None
    atol: float | None = None
    max_abs_error: float | None = None
    max_rel_error: float | None = None
    mean_abs_error: float | None = None
    baseline_median_seconds: float | None = None
    candidate_median_seconds: float | None = None
    baseline_min_seconds: float | None = None
    candidate_min_seconds: float | None = None
    baseline_sample_seconds: list[float] | None = None
    candidate_sample_seconds: list[float] | None = None
    baseline_peak_tracemalloc_bytes: int | None = None
    candidate_peak_tracemalloc_bytes: int | None = None
    speedup: float | None = None
    runtime_improvement_percent: float | None = None
    rank: int | None = None
    execution_environment: dict | None = None
    measurement_status: str


class CandidateSummaryResponse(BaseModel):
    candidate_id: UUID
    batch_id: UUID
    experiment_id: UUID
    content_sha256: str
    normalized_sha256: str | None
    is_duplicate: bool
    duplicate_of_candidate_id: UUID | None
    generation_status: str
    validation_status: str
    validation_error: str | None
    model_name: str
    response_id: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    temperature: float
    top_p: float
    max_tokens: int
    strategy_note: str | None
    error_code: str | None
    error_message: str | None
    evaluation: CandidateEvaluationResponse | None = None
    created_at: datetime


class CandidateDetailResponse(CandidateSummaryResponse):
    source_code: str
    cases: list[dict] | None = None


class ProviderRequestUsageResponse(BaseModel):
    request_index: int
    provider_name: str
    model_name: str
    response_id: str | None
    candidate_ids: list[UUID]
    request_status: str
    usage_status: str
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    cached_tokens: int | None
    retry_count: int | None
    error_code: str | None


class CandidateTokenUsageResponse(BaseModel):
    candidate_id: UUID
    request_index: int
    usage_status: str
    aggregation_scope: str
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    cached_tokens: int | None


class BatchTokenUsageResponse(BaseModel):
    usage_status: str = "pending"
    request_count: int = 0
    failed_request_count: int = 0
    missing_usage_requests: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cached_tokens: int | None = None
    total_tokens_source: str | None = None
    requests: list[ProviderRequestUsageResponse] = Field(default_factory=list)
    candidate_usage: list[CandidateTokenUsageResponse] = Field(default_factory=list)


class CandidateBatchResponse(BaseModel):
    batch_id: UUID
    experiment_id: UUID
    operator_code: str
    function_name: str
    prompt_version: str
    model_name: str
    status: str
    requested_candidates: int
    generated_candidates: int
    unique_candidates: int
    failed_candidates: int
    fallback_used: bool
    fallback_reason: str | None
    sampling_configuration: dict
    has_valid_winner: bool
    winner_candidate_id: UUID | None
    no_winner_reason: str | None
    error_code: str | None
    error_message: str | None
    rq_job_id: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    candidates: list[CandidateSummaryResponse] = []
    token_usage: BatchTokenUsageResponse = Field(default_factory=BatchTokenUsageResponse)


def _evaluation_is_trusted(ev: CandidateEvaluation | None) -> bool:
    return bool(
        ev is not None
        and ev.verification_status == "pass"
        and ev.execution_status == "succeeded"
        and has_trusted_case_measurements(ev.cases)
    )


def _eval_to_response(ev: CandidateEvaluation | None) -> CandidateEvaluationResponse | None:
    if ev is None:
        return None
    measurement_trusted = has_trusted_case_measurements(ev.cases)
    eligible = (
        ev.execution_status == "succeeded"
        and ev.verification_status == "pass"
        and measurement_trusted
    )
    return CandidateEvaluationResponse(
        execution_status=ev.execution_status,
        verification_status=ev.verification_status,
        rejection_reason=ev.rejection_reason,
        oracle=ev.oracle,
        atol=ev.atol,
        max_abs_error=ev.max_abs_error,
        max_rel_error=ev.max_rel_error,
        mean_abs_error=ev.mean_abs_error,
        baseline_median_seconds=ev.baseline_median_seconds if eligible else None,
        candidate_median_seconds=ev.candidate_median_seconds if eligible else None,
        baseline_min_seconds=ev.baseline_min_seconds if eligible else None,
        candidate_min_seconds=ev.candidate_min_seconds if eligible else None,
        baseline_sample_seconds=ev.baseline_sample_seconds if eligible else None,
        candidate_sample_seconds=ev.candidate_sample_seconds if eligible else None,
        baseline_peak_tracemalloc_bytes=ev.baseline_peak_tracemalloc_bytes if eligible else None,
        candidate_peak_tracemalloc_bytes=ev.candidate_peak_tracemalloc_bytes if eligible else None,
        speedup=ev.speedup if eligible else None,
        runtime_improvement_percent=ev.runtime_improvement_percent if eligible else None,
        rank=ev.rank if eligible else None,
        execution_environment=ev.execution_environment,
        measurement_status=measurement_status(ev.cases, trusted=measurement_trusted),
    )


def _artifact_to_summary(artifact: CandidateArtifact, ev: CandidateEvaluation | None) -> CandidateSummaryResponse:
    return CandidateSummaryResponse(
        candidate_id=artifact.id,
        batch_id=artifact.batch_id,
        experiment_id=artifact.experiment_id,
        content_sha256=artifact.content_sha256,
        normalized_sha256=artifact.normalized_sha256,
        is_duplicate=artifact.is_duplicate,
        duplicate_of_candidate_id=artifact.duplicate_of_candidate_id,
        generation_status=artifact.generation_status,
        validation_status=artifact.validation_status,
        validation_error=artifact.validation_error,
        model_name=artifact.model_name,
        response_id=artifact.response_id,
        prompt_tokens=artifact.prompt_tokens,
        completion_tokens=artifact.completion_tokens,
        temperature=artifact.temperature,
        top_p=artifact.top_p,
        max_tokens=artifact.max_tokens,
        strategy_note=artifact.strategy_note,
        error_code=artifact.error_code,
        error_message=artifact.error_message,
        evaluation=_eval_to_response(ev),
        created_at=artifact.created_at,
    )


def rank_batch_evaluations(evaluations: list[CandidateEvaluation]) -> UUID | None:
    """Rank only verified passing candidates by lowest median runtime (correctness-first gate)."""
    eligible = [
        ev for ev in evaluations
        if ev.execution_status == "succeeded"
        and ev.verification_status == "pass"
        and ev.candidate_median_seconds is not None
        and has_trusted_case_measurements(ev.cases)
    ]
    for ev in evaluations:
        ev.rank = None
    if not eligible:
        return None
    eligible.sort(
        key=lambda ev: (
            float(ev.candidate_median_seconds or float("inf")),
            float(ev.max_abs_error if ev.max_abs_error is not None else float("inf")),
        )
    )
    for idx, ev in enumerate(eligible, start=1):
        ev.rank = idx
    return eligible[0].candidate_id


def create_candidate_batch(
    db: Session,
    user: User,
    experiment_id: UUID,
    payload: CandidateGenerationRequest,
) -> CandidateBatchResponse:
    settings = get_settings()
    if not settings.nucleus_sampling_enabled:
        raise AppError(503, "feature_disabled", "Nucleus sampling candidate generation is disabled.")
    experiment = owned_experiment(db, user.id, experiment_id)
    operator = operator_by_id(db, experiment.operator_id)
    try:
        capability = get_capability(operator.code)
    except KeyError as exc:
        raise AppError(422, "unsupported_operator", f"Operator '{operator.code}' is not supported.") from exc
    if not capability.candidate_generation_supported:
        supported = ", ".join(sorted(generation_supported_operators()))
        raise AppError(
            422,
            "unsupported_operator",
            f"Multi-candidate Nucleus Sampling is not enabled for '{operator.code}'. Supported: {supported}.",
        )
    if capability.requires_density and experiment.density is None:
        raise AppError(422, "invalid_experiment", f"{capability.name} experiment requires a density value.")
    active = db.scalar(
        select(CandidateBatch.id).where(
            CandidateBatch.experiment_id == experiment.id,
            CandidateBatch.status.in_(("queued", "generating", "verifying")),
        )
    )
    if active is not None:
        raise AppError(409, "batch_in_progress", "A candidate generation batch is already active for this experiment.")

    baseline = latest_source(db, experiment.id, "baseline")
    prompt_ver = {
        "dot-product": DOT_PRODUCT_PROMPT_VERSION,
        "layer-normalization": LAYER_NORM_PROMPT_VERSION,
        "blocked-gemm": BLOCKED_GEMM_PROMPT_VERSION,
        "tree-reduction": TREE_REDUCTION_PROMPT_VERSION,
        "prefix-scan": PREFIX_SCAN_PROMPT_VERSION,
        "fir-convolution": FIR_CONVOLUTION_PROMPT_VERSION,
        "finite-difference": FINITE_DIFFERENCE_PROMPT_VERSION,
    }.get(capability.code, GENERATION_PROMPT_VERSION)
    batch = CandidateBatch(
        experiment_id=experiment.id,
        requested_by_user_id=user.id,
        parent_source_id=None if baseline is None else baseline.id,
        parent_source_sha256=_sha256(payload.source_code),
        operator_code=capability.code,
        function_name=capability.entry_point,
        prompt_version=prompt_ver,
        model_name=settings.agnes_model,
        instructions=payload.instructions,
        sampling_configuration={
            "source_code": payload.source_code,
            "top_p": payload.top_p,
            "temperature": payload.temperature,
            "max_tokens": payload.max_tokens,
            "num_candidates": payload.num_candidates,
            "model": settings.agnes_model,
        },
        requested_candidates=payload.num_candidates,
        status="queued",
    )
    db.add(batch)
    db.flush()
    project = owned_project(db, user.id, experiment.project_id)
    log_activity(
        db,
        user_id=user.id,
        workspace_id=project.workspace_id,
        project_id=project.id,
        experiment_id=experiment.id,
        kind="candidate_batch_queued",
        title="Candidate batch queued",
        detail=f"{experiment.name} (n={payload.num_candidates}, top_p={payload.top_p})",
    )
    db.commit()

    if settings.rq_async:
        try:
            from app.workers.queue import enqueue_candidate_batch

            batch.rq_job_id = enqueue_candidate_batch(str(batch.id))
            db.commit()
        except RedisError as exc:
            batch.status = "failed"
            batch.error_code = "queue_unavailable"
            batch.error_message = "Redis queue is unavailable."
            batch.finished_at = utcnow()
            db.commit()
            raise AppError(503, "queue_unavailable", "Redis queue is unavailable.") from exc
    else:
        from app.workers.jobs import execute_candidate_batch

        execute_candidate_batch(str(batch.id))

    db.expire_all()
    return get_candidate_batch_detail(db, user, batch.id)


def run_candidate_batch_pipeline(db: Session, batch: CandidateBatch, *, transport=None) -> None:
    """Execute generation, AST validation, deduplication, sandbox verification, and ranking."""
    from app.engine.runner import run_operator

    experiment = db.get(Experiment, batch.experiment_id)
    if experiment is None:
        batch.status = "failed"
        batch.error_code = "experiment_not_found"
        batch.error_message = "Experiment no longer exists."
        batch.finished_at = utcnow()
        db.commit()
        return

    baseline = latest_source(db, experiment.id, "baseline")
    cfg = batch.sampling_configuration or {}
    source_code = str(cfg.get("source_code") or (baseline.content if baseline else ""))
    request = CandidateGenerationRequest(
        source_code=source_code,
        function_name=batch.function_name,  # type: ignore[arg-type]
        language="Python",
        instructions=batch.instructions or "",
        top_p=float(cfg.get("top_p", 0.9)),
        temperature=float(cfg.get("temperature", 0.7)),
        max_tokens=int(cfg.get("max_tokens", 4096)),
        num_candidates=int(cfg.get("num_candidates", 5)),
    )

    batch.status = "generating"
    batch.started_at = utcnow()
    db.commit()

    gen_result = generate_candidates(
        request,
        operator=batch.operator_code,
        rows=experiment.rows,
        cols=experiment.cols,
        inner_dim=experiment.inner_dim,
        density=experiment.density,
        dtype=experiment.dtype,
        batch_id=str(batch.id),
        transport=transport,
    )
    gen_batch = gen_result.batch
    batch.generated_candidates = gen_batch.generated_candidates
    batch.unique_candidates = gen_batch.unique_candidates
    batch.failed_candidates = gen_batch.failed_candidates
    batch.fallback_used = gen_batch.fallback_used
    batch.fallback_reason = gen_batch.fallback_reason
    batch.status = "verifying"
    db.commit()

    # Usage belongs to the provider request/batch, not to successful candidate
    # evaluation. Persist it before candidate artifacts or sandbox execution so
    # a later non-provider failure cannot erase known provider consumption.
    for usage in gen_result.provider_usage:
        db.add(
            ProviderRequestUsage(
                batch_id=batch.id,
                request_index=usage.request_index,
                provider_name=usage.provider_name,
                model_name=usage.model_name,
                response_id=usage.response_id,
                candidate_ids=usage.candidate_ids,
                request_status=usage.request_status,
                usage_status=usage.usage_status,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                total_tokens=usage.total_tokens,
                cached_tokens=usage.cached_tokens,
                retry_count=usage.retry_count,
                error_code=usage.error_code,
            )
        )
    db.commit()

    artifacts: list[CandidateArtifact] = []
    for cand in gen_batch.candidates:
        artifact = CandidateArtifact(
            id=UUID(cand.candidate_id),
            batch_id=batch.id,
            experiment_id=experiment.id,
            source_code=cand.source_code,
            content_sha256=cand.content_sha256,
            normalized_sha256=cand.normalized_sha256,
            is_duplicate=cand.is_duplicate,
            duplicate_of_candidate_id=UUID(cand.duplicate_of_candidate_id) if cand.duplicate_of_candidate_id else None,
            generation_status=cand.generation_status,
            validation_status=cand.validation_status,
            validation_error=cand.validation_error,
            model_name=cand.model,
            response_id=cand.response_id,
            prompt_tokens=cand.prompt_tokens,
            completion_tokens=cand.completion_tokens,
            temperature=cand.temperature,
            top_p=cand.top_p,
            max_tokens=cand.max_tokens,
            strategy_note=cand.strategy_note,
            error_code=cand.error_code,
            error_message=cand.error_message,
        )
        db.add(artifact)
        artifacts.append(artifact)
    db.flush()

    baseline_source = baseline.content if baseline is not None else source_code
    warmup = int(os.environ.get("OPERATORLAB_WARMUP", "1"))
    samples = int(os.environ.get("OPERATORLAB_SAMPLES", "3"))
    include_suite = os.environ.get("OPERATORLAB_SUITE", "false").lower() == "true"

    evaluations: list[CandidateEvaluation] = []
    for artifact in artifacts:
        if artifact.generation_status != "succeeded" or artifact.validation_status != "valid" or artifact.is_duplicate:
            reason = (
                "Duplicate of another candidate in this batch."
                if artifact.is_duplicate
                else (artifact.validation_error or artifact.error_message or "Candidate failed generation or validation.")
            )
            ev = CandidateEvaluation(
                candidate_id=artifact.id,
                batch_id=batch.id,
                execution_status="skipped",
                verification_status="not_run",
                rejection_reason=reason,
            )
            db.add(ev)
            evaluations.append(ev)
            continue

        report = run_operator(
            batch.operator_code,
            rows=experiment.rows,
            cols=experiment.cols,
            inner=experiment.inner_dim,
            density=experiment.density if experiment.density is not None else 0.25,
            seed=experiment.seed,
            dtype=experiment.dtype,
            atol=experiment.atol,
            rtol=0.0,
            baseline_source=baseline_source,
            candidate_source=artifact.source_code,
            warmup=warmup,
            samples=samples,
            timeout_seconds=60.0,
            include_suite=include_suite,
        )
        headline = next((c for c in report.cases if c.name == "Configured input"), report.cases[0] if report.cases else None)
        case_records = [case.model_dump(mode="json") for case in report.cases]
        verified = (
            report.execution_status == "succeeded"
            and report.verification_status == "pass"
            and has_trusted_case_measurements(case_records)
        )

        # Correctness gate: never record benchmark speedup/rankings for unverified candidates.
        ev = CandidateEvaluation(
            candidate_id=artifact.id,
            batch_id=batch.id,
            execution_status=report.execution_status,
            verification_status=report.verification_status,
            rejection_reason=report.rejection_reason,
            oracle=str(report.configuration.get("reference") or get_capability(batch.operator_code).reference_description),
            atol=float(report.configuration.get("atol") or experiment.atol),
            max_abs_error=report.max_absolute_error,
            max_rel_error=report.max_relative_error,
            mean_abs_error=report.mean_absolute_error,
            baseline_median_seconds=headline.baseline.median if verified and headline and headline.baseline else None,
            candidate_median_seconds=headline.candidate.median if verified and headline and headline.candidate else None,
            baseline_min_seconds=headline.baseline.minimum if verified and headline and headline.baseline else None,
            candidate_min_seconds=headline.candidate.minimum if verified and headline and headline.candidate else None,
            baseline_sample_seconds=headline.baseline.samples if verified and headline and headline.baseline else None,
            candidate_sample_seconds=headline.candidate.samples if verified and headline and headline.candidate else None,
            baseline_peak_tracemalloc_bytes=(
                headline.baseline_memory.peak_tracemalloc_bytes
                if verified and headline and headline.baseline_memory else None
            ),
            candidate_peak_tracemalloc_bytes=(
                headline.candidate_memory.peak_tracemalloc_bytes
                if verified and headline and headline.candidate_memory else None
            ),
            speedup=report.speedup if verified else None,
            runtime_improvement_percent=report.runtime_improvement_percent if verified else None,
            execution_environment=report.environment,
            cases=case_records,
        )
        db.add(ev)
        evaluations.append(ev)

    winner_id = rank_batch_evaluations(evaluations)
    batch.winner_candidate_id = winner_id
    if gen_batch.generation_status == "failed" and winner_id is None:
        batch.status = "failed"
    elif gen_batch.generation_status == "partial" or any(
        ev.execution_status in {"failed", "rejected"} for ev in evaluations
    ):
        batch.status = "partial"
    else:
        batch.status = "succeeded"
    batch.finished_at = utcnow()
    batch.updated_at = utcnow()
    db.commit()


def get_candidate_batch_detail(db: Session, user: User, batch_id: UUID) -> CandidateBatchResponse:
    batch = db.get(CandidateBatch, batch_id)
    if batch is None:
        raise AppError(404, "not_found", "Candidate batch not found.")
    owned_experiment(db, user.id, batch.experiment_id)
    artifacts = db.scalars(
        select(CandidateArtifact).where(CandidateArtifact.batch_id == batch.id).order_by(CandidateArtifact.created_at.asc())
    ).all()
    evals = db.scalars(select(CandidateEvaluation).where(CandidateEvaluation.batch_id == batch.id)).all()
    eval_by_cand = {ev.candidate_id: ev for ev in evals}
    summaries = [_artifact_to_summary(a, eval_by_cand.get(a.id)) for a in artifacts]
    winner_id = batch.winner_candidate_id
    if not _evaluation_is_trusted(eval_by_cand.get(winner_id)):
        winner_id = None
    has_winner = winner_id is not None
    no_winner_reason = None if has_winner or batch.status in {"queued", "generating", "verifying"} else (
        "No candidate passed syntax validation and numerical verification."
    )
    sanitized_cfg = {k: v for k, v in (batch.sampling_configuration or {}).items() if k != "source_code"}
    return CandidateBatchResponse(
        batch_id=batch.id,
        experiment_id=batch.experiment_id,
        operator_code=batch.operator_code,
        function_name=batch.function_name,
        prompt_version=batch.prompt_version,
        model_name=batch.model_name,
        status=batch.status,
        requested_candidates=batch.requested_candidates,
        generated_candidates=batch.generated_candidates,
        unique_candidates=batch.unique_candidates,
        failed_candidates=batch.failed_candidates,
        fallback_used=batch.fallback_used,
        fallback_reason=batch.fallback_reason,
        sampling_configuration=sanitized_cfg,
        has_valid_winner=has_winner,
        winner_candidate_id=winner_id,
        no_winner_reason=no_winner_reason,
        error_code=batch.error_code,
        error_message=batch.error_message,
        rq_job_id=batch.rq_job_id,
        started_at=batch.started_at,
        finished_at=batch.finished_at,
        created_at=batch.created_at,
        candidates=summaries,
        token_usage=_batch_token_usage(db, batch),
    )


def _batch_token_usage(db: Session, batch: CandidateBatch) -> BatchTokenUsageResponse:
    records = db.scalars(
        select(ProviderRequestUsage)
        .where(ProviderRequestUsage.batch_id == batch.id)
        .order_by(ProviderRequestUsage.request_index.asc())
    ).all()
    if not records:
        active = batch.status in {"queued", "generating", "verifying"}
        return BatchTokenUsageResponse(usage_status="pending" if active else "usage_unavailable")

    def complete_sum(field: str) -> int | None:
        values = [getattr(record, field) for record in records]
        if any(value is None for value in values):
            return None
        if any(record.request_status != "succeeded" or record.retry_count != 0 for record in records):
            return None
        return sum(values)

    known_counts = any(
        value is not None
        for record in records
        for value in (record.input_tokens, record.output_tokens, record.total_tokens, record.cached_tokens)
    )
    all_usage_reported = all(record.usage_status == "reported" for record in records)
    usage_state = "reported" if all_usage_reported else "partial" if known_counts else "usage_unavailable"
    return BatchTokenUsageResponse(
        usage_status=usage_state,
        request_count=len(records),
        failed_request_count=sum(record.request_status == "failed" for record in records),
        missing_usage_requests=sum(record.usage_status != "reported" for record in records),
        input_tokens=complete_sum("input_tokens"),
        output_tokens=complete_sum("output_tokens"),
        total_tokens=complete_sum("total_tokens"),
        cached_tokens=complete_sum("cached_tokens"),
        total_tokens_source="provider_reported" if complete_sum("total_tokens") is not None else None,
        requests=[
            ProviderRequestUsageResponse(
                request_index=record.request_index,
                provider_name=record.provider_name,
                model_name=record.model_name,
                response_id=record.response_id,
                candidate_ids=[UUID(value) for value in (record.candidate_ids or [])],
                request_status=record.request_status,
                usage_status=record.usage_status,
                input_tokens=record.input_tokens,
                output_tokens=record.output_tokens,
                total_tokens=record.total_tokens,
                cached_tokens=record.cached_tokens,
                retry_count=record.retry_count,
                error_code=record.error_code,
            )
            for record in records
        ],
        candidate_usage=[
            CandidateTokenUsageResponse(
                candidate_id=UUID(candidate_id),
                request_index=record.request_index,
                usage_status=record.usage_status if len(record.candidate_ids or []) == 1 else "shared_request",
                aggregation_scope="candidate_request" if len(record.candidate_ids or []) == 1 else "shared_provider_request",
                input_tokens=record.input_tokens if len(record.candidate_ids or []) == 1 else None,
                output_tokens=record.output_tokens if len(record.candidate_ids or []) == 1 else None,
                total_tokens=record.total_tokens if len(record.candidate_ids or []) == 1 else None,
                cached_tokens=record.cached_tokens if len(record.candidate_ids or []) == 1 else None,
            )
            for record in records
            for candidate_id in (record.candidate_ids or [])
        ],
    )


def get_candidate_detail(db: Session, user: User, candidate_id: UUID) -> CandidateDetailResponse:
    artifact = db.get(CandidateArtifact, candidate_id)
    if artifact is None:
        raise AppError(404, "not_found", "Candidate not found.")
    owned_experiment(db, user.id, artifact.experiment_id)
    ev = db.scalar(select(CandidateEvaluation).where(CandidateEvaluation.candidate_id == artifact.id))
    summary = _artifact_to_summary(artifact, ev)
    return CandidateDetailResponse(
        **summary.model_dump(),
        source_code=artifact.source_code,
        cases=None if ev is None else ev.cases,
    )


def get_candidate_batch_intelligence(db: Session, user: User, batch_id: UUID):
    from app.ai.candidate_intelligence import summarize_batch_intelligence

    batch = db.get(CandidateBatch, batch_id)
    if batch is None:
        raise AppError(404, "not_found", "Candidate batch not found.")
    owned_experiment(db, user.id, batch.experiment_id)
    artifacts = db.scalars(
        select(CandidateArtifact).where(CandidateArtifact.batch_id == batch.id).order_by(CandidateArtifact.created_at.asc())
    ).all()
    evals = db.scalars(select(CandidateEvaluation).where(CandidateEvaluation.batch_id == batch.id)).all()
    eval_by_cand = {ev.candidate_id: ev for ev in evals}
    baseline = latest_source(db, batch.experiment_id, "baseline")
    baseline_src = (
        baseline.content
        if baseline is not None
        else (batch.sampling_configuration or {}).get("source_code")
    )
    cand_dicts = []
    for a in artifacts:
        ev = eval_by_cand.get(a.id)
        trusted = _evaluation_is_trusted(ev)
        cand_dicts.append(
            {
                "candidate_id": str(a.id),
                "source_code": a.source_code,
                "strategy_note": a.strategy_note,
                "generation_status": a.generation_status,
                "validation_status": a.validation_status,
                "validation_error": a.validation_error,
                "is_duplicate": a.is_duplicate,
                "evaluation": None
                if ev is None
                else {
                    "execution_status": ev.execution_status,
                    "verification_status": ev.verification_status,
                    "rejection_reason": ev.rejection_reason,
                    "max_abs_error": ev.max_abs_error,
                    "speedup": ev.speedup if trusted else None,
                    "rank": ev.rank if trusted else None,
                    "candidate_sample_seconds": ev.candidate_sample_seconds if trusted else None,
                },
            }
        )
    return summarize_batch_intelligence(
        batch_id=str(batch.id),
        status=batch.status,
        candidates=cand_dicts,
        operator_code=batch.operator_code,
        baseline_source=baseline_src,
        winner_candidate_id=(
            str(batch.winner_candidate_id)
            if _evaluation_is_trusted(eval_by_cand.get(batch.winner_candidate_id))
            else None
        ),
    )
