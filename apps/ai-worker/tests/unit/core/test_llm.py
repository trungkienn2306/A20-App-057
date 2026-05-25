from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from src.core import llm as llm_module
from src.core import config as config_module


class FakeChatOpenAI:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


@pytest.fixture(autouse=True)
def clear_llm_cache() -> None:
    llm_module.get_llm_client.cache_clear()
    yield
    llm_module.get_llm_client.cache_clear()


def test_openai_provider_uses_openai_api_key_when_present(monkeypatch):
    monkeypatch.setattr(config_module, "get_settings", lambda: SimpleNamespace(
        llm_provider="openai",
        openai_api_key="openai-key",
        llm_api_key="legacy-key",
        default_model="gpt-5",
        llm_model="legacy-model",
        llm_base_url="https://example.com/v1",
        chat_llm_timeout_seconds=25.0,
        chat_llm_max_retries=2,
    ))
    monkeypatch.setitem(__import__("sys").modules, "langchain_openai", SimpleNamespace(ChatOpenAI=FakeChatOpenAI))

    client = llm_module.get_llm_client()

    assert client.kwargs == {
        "model": "gpt-5",
        "api_key": SecretStr("openai-key"),
        "temperature": 0,
        "streaming": True,
        "timeout": 25.0,
        "max_retries": 2,
    }


def test_openai_provider_falls_back_to_legacy_api_key(monkeypatch):
    monkeypatch.setattr(config_module, "get_settings", lambda: SimpleNamespace(
        llm_provider="openai",
        openai_api_key="",
        llm_api_key="legacy-key",
        default_model="gpt-5",
        llm_model="legacy-model",
        llm_base_url="https://example.com/v1",
        chat_llm_timeout_seconds=20.0,
        chat_llm_max_retries=1,
    ))
    monkeypatch.setitem(__import__("sys").modules, "langchain_openai", SimpleNamespace(ChatOpenAI=FakeChatOpenAI))

    client = llm_module.get_llm_client()

    assert client.kwargs == {
        "model": "gpt-5",
        "api_key": SecretStr("legacy-key"),
        "temperature": 0,
        "streaming": True,
        "timeout": 20.0,
        "max_retries": 1,
    }


def test_openai_provider_raises_without_any_api_key(monkeypatch):
    monkeypatch.setattr(config_module, "get_settings", lambda: SimpleNamespace(
        llm_provider="openai",
        openai_api_key="",
        llm_api_key="",
        default_model="gpt-5",
        llm_model="legacy-model",
        llm_base_url="https://example.com/v1",
        chat_llm_timeout_seconds=25.0,
        chat_llm_max_retries=2,
    ))
    monkeypatch.setitem(__import__("sys").modules, "langchain_openai", SimpleNamespace(ChatOpenAI=FakeChatOpenAI))

    with pytest.raises(ValueError, match="Missing OpenAI API key configuration"):
        llm_module.get_llm_client()


def test_compatible_provider_uses_legacy_settings(monkeypatch):
    monkeypatch.setattr(config_module, "get_settings", lambda: SimpleNamespace(
        llm_provider="compatible",
        openai_api_key="",
        llm_api_key="legacy-key",
        default_model="gpt-5",
        llm_model="legacy-model",
        llm_base_url="https://example.com/v1",
        chat_llm_timeout_seconds=15.0,
        chat_llm_max_retries=0,
    ))
    monkeypatch.setitem(__import__("sys").modules, "langchain_openai", SimpleNamespace(ChatOpenAI=FakeChatOpenAI))

    client = llm_module.get_llm_client()

    assert client.kwargs == {
        "model": "legacy-model",
        "api_key": SecretStr("legacy-key"),
        "base_url": "https://example.com/v1",
        "temperature": 0,
        "streaming": True,
        "timeout": 15.0,
        "max_retries": 0,
    }
