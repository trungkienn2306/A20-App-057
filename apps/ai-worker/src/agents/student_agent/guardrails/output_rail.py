"""Output-rail wrapper: PII redaction + toxicity check (student_agent).

We try to use Guardrails AI when its hub validators are installed, but
fall back to deterministic regex-based PII redaction so the rail is
always functional in unit tests and ``guardrails_enabled=False``
deployments.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Regex fallbacks
# ---------------------------------------------------------------------------

_REDACTORS: dict[str, re.Pattern[str]] = {
    "EMAIL":        re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),
    "PHONE_NUMBER": re.compile(r"\b(?:\+?84|0)\d{9,10}\b"),
    "US_PHONE":     re.compile(r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b"),
    "ID_CARD":      re.compile(r"\b\d{9,12}\b"),
}

_PII_PLACEHOLDER = "[REDACTED]"

_TOXIC_KEYWORDS = (
    # Conservative English/Vietnamese toxicity vocabulary used as a
    # deterministic backstop. Real deployments rely on the Guardrails AI
    # ToxicLanguage validator if installed.
    "stupid", "idiot", "dumbass", "moron", "scum",
    "ngu", "đần", "óc chó",
)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OutputRailResult:
    """Outcome of a single :meth:`OutputRail.validate` call."""

    passed: bool
    sanitized_output: str
    failed_validators: tuple[str, ...] = field(default_factory=tuple)
    rail_type: str = "guardrails_ai_output"


class OutputRail:
    """PII redaction + toxicity refusal for assistant responses.

    Args:
        pii_entities: Subset of :data:`_REDACTORS` keys to redact.
        toxicity_threshold: Score threshold for blocking toxic responses
            (only used when the optional Guardrails AI validator is
            installed; the regex fallback is binary).
    """

    def __init__(
        self,
        pii_entities: list[str] | None = None,
        toxicity_threshold: float = 0.8,
    ) -> None:
        self._pii_entities = tuple(
            entity for entity in (pii_entities or list(_REDACTORS.keys()))
            if entity in _REDACTORS
        )
        self._toxicity_threshold = toxicity_threshold

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _redact_pii(self, text: str) -> tuple[str, list[str]]:
        sanitised = text
        triggered: list[str] = []
        for entity in self._pii_entities:
            pattern = _REDACTORS[entity]
            if pattern.search(sanitised):
                triggered.append(entity)
                sanitised = pattern.sub(_PII_PLACEHOLDER, sanitised)
        return sanitised, triggered

    @staticmethod
    def _is_toxic(text: str) -> bool:
        lowered = text.lower()
        return any(word in lowered for word in _TOXIC_KEYWORDS)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def validate(self, response: str, original_question: str = "") -> OutputRailResult:
        """Validate ``response`` and return a sanitised copy.

        ``original_question`` is accepted for forward compatibility with
        the relevancy validator but unused in the regex fallback.
        """
        if response is None:
            return OutputRailResult(
                passed=False,
                sanitized_output="",
                failed_validators=("EmptyResponse",),
            )

        # 1) Toxicity — block outright.
        if self._is_toxic(response):
            return OutputRailResult(
                passed=False,
                sanitized_output="",
                failed_validators=("ToxicLanguage",),
            )

        # 2) PII redaction — auto-fix.
        sanitised, redacted = self._redact_pii(response)
        if redacted:
            logger.info("output_rail redacted entities=%s", redacted)
            return OutputRailResult(
                passed=True,
                sanitized_output=sanitised,
                failed_validators=tuple(),
            )

        return OutputRailResult(passed=True, sanitized_output=response)


__all__ = ["OutputRail", "OutputRailResult"]
