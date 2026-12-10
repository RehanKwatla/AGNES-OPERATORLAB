import csv
import io
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import BenchmarkResult, Experiment, Operator, Project, Run, User, VerificationResult, Workspace
from app.repositories.access import text_match
from app.schemas.history import ActivityItem, HistoryItem
from app.models import ActivityLog


def list_history(db: Session, user: User, *, query: str | None, status: str | None, limit: int, offset: int) -> tuple[list[HistoryItem], int]:
    latest = (
        select(Run.experiment_id, func.max(Run.created_at).label("created_at"))
        .group_by(Run.experiment_id)
        .subquery()
    )
    statement = (
        select(Experiment, Project.name, Operator.name, Run, VerificationResult.status, BenchmarkResult.speedup)
        .join(Project, Project.id == Experiment.project_id)
        .join(Workspace, Workspace.id == Project.workspace_id)
        .join(Operator, Operator.id == Experiment.operator_id)
        .outerjoin(latest, latest.c.experiment_id == Experiment.id)
        .outerjoin(Run, (Run.experiment_id == Experiment.id) & (Run.created_at == latest.c.created_at))
        .outerjoin(VerificationResult, VerificationResult.run_id == Run.id)
        .outerjoin(BenchmarkResult, BenchmarkResult.run_id == Run.id)
        .where(Workspace.owner_user_id == user.id)
    )
    if status is not None:
        statement = statement.where(Experiment.status == status)
    if query:
        statement = statement.where(text_match(Experiment.name, Project.name, Operator.name, query=query))
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    rows = db.execute(statement.order_by(Experiment.updated_at.desc()).limit(limit).offset(offset)).all()
    items = []
    for experiment, project_name, operator_name, run, verification_status, speedup in rows:
        published = speedup if verification_status == "pass" else None
        items.append(
            HistoryItem(
                experiment_id=experiment.id,
                name=experiment.name,
                project_id=experiment.project_id,
                project_name=project_name,
                operator_id=experiment.operator_id,
                operator_name=operator_name,
                status=experiment.status,
                run_id=None if run is None else run.id,
                run_status=None if run is None else run.status,
                verification_status=verification_status,
                speedup=published,
                updated_at=experiment.updated_at,
            )
        )
    return items, total


def history_csv(items: list[HistoryItem]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["experiment", "project", "operator", "status", "run_status", "verification", "speedup"])
    for item in items:
        writer.writerow(
            [
                _csv_cell(item.name),
                _csv_cell(item.project_name),
                _csv_cell(item.operator_name),
                item.status,
                item.run_status or "",
                item.verification_status or "",
                "" if item.speedup is None else item.speedup,
            ]
        )
    return buffer.getvalue()


def _csv_cell(value: str) -> str:
    if value[:1] in {"=", "+", "-", "@"}:
        return "'" + value
    return value


def list_activity(db: Session, user: User, *, limit: int, offset: int) -> tuple[list[ActivityItem], int]:
    statement = select(ActivityLog).where(ActivityLog.user_id == user.id)
    total = db.scalar(select(func.count()).select_from(statement.order_by(None).subquery())) or 0
    rows = db.scalars(statement.order_by(ActivityLog.created_at.desc()).limit(limit).offset(offset)).all()
    items = [
        ActivityItem(
            id=row.id,
            kind=row.kind,
            title=row.title,
            detail=row.detail,
            project_id=row.project_id,
            experiment_id=row.experiment_id,
            run_id=row.run_id,
            created_at=row.created_at,
        )
        for row in rows
    ]
    return items, int(total)


def compare_runs(db: Session, user: User, left_id: UUID, right_id: UUID) -> dict:
    from app.repositories.access import owned_run
    from app.services.runs import get_run_results

    left = get_run_results(db, user, left_id)
    right = get_run_results(db, user, right_id)
    owned_run(db, user.id, left_id)
    owned_run(db, user.id, right_id)

    def side(result) -> dict:
        verified = result.verification is not None and result.verification.status == "pass"
        benchmark = result.benchmark
        return {
            "run_id": str(result.run.id),
            "execution_status": result.run.status,
            "verification_status": None if result.verification is None else result.verification.status,
            "successful_optimization": verified,
            "speedup": None if not verified or benchmark is None else benchmark.speedup,
            "candidate_median_seconds": None if benchmark is None else benchmark.candidate_median_seconds,
            "max_abs_error": None if result.verification is None else result.verification.max_abs_error,
        }

    return {"left": side(left), "right": side(right)}
