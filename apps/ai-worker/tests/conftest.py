"""Pytest fixtures shared across the ai-worker test-suite."""
from __future__ import annotations

import os
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def _disable_distributed_pipeline_locks(monkeypatch) -> None:
    monkeypatch.setenv("PIPELINE_DISTRIBUTED_LOCKS_ENABLED", "false")
    from src.core.config import get_settings

    get_settings.cache_clear()


@pytest_asyncio.fixture
async def mock_redis() -> AsyncIterator[AsyncMock]:
    """A minimal AsyncMock that mimics the redis.asyncio.Redis surface."""
    redis = AsyncMock()
    redis.get.return_value = None
    redis.set.return_value = True
    redis.delete.return_value = 1
    redis.llen.return_value = 0
    redis.rpush.return_value = 1
    redis.lrange.return_value = []
    redis.expire.return_value = True
    redis.incr.return_value = 1
    yield redis


@pytest_asyncio.fixture
async def mock_db_session() -> AsyncIterator[AsyncMock]:
    """An AsyncMock standing in for an SQLAlchemy AsyncSession."""
    session = AsyncMock()
    session.execute = AsyncMock(return_value=MagicMock())
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    yield session


# ---------------------------------------------------------------------------
# Phase 5 shared fixtures
# ---------------------------------------------------------------------------


class _FakeAIMessage:
    """Mimic langchain_core.messages.AIMessage shape."""

    def __init__(self, content: str) -> None:
        self.content = content


class _FakeChunk:
    def __init__(self, content: str) -> None:
        self.content = content


class FakeChatLLM:
    """Deterministic stand-in for langchain_openai.ChatOpenAI.

    Configure responses via :meth:`queue` (round-robin) or override
    ``responder``. Streams via :meth:`astream` chunk-by-chunk.
    """

    def __init__(self, responses: list[str] | None = None) -> None:
        self._responses = list(responses or [])
        self.calls: list[Any] = []
        self.responder: Any = None

    def queue(self, *responses: str) -> None:
        self._responses.extend(responses)

    def _next(self, prompt: Any) -> str:
        if self.responder is not None:
            return self.responder(prompt)
        if not self._responses:
            return ""
        return self._responses.pop(0)

    async def ainvoke(self, prompt: Any, *args: Any, **kwargs: Any) -> _FakeAIMessage:
        self.calls.append(prompt)
        return _FakeAIMessage(self._next(prompt))

    async def astream(self, prompt: Any, *args: Any, **kwargs: Any):
        self.calls.append(prompt)
        text = self._next(prompt)
        # Stream by ~6-char chunks to mimic OpenAI tokens
        for i in range(0, len(text), 6):
            yield _FakeChunk(text[i : i + 6])


@pytest.fixture
def mock_llm() -> FakeChatLLM:
    """A deterministic LLM that returns queued responses."""
    return FakeChatLLM()


@pytest.fixture
def test_settings(monkeypatch) -> Any:
    """Settings populated with deterministic test values."""
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-1234567890abcdef")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    from src.core.config import get_settings

    get_settings.cache_clear()
    return get_settings()


@pytest.fixture
def test_database_url() -> str | None:
    """Skip-aware Postgres URL for integration tests."""
    return os.environ.get("TEST_DATABASE_URL")
