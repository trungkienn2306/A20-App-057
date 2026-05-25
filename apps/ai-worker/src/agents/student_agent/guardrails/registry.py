"""Guardrails registry — single entry point for input + output rails.

Scoped to the ``student_agent`` package. The singleton lives in this
module (not shared with the chatbot registry) so the student-facing
agent can be tuned independently.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from src.agents.student_agent.guardrails.input_rail import NemoInputRail
from src.agents.student_agent.guardrails.output_rail import OutputRail
from src.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

FALLBACK_RESPONSE: str = (
    "Xin lỗi, tôi không thể trả lời câu hỏi này. "
    "Vui lòng thử hỏi lại hoặc liên hệ phòng Đào tạo."
)

# student_agent owns its own NeMo config — do NOT share the chatbot path.
STUDENT_AGENT_GUARDRAILS_CONFIG_PATH: Path = (
    Path(__file__).resolve().parent / "nemo_config"
)


@dataclass(frozen=True)
class GuardrailResult:
    """Unified result type for both input and output rails."""

    passed: bool
    blocked_reason: str | None = None
    sanitized_output: str | None = None
    failed_validators: tuple[str, ...] = field(default_factory=tuple)
    rail_type: str = ""


class GuardrailsRegistry:
    """Lazily initialise NeMo (input) and Guardrails AI (output) rails.

    Scoped to ``student_agent``: uses the local
    ``src/agents/student_agent/guardrails/nemo_config`` directory rather
    than the chatbot's NeMo config.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self.enabled = self._settings.guardrails_enabled

        self._input_rail: NemoInputRail | None = None
        self._output_rail: OutputRail | None = None
        self.initialization_error: str | None = None

        if self.enabled:
            try:
                self._input_rail = NemoInputRail(
                    config_path=STUDENT_AGENT_GUARDRAILS_CONFIG_PATH,
                )
                # Defer the actual NeMo import until first use.
                self._output_rail = OutputRail(
                    pii_entities=list(self._settings.pii_entities),
                    toxicity_threshold=self._settings.toxicity_threshold,
                )
            except Exception as exc:  # pragma: no cover - defensive
                logger.error(
                    "GuardrailsRegistry init failed, guardrails DISABLED: %s", exc,
                    exc_info=True,
                )
                self.enabled = False
                self.initialization_error = str(exc)

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------

    async def check_input(
        self,
        user_msg: str,
        session_id: str = "",
    ) -> GuardrailResult:
        """Run NeMo input rails (topic + jailbreak + PII)."""
        if not self.enabled or self._input_rail is None:
            return GuardrailResult(passed=True, rail_type="disabled")

        check = await self._input_rail.check(user_msg, session_id)
        if not check.passed:
            return GuardrailResult(
                passed=False,
                blocked_reason=check.reason or FALLBACK_RESPONSE,
                rail_type=check.rail,
            )
        return GuardrailResult(passed=True, rail_type=check.rail)

    # ------------------------------------------------------------------
    # Output
    # ------------------------------------------------------------------

    def check_output(
        self,
        response: str,
        question: str = "",
    ) -> GuardrailResult:
        """Run Guardrails AI output rails (PII redaction + toxicity)."""
        if not self.enabled or self._output_rail is None:
            return GuardrailResult(passed=True, rail_type="disabled")

        result = self._output_rail.validate(response, question)
        return GuardrailResult(
            passed=result.passed,
            sanitized_output=result.sanitized_output if result.passed else None,
            failed_validators=tuple(result.failed_validators),
            rail_type=result.rail_type,
            blocked_reason=None if result.passed else FALLBACK_RESPONSE,
        )


# ---------------------------------------------------------------------------
# Module-level singleton — scoped to student_agent only
# ---------------------------------------------------------------------------

_STUDENT_AGENT_REGISTRY: GuardrailsRegistry | None = None


def get_registry() -> GuardrailsRegistry:
    """Return the student_agent-scoped :class:`GuardrailsRegistry` singleton."""
    global _STUDENT_AGENT_REGISTRY
    if _STUDENT_AGENT_REGISTRY is None:
        _STUDENT_AGENT_REGISTRY = GuardrailsRegistry()
    return _STUDENT_AGENT_REGISTRY


def reset_registry() -> None:
    """Reset the student_agent singleton (testing only)."""
    global _STUDENT_AGENT_REGISTRY
    _STUDENT_AGENT_REGISTRY = None


__all__ = [
    "FALLBACK_RESPONSE",
    "STUDENT_AGENT_GUARDRAILS_CONFIG_PATH",
    "GuardrailResult",
    "GuardrailsRegistry",
    "get_registry",
    "reset_registry",
]
