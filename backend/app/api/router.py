import time
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ai.analyzer import analyze_source
from app.ai.analysis_schemas import IntelligentAnalysisRequest, IntelligentAnalysisResponse
from app.ai.intelligent_analyzer import analyze_code_intelligent
from app.ai.optimizer import review_source, suggest_candidate
from app.ai.schemas import CandidateGenerationRequest
from app.config import get_settings
from app.core.errors import AppError
from app.deps import current_user, db_session
from app.models import User
from app.repositories.access import latest_source, owned_experiment, owned_project
from app.repositories.activity import log_activity
from app.schemas.auth import LoginRequest, MeResponse, PasswordChangeRequest, RegisterRequest, TokenResponse
from app.schemas.common import Page
from app.models import SourceArtifact
from app.models.base import utcnow
from app.schemas.experiment import ExperimentCreate, ExperimentListItem, ExperimentResponse, ExperimentUpdate, SourceInput
from app.services.candidates import (
    CandidateBatchResponse,
    CandidateDetailResponse,
    create_candidate_batch,
    get_candidate_batch_detail,
    get_candidate_batch_intelligence,
    get_candidate_detail,
)
from app.services.identity import _sha256
from app.schemas.history import ActivityItem, HistoryItem
from app.schemas.operator import OperatorResponse
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.schemas.run import RunCreate, RunResponse, RunResultsResponse, RunStatusResponse, ScalingSweepRequest, ScalingSweepResponse
from app.schemas.settings import SettingsResponse, SettingsUpdate
from app.services.history import compare_runs, history_csv, list_activity, list_history, usage_summary
from app.services.identity import (
    change_password,
    create_experiment,
    create_project,
    current_profile,
    delete_experiment,
    delete_project,
    get_experiment,
    get_operator,
    get_project,
    list_experiments,
    list_operators,
    list_projects,
    login_user,
    read_settings,
    register_user,
    update_baseline_source,
    update_experiment,
    update_project,
    update_settings,
)
from app.services.runs import cancel_run, create_run, get_run, get_run_results, get_run_status, list_experiment_runs, run_scaling_sweep
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter(prefix="/api/v1")
_login_hits: dict[str, list[float]] = {}
_candidate_gen_hits: dict[str, list[float]] = {}


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: str = Field(pattern="^(approved|rejected)$")
    note: str = Field(default="", max_length=2000)


def _page(items, total: int, limit: int, offset: int):
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/health")
def health(db: Session = Depends(db_session)) -> dict:
    db.execute(text("SELECT 1"))
    settings = get_settings()
    try:
        from redis import Redis

        Redis.from_url(settings.redis_url).ping()
    except Exception as exc:
        raise AppError(503, "unavailable", "Database or Redis is unavailable.") from exc
    from app.engine.sandbox import sandbox_capabilities

    caps = sandbox_capabilities()
    return {
        "status": "ok",
        "agnes_configured": bool(settings.agnes_api_key.strip()),
        "rq_async": settings.rq_async,
        "sandbox_backend": caps["backend"],
        "sandbox_os_isolation_policy": caps["policy"],
        "sandbox_profile": caps["backend"],
        "sandbox_candidate_uid": caps["candidate_uid"],
        "sandbox_candidate_capabilities": caps["candidate_capabilities"],
        "sandbox_landlock_available": caps["landlock_available"],
        "sandbox_seccomp_library_available": caps["seccomp_library_available"],
        "sandbox_seccomp_policy": caps["seccomp_filter"],
        "sandbox_cgroup_v2_available": caps["cgroup_v2_available"],
        "sandbox_cgroup_v2_writable": caps["cgroup_v2_writable"],
        "sandbox_cgroup_v2_controllers": caps["cgroup_v2_controllers"],
        "sandbox_cgroup_v2_per_job_enforcement_available": caps["cgroup_v2_per_job_enforcement_available"],
        "sandbox_cgroup_v2_per_job_enforcement_reason": caps["cgroup_v2_per_job_enforcement_reason"],
        "sandbox_verification": caps["verification"],
        "sandbox_execution_available": caps["execution_available"],
        "sandbox_service_role": caps["role"],
    }


@router.post("/auth/register", response_model=TokenResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(db_session)) -> TokenResponse:
    return register_user(db, payload)


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(db_session)) -> TokenResponse:
    _limit_login(request.client.host if request.client else "unknown")
    return login_user(db, payload.email, payload.password)


@router.get("/auth/me", response_model=MeResponse)
def me(user: User = Depends(current_user), db: Session = Depends(db_session)) -> MeResponse:
    return current_profile(db, user)


@router.patch("/auth/password")
def patch_password(payload: PasswordChangeRequest, user: User = Depends(current_user), db: Session = Depends(db_session)) -> dict:
    return change_password(db, user, payload.current_password, payload.new_password)


@router.get("/operators", response_model=Page[OperatorResponse])
def operators(
    q: str | None = None,
    category: str | None = None,
    executable: bool | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(db_session),
) -> Page[OperatorResponse]:
    items, total = list_operators(db, query=q, category=category, executable=executable, limit=limit, offset=offset)
    return _page(items, total, limit, offset)


@router.get("/operators/{operator_id}", response_model=OperatorResponse)
def operator(operator_id: UUID, db: Session = Depends(db_session)) -> OperatorResponse:
    return get_operator(db, operator_id)


@router.get("/projects", response_model=Page[ProjectResponse])
def projects(
    q: str | None = None,
    status: str | None = None,
    workspace_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> Page[ProjectResponse]:
    items, total = list_projects(db, user, query=q, status=status, workspace_id=workspace_id, limit=limit, offset=offset)
    return _page(items, total, limit, offset)


@router.post("/projects", response_model=ProjectResponse, status_code=201)
def post_project(payload: ProjectCreate, user: User = Depends(current_user), db: Session = Depends(db_session)) -> ProjectResponse:
    return create_project(db, user, payload)


@router.get("/projects/{project_id}", response_model=ProjectResponse)
def project(project_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> ProjectResponse:
    return get_project(db, user, project_id)


@router.patch("/projects/{project_id}", response_model=ProjectResponse)
def patch_project(project_id: UUID, payload: ProjectUpdate, user: User = Depends(current_user), db: Session = Depends(db_session)) -> ProjectResponse:
    return update_project(db, user, project_id, payload)


@router.delete("/projects/{project_id}", status_code=204)
def remove_project(project_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> None:
    delete_project(db, user, project_id)


@router.get("/experiments", response_model=Page[ExperimentListItem])
def experiments(
    q: str | None = None,
    status: str | None = None,
    project_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> Page[ExperimentListItem]:
    items, total = list_experiments(db, user, query=q, status=status, project_id=project_id, limit=limit, offset=offset)
    return _page(items, total, limit, offset)


@router.post("/experiments", response_model=ExperimentResponse, status_code=201)
def post_experiment(payload: ExperimentCreate, user: User = Depends(current_user), db: Session = Depends(db_session)) -> ExperimentResponse:
    return create_experiment(db, user, payload)


@router.get("/experiments/{experiment_id}", response_model=ExperimentResponse)
def experiment(experiment_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> ExperimentResponse:
    return get_experiment(db, user, experiment_id)


@router.patch("/experiments/{experiment_id}", response_model=ExperimentResponse)
def patch_experiment(experiment_id: UUID, payload: ExperimentUpdate, user: User = Depends(current_user), db: Session = Depends(db_session)) -> ExperimentResponse:
    return update_experiment(db, user, experiment_id, payload)


@router.put("/experiments/{experiment_id}/source", response_model=ExperimentResponse)
def put_baseline_source(experiment_id: UUID, payload: SourceInput, user: User = Depends(current_user), db: Session = Depends(db_session)) -> ExperimentResponse:
    return update_baseline_source(db, user, experiment_id, payload)


@router.delete("/experiments/{experiment_id}", status_code=204)
def remove_experiment(experiment_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> None:
    delete_experiment(db, user, experiment_id)


@router.post("/experiments/{experiment_id}/candidate", response_model=ExperimentResponse)
def save_candidate(experiment_id: UUID, payload: SourceInput, user: User = Depends(current_user), db: Session = Depends(db_session)) -> ExperimentResponse:
    experiment_row = owned_experiment(db, user.id, experiment_id)
    db.add(
        SourceArtifact(
            experiment_id=experiment_row.id,
            role="suggestion",
            filename=payload.filename,
            language=experiment_row.language,
            content=payload.content,
            content_sha256=_sha256(payload.content),
            origin=payload.origin,
            model_name=None,
            model_metadata={"parent_source_id": None, "review": None},
        )
    )
    experiment_row.updated_at = utcnow()
    db.commit()
    return get_experiment(db, user, experiment_id)


@router.post("/experiments/{experiment_id}/analysis")
def analysis(experiment_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> dict:
    experiment_row = owned_experiment(db, user.id, experiment_id)
    operator_row = get_operator(db, experiment_row.operator_id)
    source = latest_source(db, experiment_row.id, "baseline")
    if source is None:
        raise AppError(422, "source_required", "This experiment has no baseline source.")
    result = analyze_source(
        operator=operator_row.name,
        source=source.content,
        rows=experiment_row.rows,
        cols=experiment_row.cols,
        density=experiment_row.density,
    )
    source.model_metadata = {**(source.model_metadata or {}), "analysis": result.model_dump()}
    project = owned_project(db, user.id, experiment_row.project_id)
    log_activity(
        db,
        user_id=user.id,
        workspace_id=project.workspace_id,
        project_id=project.id,
        experiment_id=experiment_row.id,
        kind="agnes_analysis",
        title="Agnes analysis stored",
        detail=experiment_row.name,
    )
    db.commit()
    return result.model_dump()


@router.get("/experiments/{experiment_id}/analysis")
def stored_analysis(experiment_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> dict:
    experiment_row = owned_experiment(db, user.id, experiment_id)
    source = latest_source(db, experiment_row.id, "baseline")
    stored = None if source is None or not source.model_metadata else source.model_metadata.get("analysis")
    if not isinstance(stored, dict):
        raise AppError(404, "analysis_not_found", "No analysis is stored for this experiment.")
    return stored


@router.post("/experiments/{experiment_id}/suggestions")
def suggestions(experiment_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> dict:
    return suggest_candidate(db, user, experiment_id).model_dump()


@router.post("/analysis/code", response_model=IntelligentAnalysisResponse)
def analyze_code_endpoint(
    payload: IntelligentAnalysisRequest,
    user: User = Depends(current_user),
) -> IntelligentAnalysisResponse:
    if payload.use_ai:
        _limit_candidate_generation(f"analysis:{user.id}", max_requests=30, window_seconds=600)
    return analyze_code_intelligent(payload)


@router.post(
    "/experiments/{experiment_id}/candidates/generate",
    response_model=CandidateBatchResponse,
    status_code=202,
)
def generate_candidate_batch(
    experiment_id: UUID,
    payload: CandidateGenerationRequest,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> CandidateBatchResponse:
    _limit_candidate_generation(str(user.id))
    return create_candidate_batch(db, user, experiment_id, payload)


@router.get("/candidates/batches/{batch_id}", response_model=CandidateBatchResponse)
def candidate_batch(
    batch_id: UUID,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> CandidateBatchResponse:
    return get_candidate_batch_detail(db, user, batch_id)


@router.get("/candidates/batches/{batch_id}/intelligence")
def candidate_batch_intelligence(
    batch_id: UUID,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> dict:
    return get_candidate_batch_intelligence(db, user, batch_id).model_dump()


@router.get("/candidates/{candidate_id}", response_model=CandidateDetailResponse)
def candidate_detail(
    candidate_id: UUID,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> CandidateDetailResponse:
    return get_candidate_detail(db, user, candidate_id)


@router.get("/sources/{source_id}/review")
def review_status(source_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> dict:
    from app.ai.optimizer import get_source_review_status

    return get_source_review_status(db, user, source_id)


@router.post("/sources/{source_id}/review")
def review(source_id: UUID, payload: ReviewRequest, user: User = Depends(current_user), db: Session = Depends(db_session)) -> dict:
    return review_source(db, user, source_id, payload.decision, payload.note)


@router.get("/experiments/{experiment_id}/runs", response_model=Page[RunResponse])
def experiment_runs(
    experiment_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> Page[RunResponse]:
    items, total = list_experiment_runs(db, user, experiment_id, limit=limit, offset=offset)
    return _page(items, total, limit, offset)


@router.post("/runs", response_model=RunResponse, status_code=201)
def post_run(payload: RunCreate, user: User = Depends(current_user), db: Session = Depends(db_session)) -> RunResponse:
    return create_run(db, user, payload.experiment_id)


@router.post("/runs/{run_id}/rerun", response_model=RunResponse, status_code=201)
def rerun(run_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> RunResponse:
    previous = get_run(db, user, run_id)
    return create_run(db, user, previous.experiment_id)


@router.post("/runs/{run_id}/cancel", response_model=RunResponse)
def post_cancel_run(run_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> RunResponse:
    return cancel_run(db, user, run_id)


@router.get("/runs/{run_id}", response_model=RunResponse)
def run(run_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> RunResponse:
    return get_run(db, user, run_id)


@router.get("/runs/{run_id}/status", response_model=RunStatusResponse)
def run_status(run_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> RunStatusResponse:
    return get_run_status(db, user, run_id)


@router.get("/runs/{run_id}/results", response_model=RunResultsResponse)
def run_results(run_id: UUID, user: User = Depends(current_user), db: Session = Depends(db_session)) -> RunResultsResponse:
    return get_run_results(db, user, run_id)


@router.get("/benchmarks/compare")
def benchmarks_compare(
    left: UUID,
    right: UUID,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> dict:
    return compare_runs(db, user, left, right)


@router.post("/experiments/{experiment_id}/scaling-sweep", response_model=ScalingSweepResponse)
def experiment_scaling_sweep(
    experiment_id: UUID,
    payload: ScalingSweepRequest,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> ScalingSweepResponse:
    return run_scaling_sweep(db, user, experiment_id, payload.sizes)


@router.get("/history", response_model=Page[HistoryItem])
def history(
    q: str | None = None,
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> Page[HistoryItem]:
    items, total = list_history(db, user, query=q, status=status, limit=limit, offset=offset)
    return _page(items, total, limit, offset)


@router.get("/history.csv")
def history_export(
    q: str | None = None,
    status: str | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> PlainTextResponse:
    items, _total = list_history(db, user, query=q, status=status, limit=500, offset=0)
    return PlainTextResponse(history_csv(items), media_type="text/csv")


@router.get("/activity", response_model=Page[ActivityItem])
def activity(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> Page[ActivityItem]:
    items, total = list_activity(db, user, limit=limit, offset=offset)
    return _page(items, total, limit, offset)


@router.get("/usage")
def usage(
    window: str = Query(default="7d", pattern="^(7d|30d|90d)$"),
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
) -> dict:
    return usage_summary(db, user, window)


@router.get("/settings", response_model=SettingsResponse)
def settings(user: User = Depends(current_user), db: Session = Depends(db_session)) -> SettingsResponse:
    return read_settings(db, user)


@router.patch("/settings", response_model=SettingsResponse)
def patch_settings(payload: SettingsUpdate, user: User = Depends(current_user), db: Session = Depends(db_session)) -> SettingsResponse:
    return update_settings(db, user, payload)


def _limit_login(host: str) -> None:
    try:
        from redis import Redis

        client = Redis.from_url(get_settings().redis_url)
        key = f"login_hits:{host}"
        count = client.incr(key)
        if count == 1:
            client.expire(key, 60)
        if int(count) > 30:
            raise AppError(429, "rate_limited", "Too many login attempts. Wait a minute and try again.")
        return
    except AppError:
        raise
    except Exception:
        pass
    now = time.monotonic()
    hits = [stamp for stamp in _login_hits.get(host, []) if now - stamp < 60]
    if len(hits) >= 30:
        raise AppError(429, "rate_limited", "Too many login attempts. Wait a minute and try again.")
    hits.append(now)
    _login_hits[host] = hits


def _limit_candidate_generation(user_id: str, max_requests: int = 10, window_seconds: int = 600) -> None:
    try:
        from redis import Redis

        client = Redis.from_url(get_settings().redis_url)
        key = f"candidate_gen_hits:{user_id}"
        count = client.incr(key)
        if count == 1:
            client.expire(key, window_seconds)
        if int(count) > max_requests:
            raise AppError(
                429,
                "rate_limited",
                "Too many candidate generation requests. Wait before starting another batch.",
            )
        return
    except AppError:
        raise
    except Exception:
        pass
    now = time.monotonic()
    hits = [stamp for stamp in _candidate_gen_hits.get(user_id, []) if now - stamp < window_seconds]
    if len(hits) >= max_requests:
        raise AppError(
            429,
            "rate_limited",
            "Too many candidate generation requests. Wait before starting another batch.",
        )
    hits.append(now)
    _candidate_gen_hits[user_id] = hits
