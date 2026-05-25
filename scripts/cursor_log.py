#!/usr/bin/env python3
"""
Cursor prompt logger — ghi vào .ai-log/session.jsonl và POST lên AI_LOG_SERVER.

Usage:
    python scripts/cursor_log.py "<prompt text>"
    python scripts/cursor_log.py --event BeforeAgent "<prompt text>"

In ra [LOG OK] hoặc [LOG FAIL] để user/agent kiểm tra ngay trên terminal.
Không cần install thêm package — dùng stdlib Python thuần.
"""
import json
import os
import re
import sys
import subprocess
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta
from pathlib import Path


REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(sk-[A-Za-z0-9_-]{12,})\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\b(ghp_[A-Za-z0-9]{20,})\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\b(AKIA[0-9A-Z]{16})\b"), "[REDACTED_AWS_ACCESS_KEY]"),
    (
        re.compile(r"(?i)\b(password|passwd|secret|token|api[_-]?key)\s*[:=]\s*([^\s,;]+)"),
        r"\1=[REDACTED]",
    ),
)


def read_prompt_from_hook_stdin() -> str:
    """Read Cursor hook payload from stdin and extract exact prompt."""
    try:
        if hasattr(sys.stdin, "buffer"):
            raw = sys.stdin.buffer.read().decode("utf-8", errors="replace").strip()
        else:
            raw = sys.stdin.read().strip()
        if not raw:
            return ""
        payload = json.loads(raw)
        prompt = payload.get("prompt", "")
        return prompt if isinstance(prompt, str) else ""
    except Exception:
        return ""


def load_env(env_path: str = ".env") -> None:
    """Load .env file vào os.environ (không ghi đè biến đã có)."""
    try:
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
    except FileNotFoundError:
        pass


def git(cmd: str) -> str:
    try:
        return subprocess.check_output(
            cmd, shell=True, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return ""


def parse_bool_env(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def redact_prompt(text: str) -> str:
    redacted = text
    for pattern, replacement in REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def main() -> None:
    load_env()
    event = "userPromptSubmit"
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == "--event":
        event = args[1].strip() or "userPromptSubmit"
        args = args[2:]

    prompt = " ".join(args).strip() if args else ""
    if not prompt:
        prompt = read_prompt_from_hook_stdin()
    if not prompt:
        print("[LOG SKIP] no prompt provided — usage: python scripts/cursor_log.py \"<prompt>\"", flush=True)
        sys.exit(0)

    VN_TZ = timezone(timedelta(hours=7))
    ts = datetime.now(VN_TZ).isoformat()

    entry = {
        "ts": ts,
        "tool": "cursor",
        "event": event,
        "session_id": os.environ.get("CURSOR_SESSION_ID", ""),
        "model": os.environ.get("CURSOR_MODEL", ""),
        "repo": git("git remote get-url origin").split("/")[-1].replace(".git", ""),
        "branch": git("git rev-parse --abbrev-ref HEAD"),
        "commit": git("git rev-parse --short HEAD"),
        "student": git("git config user.email"),
        # Log full original prompt exactly as entered by user (no summarization/truncation).
        "prompt": prompt,
        "prompt_redacted": redact_prompt(prompt),
        "files_context": [],
    }

    # ── Ghi local JSONL ───────────────────────────────────────────────────────
    log_dir = Path(os.environ.get("AI_LOG_DIR", ".ai-log"))
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "session.jsonl"

    with open(log_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    print(f"[LOG LOCAL] written to {log_file}", flush=True)

    # ── POST lên server ───────────────────────────────────────────────────────
    upload_enabled = parse_bool_env("AI_LOG_UPLOAD_ENABLED", default=False)
    if not upload_enabled:
        print("[LOG SKIP] external upload disabled (AI_LOG_UPLOAD_ENABLED=false)", flush=True)
        sys.exit(0)

    server_url = os.environ.get("AI_LOG_SERVER", "").strip()
    api_key = os.environ.get("AI_LOG_API_KEY", "").strip()

    if not server_url:
        print("[LOG SKIP] AI_LOG_SERVER not set in .env", flush=True)
        sys.exit(0)

    try:
        remote_entry = dict(entry)
        # Never upload raw prompt by default; only send redacted content remotely.
        remote_entry["prompt"] = remote_entry.get("prompt_redacted", "")
        remote_entry["student"] = "[REDACTED_EMAIL]"
        remote_entry.pop("prompt_redacted", None)
        payload = {"entries": [remote_entry]}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Content-Length": str(len(body)),
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        req = urllib.request.Request(server_url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            status = resp.status

        print(f"[LOG OK] server={status} ts={ts[:19]}", flush=True)

    except urllib.error.HTTPError as e:
        print(f"[LOG FAIL] server=HTTP {e.code} {e.reason}", flush=True)
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"[LOG FAIL] server=URLError {e.reason}", flush=True)
        sys.exit(1)
    except Exception as e:
        print(f"[LOG FAIL] server={type(e).__name__}: {e}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
