from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

Objective = Literal[
    "Minimize execution time",
    "Minimize memory footprint",
    "Balance speed and accuracy",
    "Maximize throughput",
]
Language = Literal["Python", "C++", "CUDA C++", "Rust"]


class SourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=200_000)
    origin: Literal["upload", "editor"] = "editor"

    @field_validator("filename", "content")
    @classmethod
    def strip_filename(cls, value: str, info) -> str:
        if info.field_name == "filename":
            cleaned = value.strip()
            if not cleaned:
                raise ValueError("Must not be empty.")
            return cleaned
        if not value.strip():
            raise ValueError("Must not be empty.")
        return value


class ExperimentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    operator_id: UUID
    name: str = Field(min_length=1, max_length=160)
    language: Language = "Python"
    objective: Objective = "Minimize execution time"
    rows: int = Field(ge=1, le=512)
    cols: int = Field(ge=1, le=512)
    inner_dim: int = Field(ge=1, le=512)
    density: float | None = Field(default=None, gt=0, le=1)
    seed: int = Field(default=1, ge=0, le=2_147_483_647)
    dtype: Literal["float64"] = "float64"
    atol: float = Field(default=1e-6, gt=0, le=1)
    source: SourceInput | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Must not be empty.")
        return cleaned


class ExperimentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    objective: Objective | None = None
    rows: int | None = Field(default=None, ge=1, le=512)
    cols: int | None = Field(default=None, ge=1, le=512)
    inner_dim: int | None = Field(default=None, ge=1, le=512)
    density: float | None = Field(default=None, gt=0, le=1)
    seed: int | None = Field(default=None, ge=0, le=2_147_483_647)
    atol: float | None = Field(default=None, gt=0, le=1)

    @field_validator("name")
    @classmethod
    def strip_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Must not be empty.")
        return cleaned


class SourceResponse(BaseModel):
    id: UUID
    role: str
    filename: str
    language: str
    content: str
    content_sha256: str
    origin: str
    model_name: str | None
    model_metadata: dict | None
    created_at: datetime


class ExperimentResponse(BaseModel):
    id: UUID
    project_id: UUID
    operator_id: UUID
    operator_code: str
    operator_name: str
    name: str
    language: str
    objective: str
    status: str
    rows: int
    cols: int
    inner_dim: int
    density: float | None
    seed: int
    dtype: str
    atol: float
    sources: list[SourceResponse]
    created_at: datetime
    updated_at: datetime


class ExperimentListItem(BaseModel):
    id: UUID
    project_id: UUID
    project_name: str
    operator_id: UUID
    operator_name: str
    name: str
    status: str
    language: str
    updated_at: datetime
