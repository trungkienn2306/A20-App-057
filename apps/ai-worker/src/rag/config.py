from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


AI_WORKER_DIR = Path(__file__).resolve().parents[2]


class RagSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(AI_WORKER_DIR / ".env"),
        extra="ignore",
    )

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""
    ingest_base_url: str = "http://localhost:8317/v1"
    ingest_api_key: str = ""
    ingest_model: str = "gpt-5.4-mini"
    ingest_input_cost_per_1m_tokens: float = Field(default=0.0, ge=0)
    ingest_output_cost_per_1m_tokens: float = Field(default=0.0, ge=0)
    llm_api_key: str = ""
    answer_provider: str = "openai"
    answer_base_url: str = "http://localhost:8317/v1"
    answer_api_key: str = ""
    answer_model: str = "gpt-5.4-mini"
    answer_local_model_path: str = str(
        AI_WORKER_DIR / "src" / "llm-finetune" / "qwen2_5_1_5b_student_chatbot_merged"
    )
    answer_local_max_new_tokens: int = Field(default=320, gt=0)
    answer_input_cost_per_1m_tokens: float = Field(default=0.0, ge=0)
    answer_output_cost_per_1m_tokens: float = Field(default=0.0, ge=0)
    embedding_base_url: str = "https://api.openai.com/v1"
    embedding_api_key: str = ""
    embedding_model: str = "text-embedding-3-large"
    embedding_dimension: int = Field(default=3072, gt=0)
    embedding_batch_size: int = Field(default=16, gt=0)
    embedding_input_cost_per_1m_tokens: float = Field(default=0.0, ge=0)
    max_article_tokens: int = Field(default=1000, gt=0)
    max_clause_tokens: int = Field(default=900, gt=0)
    chunk_overlap: int = Field(default=100, ge=0)
    max_ingest_file_bytes: int = Field(default=10_000_000, gt=0)
    rag_retrieval_vector_top_k: int = Field(default=20, gt=0)
    rag_retrieval_fulltext_top_k: int = Field(default=20, gt=0)
    rag_graph_retrieval_enabled: bool = True
    rag_graph_top_k: int = Field(default=8, ge=0)
    rag_graph_entity_top_k: int = Field(default=8, ge=0)
    rag_context_max_chunks: int = Field(default=8, gt=0)
    jina_rerank_api_key: str = ""
    jina_rerank_model: str = "jina-reranker-v3"
    jina_rerank_base_url: str = "https://api.jina.ai/v1/rerank"
    jina_rerank_top_n: int = Field(default=8, gt=0)
    jina_rerank_timeout_seconds: float = Field(default=15.0, gt=0)
