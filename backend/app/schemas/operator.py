from uuid import UUID

from pydantic import BaseModel


class OperatorResponse(BaseModel):
    id: UUID
    code: str
    name: str
    category: str
    summary: str
    tag: str
    symbol: str
    complexity: str
    executable: bool
