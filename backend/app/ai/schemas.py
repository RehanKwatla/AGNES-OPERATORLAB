from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class CandidateGenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_code: str = Field(min_length=1, max_length=200_000)
    function_name: Literal[
        "sparse_gemm",
        "dot_product",
        "layer_norm",
        "dense_gemm",
        "tree_reduction",
        "prefix_scan",
        "fir_convolution",
        "finite_difference",
    ] = "sparse_gemm"
    language: Literal["Python"] = "Python"
    instructions: str = Field(default="", max_length=4000)
    top_p: float = Field(default=0.9, gt=0.0, le=1.0)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(default=4096, ge=64, le=8192)
    num_candidates: Literal[5] = 5

    @field_validator("source_code")
    @classmethod
    def source_non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("source_code must not be empty.")
        return value


class CandidateValidationResult(BaseModel):
    valid: bool
    status: Literal["valid", "invalid_syntax", "invalid_signature", "empty", "malformed"]
    error: str | None = None


class GeneratedCandidate(BaseModel):
    candidate_id: str
    source_code: str
    content_sha256: str
    normalized_sha256: str | None = None
    is_duplicate: bool = False
    duplicate_of_candidate_id: str | None = None
    generation_status: Literal["succeeded", "failed"]
    validation_status: Literal["valid", "invalid_syntax", "invalid_signature", "empty", "malformed", "not_validated"]
    validation_error: str | None = None
    model: str
    response_id: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    temperature: float
    top_p: float
    max_tokens: int
    strategy_note: str | None = None
    error_code: str | None = None
    error_message: str | None = None


class CandidateBatch(BaseModel):
    batch_id: str
    operator: Literal[
        "sparse-gemm",
        "dot-product",
        "layer-normalization",
        "blocked-gemm",
        "tree-reduction",
        "prefix-scan",
        "fir-convolution",
        "finite-difference",
    ] = "sparse-gemm"
    function_name: Literal[
        "sparse_gemm",
        "dot_product",
        "layer_norm",
        "dense_gemm",
        "tree_reduction",
        "prefix_scan",
        "fir_convolution",
        "finite_difference",
    ] = "sparse_gemm"
    prompt_version: str
    parent_source_sha256: str
    requested_candidates: int
    generated_candidates: int
    unique_candidates: int
    failed_candidates: int
    generation_status: Literal["succeeded", "partial", "failed"]
    fallback_used: bool = False
    fallback_reason: str | None = None
    sampling_configuration: dict
    candidates: list[GeneratedCandidate] = Field(default_factory=list)


class ProviderUsageRequest(BaseModel):
    request_index: int
    provider_name: str
    model_name: str
    response_id: str | None = None
    candidate_ids: list[str] = Field(default_factory=list)
    request_status: Literal["succeeded", "failed"]
    usage_status: Literal["reported", "partial", "usage_unavailable"]
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cached_tokens: int | None = None
    retry_count: int | None = None
    error_code: str | None = None


class CandidateGenerationResult(BaseModel):
    batch: CandidateBatch
    duration_ms: int
    created_at: str
    provider_usage: list[ProviderUsageRequest] = Field(default_factory=list)
