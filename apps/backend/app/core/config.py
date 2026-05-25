from functools import lru_cache
from typing import List

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_JWT_DEFAULT = "change-me-in-production-min-32-chars-required"
_DEV_DATABASE_URL = "postgresql+asyncpg://admin:admin_password@localhost:5432/ai20k_db"
_DEV_POSTGRES_USER = "admin"
_DEV_POSTGRES_PASSWORD = "admin_password"
_DEV_S3_ACCESS_KEY_ID = "minioadmin"
_DEV_S3_SECRET_ACCESS_KEY = "minioadmin123"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    environment: str = "development"
    log_level: str = "INFO"
    app_name: str = "academic-workflow-backend"
    app_version: str = "1.0.0"
    debug: bool = False

    # Database
    database_url: str = _DEV_DATABASE_URL
    postgres_user: str = _DEV_POSTGRES_USER
    postgres_password: str = _DEV_POSTGRES_PASSWORD
    postgres_db: str = "ai20k_db"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_host: str = "localhost"
    redis_port: int = 6379

    # JWT
    jwt_secret_key: str = _INSECURE_JWT_DEFAULT
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7
    jwt_issuer: str = ""
    jwt_audience: str = ""

    # CORS
    cors_origins: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Internal API key (used by AI worker to call back)
    backend_api_key: str = Field(
        "",
        validation_alias=AliasChoices("BACKEND_API_KEY", "BACKEND_INTERNAL_API_TOKEN"),
    )
    allow_insecure_internal_callbacks: bool = False

    # S3 / MinIO
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key_id: str = _DEV_S3_ACCESS_KEY_ID
    s3_secret_access_key: str = _DEV_S3_SECRET_ACCESS_KEY
    s3_bucket_name: str = "ai20k-documents"
    s3_region: str = "us-east-1"
    # Auto-create bucket if missing (recommended for local/staging, optional for prod).
    s3_auto_create_bucket: bool = True
    # Validate bucket readiness during app startup.
    s3_startup_bucket_check: bool = True
    # If startup bucket check fails, crash app instead of warn-only.
    s3_startup_fail_fast: bool = False
    # Public URL used when rewriting presigned URLs for browser consumption.
    # Leave empty to use s3_endpoint_url (suitable when backend and browser
    # share the same network, e.g. local dev without Docker networking issues).
    # In Docker: backend talks to MinIO via "http://minio:9000" (internal),
    # but browsers need "http://localhost:9000" (host-mapped port).
    # Set S3_PUBLIC_ENDPOINT_URL=http://localhost:9000 in your .env.
    s3_public_endpoint_url: str = ""

    # ── External Integration Adapters ─────────────────────────────────────────
    # Mode: "mock" (default, no credentials needed) | "real" (needs credentials)

    # SIS — Student Information System
    sis_adapter: str = "mock"
    sis_base_url: str = "https://sis.university.edu.vn/api/v1"
    sis_api_key: str = ""
    sis_cache_ttl_seconds: int = 600   # 10 min

    # HRM — Human Resource Management
    hrm_adapter: str = "mock"
    hrm_base_url: str = "https://hrm.university.edu.vn/api/v1"
    hrm_api_key: str = ""
    hrm_cache_ttl_seconds: int = 1800  # 30 min

    # SMS — Notification gateway
    sms_adapter: str = "mock"
    sms_api_key: str = ""
    sms_sender_id: str = "UNIVERSITY"

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters")
        return v

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if not self.is_production:
            return self

        errors: list[str] = []

        if self.jwt_secret_key == _INSECURE_JWT_DEFAULT:
            errors.append(
                "JWT_SECRET_KEY must be explicitly set in production. "
                "The application refuses to start with the default insecure value."
            )

        if self.database_url == _DEV_DATABASE_URL:
            errors.append(
                "DATABASE_URL must be explicitly set in production. "
                "The application refuses to start with the default development database URL."
            )

        if self.postgres_user == _DEV_POSTGRES_USER:
            errors.append(
                "POSTGRES_USER must be explicitly set in production. "
                "The application refuses to start with the default development user 'admin'."
            )

        if self.postgres_password == _DEV_POSTGRES_PASSWORD:
            errors.append(
                "POSTGRES_PASSWORD must be explicitly set in production. "
                "The application refuses to start with the default development password."
            )

        if self.s3_access_key_id == _DEV_S3_ACCESS_KEY_ID:
            errors.append(
                "S3_ACCESS_KEY_ID must be explicitly set in production. "
                "The application refuses to start with the default MinIO access key."
            )

        if self.s3_secret_access_key == _DEV_S3_SECRET_ACCESS_KEY:
            errors.append(
                "S3_SECRET_ACCESS_KEY must be explicitly set in production. "
                "The application refuses to start with the default MinIO secret key."
            )

        if len(self.backend_api_key.strip()) < 32:
            errors.append(
                "BACKEND_API_KEY must be explicitly set in production with at least 32 characters. "
                "The application refuses to start without a strong internal callback key."
            )

        if errors:
            raise ValueError(
                "Production startup blocked due to insecure default credentials:\n"
                + "\n".join(f"  - {e}" for e in errors)
            )

        return self

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def DATABASE_URL(self) -> str:
        """Uppercase alias for backward compatibility with Dev 2 session import."""
        return self.database_url

    @property
    def DEBUG(self) -> bool:
        """Uppercase alias for backward compatibility with Dev 2 session import."""
        return self.debug


@lru_cache
def get_settings() -> Settings:
    """Cached settings — only parsed once per process."""
    return Settings()
