import platform
import hashlib
import json
from datetime import timezone
from uuid import UUID

from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.engine import CANDIDATE_KERNEL, BASELINE_KERNEL, ExecutionOutcome, TimeBudgetExceeded, execute_sparse_gemm
from app.core.errors import AppError
from app.core.sparse_gemm import scipy_spgemm
from app.engine.benchmarking.reliability import classify_reliability
from app.engine.benchmarking.provenance import has_trusted_case_measurements, has_trusted_run_measurement, measurement_status
from app.models import BenchmarkResult, Experiment, Run, SourceArtifact, User, VerificationResult
from app.models.base import utcnow
from app.repositories.access import current_suggestion, latest_source, operator_by_id, owned_experiment, owned_project, owned_run
from app.repositories.activity import log_activity
from app.schemas.run import (
    BenchmarkResponse,
    RunResponse,
    RunResultsResponse,
    RunStatusResponse,
    ScalingSweepPoint,
    ScalingSweepResponse,
    VerificationResponse,
)
from app.services.identity import _sha256
import inspect


def run_response(run: Run) -> RunResponse:
    return RunResponse(
        id=run.id,
        experiment_id=run.experiment_id,
        status=run.status,
        error_code=run.error_code,
        error_message=run.error_message,
        config_snapshot=run.config_snapshot,
        execution_environment=run.execution_environment,
        baseline_source_id=run.baseline_source_id,
        candidate_source_id=run.candidate_source_id,
        rq_job_id=run.rq_job_id,
        started_at=run.started_at,
        finished_at=run.finished_at,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


def create_run(db: Session, user: User, experiment_id: UUID) -> RunResponse:
    experiment = owned_experiment(db, user.id, experiment_id)
    operator = operator_by_id(db, experiment.operator_id)
    if not operator.executable:
        raise AppError(422, "not_executable", "This operator is catalogued but has no executable kernel.")
    source = latest_source(db, experiment.id, "baseline")
    if source is None:
        raise AppError(422, "source_required", "This experiment has no baseline source.")
    if not get_settings().rq_async:
        from app.engine.sandbox import require_sandbox
        require_sandbox()
    active = db.scalar(
        select(Run.id).where(Run.experiment_id == experiment.id, Run.status.in_(("queued", "running")))
    )
    if active is not None:
        raise AppError(409, "run_in_progress", "A run is already queued or running for this experiment.")
    suggestion = current_suggestion(db, experiment.id, source)
    review = None if suggestion is None or not suggestion.model_metadata else suggestion.model_metadata.get("review")
    if isinstance(review, dict) and review.get("decision") == "rejected":
        raise AppError(
            409,
            "suggestion_rejected",
            "The latest candidate suggestion was rejected. Save or generate a new candidate before running.",
        )
    if isinstance(review, dict) and review.get("decision") == "approved":
        current_workload = {
            "operator_id": str(experiment.operator_id),
            "rows": experiment.rows,
            "cols": experiment.cols,
            "inner_dim": experiment.inner_dim,
            "density": experiment.density,
            "seed": experiment.seed,
            "dtype": experiment.dtype,
            "atol": experiment.atol,
        }
        if (
            (review.get("user_id") and review.get("user_id") != str(user.id))
            or (review.get("candidate_sha256") and review.get("candidate_sha256") != suggestion.content_sha256)
            or (review.get("workload_snapshot") and review.get("workload_snapshot") != current_workload)
        ):
            raise AppError(
                409,
                "approval_stale",
                "Candidate or workload configuration changed after approval. Re-approve in OperatorLab before running.",
            )
    run = Run(
        experiment_id=experiment.id,
        requested_by_user_id=user.id,
        baseline_source_id=source.id,
        status="queued",
        config_snapshot={
            "operator_code": operator.code,
            "operator_id": str(operator.id),
            "language": experiment.language,
            "objective": experiment.objective,
            "rows": experiment.rows,
            "cols": experiment.cols,
            "inner_dim": experiment.inner_dim,
            "density": experiment.density,
            "seed": experiment.seed,
            "dtype": experiment.dtype,
            "atol": experiment.atol,
            "baseline_source_id": str(source.id),
            "baseline_sha256": source.content_sha256,
            "user_source_executed": False,
        },
    )
    db.add(run)
    experiment.status = "running"
    experiment.updated_at = utcnow()
    db.flush()
    project = owned_project(db, user.id, experiment.project_id)
    log_activity(
        db,
        user_id=user.id,
        workspace_id=project.workspace_id,
        project_id=project.id,
        experiment_id=experiment.id,
        run_id=run.id,
        kind="run_queued",
        title="Run queued",
        detail=experiment.name,
    )
    db.commit()
    settings = get_settings()
    if settings.rq_async:
        try:
            from app.workers.queue import enqueue_run

            run.rq_job_id = enqueue_run(str(run.id))
            db.commit()
        except RedisError as exc:
            run.status = "failed"
            run.error_code = "queue_unavailable"
            run.error_message = "Redis queue is unavailable."
            experiment.status = "failed"
            db.commit()
            raise AppError(503, "queue_unavailable", "Redis queue is unavailable.") from exc
    else:
        from app.workers.jobs import execute_run

        execute_run(str(run.id))
    db.expire_all()
    fresh = db.get(Run, run.id)
    if fresh is None:
        raise AppError(500, "internal_error", "Run disappeared after it was created.")
    return run_response(fresh)


def get_run(db: Session, user: User, run_id: UUID) -> RunResponse:
    return run_response(owned_run(db, user.id, run_id))


def list_experiment_runs(
    db: Session,
    user: User,
    experiment_id: UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[RunResponse], int]:
    experiment = owned_experiment(db, user.id, experiment_id)
    statement = select(Run).where(Run.experiment_id == experiment.id)
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    rows = db.scalars(statement.order_by(Run.created_at.desc()).limit(limit).offset(offset)).all()
    return [run_response(row) for row in rows], int(total)


def cancel_run(db: Session, user: User, run_id: UUID) -> RunResponse:
    run = owned_run(db, user.id, run_id)
    if run.status not in {"queued", "running"}:
        raise AppError(409, "run_not_cancellable", f"Cannot cancel a run with status '{run.status}'.")
    experiment = owned_experiment(db, user.id, run.experiment_id)
    project = owned_project(db, user.id, experiment.project_id)
    fail_run(db, run, experiment, "cancelled", "Run cancelled by user.")
    log_activity(
        db,
        user_id=user.id,
        workspace_id=project.workspace_id,
        project_id=project.id,
        experiment_id=experiment.id,
        run_id=run.id,
        kind="run_cancelled",
        title="Run cancelled",
        detail=experiment.name,
    )
    db.commit()
    db.refresh(run)
    return run_response(run)


def get_run_status(db: Session, user: User, run_id: UUID) -> RunStatusResponse:
    run = owned_run(db, user.id, run_id)
    return RunStatusResponse(
        id=run.id,
        status=run.status,
        error_code=run.error_code,
        error_message=run.error_message,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def get_run_results(db: Session, user: User, run_id: UUID) -> RunResultsResponse:
    run = owned_run(db, user.id, run_id)
    verification = db.scalar(select(VerificationResult).where(VerificationResult.run_id == run.id))
    benchmark = db.scalar(select(BenchmarkResult).where(BenchmarkResult.run_id == run.id))
    trusted_measurement = benchmark is not None and has_trusted_run_measurement(
        benchmark.timing_method,
        None if verification is None else verification.cases,
        run.execution_environment,
    )
    return RunResultsResponse(
        run=run_response(run),
        verification=None if verification is None else VerificationResponse(
            id=verification.id,
            run_id=verification.run_id,
            oracle=verification.oracle,
            atol=verification.atol,
            status=verification.status,
            max_abs_error=verification.max_abs_error,
            max_rel_error=verification.max_rel_error,
            mean_abs_error=_env_float(run.execution_environment, "mean_absolute_error"),
            execution_status=None if run.execution_environment is None else run.execution_environment.get("execution_status"),
            cases=verification.cases,
            created_at=verification.created_at,
        ),
        benchmark=None if benchmark is None else BenchmarkResponse(
            id=benchmark.id,
            run_id=benchmark.run_id,
            baseline_kernel_id=benchmark.baseline_kernel_id,
            candidate_kernel_id=benchmark.candidate_kernel_id,
            timing_method=benchmark.timing_method,
            memory_method=benchmark.memory_method,
            baseline_sample_seconds=benchmark.baseline_sample_seconds if trusted_measurement else None,
            candidate_sample_seconds=benchmark.candidate_sample_seconds if trusted_measurement else None,
            baseline_median_seconds=benchmark.baseline_median_seconds if trusted_measurement else None,
            candidate_median_seconds=benchmark.candidate_median_seconds if trusted_measurement else None,
            baseline_min_seconds=benchmark.baseline_min_seconds if trusted_measurement else None,
            candidate_min_seconds=benchmark.candidate_min_seconds if trusted_measurement else None,
            baseline_peak_tracemalloc_bytes=benchmark.baseline_peak_tracemalloc_bytes if trusted_measurement else None,
            candidate_peak_tracemalloc_bytes=benchmark.candidate_peak_tracemalloc_bytes if trusted_measurement else None,
            baseline_peak_rss_bytes=_env_int(run.execution_environment, "baseline_peak_rss_bytes") if trusted_measurement else None,
            candidate_peak_rss_bytes=_env_int(run.execution_environment, "candidate_peak_rss_bytes") if trusted_measurement else None,
            speedup=benchmark.speedup if trusted_measurement and verification.status == "pass" else None,
            runtime_improvement_percent=_env_float(run.execution_environment, "runtime_improvement_percent") if trusted_measurement and verification.status == "pass" else None,
            memory_reduction_percent=_env_float(run.execution_environment, "memory_reduction_percent") if trusted_measurement and verification.status == "pass" else None,
            measurement_status=measurement_status(
                None if verification is None else verification.cases,
                trusted=trusted_measurement,
            ),
            baseline_metadata=benchmark.baseline_metadata,
            reliability=benchmark.reliability,
            created_at=benchmark.created_at,
        ),
    )


def _fingerprint(value: dict) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _benchmark_metadata(db: Session, run: Run, baseline: SourceArtifact | None, report, headline) -> tuple[dict, dict]:
    source_sha = None if baseline is None else baseline.content_sha256
    expected_source_id = run.config_snapshot.get("baseline_source_id")
    expected_sha = run.config_snapshot.get("baseline_sha256")
    observed_sha = report.baseline_source_sha256
    if baseline is None:
        validity = "missing"
    elif str(baseline.id) != expected_source_id or source_sha != expected_sha or source_sha != observed_sha:
        validity = "hash_mismatch"
    else:
        validity = "valid"

    config_keys = (
        "operator_code", "rows", "cols", "inner", "density", "seed", "dtype",
        "atol", "rtol", "warmup", "samples", "timeout_seconds", "memory_bytes",
    )
    workload = {key: report.configuration.get(key) for key in config_keys}
    environment_keys = ("python", "os", "machine", "processor", "numpy", "scipy", "blas", "timing_method", "device", "sandbox")
    stable_environment = {key: report.environment.get(key) for key in environment_keys}
    workload_fingerprint = _fingerprint(workload)
    environment_fingerprint = _fingerprint(stable_environment)

    previous = db.scalar(
        select(BenchmarkResult)
        .join(Run, BenchmarkResult.run_id == Run.id)
        .where(Run.experiment_id == run.experiment_id, Run.created_at < run.created_at)
        .order_by(Run.created_at.desc())
        .limit(1)
    )
    previous_id = None
    if previous is None:
        comparability = "no_previous_run"
    else:
        previous_id = str(previous.run_id)
        prior = previous.baseline_metadata
        if not isinstance(prior, dict):
            comparability = "unknown"
        elif (
            prior.get("source_sha256") == source_sha
            and prior.get("workload_fingerprint") == workload_fingerprint
            and prior.get("environment_fingerprint") == environment_fingerprint
        ):
            comparability = "comparable"
        else:
            comparability = "not_comparable"

    baseline_metadata = {
        "schema_version": 1,
        "source_id": None if baseline is None else str(baseline.id),
        "source_sha256": source_sha,
        "selection_reason": "baseline source pinned to run when it was queued" if baseline is not None else "baseline source missing",
        "validity_status": validity,
        "source_created_at": None if baseline is None else baseline.created_at.isoformat(),
        "source_age_seconds": None if baseline is None else max(
            (run.created_at - (baseline.created_at if baseline.created_at.tzinfo else baseline.created_at.replace(tzinfo=timezone.utc))).total_seconds(),
            0.0,
        ),
        "expiry_status": "no_expiry_policy_defined",
        "warmup_calls_excluded": report.configuration.get("warmup"),
        "sample_count": 0 if headline is None or headline.baseline is None else len(headline.baseline.samples),
        "workload_fingerprint": workload_fingerprint,
        "environment_fingerprint": environment_fingerprint,
        "previous_run_comparability": comparability,
        "previous_run_id": previous_id,
    }
    baseline_samples = None if headline is None or headline.baseline is None else list(headline.baseline.samples)
    candidate_samples = None if headline is None or headline.candidate is None else list(headline.candidate.samples)
    reliability = classify_reliability(
        baseline_samples,
        candidate_samples,
        report.environment,
        comparison_status=comparability,
    )
    return baseline_metadata, reliability


def _env_float(environment: dict | None, key: str) -> float | None:
    if not environment or environment.get(key) is None:
        return None
    try:
        return float(environment[key])
    except (TypeError, ValueError):
        return None


def _env_int(environment: dict | None, key: str) -> int | None:
    if not environment or environment.get(key) is None:
        return None
    try:
        return int(environment[key])
    except (TypeError, ValueError):
        return None


def persist_execution(db: Session, run: Run, experiment: Experiment, outcome: ExecutionOutcome) -> None:
    import numpy as np
    from scipy import __version__ as scipy_version

    content = inspect.getsource(scipy_spgemm)
    candidate = SourceArtifact(
        experiment_id=experiment.id,
        role="suggestion",
        filename="scipy_csr_spgemm.py",
        language="Python",
        content=content,
        content_sha256=_sha256(content),
        origin="builtin",
        model_name=None,
        model_metadata=None,
    )
    db.add(candidate)
    db.flush()
    run.candidate_source_id = candidate.id
    run.execution_environment = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy_version,
        "machine": platform.machine(),
        "baseline_kernel": BASELINE_KERNEL,
        "candidate_kernel": CANDIDATE_KERNEL,
        "user_source_executed": False,
        "timing_method": "perf_counter",
        "memory_method": "tracemalloc",
        "sample_count": len(outcome.baseline.sample_seconds),
        "warmup": 1,
    }
    run.status = "succeeded"
    run.finished_at = utcnow()
    run.updated_at = utcnow()
    experiment.status = "verified"
    experiment.updated_at = utcnow()
    db.add(
        VerificationResult(
            run_id=run.id,
            oracle="numpy.matmul",
            atol=outcome.atol,
            status=outcome.verification_status,
            max_abs_error=outcome.max_abs_error,
            max_rel_error=outcome.max_rel_error,
            cases=[case.__dict__ for case in outcome.cases],
        )
    )
    db.add(
        BenchmarkResult(
            run_id=run.id,
            baseline_kernel_id=outcome.baseline.kernel_id,
            candidate_kernel_id=outcome.candidate.kernel_id,
            timing_method="perf_counter",
            memory_method="tracemalloc",
            baseline_sample_seconds=outcome.baseline.sample_seconds,
            candidate_sample_seconds=outcome.candidate.sample_seconds,
            baseline_median_seconds=outcome.baseline.median_seconds,
            candidate_median_seconds=outcome.candidate.median_seconds,
            baseline_min_seconds=outcome.baseline.min_seconds,
            candidate_min_seconds=outcome.candidate.min_seconds,
            baseline_peak_tracemalloc_bytes=outcome.baseline.peak_tracemalloc_bytes,
            candidate_peak_tracemalloc_bytes=outcome.candidate.peak_tracemalloc_bytes,
            speedup=outcome.speedup,
        )
    )


def fail_run(db: Session, run: Run, experiment: Experiment, code: str, message: str) -> None:
    run.status = "failed"
    run.error_code = code
    run.error_message = message[:2000]
    run.finished_at = utcnow()
    run.updated_at = utcnow()
    experiment.status = "failed"
    experiment.updated_at = utcnow()


def persist_report(db: Session, run: Run, experiment: Experiment, report, candidate_source: str, candidate_origin: str, candidate_metadata: dict | None) -> None:
    from app.engine.benchmarking.statistics import runtime_improvement_percent

    baseline = db.get(SourceArtifact, run.baseline_source_id) if run.baseline_source_id else None
    existing = current_suggestion(db, experiment.id, baseline) if baseline else None
    if existing is not None and existing.content == candidate_source:
        run.candidate_source_id = existing.id
    else:
        candidate = SourceArtifact(
            experiment_id=experiment.id,
            role="suggestion",
            filename="candidate.py",
            language=experiment.language,
            content=candidate_source,
            content_sha256=_sha256(candidate_source),
            origin=candidate_origin,
            model_name=None if candidate_metadata is None else candidate_metadata.get("model"),
            model_metadata=candidate_metadata,
        )
        db.add(candidate)
        db.flush()
        run.candidate_source_id = candidate.id
    headline = next((case for case in report.cases if case.name == "Configured input"), report.cases[0] if report.cases else None)
    baseline_rss = None if headline is None or headline.baseline_memory is None else headline.baseline_memory.peak_rss_bytes
    candidate_rss = None if headline is None or headline.candidate_memory is None else headline.candidate_memory.peak_rss_bytes
    trusted_cases = [case.model_dump(mode="json") for case in report.cases]
    verified = (
        report.verification_status == "pass"
        and report.execution_status == "succeeded"
        and has_trusted_case_measurements(trusted_cases)
    )
    baseline_metadata, reliability = _benchmark_metadata(db, run, baseline, report, headline)
    improvement = report.runtime_improvement_percent if verified else None
    memory_reduction = runtime_improvement_percent(
        None if baseline_rss is None else float(baseline_rss),
        None if candidate_rss is None else float(candidate_rss),
    ) if verified else None
    run.execution_environment = {
        **report.environment,
        "execution_status": report.execution_status,
        "verification_status": report.verification_status,
        "measurement_verified": has_trusted_case_measurements(trusted_cases),
        "measurement_status": measurement_status(trusted_cases),
        "mean_absolute_error": report.mean_absolute_error,
        "runtime_improvement_percent": improvement,
        "memory_reduction_percent": memory_reduction,
        "baseline_peak_rss_bytes": baseline_rss,
        "candidate_peak_rss_bytes": candidate_rss,
        "baseline_source_sha256": report.baseline_source_sha256,
        "candidate_source_sha256": report.candidate_source_sha256,
        "input_sha256": None if headline is None else headline.input_sha256,
        "user_source_executed": True,
        "device": "cpu",
    }
    run.finished_at = utcnow()
    run.updated_at = utcnow()
    if report.execution_status == "rejected":
        run.status = "failed"
        run.error_code = str(report.environment.get("sandbox_error_code") or "rejected")
        run.error_message = (report.rejection_reason or "The run configuration was rejected.")[:2000]
        experiment.status = "failed"
    elif report.execution_status == "failed":
        run.status = "failed"
        run.error_code = "execution_failed"
        run.error_message = (report.rejection_reason or "The worker did not produce a comparable result.")[:2000]
        experiment.status = "failed"
    else:
        run.status = "succeeded"
        run.error_code = None
        run.error_message = None
        experiment.status = "verified" if verified else "failed"
    experiment.updated_at = utcnow()
    verification_status = report.verification_status if report.verification_status in {"pass", "fail", "error"} else "error"
    oracle_label = str(report.configuration.get("reference") or "")
    if not oracle_label:
        from app.core.capabilities import get_capability

        try:
            oracle_label = get_capability(str(report.operator)).reference_description
        except KeyError:
            oracle_label = f"{report.operator} reference oracle"
    db.add(
        VerificationResult(
            run_id=run.id,
            oracle=oracle_label,
            atol=float(report.configuration.get("atol") or experiment.atol),
            status=verification_status,
            max_abs_error=report.max_absolute_error,
            max_rel_error=report.max_relative_error,
            cases=trusted_cases,
        )
    )
    if headline is not None and headline.baseline is not None and headline.candidate is not None and headline.baseline.median is not None and headline.candidate.median is not None:
        db.add(
            BenchmarkResult(
                run_id=run.id,
                baseline_kernel_id="baseline",
                candidate_kernel_id="candidate",
                timing_method="host_wall_process",
                memory_method="not-collected",
                baseline_sample_seconds=headline.baseline.samples,
                candidate_sample_seconds=headline.candidate.samples,
                baseline_median_seconds=headline.baseline.median,
                candidate_median_seconds=headline.candidate.median,
                baseline_min_seconds=headline.baseline.median if headline.baseline.minimum is None else headline.baseline.minimum,
                candidate_min_seconds=headline.candidate.median if headline.candidate.minimum is None else headline.candidate.minimum,
                baseline_peak_tracemalloc_bytes=0 if headline.baseline_memory is None or headline.baseline_memory.peak_tracemalloc_bytes is None else headline.baseline_memory.peak_tracemalloc_bytes,
                candidate_peak_tracemalloc_bytes=0 if headline.candidate_memory is None or headline.candidate_memory.peak_tracemalloc_bytes is None else headline.candidate_memory.peak_tracemalloc_bytes,
                baseline_metadata=baseline_metadata,
                reliability=reliability,
                speedup=report.speedup if verified else None,
            )
        )


def execute_sparse_or_refuse(experiment: Experiment) -> ExecutionOutcome:
    if experiment.density is None:
        raise AppError(422, "invalid_density", "Sparse GEMM requires a density between 0 and 1.")
    try:
        return execute_sparse_gemm(
            rows=experiment.rows,
            cols=experiment.cols,
            inner=experiment.inner_dim,
            density=experiment.density,
            seed=experiment.seed,
            atol=experiment.atol,
        )
    except TimeBudgetExceeded as exc:
        raise AppError(408, "time_budget_exceeded", "A kernel sample exceeded the 30 second budget.") from exc


def run_scaling_sweep(
    db: Session,
    user: User,
    experiment_id: UUID,
    sizes: list[int],
) -> ScalingSweepResponse:
    from app.engine.runner import run_operator

    experiment = owned_experiment(db, user.id, experiment_id)
    operator = operator_by_id(db, experiment.operator_id)
    if not operator.executable:
        raise AppError(422, "not_executable", "This operator is catalogued but has no executable kernel.")

    baseline = latest_source(db, experiment.id, "baseline")
    if baseline is None:
        raise AppError(422, "source_required", "This experiment has no baseline source.")
    candidate = current_suggestion(db, experiment.id, baseline) or baseline

    clean_sizes = sorted({int(s) for s in sizes})
    if any(s < 1 or s > 512 for s in clean_sizes):
        raise AppError(422, "invalid_dimension", "Scaling sweep dimensions must be between 1 and 512.")

    points: list[ScalingSweepPoint] = []
    for n in clean_sizes:
        report = run_operator(
            operator.code,
            rows=n,
            cols=n,
            inner=n,
            density=float(experiment.density or 0.25),
            seed=experiment.seed,
            dtype=experiment.dtype,
            atol=experiment.atol,
            baseline_source=baseline.content,
            candidate_source=candidate.content,
            warmup=1,
            samples=3,
            include_suite=False,
        )
        headline = report.cases[0] if report.cases else None
        verified = report.verification_status == "pass" and report.execution_status == "succeeded"
        points.append(
            ScalingSweepPoint(
                size=n,
                execution_status=report.execution_status,
                verification_status=report.verification_status,
                max_abs_error=report.max_absolute_error,
                baseline_median_seconds=None if headline is None or headline.baseline is None else headline.baseline.median,
                candidate_median_seconds=None if headline is None or headline.candidate is None else headline.candidate.median,
                baseline_peak_tracemalloc_bytes=None if headline is None or headline.baseline_memory is None else headline.baseline_memory.peak_tracemalloc_bytes,
                candidate_peak_tracemalloc_bytes=None if headline is None or headline.candidate_memory is None else headline.candidate_memory.peak_tracemalloc_bytes,
                speedup=report.speedup if verified else None,
                runtime_improvement_percent=report.runtime_improvement_percent if verified else None,
            )
        )

    return ScalingSweepResponse(
        experiment_id=experiment.id,
        operator_code=operator.code,
        atol=experiment.atol,
        points=points,
    )
