from __future__ import annotations

import pytest

from src.rag.llm.client import IngestLlmMetrics, TrackedLlmClient


class FakeMessage:
    content = "{}"
    usage_metadata = {"input_tokens": 1000, "output_tokens": 200}


class FakeLLM:
    async def ainvoke(self, prompt: str):
        return FakeMessage()


@pytest.mark.asyncio
async def test_tracked_llm_records_usage_latency_and_cost() -> None:
    metrics = IngestLlmMetrics(
        input_cost_per_1m_tokens=0.75,
        output_cost_per_1m_tokens=4.50,
    )
    client = TrackedLlmClient(FakeLLM(), metrics, phase="metadata_enrichment")

    await client.ainvoke("prompt")

    report = metrics.to_report()
    assert report["input_tokens"] == 1000
    assert report["output_tokens"] == 200
    assert report["estimated_cost_usd"] == pytest.approx(0.00165)
    assert report["calls"][0]["phase"] == "metadata_enrichment"
    assert report["calls"][0]["latency_ms"] >= 0
