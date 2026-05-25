"""Guardrails layer for the student_agent (NeMo input + output rails)."""
from __future__ import annotations

from src.agents.student_agent.guardrails.input_rail import (
    NemoInputRail,
    RailCheck,
)
from src.agents.student_agent.guardrails.output_rail import (
    OutputRail,
    OutputRailResult,
)
from src.agents.student_agent.guardrails.registry import (
    FALLBACK_RESPONSE,
    GuardrailResult,
    GuardrailsRegistry,
    get_registry,
    reset_registry,
)

__all__ = [
    "FALLBACK_RESPONSE",
    "GuardrailResult",
    "GuardrailsRegistry",
    "NemoInputRail",
    "OutputRail",
    "OutputRailResult",
    "RailCheck",
    "get_registry",
    "reset_registry",
]
