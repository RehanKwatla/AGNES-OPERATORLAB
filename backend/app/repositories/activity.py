from uuid import UUID

from sqlalchemy.orm import Session

from app.models import ActivityLog
from app.models.base import utcnow


def log_activity(
    db: Session,
    *,
    user_id: UUID,
    kind: str,
    title: str,
    detail: str,
    workspace_id: UUID | None = None,
    project_id: UUID | None = None,
    experiment_id: UUID | None = None,
    run_id: UUID | None = None,
) -> None:
    db.add(
        ActivityLog(
            user_id=user_id,
            workspace_id=workspace_id,
            project_id=project_id,
            experiment_id=experiment_id,
            run_id=run_id,
            kind=kind,
            title=title,
            detail=detail,
            created_at=utcnow(),
        )
    )
