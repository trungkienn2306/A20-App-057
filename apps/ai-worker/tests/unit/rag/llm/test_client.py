from __future__ import annotations

import pytest

from src.rag.llm.client import parse_json_response


def test_parse_json_response_accepts_plain_json() -> None:
    assert parse_json_response('{"ok": true}') == {"ok": True}


def test_parse_json_response_accepts_fenced_json() -> None:
    assert parse_json_response('```json\n{"ok": true}\n```') == {"ok": True}


def test_parse_json_response_rejects_invalid_json() -> None:
    with pytest.raises(ValueError, match="Invalid JSON"):
        parse_json_response("not json")
