from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from src.agents.student_agent.router import get_current_user
from src.core.rate_limiter import RateLimiter
from src.core.redis import get_redis
from src.rag.retrieval.models import Citation, RetrievalQuery
from src.rag.retrieval.service import RagAnswerService, build_rag_answer_service

logger = logging.getLogger(__name__)
router = APIRouter()
_RAG_RATE_LIMITER: RateLimiter | None = None
_RAG_ANSWER_SERVICE: RagAnswerService | None = None


class RagQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    session_id: str | None = Field(default=None, max_length=128)
    top_k: int | None = Field(default=None, ge=1, le=20)


class CitationResponse(BaseModel):
    chunk_id: str
    document_name: str = ""
    legal_path: str = ""
    page_start: int | None = None
    page_end: int | None = None


class RagQueryResponse(BaseModel):
    answer: str
    citations: list[CitationResponse]
    metadata: dict[str, Any]


def get_rag_answer_service() -> RagAnswerService:
    global _RAG_ANSWER_SERVICE
    if _RAG_ANSWER_SERVICE is None:
        _RAG_ANSWER_SERVICE = build_rag_answer_service()
    return _RAG_ANSWER_SERVICE


def close_rag_answer_service() -> None:
    global _RAG_ANSWER_SERVICE
    if _RAG_ANSWER_SERVICE is None:
        return
    _RAG_ANSWER_SERVICE.close()
    _RAG_ANSWER_SERVICE = None


async def check_rag_rate_limit(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    global _RAG_RATE_LIMITER
    user_id = str(current_user.get("id") or "")
    try:
        if _RAG_RATE_LIMITER is None:
            _RAG_RATE_LIMITER = RateLimiter(redis=get_redis(), key_prefix="rate:rag_query")
        result = await _RAG_RATE_LIMITER.check(user_id)
    except Exception:  # noqa: BLE001
        logger.exception("RAG rate limiter degraded; failing closed")
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Rate limit unavailable") from None
    if not result.allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Rate limit exceeded")
    return current_user


@router.post("/query", response_model=RagQueryResponse)
async def query_rag(
    request: RagQueryRequest,
    current_user: dict[str, Any] = Depends(check_rag_rate_limit),
    service: RagAnswerService = Depends(get_rag_answer_service),
) -> RagQueryResponse:
    try:
        result = await service.answer(
            RetrievalQuery(
                query=request.query,
                session_id=request.session_id,
                top_k=request.top_k,
                user_id=str(current_user.get("id")) if current_user.get("id") is not None else None,
                role=str(current_user.get("role")) if current_user.get("role") is not None else None,
            )
        )
    except ValueError as exc:
        logger.info("Invalid RAG query request: %s", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid RAG query request") from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="RAG query service unavailable") from exc
    return RagQueryResponse(
        answer=result.answer,
        citations=[_citation_response(citation) for citation in result.citations],
        metadata=result.metadata,
    )


def _citation_response(citation: Citation) -> CitationResponse:
    return CitationResponse(
        chunk_id=citation.chunk_id,
        document_name=citation.document_name,
        legal_path=citation.legal_path,
        page_start=citation.page_start,
        page_end=citation.page_end,
    )
