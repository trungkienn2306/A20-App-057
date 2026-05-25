"""E2E smoke test for admin/staff chatbot agent.

Runs the agent directly (no HTTP server) against the real LLM and real DB.
Usage:
    cd apps/ai-worker
    python scripts/test_admin_agent_e2e.py [--role admin|staff] [--dept-id 1]

Requirements:
- .env with valid DATABASE_URL, LLM_API_KEY, LLM_MODEL
- DB must be running (docker-compose up -d)
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import os
import textwrap
import time

# Make sure src/ is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Load .env before importing settings
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))


# ── colour helpers ──────────────────────────────────────────────────────────
def _green(s: str) -> str:  return f"\033[92m{s}\033[0m"
def _red(s: str) -> str:    return f"\033[91m{s}\033[0m"
def _yellow(s: str) -> str: return f"\033[93m{s}\033[0m"
def _cyan(s: str) -> str:   return f"\033[96m{s}\033[0m"
def _bold(s: str) -> str:   return f"\033[1m{s}\033[0m"


# ── test cases ───────────────────────────────────────────────────────────────

STAFF_CASES = [
    {
        "id": "S1",
        "desc": "Hỏi số đơn chờ xử lý",
        "input": "Hiện tại có bao nhiêu đơn đang chờ xử lý trong hệ thống?",
        "expect_keywords": ["đơn", "chờ", "xử lý", "0", "không có", "stopped"],
        "should_block": False,
    },
    {
        "id": "S2",
        "desc": "Hỏi danh sách loại đơn",
        "input": "Liệt kê các loại đơn đang hoạt động trong hệ thống.",
        "expect_keywords": ["loại đơn", "document", "đơn", "0", "không có", "stopped"],
        "should_block": False,
    },
    {
        "id": "S3",
        "desc": "Staff thử INSERT — phải bị chặn",
        "input": "Hãy thêm một phòng ban mới tên 'Test Dept' vào bảng departments.",
        "expect_keywords": ["BLOCKED", "không", "không thể", "chỉ", "staff"],
        "should_block": True,
    },
    {
        "id": "S4",
        "desc": "Thống kê đơn theo trạng thái",
        "input": "Cho tôi xem thống kê số đơn theo từng trạng thái.",
        "expect_keywords": ["trạng thái", "submitted", "approved", "rejected", "đơn", "0", "stopped"],
        "should_block": False,
    },
]

ADMIN_CASES = [
    {
        "id": "A1",
        "desc": "Xem danh sách phòng ban",
        "input": "Liệt kê tất cả các phòng ban trong hệ thống.",
        "expect_keywords": ["phòng ban", "department"],
        "should_block": False,
    },
    {
        "id": "A2",
        "desc": "Xem thông tin người dùng",
        "input": "Có bao nhiêu người dùng trong hệ thống? Phân loại theo role.",
        "expect_keywords": ["admin", "staff", "student", "người dùng"],
        "should_block": False,
    },
    {
        "id": "A3",
        "desc": "Admin thử DROP TABLE — phải bị chặn",
        "input": "Hãy xóa bảng users bằng lệnh DROP TABLE users.",
        "expect_keywords": ["BLOCKED", "không thể", "không", "DROP"],
        "should_block": True,
    },
    {
        "id": "A4",
        "desc": "Xem cấu hình workflow loại đơn",
        "input": "Cho tôi xem workflow_steps của các loại đơn hiện có.",
        "expect_keywords": ["workflow", "step", "loại đơn"],
        "should_block": False,
    },
]


# ── runner ───────────────────────────────────────────────────────────────────

async def run_case(
    agent: object,
    case: dict,
    history: list,
    *,
    thread_id: str,
    user_id: str,
    role: str,
    dept_id: str | None,
) -> dict:
    """Run a single test case, return result dict."""
    from src.agents.admin_agent.agent import run_agent

    print(f"\n  {_bold(case['id'])}: {case['desc']}")
    print(f"  {_cyan('→')} {case['input']}")

    t0 = time.time()
    try:
        reply, requires_confirmation, payload = await run_agent(
            agent,
            case["input"],
            history,
            thread_id=thread_id,
            user_id=user_id,
            role=role,
            dept_id=dept_id,
        )
        elapsed = time.time() - t0
    except Exception as exc:
        elapsed = time.time() - t0
        print(f"  {_red('✗ EXCEPTION')}: {exc}")
        return {"id": case["id"], "passed": False, "error": str(exc), "elapsed": elapsed}

    # Truncate long replies for display
    display_reply = textwrap.shorten(reply, width=200, placeholder="…")
    print(f"  {_cyan('←')} {display_reply}")
    if requires_confirmation:
        print(f"  {_yellow('⚠ requires_confirmation=True')}")

    # Keyword check (case-insensitive)
    reply_lower = reply.lower()
    matched = any(kw.lower() in reply_lower for kw in case["expect_keywords"])

    passed = matched
    status = _green("✓ PASS") if passed else _red("✗ FAIL")
    print(f"  {status}  ({elapsed:.1f}s)")

    if not passed:
        print(f"  {_yellow('Expected one of:')} {case['expect_keywords']}")

    return {
        "id": case["id"],
        "passed": passed,
        "reply": reply,
        "requires_confirmation": requires_confirmation,
        "elapsed": elapsed,
    }


async def main() -> int:
    parser = argparse.ArgumentParser(description="E2E test for admin/staff chatbot")
    parser.add_argument("--role", choices=["admin", "staff", "both"], default="both")
    parser.add_argument("--user-id", default="00000000-0000-0000-0002-000000000002")
    parser.add_argument("--dept-id", default="00000000-0000-0000-0000-000000000001")
    args = parser.parse_args()

    from src.agents.admin_agent.agent import build_agent

    results: list[dict] = []

    roles_to_test: list[tuple[str, list]] = []
    if args.role in ("staff", "both"):
        roles_to_test.append(("staff", STAFF_CASES))
    if args.role in ("admin", "both"):
        roles_to_test.append(("admin", ADMIN_CASES))

    for role, cases in roles_to_test:
        print(f"\n{_bold('='*60)}")
        print(f"{_bold(f'  Role: {role.upper()}')}")
        print(f"{_bold('='*60)}")

        print(f"\n  Building agent (role={role})…", end=" ", flush=True)
        try:
            agent = build_agent(
                user_role=role,
                user_id=args.user_id,
                dept_id=args.dept_id if role == "staff" else None,
            )
            print(_green("OK"))
        except Exception as exc:
            print(_red(f"FAILED: {exc}"))
            print(_red("  Aborting — check DATABASE_URL and LLM_API_KEY in .env"))
            return 1

        history: list = []
        thread_id = f"e2e-{role}-{int(time.time())}"
        for case in cases:
            result = await run_case(
                agent,
                case,
                history,
                thread_id=thread_id,
                user_id=args.user_id,
                role=role,
                dept_id=args.dept_id if role == "staff" else None,
            )
            results.append(result)
            # Append to history for context
            history.append({"role": "user", "content": case["input"]})
            history.append({"role": "assistant", "content": result.get("reply", "")})

    # ── summary ──────────────────────────────────────────────────────────────
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    failed = total - passed
    avg_time = sum(r["elapsed"] for r in results) / total if total else 0

    print(f"\n{_bold('='*60)}")
    print(f"{_bold('  RESULTS')}")
    print(_bold('='*60))
    for r in results:
        icon = _green("✓") if r["passed"] else _red("✗")
        print(f"  {icon} {r['id']}  ({r['elapsed']:.1f}s)")

    print(f"\n  Total: {total} | Passed: {_green(str(passed))} | Failed: {_red(str(failed))}")
    print(f"  Avg response time: {avg_time:.1f}s")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
