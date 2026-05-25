from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.rag.config import RagSettings
from src.rag.retrieval.tracing import answer_pricing


def test_rag_settings_defaults_match_ingest_plan() -> None:
    settings = RagSettings(_env_file=None)

    assert settings.neo4j_uri == "bolt://localhost:7687"
    assert settings.neo4j_user == "neo4j"
    assert settings.ingest_model == "gpt-5.4-mini"
    assert settings.embedding_base_url == "https://api.openai.com/v1"
    assert settings.embedding_model == "text-embedding-3-large"
    assert settings.embedding_dimension == 3072
    assert settings.max_article_tokens == 1000
    assert settings.max_clause_tokens == 900
    assert settings.embedding_batch_size == 16
    assert settings.embedding_input_cost_per_1m_tokens == 0
    assert settings.answer_model == "gpt-5.4-mini"
    assert settings.answer_input_cost_per_1m_tokens == 0
    assert settings.answer_output_cost_per_1m_tokens == 0
    assert settings.rag_retrieval_vector_top_k == 20
    assert settings.rag_context_max_chunks == 8
    assert settings.jina_rerank_model == "jina-reranker-v3"


def test_rag_settings_rejects_invalid_chunk_limits() -> None:
    with pytest.raises(ValidationError):
        RagSettings(max_article_tokens=0)

    with pytest.raises(ValidationError):
        RagSettings(max_clause_tokens=0)


def test_rag_settings_validates_embedding_dimension() -> None:
    with pytest.raises(ValidationError):
        RagSettings(embedding_dimension=0)


def test_rag_settings_validates_embedding_batch_size() -> None:
    with pytest.raises(ValidationError):
        RagSettings(embedding_batch_size=0)


def test_rag_settings_validates_embedding_input_cost() -> None:
    with pytest.raises(ValidationError):
        RagSettings(embedding_input_cost_per_1m_tokens=-0.01)


@pytest.mark.parametrize("field", ["answer_input_cost_per_1m_tokens", "answer_output_cost_per_1m_tokens"])
def test_rag_settings_validates_answer_costs(field: str) -> None:
    with pytest.raises(ValidationError):
        RagSettings(**{field: -0.01})


def test_answer_pricing_falls_back_only_when_answer_costs_are_unset() -> None:
    defaulted = RagSettings(ingest_input_cost_per_1m_tokens=100.0, ingest_output_cost_per_1m_tokens=200.0)
    explicit_zero = RagSettings(
        ingest_input_cost_per_1m_tokens=100.0,
        ingest_output_cost_per_1m_tokens=200.0,
        answer_input_cost_per_1m_tokens=0.0,
        answer_output_cost_per_1m_tokens=0.0,
    )

    assert answer_pricing(defaulted) == (100.0, 200.0)
    assert answer_pricing(explicit_zero) == (0.0, 0.0)
