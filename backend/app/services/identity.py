import hashlib
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import create_access_token, hash_password, verify_password
from app.engine.operators.dense_matmul import BASELINE_SOURCE as DENSE_BASELINE_SOURCE
from app.engine.operators.dot_product import BASELINE_SOURCE as DOT_BASELINE_SOURCE
from app.engine.operators.layer_norm import BASELINE_SOURCE as LAYER_BASELINE_SOURCE
from app.engine.operators.sparse_matmul import BASELINE_SOURCE
from app.models import Experiment, Operator, Project, Run, SourceArtifact, User, UserSettings, Workspace
from app.models.base import utcnow
from app.repositories.access import (
    get_user_by_email,
    latest_source,
    operator_by_id,
    owned_experiment,
    owned_project,
    owned_workspace,
    primary_workspace,
    settings_for,
    text_match,
)
from app.repositories.activity import log_activity
from app.schemas.auth import MeResponse, RegisterRequest, TokenResponse, UserPublic
from app.schemas.experiment import ExperimentCreate, ExperimentListItem, ExperimentResponse, ExperimentUpdate, SourceInput, SourceResponse
from app.schemas.operator import OperatorResponse
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.schemas.settings import SettingsResponse, SettingsUpdate


def _user_public(user: User) -> UserPublic:
    return UserPublic(id=user.id, email=user.email, display_name=user.display_name, created_at=user.created_at)


def register_user(db: Session, payload: RegisterRequest) -> TokenResponse:
    if get_user_by_email(db, payload.email) is not None:
        raise AppError(409, "email_taken", "An account with this email already exists.")
    user = User(email=payload.email, password_hash=hash_password(payload.password), display_name=payload.display_name)
    db.add(user)
    db.flush()
    workspace = Workspace(name=f"{payload.display_name}'s workspace", owner_user_id=user.id)
    db.add(workspace)
    db.add(
        UserSettings(
            user_id=user.id,
            role="Research engineer",
            timezone="UTC",
            default_language="Python",
            default_objective="Minimize execution time",
            default_atol=1e-6,
            require_verification=True,
            reduced_motion=False,
            onboarding_tour_status="pending",
        )
    )
    log_activity(db, user_id=user.id, kind="user_registered", title="Account created", detail=payload.email, workspace_id=workspace.id)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "email_taken", "An account with this email already exists.") from exc
    db.refresh(user)
    return TokenResponse(access_token=create_access_token(user.id), user=_user_public(user))


def login_user(db: Session, email: str, password: str) -> TokenResponse:
    user = get_user_by_email(db, email)
    if user is None or not verify_password(password, user.password_hash):
        raise AppError(401, "invalid_credentials", "Email or password is incorrect.")
    return TokenResponse(access_token=create_access_token(user.id), user=_user_public(user))


def current_profile(db: Session, user: User) -> MeResponse:
    workspace = primary_workspace(db, user.id)
    if workspace is None:
        raise AppError(409, "workspace_missing", "This account has no workspace.")
    return MeResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        created_at=user.created_at,
        workspace_id=workspace.id,
    )


def change_password(db: Session, user: User, current_password: str, new_password: str) -> dict:
    if not verify_password(current_password, user.password_hash):
        raise AppError(401, "invalid_credentials", "Current password is incorrect.")
    user.password_hash = hash_password(new_password)
    user.updated_at = utcnow()
    db.commit()
    return {"status": "ok"}


def _project_response(project: Project, experiment_count: int, last_run_at) -> ProjectResponse:
    return ProjectResponse(
        id=project.id,
        workspace_id=project.workspace_id,
        name=project.name,
        description=project.description,
        status=project.status,
        experiment_count=experiment_count,
        last_run_at=last_run_at,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def _project_stats(db: Session, project_ids: list[UUID]) -> dict[UUID, tuple[int, object]]:
    if not project_ids:
        return {}
    rows = db.execute(
        select(
            Experiment.project_id,
            func.count(func.distinct(Experiment.id)),
            func.max(Run.finished_at),
        )
        .outerjoin(Run, Run.experiment_id == Experiment.id)
        .where(Experiment.project_id.in_(project_ids))
        .group_by(Experiment.project_id)
    ).all()
    return {project_id: (int(count), last_run) for project_id, count, last_run in rows}


def list_projects(db: Session, user: User, *, query: str | None, status: str | None, workspace_id: UUID | None, limit: int, offset: int) -> tuple[list[ProjectResponse], int]:
    statement = (
        select(Project)
        .join(Workspace, Workspace.id == Project.workspace_id)
        .where(Workspace.owner_user_id == user.id)
    )
    if workspace_id is not None:
        statement = statement.where(Project.workspace_id == workspace_id)
    if status is not None:
        statement = statement.where(Project.status == status)
    if query:
        statement = statement.where(text_match(Project.name, Project.description, query=query))
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    projects = list(db.scalars(statement.order_by(Project.updated_at.desc()).limit(limit).offset(offset)))
    stats = _project_stats(db, [project.id for project in projects])
    items = []
    for project in projects:
        count, last_run = stats.get(project.id, (0, None))
        items.append(_project_response(project, count, last_run))
    return items, int(total)


def create_project(db: Session, user: User, payload: ProjectCreate) -> ProjectResponse:
    if payload.workspace_id is None:
        workspace = primary_workspace(db, user.id)
        if workspace is None:
            raise AppError(409, "workspace_missing", "This account has no workspace.")
    else:
        workspace = owned_workspace(db, user.id, payload.workspace_id)
    project = Project(workspace_id=workspace.id, name=payload.name, description=payload.description, status="active")
    db.add(project)
    db.flush()
    log_activity(
        db,
        user_id=user.id,
        workspace_id=workspace.id,
        project_id=project.id,
        kind="project_created",
        title="Project created",
        detail=project.name,
    )
    db.commit()
    db.refresh(project)
    return _project_response(project, 0, None)


def get_project(db: Session, user: User, project_id: UUID) -> ProjectResponse:
    project = owned_project(db, user.id, project_id)
    stats = _project_stats(db, [project.id])
    count, last_run = stats.get(project.id, (0, None))
    return _project_response(project, count, last_run)


def update_project(db: Session, user: User, project_id: UUID, payload: ProjectUpdate) -> ProjectResponse:
    project = owned_project(db, user.id, project_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise AppError(422, "validation_error", "No fields to update.")
    for key, value in changes.items():
        setattr(project, key, value)
    project.updated_at = utcnow()
    log_activity(
        db,
        user_id=user.id,
        workspace_id=project.workspace_id,
        project_id=project.id,
        kind="project_updated",
        title="Project updated",
        detail=project.name,
    )
    db.commit()
    db.refresh(project)
    stats = _project_stats(db, [project.id])
    count, last_run = stats.get(project.id, (0, None))
    return _project_response(project, count, last_run)


def delete_project(db: Session, user: User, project_id: UUID) -> None:
    project = owned_project(db, user.id, project_id)
    log_activity(
        db,
        user_id=user.id,
        workspace_id=project.workspace_id,
        kind="project_deleted",
        title="Project deleted",
        detail=project.name,
    )
    db.execute(delete(Project).where(Project.id == project.id))
    db.commit()


def list_operators(db: Session, *, query: str | None, category: str | None, executable: bool | None, limit: int, offset: int) -> tuple[list[OperatorResponse], int]:
    statement = select(Operator)
    if category:
        statement = statement.where(Operator.category == category)
    if executable is not None:
        statement = statement.where(Operator.executable.is_(executable))
    if query:
        statement = statement.where(text_match(Operator.name, Operator.code, Operator.summary, query=query))
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    rows = db.scalars(statement.order_by(Operator.category, Operator.name).limit(limit).offset(offset))
    return [_operator_response(row) for row in rows], int(total)


def get_operator(db: Session, operator_id: UUID) -> OperatorResponse:
    return _operator_response(operator_by_id(db, operator_id))


def _operator_response(operator: Operator) -> OperatorResponse:
    from app.core.capabilities import OPERATOR_CAPABILITIES

    cap = OPERATOR_CAPABILITIES.get(operator.code)
    generation_enabled = bool(operator.executable and cap and cap.candidate_generation_supported)
    disabled_reason: str | None = None
    if not operator.executable:
        disabled_reason = f"Catalog only: no backend sandbox runner is registered for {operator.name}."
    elif not generation_enabled:
        disabled_reason = (
            f"Executable in sandbox, but AI candidate generation is intentionally disabled for {operator.code}."
        )
    return OperatorResponse(
        id=operator.id,
        code=operator.code,
        name=operator.name,
        category=operator.category,
        summary=operator.summary,
        tag=operator.tag,
        symbol=operator.symbol,
        complexity=operator.complexity,
        executable=operator.executable,
        generation_enabled=generation_enabled,
        generation_disabled_reason=disabled_reason,
    )


def _sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def builtin_baseline_source() -> str:
    return BASELINE_SOURCE


def _source_response(source: SourceArtifact) -> SourceResponse:
    return SourceResponse(
        id=source.id,
        role=source.role,
        filename=source.filename,
        language=source.language,
        content=source.content,
        content_sha256=source.content_sha256,
        origin=source.origin,
        model_name=source.model_name,
        model_metadata=source.model_metadata,
        created_at=source.created_at,
    )


def _experiment_response(db: Session, experiment: Experiment) -> ExperimentResponse:
    operator = operator_by_id(db, experiment.operator_id)
    sources = list(
        db.scalars(
            select(SourceArtifact)
            .where(SourceArtifact.experiment_id == experiment.id)
            .order_by(SourceArtifact.created_at.asc())
        )
    )
    return ExperimentResponse(
        id=experiment.id,
        project_id=experiment.project_id,
        operator_id=experiment.operator_id,
        operator_code=operator.code,
        operator_name=operator.name,
        name=experiment.name,
        language=experiment.language,
        objective=experiment.objective,
        status=experiment.status,
        rows=experiment.rows,
        cols=experiment.cols,
        inner_dim=experiment.inner_dim,
        density=experiment.density,
        seed=experiment.seed,
        dtype=experiment.dtype,
        atol=experiment.atol,
        sources=[_source_response(source) for source in sources],
        created_at=experiment.created_at,
        updated_at=experiment.updated_at,
    )


def create_experiment(db: Session, user: User, payload: ExperimentCreate) -> ExperimentResponse:
    project = owned_project(db, user.id, payload.project_id)
    operator = operator_by_id(db, payload.operator_id)
    if operator.code == "sparse-gemm" and payload.density is None:
        raise AppError(422, "invalid_density", "Sparse GEMM requires a density between 0 and 1.")
    experiment = Experiment(
        project_id=project.id,
        operator_id=operator.id,
        name=payload.name,
        language=payload.language,
        objective=payload.objective,
        status="draft",
        rows=payload.rows,
        cols=payload.cols,
        inner_dim=payload.inner_dim,
        density=payload.density,
        seed=payload.seed,
        dtype=payload.dtype,
        atol=payload.atol,
    )
    db.add(experiment)
    db.flush()
    if payload.source is None:
        if operator.code == "blocked-gemm":
            content = DENSE_BASELINE_SOURCE
            filename = "naive_dense_gemm.py"
        elif operator.code == "dot-product":
            content = DOT_BASELINE_SOURCE
            filename = "naive_dot_product.py"
        elif operator.code == "layer-normalization":
            content = LAYER_BASELINE_SOURCE
            filename = "naive_layer_norm.py"
        else:
            content = builtin_baseline_source()
            filename = "naive_csr_spgemm.py"
        origin = "builtin"
    else:
        content = payload.source.content
        filename = payload.source.filename
        origin = payload.source.origin
    db.add(
        SourceArtifact(
            experiment_id=experiment.id,
            role="baseline",
            filename=filename,
            language=payload.language,
            content=content,
            content_sha256=_sha256(content),
            origin=origin,
            model_name=None,
            model_metadata=None,
        )
    )
    project.updated_at = utcnow()
    log_activity(
        db,
        user_id=user.id,
        workspace_id=project.workspace_id,
        project_id=project.id,
        experiment_id=experiment.id,
        kind="experiment_created",
        title="Experiment created",
        detail=f"{experiment.name} · {operator.name}",
    )
    db.commit()
    db.refresh(experiment)
    return _experiment_response(db, experiment)


def list_experiments(db: Session, user: User, *, query: str | None, status: str | None, project_id: UUID | None, limit: int, offset: int) -> tuple[list[ExperimentListItem], int]:
    statement = (
        select(Experiment, Project.name, Operator.name)
        .join(Project, Project.id == Experiment.project_id)
        .join(Workspace, Workspace.id == Project.workspace_id)
        .join(Operator, Operator.id == Experiment.operator_id)
        .where(Workspace.owner_user_id == user.id)
    )
    if project_id is not None:
        statement = statement.where(Experiment.project_id == project_id)
    if status is not None:
        statement = statement.where(Experiment.status == status)
    if query:
        statement = statement.where(text_match(Experiment.name, Project.name, Operator.name, query=query))
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    rows = db.execute(statement.order_by(Experiment.updated_at.desc()).limit(limit).offset(offset)).all()
    items = [
        ExperimentListItem(
            id=experiment.id,
            project_id=experiment.project_id,
            project_name=project_name,
            operator_id=experiment.operator_id,
            operator_name=operator_name,
            name=experiment.name,
            status=experiment.status,
            language=experiment.language,
            updated_at=experiment.updated_at,
        )
        for experiment, project_name, operator_name in rows
    ]
    return items, int(total)


def get_experiment(db: Session, user: User, experiment_id: UUID) -> ExperimentResponse:
    experiment = owned_experiment(db, user.id, experiment_id)
    return _experiment_response(db, experiment)


def update_experiment(db: Session, user: User, experiment_id: UUID, payload: ExperimentUpdate) -> ExperimentResponse:
    experiment = owned_experiment(db, user.id, experiment_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise AppError(422, "validation_error", "No fields to update.")
    operator = operator_by_id(db, experiment.operator_id)
    next_density = changes.get("density", experiment.density)
    if operator.code == "sparse-gemm" and next_density is None:
        raise AppError(422, "invalid_density", "Sparse GEMM requires a density between 0 and 1.")
    for key, value in changes.items():
        setattr(experiment, key, value)
    if any(k in changes for k in ("rows", "cols", "inner_dim", "density", "seed", "dtype", "atol")):
        latest_sug = latest_source(db, experiment.id, "suggestion")
        if latest_sug is not None and isinstance(latest_sug.model_metadata, dict) and latest_sug.model_metadata.get("review") is not None:
            latest_sug.model_metadata = {**latest_sug.model_metadata, "review": None}
    experiment.updated_at = utcnow()
    project = owned_project(db, user.id, experiment.project_id)
    log_activity(
        db,
        user_id=user.id,
        workspace_id=project.workspace_id,
        project_id=project.id,
        experiment_id=experiment.id,
        kind="experiment_updated",
        title="Experiment updated",
        detail=experiment.name,
    )
    db.commit()
    db.refresh(experiment)
    return _experiment_response(db, experiment)


def update_baseline_source(db: Session, user: User, experiment_id: UUID, payload: SourceInput) -> ExperimentResponse:
    experiment = owned_experiment(db, user.id, experiment_id)
    db.add(
        SourceArtifact(
            experiment_id=experiment.id,
            role="baseline",
            filename=payload.filename,
            language=experiment.language,
            content=payload.content,
            content_sha256=_sha256(payload.content),
            origin=payload.origin,
            model_name=None,
            model_metadata=None,
        )
    )
    experiment.updated_at = utcnow()
    project = owned_project(db, user.id, experiment.project_id)
    log_activity(
        db,
        user_id=user.id,
        workspace_id=project.workspace_id,
        project_id=project.id,
        experiment_id=experiment.id,
        kind="baseline_updated",
        title="Baseline source updated",
        detail=f"{experiment.name} · {payload.filename}",
    )
    db.commit()
    return _experiment_response(db, experiment)


def delete_experiment(db: Session, user: User, experiment_id: UUID) -> None:
    experiment = owned_experiment(db, user.id, experiment_id)
    project = owned_project(db, user.id, experiment.project_id)
    log_activity(
        db,
        user_id=user.id,
        workspace_id=project.workspace_id,
        project_id=project.id,
        kind="experiment_deleted",
        title="Experiment deleted",
        detail=experiment.name,
    )
    db.execute(delete(Experiment).where(Experiment.id == experiment.id))
    db.commit()


def read_settings(db: Session, user: User) -> SettingsResponse:
    settings = settings_for(db, user.id)
    if settings is None:
        raise AppError(404, "not_found", "Settings not found.")
    return _settings_response(user, settings)


def update_settings(db: Session, user: User, payload: SettingsUpdate) -> SettingsResponse:
    settings = settings_for(db, user.id)
    if settings is None:
        raise AppError(404, "not_found", "Settings not found.")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise AppError(422, "validation_error", "No fields to update.")
    if "email" in changes and changes["email"] != user.email:
        if get_user_by_email(db, changes["email"]) is not None:
            raise AppError(409, "email_taken", "An account with this email already exists.")
        user.email = changes["email"]
    if "display_name" in changes:
        user.display_name = changes["display_name"]
    for key, value in changes.items():
        if key in {"email", "display_name"}:
            continue
        setattr(settings, key, value)
    user.updated_at = utcnow()
    settings.updated_at = utcnow()
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "email_taken", "An account with this email already exists.") from exc
    db.refresh(user)
    db.refresh(settings)
    return _settings_response(user, settings)


def _settings_response(user: User, settings: UserSettings) -> SettingsResponse:
    return SettingsResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=settings.role,
        timezone=settings.timezone,
        default_language=settings.default_language,
        default_objective=settings.default_objective,
        default_atol=settings.default_atol,
        require_verification=settings.require_verification,
        reduced_motion=settings.reduced_motion,
        onboarding_tour_status=settings.onboarding_tour_status,
        updated_at=settings.updated_at,
    )
