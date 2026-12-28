from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_ttl_seconds: int = 60 * 60 * 12
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    rq_async: bool = True
    rq_queue_name: str = "operatorlab"
    password_bcrypt_rounds: int = Field(default=12, ge=4, le=14)
    environment: str = "local"

    seed_user_email: str = "rehan.khan@atlas-research.dev"
    seed_user_password: str = ""
    seed_user_name: str = "Rehan Khan"
    seed_workspace_name: str = "Atlas Research"
    seed_project_name: str = "Linear Algebra Core"
    agnes_base_url: str = "https://apihub.agnes-ai.com/v1"
    agnes_api_key: str = ""
    agnes_model: str = "agnes-2.5-flash"
    agnes_timeout_seconds: float = 60.0
    nucleus_sampling_enabled: bool = True
    sandbox_os_isolation: str = "auto"  # required, auto or disabled
    sandbox_service_role: str = "combined"  # combined, api or worker

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return "postgresql+psycopg://" + value[len("postgres://") :]
        if value.startswith("postgresql://"):
            return "postgresql+psycopg://" + value[len("postgresql://") :]
        return value

    @model_validator(mode="after")
    def secret_is_set(self) -> "Settings":
        if self.sandbox_os_isolation.strip().lower() not in {"required", "auto", "disabled"}:
            raise ValueError("SANDBOX_OS_ISOLATION must be required, auto or disabled.")
        if self.sandbox_service_role.strip().lower() not in {"combined", "api", "worker"}:
            raise ValueError("SANDBOX_SERVICE_ROLE must be combined, api or worker.")
        if len(self.jwt_secret) < 16:
            raise ValueError("JWT_SECRET must be at least 16 characters.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
