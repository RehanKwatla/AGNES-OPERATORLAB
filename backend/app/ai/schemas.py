from typing import Literal

from pydantic import BaseModel, Field


class Finding(BaseModel):
    severity: Literal["info", "low", "medium", "high"]
    title: str
    evidence: str
    action: str
    measured: bool = False


class AnalysisResult(BaseModel):
    summary: str
    findings: list[Finding] = Field(default_factory=list)
    prompt_version: str
    model: str
    input_hash: str
    response_id: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    duration_ms: int
    retry_count: int
    created_at: str


class SuggestionResult(BaseModel):
    source_id: str
    content: str
    parent_source_id: str
    model: str
    prompt_version: str
    input_hash: str
    response_id: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    duration_ms: int
    retry_count: int
