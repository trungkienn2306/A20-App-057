"""Prompt/example regression tests for canonical admin schema terms."""
from __future__ import annotations

from src.agents.admin_agent.prompts.examples import ADMIN_EXAMPLES, STAFF_EXAMPLES
from src.agents.admin_agent.prompts.system import ADMIN_SYSTEM_PROMPT, STAFF_SYSTEM_PROMPT


def _combined_prompt_text() -> str:
    chunks: list[str] = [ADMIN_SYSTEM_PROMPT, STAFF_SYSTEM_PROMPT]
    for example in [*ADMIN_EXAMPLES, *STAFF_EXAMPLES]:
        chunks.extend(str(value) for value in example.values())
    return "\n".join(chunks)


def test_prompts_do_not_teach_invalid_document_schema() -> None:
    text = _combined_prompt_text()

    assert "doc.dept_id" not in text
    assert "d.dept_id" not in text
    assert "WHERE dept_id" not in text
    assert "submitted_at" not in text
    assert "SELECT id, title" not in text
    assert "FROM requests" not in text


def test_prompts_include_tool_step_repair_instruction() -> None:
    text = _combined_prompt_text()

    assert "TOOL_STEP_FAILED" in text
    assert "correction_hint" in text
    assert "documents.current_dept_id" in text
    assert "documents.student_id" in text
