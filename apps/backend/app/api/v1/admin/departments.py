"""
Admin — Departments API router.

Protected: ADMIN role required for all endpoints.
"""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_admin
from app.core.db import get_session
from app.models.enums import DepartmentType
from app.schemas.common import PaginatedResponse, SuccessResponse
from app.schemas.department import DepartmentCreate, DepartmentRead, DepartmentUpdate
from app.services import department_service

router = APIRouter(prefix="/admin/departments")


@router.post("", response_model=DepartmentRead, status_code=status.HTTP_201_CREATED)
async def create_department(
    payload: DepartmentCreate,
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Create a new department (OFFICE or FACULTY)."""
    return await department_service.create_department(payload, session)


@router.get("", response_model=PaginatedResponse[DepartmentRead])
async def list_departments(
    type: Optional[DepartmentType] = Query(default=None, description="Filter by OFFICE or FACULTY"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """List all departments with optional type filter."""
    items, total = await department_service.list_departments(session, type, page, size)
    return PaginatedResponse.build(
        items=[DepartmentRead.model_validate(d) for d in items],
        total=total,
        page=page,
        size=size,
    )


@router.get("/{dept_id}", response_model=DepartmentRead)
async def get_department(
    dept_id: uuid.UUID,
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Get a single department by ID."""
    return await department_service.get_department(dept_id, session)


@router.put("/{dept_id}", response_model=DepartmentRead)
async def update_department(
    dept_id: uuid.UUID,
    payload: DepartmentUpdate,
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Update a department's name, code, or type."""
    return await department_service.update_department(dept_id, payload, session)


@router.delete("/{dept_id}", response_model=SuccessResponse, status_code=status.HTTP_200_OK)
async def delete_department(
    dept_id: uuid.UUID,
    _user=Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    """Delete a department. Will fail if department has active documents."""
    await department_service.delete_department(dept_id, session)
    return SuccessResponse(message="Đã xóa phòng ban thành công.")


# ── Public read endpoint (shared with Dev 1 — no admin required) ──────────────

public_router = APIRouter(prefix="/departments")


@public_router.get("", response_model=PaginatedResponse[DepartmentRead])
async def list_departments_public(
    type: Optional[DepartmentType] = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=100, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
):
    """
    Public read-only department list.
    Used by Dev 1's frontend (student upload form dropdown) and Dev 2's staff UI.
    """
    items, total = await department_service.list_departments(session, type, page, size)
    return PaginatedResponse.build(
        items=[DepartmentRead.model_validate(d) for d in items],
        total=total,
        page=page,
        size=size,
    )


@public_router.get("/{dept_id}", response_model=DepartmentRead)
async def get_department_public(
    dept_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Public read-only department detail by ID."""
    return await department_service.get_department(dept_id, session)
