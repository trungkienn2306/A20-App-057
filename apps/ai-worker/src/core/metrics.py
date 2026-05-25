"""Small in-process metrics registry for ai-worker health and tests."""
from __future__ import annotations

from dataclasses import dataclass, field
from time import perf_counter


@dataclass
class MetricsRegistry:
    counters: dict[str, int] = field(default_factory=dict)
    gauges: dict[str, float] = field(default_factory=dict)

    def increment(self, name: str, amount: int = 1) -> None:
        self.counters[name] = self.counters.get(name, 0) + amount

    def set_gauge(self, name: str, value: float) -> None:
        self.gauges[name] = value

    def snapshot(self) -> dict[str, dict[str, float | int]]:
        return {
            "counters": dict(sorted(self.counters.items())),
            "gauges": dict(sorted(self.gauges.items())),
        }


metrics = MetricsRegistry()


class timer:
    def __init__(self, metric_name: str) -> None:
        self._metric_name = metric_name
        self._start = 0.0

    def __enter__(self) -> None:
        self._start = perf_counter()

    def __exit__(self, exc_type, exc, tb) -> None:
        elapsed_ms = (perf_counter() - self._start) * 1000
        metrics.set_gauge(self._metric_name, elapsed_ms)
