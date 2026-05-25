"""Application configuration loaded from environment / .env file."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


AI_WORKER_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """AI worker settings shared by API, Celery worker, and audit consumer."""

    model_config = SettingsConfigDict(
        env_file=str(AI_WORKER_DIR / ".env"),
        extra="ignore",
        populate_by_name=True,
    )

    # ---- App ----
    environment: str = Field("development", validation_alias=AliasChoices("ENVIRONMENT", "ENV"))
    debug: bool = False
    log_level: str = "INFO"

    # ---- Database (read-only connection to shared PostgreSQL) ----
    database_url: str = (
        "postgresql+asyncpg://chatbot_reader:change_me@localhost:5432/ai20k_db"
    )

    # ---- Redis / Celery ----
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None
    celery_task_soft_time_limit_seconds: int = 300
    celery_task_time_limit_seconds: int = 360
    celery_task_max_retries: int = 3
    celery_task_retry_backoff_seconds: int = 10
    celery_job_state_ttl_seconds: int = 86400
    celery_dlq_key: str = "ai-worker:jobs:deadletter"
    verify_document_timeout_seconds: int = 150

    # ---- Backend internal API ----
    backend_internal_api_url: str = Field(
        "http://localhost:8000",
        validation_alias=AliasChoices("BACKEND_INTERNAL_API_URL", "BACKEND_URL"),
    )
    backend_internal_api_token: str = Field(
        "",
        validation_alias=AliasChoices("BACKEND_INTERNAL_API_TOKEN", "BACKEND_API_KEY"),
    )
    backend_callback_timeout_seconds: float = 30.0

    # ---- MinIO / S3 ----
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key_id: str = "minioadmin"
    s3_secret_access_key: str = "minioadmin123"
    s3_bucket_name: str = "ai20k-documents"
    s3_region: str = "us-east-1"

    # ---- Chatbot metadata cache ----
    chatbot_cache_enabled: bool = True
    chatbot_metadata_cache_ttl_seconds: int = 600
    chatbot_department_cache_ttl_seconds: int = 1800

    # ---- JWT (verify only — shared secret with backend) ----
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = ""
    jwt_audience: str = ""

    # ---- LLM Configuration ----
    llm_provider: str = "openai"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    default_model: str = "gpt-4o-mini"

    # ---- LLM (OpenAI-compatible endpoint - Legacy) ----
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"

    # ---- Agent tuning ----
    agent_recursion_limit: int = 15
    agent_durable_memory_enabled: bool = False
    agent_checkpointer_backend: str = "postgres"
    chat_llm_timeout_seconds: float = 25.0
    chat_llm_max_retries: int = 2
    chat_tool_timeout_seconds: float = 10.0
    chat_tool_max_retries: int = 1
    chat_tool_retry_backoff_seconds: float = 0.2

    # ---- Pipeline tuning ----
    rate_limit_per_minute: int = 10
    expensive_route_rate_limit_per_minute: int = 5
    pipeline_distributed_locks_enabled: bool = True
    pipeline_max_concurrent: int = 10
    pipeline_sem_timeout_seconds: float = 12.0
    admin_pipeline_sem_timeout_seconds: float = 12.0
    pipeline_invoke_timeout_seconds: float = 45.0
    pipeline_lock_lease_ttl_seconds: float = 120.0

    # ---- Conversation history ----
    agent_history_message_limit: int = 20

    # ---- Langfuse ----
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    # ---- Guardrails ----
    guardrails_enabled: bool = True
    pii_entities: list[str] = ["PHONE_NUMBER", "ID_CARD", "EMAIL"]
    toxicity_threshold: float = 0.8

    # ---- CORS ----
    cors_origins: list[str] = ["http://localhost:3000"]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"prod", "production"}

    @property
    def resolved_celery_broker_url(self) -> str:
        return self.celery_broker_url or self.redis_url

    @property
    def resolved_celery_result_backend(self) -> str:
        return self.celery_result_backend or self.redis_url

    def validate_security_config(self) -> None:
        """Validate security-sensitive runtime configuration."""
        secret = self.jwt_secret_key.strip()
        if not secret:
            raise ValueError(
                "JWT_SECRET_KEY is required for ai-worker. "
                "Set it in apps/ai-worker/.env and keep it synchronized with backend issuer."
            )
        if len(secret) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters for ai-worker.")

    def validate_pipeline_config(self) -> None:
        """Validate pipeline concurrency and timeout settings."""
        if self.pipeline_max_concurrent < 1:
            raise ValueError("PIPELINE_MAX_CONCURRENT must be at least 1")
        positive_values = {
            "PIPELINE_SEM_TIMEOUT_SECONDS": self.pipeline_sem_timeout_seconds,
            "ADMIN_PIPELINE_SEM_TIMEOUT_SECONDS": self.admin_pipeline_sem_timeout_seconds,
            "PIPELINE_INVOKE_TIMEOUT_SECONDS": self.pipeline_invoke_timeout_seconds,
            "PIPELINE_LOCK_LEASE_TTL_SECONDS": self.pipeline_lock_lease_ttl_seconds,
            "CHAT_LLM_TIMEOUT_SECONDS": self.chat_llm_timeout_seconds,
            "CHAT_TOOL_TIMEOUT_SECONDS": self.chat_tool_timeout_seconds,
            "CHAT_TOOL_RETRY_BACKOFF_SECONDS": self.chat_tool_retry_backoff_seconds,
        }
        invalid = [name for name, value in positive_values.items() if value <= 0]
        if invalid:
            raise ValueError("Pipeline timeout settings must be positive: " + ", ".join(sorted(invalid)))
        invalid_retries = []
        if self.chat_llm_max_retries < 0:
            invalid_retries.append("CHAT_LLM_MAX_RETRIES")
        if self.chat_tool_max_retries < 0:
            invalid_retries.append("CHAT_TOOL_MAX_RETRIES")
        if invalid_retries:
            raise ValueError("Chat retry settings must be non-negative: " + ", ".join(sorted(invalid_retries)))
        if self.chat_llm_timeout_seconds >= self.pipeline_invoke_timeout_seconds:
            raise ValueError("CHAT_LLM_TIMEOUT_SECONDS must be below PIPELINE_INVOKE_TIMEOUT_SECONDS")
        if self.chat_tool_timeout_seconds >= self.pipeline_invoke_timeout_seconds:
            raise ValueError("CHAT_TOOL_TIMEOUT_SECONDS must be below PIPELINE_INVOKE_TIMEOUT_SECONDS")
        minimum_ttl = self.pipeline_invoke_timeout_seconds * 2
        if self.pipeline_lock_lease_ttl_seconds < minimum_ttl:
            raise ValueError(
                "PIPELINE_LOCK_LEASE_TTL_SECONDS must be at least twice PIPELINE_INVOKE_TIMEOUT_SECONDS"
            )

    def validate_runtime_config(self) -> None:
        """Fail fast when production is missing required external dependencies."""
        self.validate_security_config()
        self.validate_pipeline_config()
        if not self.is_production:
            return

        required_values = {
            "BACKEND_INTERNAL_API_URL": self.backend_internal_api_url,
            "BACKEND_INTERNAL_API_TOKEN": self.backend_internal_api_token,
            "REDIS_URL": self.redis_url,
            "S3_ENDPOINT_URL": self.s3_endpoint_url,
            "S3_ACCESS_KEY_ID": self.s3_access_key_id,
            "S3_SECRET_ACCESS_KEY": self.s3_secret_access_key,
            "S3_BUCKET_NAME": self.s3_bucket_name,
        }
        provider = self.llm_provider.strip().lower()
        if provider == "anthropic":
            required_values["ANTHROPIC_API_KEY"] = self.anthropic_api_key
        elif provider == "openai":
            required_values["OPENAI_API_KEY"] = self.openai_api_key or self.llm_api_key
        elif provider == "compatible":
            required_values["LLM_API_KEY"] = self.llm_api_key
        else:
            raise ValueError(f"Unsupported LLM_PROVIDER for production: {self.llm_provider}")

        missing = [name for name, value in required_values.items() if not str(value).strip()]
        if missing:
            raise ValueError(
                "Missing production ai-worker settings: " + ", ".join(sorted(missing))
            )

        unsafe_values = {
            "BACKEND_INTERNAL_API_TOKEN": {"", "change_me", "dev", "test"},
            "S3_ACCESS_KEY_ID": {"minioadmin"},
            "S3_SECRET_ACCESS_KEY": {"minioadmin123", "change_me"},
        }
        unsafe = [
            name
            for name, blocked_values in unsafe_values.items()
            if str(required_values[name]).strip() in blocked_values
        ]
        if unsafe:
            raise ValueError(
                "Unsafe production ai-worker defaults: " + ", ".join(sorted(unsafe))
            )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached Settings singleton."""
    return Settings()  # type: ignore[call-arg]
