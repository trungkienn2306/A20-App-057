"""
Shared pytest fixtures for backend tests.

Strategy:
- Use SQLite in-memory (aiosqlite) — no real PostgreSQL needed for unit/integration tests
- Override get_session dependency to inject test DB session
- Provide pre-built JWT tokens for each role
- Provide factory helpers for creating test entities
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from app.core.security import UserContext
from app.core.db import get_session
from app.main import create_app
from app.models.department import Department
from app.models.document_type import DocumentType
from app.models.document import Document
from app.models.approval import Approval
from app.models.enums import (
    ApprovalAction,
    DepartmentType,
    DocumentStatus,
    UserRole,
)

# ── In-memory SQLite engine ───────────────────────────────────────────────────

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)

TestSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(_type, _compiler, **_kwargs):
    """Allow PostgreSQL JSONB columns to be created in SQLite-backed tests."""
    return "JSON"


# ── Session fixture ───────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="function")
async def session() -> AsyncGenerator[AsyncSession, None]:
    """Create fresh tables for each test, yield a session, then drop."""
    async with test_engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    async with TestSessionLocal() as s:
        yield s

    async with test_engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)


# ── App + HTTP client ─────────────────────────────────────────────────────────

@pytest.fixture(scope="function")
async def client(session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """ASGI test client with DB session dependency override."""
    app = create_app()

    async def _override_get_session() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_session] = _override_get_session

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c

    app.dependency_overrides.clear()


# ── JWT token helpers ─────────────────────────────────────────────────────────

def _make_token(user_id: uuid.UUID, role: str, dept_id: uuid.UUID | None = None) -> str:
    from app.core.security import create_access_token

    return create_access_token(user_id, role, dept_id)


@pytest.fixture()
def admin_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture()
def staff_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture()
def dept_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture()
def admin_token(admin_id: uuid.UUID) -> str:
    return _make_token(admin_id, "ADMIN")


@pytest.fixture()
def staff_token(staff_id: uuid.UUID, dept_id: uuid.UUID) -> str:
    return _make_token(staff_id, "STAFF", dept_id)


@pytest.fixture()
def student_token() -> str:
    return _make_token(uuid.uuid4(), "STUDENT")


# ── Auth header helpers ───────────────────────────────────────────────────────

@pytest.fixture()
def admin_headers(admin_token: str) -> dict:
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture()
def staff_headers(staff_token: str) -> dict:
    return {"Authorization": f"Bearer {staff_token}"}


@pytest.fixture()
def student_headers(student_token: str) -> dict:
    return {"Authorization": f"Bearer {student_token}"}


# ── Entity factories ──────────────────────────────────────────────────────────

async def create_department(
    session: AsyncSession,
    name: str = "Test Department",
    code: str = "TEST_DEPT",
    dept_type: DepartmentType = DepartmentType.OFFICE,
) -> Department:
    dept = Department(name=name, code=code, type=dept_type)
    session.add(dept)
    await session.commit()
    await session.refresh(dept)
    return dept


async def create_document_type(
    session: AsyncSession,
    dept_id: uuid.UUID,
    name: str = "Test Doc Type",
    sla_hours: int = 48,
) -> DocumentType:
    workflow_steps = [
        {
            "step_order": 0,
            "dept_id": str(dept_id),
            "role_required": "STAFF",
            "ai_auto_route_capable": False,
        }
    ]
    dt = DocumentType(name=name, sla_hours=sla_hours, workflow_steps=workflow_steps)
    session.add(dt)
    await session.commit()
    await session.refresh(dt)
    return dt


async def create_document(
    session: AsyncSession,
    student_id: uuid.UUID,
    doc_type_id: uuid.UUID,
    dept_id: uuid.UUID,
    status: DocumentStatus = DocumentStatus.ROUTED_STEP_0,
    sla_hours_from_now: int = 48,
) -> Document:
    from datetime import timedelta

    doc = Document(
        student_id=student_id,
        doc_type_id=doc_type_id,
        current_dept_id=dept_id,
        status=status,
        current_step_index=0,
        file_url="https://example.com/test.pdf",
        sla_deadline=datetime.now(tz=timezone.utc) + timedelta(hours=sla_hours_from_now),
    )
    session.add(doc)
    await session.commit()
    await session.refresh(doc)
    return doc
