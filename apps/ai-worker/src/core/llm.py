"""LLM client factory — creates a ChatOpenAI instance from settings."""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from pydantic import SecretStr


@lru_cache(maxsize=1)
def get_llm_client() -> Any:
    """Return a cached ChatOpenAI instance configured from settings."""
    from src.core.config import get_settings
    from langchain_openai import ChatOpenAI

    s = get_settings()

    if s.llm_provider == "openai":
        api_key = s.openai_api_key or s.llm_api_key
        model = s.default_model or s.llm_model
        if not api_key:
            raise ValueError("Missing OpenAI API key configuration")
        return ChatOpenAI(
            model=model,
            api_key=SecretStr(api_key),
            temperature=0,
            streaming=True,
            timeout=s.chat_llm_timeout_seconds,
            max_retries=s.chat_llm_max_retries,
        )

    if not s.llm_api_key:
        raise ValueError("Missing compatible LLM API key configuration")
    return ChatOpenAI(
        model=s.llm_model,
        api_key=SecretStr(s.llm_api_key),
        base_url=s.llm_base_url,
        temperature=0,
        streaming=True,
        timeout=s.chat_llm_timeout_seconds,
        max_retries=s.chat_llm_max_retries,
    )
