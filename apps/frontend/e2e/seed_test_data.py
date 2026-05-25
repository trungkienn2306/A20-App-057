"""
E2E Test Seed Script — AI20K-013
=================================
Creates a test student user in PostgreSQL for Playwright E2E tests.

Usage:
    python e2e/seed_test_data.py

Requirements:
    pip install asyncpg passlib[bcrypt] python-dotenv
    (these are already in apps/backend/requirements.txt)

Environment variables (reads from F:/A20-App-057/.env):
    DATABASE_URL  — asyncpg-compatible PostgreSQL URL
"""

import asyncio
import os
import sys
from pathlib import Path

# Load .env from project root
env_file = Path(__file__).parents[3] / ".env"
if env_file.exists():
    from dotenv import load_dotenv
    load_dotenv(env_file)

import asyncpg
from passlib.context import CryptContext

# ──────────────────────────────────────────────
# Test credentials — referenced in E2E specs
# ──────────────────────────────────────────────
TEST_STUDENT = {
    "email": "student_e2e@test.edu.vn",
    "password": "Test@1234",
    "full_name": "Nguyen Van E2E",
    "role": "STUDENT",
    "status": "ACTIVE",
    "student_id": "SV_E2E_001",
}

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


async def seed() -> None:
    raw_url = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://admin:admin_password@localhost:5432/ai20k_db",
    )
    # asyncpg requires plain "postgresql://" (not "+asyncpg")
    dsn = raw_url.replace("postgresql+asyncpg://", "postgresql://")

    print(f"[seed] Connecting to: {dsn}")
    conn: asyncpg.Connection = await asyncpg.connect(dsn)

    try:
        # Idempotent — delete existing test user and related documents first
        # Delete documents first (FK constraint from documents → users)
        test_user_id = await conn.fetchval(
            "SELECT id FROM users WHERE email = $1", TEST_STUDENT["email"]
        )
        if test_user_id:
            await conn.execute(
                "DELETE FROM documents WHERE student_id = $1", test_user_id
            )
            await conn.execute(
                "DELETE FROM users WHERE id = $1", test_user_id
            )

        hashed = pwd_ctx.hash(TEST_STUDENT["password"])

        row = await conn.fetchrow(
            """
            INSERT INTO users (email, hashed_password, full_name, role, status, student_id)
            VALUES ($1, $2, $3, $4, $5, $6)
            RETURNING id
            """,
            TEST_STUDENT["email"],
            hashed,
            TEST_STUDENT["full_name"],
            TEST_STUDENT["role"],
            TEST_STUDENT["status"],
            TEST_STUDENT["student_id"],
        )

        print(f"[seed] ✅ Created test student  id={row['id']}  email={TEST_STUDENT['email']}")
        print(f"[seed]    password: {TEST_STUDENT['password']}")

    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(seed())
