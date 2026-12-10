from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class HistoryItem(BaseModel):
    experiment_id: UUID
    name: str
    project_id: UUID
    project_name: str
    operator_id: UUID
    operator_name: str
    status: str
    run_id: UUID | None
    run_status: str | None
    verification_status: str | None
    speedup: float | None
    updated_at: datetime


class ActivityItem(BaseModel):
    id: UUID
    kind: str
    title: str
    detail: str
    project_id: UUID | None
    experiment_id: UUID | None
    run_id: UUID | None
    created_at: datetime
