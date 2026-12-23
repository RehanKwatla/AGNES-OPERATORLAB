from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StaticFinding(BaseModel):
    severity: Literal["info", "low", "medium", "high"]
    category: Literal["loop", "memory", "vectorization", "data_structure", "signature", "syntax"]
    title: str
    evidence: str
    line_number: int | None = None
    measured: Literal[False] = False


class OptimizationStrategy(BaseModel):
    id: str
    name: str
    category: Literal[
        "loop_optimization",
        "memory_locality",
        "vectorization",
        "blocking_tiling",
        "sparse_data_structure",
        "parallelization",
    ]
    applicable_operators: list[str]
    rationale: str
    trade_offs: str


class SuggestedExperimentConfig(BaseModel):
    operator_code: str | None = None
    rows: int = 64
    cols: int = 64
    inner_dim: int = 64
    density: float | None = 0.25
    dtype: Literal["float64"] = "float64"
    atol: float = 1e-6


class StaticAnalysisResult(BaseModel):
    detected_operator: str
    operator_code: str | None
    executable: bool
    candidate_generation_supported: bool
    function_name: str | None
    parameters: list[str] = Field(default_factory=list)
    data_structures: list[str] = Field(default_factory=list)
    loop_nesting_depth: int = 0
    complexity_estimate: str
    memory_pattern: str
    findings: list[StaticFinding] = Field(default_factory=list)
    recommended_strategies: list[OptimizationStrategy] = Field(default_factory=list)
    suggested_experiment: SuggestedExperimentConfig | None = None


class IntelligentAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_code: str = Field(min_length=1, max_length=200_000)
    operator_hint: str | None = Field(default=None, max_length=64)
    rows: int | None = Field(default=None, ge=1, le=512)
    cols: int | None = Field(default=None, ge=1, le=512)
    inner_dim: int | None = Field(default=None, ge=1, le=512)
    density: float | None = Field(default=None, gt=0.0, le=1.0)
    use_ai: bool = True

    @field_validator("source_code")
    @classmethod
    def non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("source_code must not be empty.")
        return value


class IntelligentAnalysisResponse(BaseModel):
    static: StaticAnalysisResult
    ai_status: Literal["completed", "skipped", "unavailable", "malformed"]
    ai_summary: str | None = None
    bottleneck_analysis: list[str] = Field(default_factory=list)
    optimization_recommendations: list[str] = Field(default_factory=list)
    trade_offs: list[str] = Field(default_factory=list)
    uncertainty_note: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    measured: Literal[False] = False
    duration_ms: int = 0
