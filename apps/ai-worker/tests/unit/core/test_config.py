from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.core.config import Settings
from src.main import create_app


def test_validate_security_config_requires_jwt_secret() -> None:
    settings = Settings(jwt_secret_key="   ")

    with pytest.raises(ValueError, match="JWT_SECRET_KEY is required"):
        settings.validate_security_config()


def test_validate_security_config_requires_minimum_length() -> None:
    settings = Settings(jwt_secret_key="short-secret")

    with pytest.raises(ValueError, match="at least 32 characters"):
        settings.validate_security_config()


def test_validate_security_config_accepts_valid_secret() -> None:
    settings = Settings(jwt_secret_key="a" * 32)

    settings.validate_security_config()


def test_validate_pipeline_config_requires_positive_values() -> None:
    settings = Settings(jwt_secret_key="a" * 32, pipeline_sem_timeout_seconds=0)

    with pytest.raises(ValueError, match="must be positive"):
        settings.validate_pipeline_config()


def test_validate_pipeline_config_requires_safe_lease_ttl() -> None:
    settings = Settings(
        jwt_secret_key="a" * 32,
        pipeline_invoke_timeout_seconds=45.0,
        pipeline_lock_lease_ttl_seconds=60.0,
    )

    with pytest.raises(ValueError, match="at least twice"):
        settings.validate_pipeline_config()


def test_validate_pipeline_config_rejects_invalid_chat_retry_settings() -> None:
    settings = Settings(jwt_secret_key="a" * 32, chat_llm_max_retries=-1)

    with pytest.raises(ValueError, match="Chat retry settings"):
        settings.validate_pipeline_config()


def test_validate_pipeline_config_requires_llm_timeout_below_pipeline_timeout() -> None:
    settings = Settings(
        jwt_secret_key="a" * 32,
        chat_llm_timeout_seconds=45.0,
        pipeline_invoke_timeout_seconds=45.0,
    )

    with pytest.raises(ValueError, match="CHAT_LLM_TIMEOUT_SECONDS"):
        settings.validate_pipeline_config()


def test_validate_pipeline_config_requires_tool_timeout_below_pipeline_timeout() -> None:
    settings = Settings(
        jwt_secret_key="a" * 32,
        chat_tool_timeout_seconds=45.0,
        pipeline_invoke_timeout_seconds=45.0,
    )

    with pytest.raises(ValueError, match="CHAT_TOOL_TIMEOUT_SECONDS"):
        settings.validate_pipeline_config()


def test_validate_runtime_config_fails_when_production_secret_missing() -> None:
    settings = Settings(
        environment="production",
        jwt_secret_key="a" * 32,
        backend_internal_api_token="",
        openai_api_key="openai-key",
        s3_access_key_id="prod-access-key",
        s3_secret_access_key="prod-secret-key",
    )

    with pytest.raises(ValueError, match="BACKEND_INTERNAL_API_TOKEN"):
        settings.validate_runtime_config()


def test_validate_runtime_config_requires_active_provider_key() -> None:
    settings = Settings(
        environment="production",
        jwt_secret_key="a" * 32,
        backend_internal_api_token="prod-token",
        openai_api_key="",
        llm_api_key="",
        s3_access_key_id="prod-access-key",
        s3_secret_access_key="prod-secret-key",
    )

    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        settings.validate_runtime_config()


def test_validate_runtime_config_rejects_production_dev_s3_defaults() -> None:
    settings = Settings(
        environment="production",
        jwt_secret_key="a" * 32,
        backend_internal_api_token="prod-token",
        openai_api_key="openai-key",
        s3_access_key_id="minioadmin",
        s3_secret_access_key="minioadmin123",
    )

    with pytest.raises(ValueError, match="Unsafe production"):
        settings.validate_runtime_config()


def test_create_app_fails_fast_when_jwt_config_invalid(monkeypatch) -> None:
    import src.main as main_module

    def _raise_invalid_config() -> None:
        raise ValueError("JWT_SECRET_KEY is required for ai-worker.")

    monkeypatch.setattr(
        main_module,
        "get_settings",
        lambda: SimpleNamespace(
            validate_runtime_config=_raise_invalid_config,
            cors_origins=["http://localhost:3000"],
        ),
    )

    app = create_app()

    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY is required"):
        with TestClient(app):
            pass
