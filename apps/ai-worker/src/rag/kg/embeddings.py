from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Protocol
from urllib.parse import urlparse
import time

from langchain_openai import OpenAIEmbeddings

from src.rag.config import RagSettings
from src.rag.kg.schema import CanonicalKG

ENTITY_EMBEDDING_TEXT_MAX_CHARS = 6000
ENTITY_RELATION_CONTEXT_LIMIT = 5


class SupportsAEmbedDocuments(Protocol):
    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        ...


@dataclass(slots=True)
class EmbeddingBatchMetric:
    batch_size: int
    estimated_input_tokens: int
    latency_ms: float
    success: bool
    error_type: str | None = None


@dataclass(slots=True)
class IngestEmbeddingMetrics:
    batches: list[EmbeddingBatchMetric] = field(default_factory=list)

    def add_success(self, batch_size: int, estimated_input_tokens: int, latency_ms: float) -> None:
        self.batches.append(
            EmbeddingBatchMetric(
                batch_size=batch_size,
                estimated_input_tokens=estimated_input_tokens,
                latency_ms=latency_ms,
                success=True,
            )
        )

    def add_failure(
        self,
        batch_size: int,
        estimated_input_tokens: int,
        latency_ms: float,
        error_type: str,
    ) -> None:
        self.batches.append(
            EmbeddingBatchMetric(
                batch_size=batch_size,
                estimated_input_tokens=estimated_input_tokens,
                latency_ms=latency_ms,
                success=False,
                error_type=error_type,
            )
        )

    def to_report(self, input_cost_per_1m_tokens: float) -> dict[str, Any]:
        total_batches = len(self.batches)
        failed_batches = sum(1 for batch in self.batches if not batch.success)
        estimated_input_tokens = sum(batch.estimated_input_tokens for batch in self.batches)
        estimated_cost = estimated_input_tokens * input_cost_per_1m_tokens / 1_000_000
        total_latency_ms = sum(batch.latency_ms for batch in self.batches)
        batch_sizes = [batch.batch_size for batch in self.batches]
        avg_batch_size = sum(batch_sizes) / total_batches if total_batches else 0.0
        error_types: dict[str, int] = {}
        for batch in self.batches:
            if batch.error_type is None:
                continue
            error_types[batch.error_type] = error_types.get(batch.error_type, 0) + 1
        return {
            "requests_total": total_batches,
            "requests_failed": failed_batches,
            "request_error_rate": round(failed_batches / total_batches, 6) if total_batches else 0.0,
            "input_texts": sum(batch.batch_size for batch in self.batches),
            "estimated_input_tokens": estimated_input_tokens,
            "input_cost_per_1m_tokens_usd": input_cost_per_1m_tokens,
            "estimated_cost_usd": round(estimated_cost, 8),
            "latency_ms": {
                "total": round(total_latency_ms, 2),
                "avg": round(total_latency_ms / total_batches, 2) if total_batches else 0.0,
            },
            "batch_size": {
                "min": min(batch_sizes) if batch_sizes else 0,
                "max": max(batch_sizes) if batch_sizes else 0,
                "avg": round(avg_batch_size, 2),
            },
            "errors": error_types,
        }


def build_ingest_embeddings(settings: RagSettings) -> OpenAIEmbeddings:
    api_key = settings.embedding_api_key or settings.llm_api_key or settings.ingest_api_key
    if not api_key:
        raise ValueError("EMBEDDING_API_KEY, LLM_API_KEY, or INGEST_API_KEY is required when chunk embeddings are enabled")
    validate_ingest_base_url(settings.embedding_base_url)
    return OpenAIEmbeddings(
        model=settings.embedding_model,
        openai_api_key=api_key,
        openai_api_base=settings.embedding_base_url,
    )


def validate_ingest_base_url(base_url: str) -> None:
    parsed = urlparse(base_url)
    host = parsed.hostname or ""
    is_localhost = host in {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme == "https" or (parsed.scheme == "http" and is_localhost):
        return
    raise ValueError("EMBEDDING_BASE_URL must use HTTPS or localhost HTTP")


async def embed_chunk_vectors(
    kg: CanonicalKG,
    embeddings: SupportsAEmbedDocuments,
    embedding_dimension: int,
    batch_size: int = 16,
    metrics: IngestEmbeddingMetrics | None = None,
) -> CanonicalKG:
    texts = [chunk.embedding_text or chunk.content for chunk in kg.chunks]
    vectors = await embed_text_vectors(
        texts,
        embeddings,
        embedding_dimension,
        batch_size=batch_size,
        metrics=metrics,
    )
    chunks = tuple(replace(chunk, embedding=vector) for chunk, vector in zip(kg.chunks, vectors))
    return CanonicalKG(
        document=kg.document,
        chunks=chunks,
        entities=kg.entities,
        relations=kg.relations,
    )


async def embed_text_vectors(
    texts: list[str],
    embeddings: SupportsAEmbedDocuments,
    embedding_dimension: int,
    batch_size: int = 16,
    metrics: IngestEmbeddingMetrics | None = None,
) -> list[tuple[float, ...]]:
    if batch_size <= 0:
        raise ValueError("embedding batch size must be positive")
    vectors: list[list[float]] = []
    for index in range(0, len(texts), batch_size):
        batch = texts[index : index + batch_size]
        estimated_input_tokens = sum(_rough_token_estimate(text) for text in batch)
        started_at = time.perf_counter()
        try:
            vectors.extend(await embeddings.aembed_documents(batch))
            latency_ms = (time.perf_counter() - started_at) * 1000
            if metrics is not None:
                metrics.add_success(len(batch), estimated_input_tokens, latency_ms)
        except Exception as exc:
            latency_ms = (time.perf_counter() - started_at) * 1000
            if metrics is not None:
                metrics.add_failure(len(batch), estimated_input_tokens, latency_ms, type(exc).__name__)
            raise ValueError(
                "Embedding request failed; verify EMBEDDING_BASE_URL, EMBEDDING_API_KEY, and EMBEDDING_MODEL"
            ) from exc
    if len(vectors) != len(texts):
        raise ValueError("Embedding count mismatch")
    return [_validated_vector(vector, embedding_dimension) for vector in vectors]


def build_entity_embedding_text(
    entity: dict[str, Any],
    relation_contexts: list[dict[str, Any]] | None = None,
    *,
    max_chars: int = ENTITY_EMBEDDING_TEXT_MAX_CHARS,
    relation_limit: int = ENTITY_RELATION_CONTEXT_LIMIT,
) -> str:
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    if relation_limit < 0:
        raise ValueError("relation_limit must be non-negative")
    aliases = _string_list(entity.get("aliases"))
    lines = [
        _field_line("Name", entity.get("name")),
        _field_line("Normalized name", entity.get("normalized_name")),
        _field_line("Type", entity.get("entity_type")),
        _field_line("Aliases", "; ".join(aliases)),
        _field_line("Description", entity.get("description")),
    ]
    relation_lines = [_relation_context_line(context) for context in (relation_contexts or [])[:relation_limit]]
    text = "\n".join(
        line
        for line in (*lines, "Related context:", *relation_lines)
        if line.strip()
    )
    return text[:max_chars].strip()


def _field_line(label: str, value: Any) -> str:
    text = _string_value(value)
    return f"{label}: {text}" if text else ""


def _relation_context_line(context: dict[str, Any]) -> str:
    relation_type = _string_value(context.get("relation_type"))
    description = _string_value(context.get("description"))
    keywords = "; ".join(_string_list(context.get("keywords")))
    evidence_text = _string_value(context.get("evidence_text"))
    parts = [part for part in (relation_type, description, keywords, evidence_text) if part]
    return f"- {' | '.join(parts)}" if parts else ""


def _string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items = [_string_value(item) for item in value]
        return [item for item in items if item]
    text = _string_value(value)
    return [text] if text else []


def _string_value(value: Any) -> str:
    return " ".join(str(value or "").split())


def _validated_vector(vector: Any, embedding_dimension: int) -> tuple[float, ...]:
    if not isinstance(vector, list):
        raise ValueError("Embedding vector must be a list")
    if len(vector) != embedding_dimension:
        raise ValueError("Embedding dimension mismatch")
    return tuple(float(value) for value in vector)


def _rough_token_estimate(text: str) -> int:
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)
