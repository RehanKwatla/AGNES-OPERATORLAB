import os
from uuid import UUID

from app.database import SessionLocal
from app.models import Experiment, Run, SourceArtifact
from app.models.base import utcnow
from app.repositories.access import current_suggestion, latest_source, operator_by_id

DEFAULT_CANDIDATE = "def sparse_gemm(A, B):\n    return A @ B\n"
DEFAULT_CANDIDATES = {
    "sparse-gemm": "def sparse_gemm(A, B):\n    return A @ B\n",
    "blocked-gemm": "def dense_gemm(A, B):\n    return A @ B\n",
    "dot-product": "import numpy as np\n\ndef dot_product(a, b):\n    return np.dot(a, b)\n",
    "layer-normalization": "import numpy as np\n\ndef layer_norm(x, eps):\n    mean = np.mean(x)\n    variance = np.mean((x - mean) ** 2)\n    return (x - mean) / np.sqrt(variance + eps)\n",
    "tree-reduction": "import numpy as np\n\ndef tree_reduction(values, _unused=None):\n    return np.asarray(np.sum(values))\n",
    "prefix-scan": "import numpy as np\n\ndef prefix_scan(values, _unused=None):\n    return np.asarray(np.cumsum(values))\n",
    "radix-4-fft": "import numpy as np\n\ndef radix4_fft(values, _unused=None):\n    return np.asarray(np.fft.fft(values))\n",
    "fir-convolution": "import numpy as np\n\ndef fir_convolution(signal, kernel):\n    return np.asarray(np.convolve(signal, kernel, mode='same'))\n",
    "finite-difference": "import numpy as np\n\ndef finite_difference(values, _unused=None):\n    return (values[2:] - values[:-2]) * 0.5\n",
}


def execute_run(run_id: str) -> None:
    from app.engine.runner import run_operator
    from app.engine.sandbox import require_sandbox
    from app.engine.isolation import SandboxUnavailable
    from app.services.runs import fail_run, persist_report

    db = SessionLocal()
    try:
        run = db.get(Run, UUID(run_id))
        if run is None or run.status not in {"queued", "running"}:
            return
        experiment = db.get(Experiment, run.experiment_id)
        if experiment is None:
            return
        run.status = "running"
        run.started_at = utcnow()
        run.updated_at = utcnow()
        db.commit()
        operator = operator_by_id(db, experiment.operator_id)
        if operator.code not in DEFAULT_CANDIDATES:
            fail_run(db, run, experiment, "not_executable", "This operator cannot be executed.")
            db.commit()
            return
        baseline = db.get(SourceArtifact, run.baseline_source_id) if run.baseline_source_id else None
        if baseline is None or (operator.code == "sparse-gemm" and experiment.density is None):
            fail_run(db, run, experiment, "invalid_experiment", "This experiment is missing a baseline source or required density.")
            db.commit()
            return
        suggestion = current_suggestion(db, experiment.id, baseline)
        if suggestion is not None:
            candidate_source, origin, metadata = suggestion.content, suggestion.origin, suggestion.model_metadata
        elif baseline.origin != "builtin":
            candidate_source, origin, metadata = baseline.content, baseline.origin, None
        else:
            candidate_source, origin, metadata = DEFAULT_CANDIDATES[operator.code], "builtin", None
        require_sandbox()
        report = run_operator(
            operator.code,
            rows=experiment.rows,
            cols=experiment.cols,
            inner=experiment.inner_dim,
            density=experiment.density if experiment.density is not None else 1.0,
            seed=experiment.seed,
            dtype=experiment.dtype,
            atol=experiment.atol,
            rtol=0.0,
            baseline_source=baseline.content,
            candidate_source=candidate_source,
            warmup=int(os.environ.get("OPERATORLAB_WARMUP", "1")),
            samples=int(os.environ.get("OPERATORLAB_SAMPLES", "3")),
            timeout_seconds=60.0,
            include_suite=os.environ.get("OPERATORLAB_SUITE", "false").lower() == "true",
        )
        persist_report(db, run, experiment, report, candidate_source, origin, metadata)
        db.commit()
    except SandboxUnavailable as exc:
        db.rollback()
        run = db.get(Run, UUID(run_id))
        if run is not None:
            experiment = db.get(Experiment, run.experiment_id)
            if experiment is not None and run.status in {"queued", "running"}:
                fail_run(db, run, experiment, exc.code, exc.message + " " + str(exc.details.get("reason")))
                db.commit()
    except Exception as exc:
        db.rollback()
        run = db.get(Run, UUID(run_id))
        if run is not None:
            experiment = db.get(Experiment, run.experiment_id)
            if experiment is not None and run.status in {"queued", "running"}:
                fail_run(db, run, experiment, "worker_error", str(exc)[:500])
                db.commit()
    finally:
        db.close()


def execute_candidate_batch(batch_id: str) -> None:
    from urllib.parse import urlsplit

    from app.core.errors import AppError
    from app.config import get_settings
    from app.engine.sandbox import require_sandbox
    from app.models import CandidateBatch, ProviderRequestUsage
    from app.services.candidates import run_candidate_batch_pipeline

    db = SessionLocal()
    try:
        batch = db.get(CandidateBatch, UUID(batch_id))
        if batch is None or batch.status not in {"queued", "generating"}:
            return
        require_sandbox()
        run_candidate_batch_pipeline(db, batch)
    except AppError as exc:
        db.rollback()
        batch = db.get(CandidateBatch, UUID(batch_id))
        if batch is not None and batch.status in {"queued", "generating", "verifying"}:
            provider_errors = {
                "agnes_error", "agnes_unavailable", "agnes_timeout", "agnes_unauthorized", "agnes_malformed"
            }
            if exc.code in provider_errors:
                settings = get_settings()
                db.add(
                    ProviderRequestUsage(
                        batch_id=batch.id,
                        request_index=0,
                        provider_name=urlsplit(settings.agnes_base_url).hostname or "unknown",
                        model_name=settings.agnes_model,
                        response_id=None,
                        candidate_ids=[],
                        request_status="failed",
                        usage_status="usage_unavailable",
                        input_tokens=None,
                        output_tokens=None,
                        total_tokens=None,
                        cached_tokens=None,
                        retry_count=exc.details.get("retry_count"),
                        error_code=exc.code,
                    )
                )
            batch.status = "failed"
            batch.error_code = exc.code
            batch.error_message = exc.message[:500]
            batch.finished_at = utcnow()
            batch.updated_at = utcnow()
            db.commit()
    except Exception as exc:
        db.rollback()
        batch = db.get(CandidateBatch, UUID(batch_id))
        if batch is not None and batch.status in {"queued", "generating", "verifying"}:
            batch.status = "failed"
            batch.error_code = "worker_error"
            batch.error_message = str(exc)[:500]
            batch.finished_at = utcnow()
            batch.updated_at = utcnow()
            db.commit()
    finally:
        db.close()
