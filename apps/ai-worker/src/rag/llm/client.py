from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from langchain_openai import ChatOpenAI

from src.rag.config import RagSettings


JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


@dataclass(slots=True)
class LlmCallMetric:
    phase: str
    input_tokens: int
    output_tokens: int
    latency_ms: float


@dataclass(slots=True)
class IngestLlmMetrics:
    input_cost_per_1m_tokens: float
    output_cost_per_1m_tokens: float
    calls: list[LlmCallMetric] = field(default_factory=list)

    def add_call(
        self,
        phase: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: float,
    ) -> None:
        self.calls.append(
            LlmCallMetric(
                phase=phase,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
            )
        )

    def to_report(self) -> dict[str, Any]:
        input_tokens = sum(call.input_tokens for call in self.calls)
        output_tokens = sum(call.output_tokens for call in self.calls)
        estimated_cost = (
            input_tokens * self.input_cost_per_1m_tokens
            + output_tokens * self.output_cost_per_1m_tokens
        ) / 1_000_000
        return {
            "input_cost_per_1m_tokens_usd": self.input_cost_per_1m_tokens,
            "output_cost_per_1m_tokens_usd": self.output_cost_per_1m_tokens,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "estimated_cost_usd": round(estimated_cost, 8),
            "total_latency_ms": round(sum(call.latency_ms for call in self.calls), 2),
            "calls": [
                {
                    "phase": call.phase,
                    "input_tokens": call.input_tokens,
                    "output_tokens": call.output_tokens,
                    "latency_ms": round(call.latency_ms, 2),
                }
                for call in self.calls
            ],
        }


class TrackedLlmClient:
    def __init__(self, llm: Any, metrics: IngestLlmMetrics, phase: str) -> None:
        self._llm = llm
        self._metrics = metrics
        self._phase = phase

    async def ainvoke(self, prompt: Any) -> Any:
        started_at = time.perf_counter()
        response = await self._llm.ainvoke(prompt)
        latency_ms = (time.perf_counter() - started_at) * 1000
        input_tokens, output_tokens = _extract_token_usage(response)
        self._metrics.add_call(self._phase, input_tokens, output_tokens, latency_ms)
        return response


def build_ingest_llm(settings: RagSettings) -> ChatOpenAI:
    if not settings.ingest_api_key:
        raise ValueError("INGEST_API_KEY is required when LLM extraction is enabled")
    return ChatOpenAI(
        model=settings.ingest_model,
        openai_api_key=settings.ingest_api_key,
        openai_api_base=settings.ingest_base_url,
        temperature=0,
        streaming=False,
    )


def parse_json_response(content: Any) -> dict[str, Any]:
    text = _message_text(content).strip()
    fence_match = JSON_FENCE_RE.match(text)
    if fence_match:
        text = fence_match.group(1).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid JSON response from LLM") from exc
    if not isinstance(parsed, dict):
        raise ValueError("LLM JSON response must be an object")
    return parsed


def _message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if hasattr(content, "content"):
        return str(content.content)
    return str(content)


def _extract_token_usage(response: Any) -> tuple[int, int]:
    usage_metadata = getattr(response, "usage_metadata", None)
    if isinstance(usage_metadata, dict):
        return (
            int(usage_metadata.get("input_tokens") or 0),
            int(usage_metadata.get("output_tokens") or 0),
        )

    response_metadata = getattr(response, "response_metadata", None)
    if isinstance(response_metadata, dict):
        token_usage = response_metadata.get("token_usage") or response_metadata.get("usage")
        if isinstance(token_usage, dict):
            return (
                int(token_usage.get("prompt_tokens") or token_usage.get("input_tokens") or 0),
                int(token_usage.get("completion_tokens") or token_usage.get("output_tokens") or 0),
            )

    return 0, 0
