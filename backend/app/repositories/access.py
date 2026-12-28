from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Experiment, Operator, Project, Run, SourceArtifact, User, UserSettings, Workspace


def contains(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def primary_workspace(db: Session, user_id: UUID) -> Workspace | None:
    return db.scalar(select(Workspace).where(Workspace.owner_user_id == user_id).order_by(Workspace.created_at.asc()))


def owned_workspace(db: Session, user_id: UUID, workspace_id: UUID) -> Workspace:
    workspace = db.scalar(select(Workspace).where(Workspace.id == workspace_id, Workspace.owner_user_id == user_id))
    if workspace is None:
        raise AppError(404, "not_found", "Workspace not found.")
    return workspace


def owned_project(db: Session, user_id: UUID, project_id: UUID) -> Project:
    project = db.scalar(
        select(Project)
        .join(Workspace, Workspace.id == Project.workspace_id)
        .where(Project.id == project_id, Workspace.owner_user_id == user_id)
    )
    if project is None:
        raise AppError(404, "not_found", "Project not found.")
    return project


def owned_experiment(db: Session, user_id: UUID, experiment_id: UUID) -> Experiment:
    experiment = db.scalar(
        select(Experiment)
        .join(Project, Project.id == Experiment.project_id)
        .join(Workspace, Workspace.id == Project.workspace_id)
        .where(Experiment.id == experiment_id, Workspace.owner_user_id == user_id)
    )
    if experiment is None:
        raise AppError(404, "not_found", "Experiment not found.")
    return experiment


def owned_run(db: Session, user_id: UUID, run_id: UUID) -> Run:
    run = db.scalar(
        select(Run)
        .join(Experiment, Experiment.id == Run.experiment_id)
        .join(Project, Project.id == Experiment.project_id)
        .join(Workspace, Workspace.id == Project.workspace_id)
        .where(Run.id == run_id, Workspace.owner_user_id == user_id)
    )
    if run is None:
        raise AppError(404, "not_found", "Run not found.")
    return run


def latest_source(db: Session, experiment_id: UUID, role: str) -> SourceArtifact | None:
    return db.scalar(
        select(SourceArtifact)
        .where(SourceArtifact.experiment_id == experiment_id, SourceArtifact.role == role)
        .order_by(SourceArtifact.created_at.desc())
    )


def current_suggestion(db: Session, experiment_id: UUID, baseline: SourceArtifact) -> SourceArtifact | None:
    suggestion = latest_source(db, experiment_id, "suggestion")
    # A candidate produced before the latest baseline belongs to an older source.
    if suggestion is None or suggestion.created_at < baseline.created_at:
        return None
    return suggestion


def settings_for(db: Session, user_id: UUID) -> UserSettings | None:
    return db.scalar(select(UserSettings).where(UserSettings.user_id == user_id))


def operator_by_id(db: Session, operator_id: UUID) -> Operator:
    operator = db.get(Operator, operator_id)
    if operator is None:
        raise AppError(404, "not_found", "Operator not found.")
    return operator


def scoped_experiments(user_id: UUID) -> Select:
    return (
        select(Experiment)
        .join(Project, Project.id == Experiment.project_id)
        .join(Workspace, Workspace.id == Project.workspace_id)
        .join(Operator, Operator.id == Experiment.operator_id)
        .where(Workspace.owner_user_id == user_id)
    )


def text_match(*columns, query: str):
    pattern = contains(query)
    return or_(*[column.ilike(pattern, escape="\\") for column in columns])


def count_of(statement: Select) -> Select:
    return select(func.count()).select_from(statement.order_by(None).subquery())
