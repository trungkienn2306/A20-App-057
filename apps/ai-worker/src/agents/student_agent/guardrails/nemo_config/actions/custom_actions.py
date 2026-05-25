"""Custom NeMo Guardrails actions for student_agent: log + escalate hooks.

Registered in :func:`register_actions`. Both actions are intentionally
side-effect light — they delegate to the standard :mod:`logging` module
so production deployments can plug in their existing log pipeline
without touching this file.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("student_agent.guardrails")


async def log_blocked_input(
    user_message: str = "",
    rail: str = "unknown",
    session_id: str = "",
) -> dict[str, Any]:
    """Record a blocked input event for downstream auditing."""
    logger.warning(
        "guardrail_blocked rail=%s session=%s message=%r",
        rail,
        session_id,
        user_message[:200],
    )
    return {"logged": True, "rail": rail}


async def escalate_to_human(
    user_message: str = "",
    reason: str = "",
    session_id: str = "",
) -> dict[str, Any]:
    """Mark a session for human review.

    Real escalation (PagerDuty, Slack, etc.) is intentionally out of
    scope for this module — we only emit a structured log line and
    return a flag the caller can attach to the conversation state.
    """
    logger.error(
        "guardrail_escalate session=%s reason=%s message=%r",
        session_id,
        reason,
        user_message[:200],
    )
    return {"escalated": True, "reason": reason}


def register_actions(rails: Any) -> None:
    """Register both actions on a :class:`LLMRails` instance."""
    rails.register_action(log_blocked_input, name="log_blocked_input")
    rails.register_action(escalate_to_human, name="escalate_to_human")


__all__ = ["log_blocked_input", "escalate_to_human", "register_actions"]
