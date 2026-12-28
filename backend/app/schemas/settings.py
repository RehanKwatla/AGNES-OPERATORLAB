from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.experiment import Language, Objective

OnboardingTourStatus = Literal["pending", "completed", "dismissed"]


class SettingsResponse(BaseModel):
    user_id: UUID
    email: EmailStr
    display_name: str
    role: str
    timezone: str
    default_language: str
    default_objective: str
    default_atol: float
    require_verification: bool
    reduced_motion: bool
    onboarding_tour_status: OnboardingTourStatus
    updated_at: datetime


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    role: Literal["Research engineer", "Workspace administrator", "Analyst"] | None = None
    timezone: Literal["Asia/Kolkata", "UTC", "America/Los_Angeles"] | None = None
    default_language: Language | None = None
    default_objective: Objective | None = None
    default_atol: float | None = Field(default=None, gt=0, le=1)
    require_verification: bool | None = None
    reduced_motion: bool | None = None
    onboarding_tour_status: OnboardingTourStatus | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        if value is None:
            return None
        return str(value).strip().lower()

    @field_validator("display_name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Must not be empty.")
        return cleaned
