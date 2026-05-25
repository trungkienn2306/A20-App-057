"""
Department service — business logic for department CRUD.
"""

from __future__ import annotations

import uuid
from typing import List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.exceptions.domain import DuplicateResourceException, NotFoundException
from app.models.department import Department
from app.models.enums import DepartmentType
from app.schemas.department import DepartmentCreate, DepartmentUpdate


async def create_department(
    payload: DepartmentCreate,
    session: AsyncSession,
) -> Department:
    dept = Department(
        name=payload.name,
        code=payload.code,
        type=payload.type,
    )
    session.add(dept)
    try:
        await session.commit()
        await session.refresh(dept)
    except IntegrityError:
        await session.rollback()
        raise DuplicateResourceException("Phòng ban", "name hoặc code")
    return dept


async def list_departments(
    session: AsyncSession,
    dept_type: Optional[DepartmentType] = None,
    page: int = 1,
    size: int = 50,
) -> Tuple[List[Department], int]:
    stmt = select(Department)
    if dept_type:
        stmt = stmt.where(Department.type == dept_type)

    count_stmt = select(func.count()).select_from(Department)
    if dept_type:
        count_stmt = count_stmt.where(Department.type == dept_type)

    result = await session.execute(stmt.offset((page - 1) * size).limit(size))
    items = result.scalars().all()

    count_result = await session.execute(count_stmt)
    total = count_result.scalar_one()
    return list(items), total


async def get_department(dept_id: uuid.UUID, session: AsyncSession) -> Department:
    dept = await session.get(Department, dept_id)
    if not dept:
        raise NotFoundException("Phòng ban")
    return dept


async def update_department(
    dept_id: uuid.UUID,
    payload: DepartmentUpdate,
    session: AsyncSession,
) -> Department:
    dept = await get_department(dept_id, session)
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(dept, field, value)
    session.add(dept)
    try:
        await session.commit()
        await session.refresh(dept)
    except IntegrityError:
        await session.rollback()
        raise DuplicateResourceException("Phòng ban", "name hoặc code")
    return dept


async def delete_department(dept_id: uuid.UUID, session: AsyncSession) -> None:
    dept = await get_department(dept_id, session)
    await session.delete(dept)
    await session.commit()


async def get_departments_by_ids(
    dept_ids: List[uuid.UUID],
    session: AsyncSession,
) -> List[uuid.UUID]:
    """Return which IDs from the given list actually exist in DB."""
    if not dept_ids:
        return []
    stmt = select(Department.id).where(Department.id.in_(dept_ids))
    result = await session.execute(stmt)
    return list(result.scalars().all())
