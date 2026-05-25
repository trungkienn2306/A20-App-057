"""
Seed script — populates the database with initial data for development/testing.

Creates:
  - 4 Departments
  - 3 Document Types with workflow steps
  - 7 Test users (1 admin, 2 staff, 2 approvers, 2 students)

Usage:
    cd apps/backend
    python -m scripts.seed_data
    # or
    python ../../scripts/seed_data.py
"""

import asyncio
import sys
import uuid
from pathlib import Path

# Ensure the backend app is on the path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "backend"))

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.department import Department
from app.models.document_type import DocumentType
from app.models.enums import DepartmentType, UserRole, UserStatus
from app.models.user import User

settings = get_settings()


# ── Fixed UUIDs for deterministic seeding ─────────────────────────────────────

DEPT_DAO_TAO = uuid.UUID("00000000-0000-0000-0000-000000000001")
DEPT_CTSV = uuid.UUID("00000000-0000-0000-0000-000000000002")
DEPT_CNTT = uuid.UUID("00000000-0000-0000-0000-000000000003")
DEPT_KINHTE = uuid.UUID("00000000-0000-0000-0000-000000000004")

DOCTYPE_NGHI_HOC = uuid.UUID("00000000-0000-0000-0001-000000000001")
DOCTYPE_XAC_NHAN = uuid.UUID("00000000-0000-0000-0001-000000000002")
DOCTYPE_KHIEU_NAI = uuid.UUID("00000000-0000-0000-0001-000000000003")

USER_ADMIN = uuid.UUID("00000000-0000-0000-0002-000000000001")
USER_STAFF_DAO_TAO = uuid.UUID("00000000-0000-0000-0002-000000000002")
USER_STAFF_CTSV = uuid.UUID("00000000-0000-0000-0002-000000000003")
USER_APPROVER_DAO_TAO = uuid.UUID("00000000-0000-0000-0002-000000000004")
USER_APPROVER_CTSV = uuid.UUID("00000000-0000-0000-0002-000000000005")
USER_STUDENT_1 = uuid.UUID("00000000-0000-0000-0002-000000000006")
USER_STUDENT_2 = uuid.UUID("00000000-0000-0000-0002-000000000007")


# ── Seed data definitions ──────────────────────────────────────────────────────

DEPARTMENTS = [
    Department(
        id=DEPT_DAO_TAO,
        name="Phòng Đào tạo",
        code="DAO_TAO",
        type=DepartmentType.OFFICE,
    ),
    Department(
        id=DEPT_CTSV,
        name="Phòng Công tác sinh viên",
        code="CTSV",
        type=DepartmentType.OFFICE,
    ),
    Department(
        id=DEPT_CNTT,
        name="Khoa Công nghệ thông tin",
        code="CNTT",
        type=DepartmentType.FACULTY,
    ),
    Department(
        id=DEPT_KINHTE,
        name="Khoa Kinh tế",
        code="KINHTE",
        type=DepartmentType.FACULTY,
    ),
]

DOCUMENT_TYPES = [
    DocumentType(
        id=DOCTYPE_NGHI_HOC,
        name="Đơn xin nghỉ học",
        sla_hours=48,
        workflow_steps=[
            {"step_order": 0, "dept_id": str(DEPT_CTSV), "role": "STAFF", "ai_auto_route_capable": False},
            {"step_order": 1, "dept_id": str(DEPT_CTSV), "role": "APPROVER", "ai_auto_route_capable": False},
        ],
        form_schema={
            "fields": [
                {"id": "ly_do", "label": "Lý do nghỉ học", "type": "PARAGRAPH", "required": True},
                {"id": "thoi_gian_nghi", "label": "Thời gian dự kiến nghỉ", "type": "SHORT_TEXT", "required": True},
                {"id": "so_dien_thoai", "label": "Số điện thoại liên hệ", "type": "SHORT_TEXT", "required": True},
            ],
        },
        required_fields=[
            {"name": "ly_do", "label": "Lý do nghỉ học", "type": "textarea", "required": True},
            {"name": "thoi_gian_nghi", "label": "Thời gian dự kiến nghỉ", "type": "text", "required": True},
            {"name": "so_dien_thoai", "label": "Số điện thoại liên hệ", "type": "text", "required": True},
        ],
    ),
    DocumentType(
        id=DOCTYPE_XAC_NHAN,
        name="Xác nhận sinh viên",
        sla_hours=24,
        workflow_steps=[
            {"step_order": 0, "dept_id": str(DEPT_DAO_TAO), "role": "STAFF", "ai_auto_route_capable": True},
        ],
        form_schema={
            "fields": [
                {
                    "id": "muc_dich",
                    "label": "Mục đích xác nhận",
                    "type": "DROPDOWN",
                    "required": True,
                    "options": ["Vay vốn ngân hàng", "Xin việc làm thêm", "Làm hộ chiếu", "Khác"],
                },
            ],
        },
        required_fields=[
            {"name": "muc_dich", "label": "Mục đích xác nhận", "type": "select",
             "options": ["Vay vốn ngân hàng", "Xin việc làm thêm", "Làm hộ chiếu", "Khác"],
             "required": True},
        ],
    ),
    DocumentType(
        id=DOCTYPE_KHIEU_NAI,
        name="Khiếu nại điểm thi",
        sla_hours=72,
        workflow_steps=[
            {"step_order": 0, "dept_id": str(DEPT_CNTT), "role": "STAFF", "ai_auto_route_capable": False},
            {"step_order": 1, "dept_id": str(DEPT_CNTT), "role": "APPROVER", "ai_auto_route_capable": False},
            {"step_order": 2, "dept_id": str(DEPT_DAO_TAO), "role": "APPROVER", "ai_auto_route_capable": False},
        ],
        form_schema={
            "fields": [
                {"id": "mon_hoc", "label": "Môn học khiếu nại", "type": "SHORT_TEXT", "required": True},
                {"id": "diem_hien_tai", "label": "Điểm hiện tại", "type": "NUMBER", "required": True},
                {"id": "ly_do_khieu_nai", "label": "Lý do khiếu nại", "type": "PARAGRAPH", "required": True},
            ],
        },
        required_fields=[
            {"name": "mon_hoc", "label": "Môn học khiếu nại", "type": "text", "required": True},
            {"name": "diem_hien_tai", "label": "Điểm hiện tại", "type": "number", "required": True},
            {"name": "ly_do_khieu_nai", "label": "Lý do khiếu nại", "type": "textarea", "required": True},
        ],
    ),
]

USERS = [
    User(
        id=USER_ADMIN,
        email="admin@university.edu.vn",
        hashed_password=hash_password("Admin@123456"),
        full_name="Quản trị viên hệ thống",
        role=UserRole.ADMIN,
        status=UserStatus.ACTIVE,
    ),
    User(
        id=USER_STAFF_DAO_TAO,
        email="staff.daotao@university.edu.vn",
        hashed_password=hash_password("Staff@123456"),
        full_name="Nguyễn Văn An (Đào tạo)",
        role=UserRole.STAFF,
        status=UserStatus.ACTIVE,
        dept_id=DEPT_DAO_TAO,
    ),
    User(
        id=USER_STAFF_CTSV,
        email="staff.ctsv@university.edu.vn",
        hashed_password=hash_password("Staff@123456"),
        full_name="Trần Thị Bình (CTSV)",
        role=UserRole.STAFF,
        status=UserStatus.ACTIVE,
        dept_id=DEPT_CTSV,
    ),
    User(
        id=USER_APPROVER_DAO_TAO,
        email="approver.daotao@university.edu.vn",
        hashed_password=hash_password("Approver@123456"),
        full_name="Lê Văn Cường (Trưởng phòng Đào tạo)",
        role=UserRole.APPROVER,
        status=UserStatus.ACTIVE,
        dept_id=DEPT_DAO_TAO,
    ),
    User(
        id=USER_APPROVER_CTSV,
        email="approver.ctsv@university.edu.vn",
        hashed_password=hash_password("Approver@123456"),
        full_name="Phạm Thị Dung (Trưởng phòng CTSV)",
        role=UserRole.APPROVER,
        status=UserStatus.ACTIVE,
        dept_id=DEPT_CTSV,
    ),
    User(
        id=USER_STUDENT_1,
        email="sv001@student.university.edu.vn",
        hashed_password=hash_password("Student@123456"),
        full_name="Hoàng Văn Em",
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
        student_id="SV2021001",
    ),
    User(
        id=USER_STUDENT_2,
        email="sv002@student.university.edu.vn",
        hashed_password=hash_password("Student@123456"),
        full_name="Nguyễn Thị Phương",
        role=UserRole.STUDENT,
        status=UserStatus.ACTIVE,
        student_id="SV2021002",
    ),
]


# ── Engine & session ───────────────────────────────────────────────────────────

engine = create_async_engine(settings.database_url, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def _upsert(session: AsyncSession, model_class, instance) -> bool:
    """Insert if not exists. Returns True if inserted, False if skipped."""
    existing = await session.get(model_class, instance.id)
    if existing:
        return False
    session.add(instance)
    return True


async def seed() -> None:
    async with AsyncSessionLocal() as session:
        inserted = {"departments": 0, "document_types": 0, "users": 0}

        print("Seeding departments...")
        for dept in DEPARTMENTS:
            if await _upsert(session, Department, dept):
                inserted["departments"] += 1
                print(f"  ✓ {dept.name}")
            else:
                print(f"  → skipped (exists): {dept.name}")

        await session.flush()

        print("\nSeeding document types...")
        for dt in DOCUMENT_TYPES:
            if await _upsert(session, DocumentType, dt):
                inserted["document_types"] += 1
                print(f"  ✓ {dt.name} ({len(dt.workflow_steps)} steps, SLA {dt.sla_hours}h)")
            else:
                print(f"  → skipped (exists): {dt.name}")

        await session.flush()

        print("\nSeeding users...")
        for user in USERS:
            if await _upsert(session, User, user):
                inserted["users"] += 1
                print(f"  ✓ [{user.role.value:9}] {user.email}")
            else:
                print(f"  → skipped (exists): {user.email}")

        await session.commit()

        print(f"\n✅ Seeding complete:")
        print(f"   Departments  : {inserted['departments']} inserted")
        print(f"   Document types: {inserted['document_types']} inserted")
        print(f"   Users        : {inserted['users']} inserted")
        print()
        print("Test accounts:")
        print("  admin@university.edu.vn          / Admin@123456    [ADMIN]")
        print("  staff.daotao@university.edu.vn   / Staff@123456    [STAFF — Phòng Đào tạo]")
        print("  staff.ctsv@university.edu.vn     / Staff@123456    [STAFF — Phòng CTSV]")
        print("  approver.daotao@university.edu.vn/ Approver@123456 [APPROVER — Phòng Đào tạo]")
        print("  approver.ctsv@university.edu.vn  / Approver@123456 [APPROVER — Phòng CTSV]")
        print("  sv001@student.university.edu.vn  / Student@123456  [STUDENT SV2021001]")
        print("  sv002@student.university.edu.vn  / Student@123456  [STUDENT SV2021002]")


if __name__ == "__main__":
    import os
    # Force UTF-8 output on Windows to handle Vietnamese + emoji characters
    if os.name == "nt":
        import sys
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    asyncio.run(seed())
