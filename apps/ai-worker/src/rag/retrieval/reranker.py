from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from src.rag.retrieval.models import RerankResult, RetrievedChunk

logger = logging.getLogger(__name__)


class JinaReranker:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str,
        top_n: int,
        timeout_seconds: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url
        self._top_n = top_n
        self._timeout_seconds = timeout_seconds
        self._client = client

    async def rerank(self, query: str, chunks: list[RetrievedChunk]) -> RerankResult:
        if not chunks:
            return RerankResult(chunks=[], status="skipped")
        if not self._api_key:
            return RerankResult(chunks=chunks[: self._top_n], status="skipped", error_type="MissingApiKey")
        try:
            response = await self._post(query, chunks)
            response.raise_for_status()
            return RerankResult(chunks=_parse_response(response.json(), chunks, self._top_n), status="success")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("Jina rerank degraded: %s", type(exc).__name__)
            return RerankResult(chunks=chunks[: self._top_n], status="degraded", error_type=type(exc).__name__)

    async def _post(self, query: str, chunks: list[RetrievedChunk]) -> httpx.Response:
        payload = {
            "model": self._model,
            "query": query,
            "documents": [_document_text(chunk) for chunk in chunks],
            "top_n": min(self._top_n, len(chunks)),
        }
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        if self._client is not None:
            return await self._client.post(self._base_url, json=payload, headers=headers, timeout=self._timeout_seconds)
        async with httpx.AsyncClient() as client:
            return await client.post(self._base_url, json=payload, headers=headers, timeout=self._timeout_seconds)


def _parse_response(payload: dict[str, Any], chunks: list[RetrievedChunk], top_n: int) -> list[RetrievedChunk]:
    results = payload.get("results")
    if not isinstance(results, list):
        raise ValueError("Jina rerank response missing results")
    reranked: list[RetrievedChunk] = []
    for result in results:
        if not isinstance(result, dict):
            continue
        index = result.get("index")
        if not isinstance(index, int) or index < 0 or index >= len(chunks):
            continue
        score = result.get("relevance_score", result.get("score"))
        reranked.append(chunks[index].with_score(float(score or 0.0), source="rerank"))
    if not reranked:
        raise ValueError("Jina rerank response did not reference candidates")
    return reranked[:top_n]


def _document_text(chunk: RetrievedChunk) -> str:
    details = [chunk.document_name, chunk.legal_path, chunk.summary, chunk.content]
    return "\n".join(detail for detail in details if detail)
