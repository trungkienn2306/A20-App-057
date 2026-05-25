"""Tests for chatbot schema migrations."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import sqlalchemy as sa


def _load_migration() -> Any:
    migration_path = (
        Path(__file__).resolve().parents[1]
        / "alembic"
        / "versions"
        / "0007_add_agent_type_to_chat_sessions.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0007", migration_path)
    assert spec is not None
    assert spec.loader is not None

    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_add_agent_type_migration_defines_expected_column() -> None:
    migration = _load_migration()
    calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
    migration.op = SimpleNamespace(
        add_column=lambda *args, **kwargs: calls.append(("add_column", args, kwargs)),
        create_index=lambda *args, **kwargs: calls.append(("create_index", args, kwargs)),
    )

    migration.upgrade()

    assert migration.revision == "0007"
    assert migration.down_revision == "0006"

    add_column_call = calls[0]
    assert add_column_call[0] == "add_column"
    assert add_column_call[1][0] == "chat_sessions"
    column = add_column_call[1][1]
    assert column.name == "agent_type"
    assert isinstance(column.type, sa.String)
    assert column.type.length == 50
    assert column.nullable is False
    assert str(column.server_default.arg) == "'student_agent'"

    assert calls[1] == (
        "create_index",
        ("ix_chat_sessions_agent_type", "chat_sessions", ["agent_type"]),
        {},
    )


def test_add_agent_type_migration_downgrade_drops_column_and_index() -> None:
    migration = _load_migration()
    calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
    migration.op = SimpleNamespace(
        drop_index=lambda *args, **kwargs: calls.append(("drop_index", args, kwargs)),
        drop_column=lambda *args, **kwargs: calls.append(("drop_column", args, kwargs)),
    )

    migration.downgrade()

    assert calls == [
        ("drop_index", ("ix_chat_sessions_agent_type",), {"table_name": "chat_sessions"}),
        ("drop_column", ("chat_sessions", "agent_type"), {}),
    ]
