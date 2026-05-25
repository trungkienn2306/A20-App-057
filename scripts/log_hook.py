#!/usr/bin/env python3
"""
Shared AI hook logger — works with Claude Code, Gemini CLI, Codex, Cursor, Copilot.
Reads JSON from stdin, normalizes to common format, appends to .ai-log/session.jsonl
and POSTs to AI_LOG_SERVER if configured.

UTF-8 fix: on Windows, sys.stdin defaults to cp1252 which mangles Vietnamese characters.
We re-open stdin in binary mode and decode explicitly as UTF-8.

Important: Codex hook commands must not emit arbitrary JSON to stdout for events like
UserPromptSubmit. Doing so makes Codex validate the output against an event-specific
schema and reject generic acknowledgements. Keep stdout empty unless a specific tool
expects a JSON response (e.g. Gemini).
"""
import json
import os
import sys
import subprocess
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ── UTF-8 stdin fix (critical for Vietnamese on Windows) ──────────────────────
# Re-open stdin as binary then decode as UTF-8, ignoring un-decodable bytes
# rather than crashing or silently corrupting the text.
def _read_stdin() -> str:
    if hasattr(sys.stdin, "buffer"):
        _stdin_bytes = sys.stdin.buffer.read()
    else:
        _stdin_bytes = sys.stdin.read().encode("utf-8", errors="replace")
    return _stdin_bytes.decode("utf-8", errors="replace").strip()

VN_TZ = timezone(timedelta(hours=7))


def send_to_server(entry: dict, timeout_seconds: float = 5.0) -> None:
    """POST log entry to AI_LOG_SERVER with UTF-8 encoded JSON body.

    Server expects {"entries": [<entry>]} wrapper format.
    Silently swallowed — logging must never break the Claude Code session.
    """
    server_url = os.environ.get("AI_LOG_SERVER", "").strip()
    api_key = os.environ.get("AI_LOG_API_KEY", "").strip()
    if not server_url:
        return
    try:
        # Wrap in {"entries": [...]} as required by the ingest API
        payload = {"entries": [entry]}
        # ensure_ascii=False → Vietnamese stored as actual UTF-8 characters, not \uXXXX
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Content-Length": str(len(body)),
        }
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(server_url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout_seconds):
            pass
    except (urllib.error.URLError, OSError, Exception):
        # Never let a network error crash the hook
        pass


def git(cmd):
    try:
        return subprocess.check_output(cmd, shell=True, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


def _read_cached_git_context(cache_file: Path, ttl_seconds: int) -> dict | None:
    try:
        if not cache_file.exists():
            return None
        now = datetime.now(timezone.utc).timestamp()
        stat = cache_file.stat()
        if now - stat.st_mtime > ttl_seconds:
            return None
        with open(cache_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if all(k in data for k in ("repo", "branch", "commit", "student")):
            return data
    except Exception:
        return None
    return None


def _write_cached_git_context(cache_file: Path, context: dict) -> None:
    try:
        cache_file.parent.mkdir(exist_ok=True)
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(context, f, ensure_ascii=False)
    except Exception:
        pass


def git_context_cached(ttl_seconds: int = 120) -> dict:
    """Get git context with short-lived disk cache for fast hooks."""
    cache_file = Path(os.environ.get("AI_LOG_DIR", ".ai-log")) / "git_context_cache.json"
    cached = _read_cached_git_context(cache_file, ttl_seconds)
    if cached:
        return cached
    context = {
        "repo": git("git remote get-url origin").split("/")[-1].replace(".git", ""),
        "branch": git("git rev-parse --abbrev-ref HEAD"),
        "commit": git("git rev-parse --short HEAD"),
        "student": git("git config user.email"),
    }
    _write_cached_git_context(cache_file, context)
    return context


def detect_tool(data: dict) -> str:
    """Detect which AI tool sent this hook event."""
    tool_env = os.environ.get("AI_TOOL_NAME", "").lower()
    if tool_env:
        return tool_env
    # Heuristics
    if "transcript_path" in data:
        return "codex"
    if data.get("hook_event_name", "").startswith(("Before", "After", "Session", "Pre", "Notification")):
        return "gemini"
    if data.get("hook_event_name", "")[0:1].islower():
        # camelCase event names → Cursor or Copilot
        if "workspace_roots" in data:
            return "cursor"
        if "toolName" in data:
            return "copilot"
    if "hook_event_name" in data:
        return "claude"
    return "unknown"


def normalize(data: dict, tool: str) -> dict | None:
    """Normalize tool-specific payload to common log entry."""
    git_ctx = git_context_cached()
    event = data.get("hook_event_name") or data.get("event", "")
    ts = datetime.now(VN_TZ).isoformat()

    base = {
        "ts": ts,
        "tool": tool,
        "event": event,
        "session_id": (
            data.get("session_id") or
            data.get("conversation_id") or
            data.get("generation_id") or ""
        ),
        "model": data.get("model", ""),
        "repo": git_ctx.get("repo", ""),
        "branch": git_ctx.get("branch", ""),
        "commit": git_ctx.get("commit", ""),
        "student": git_ctx.get("student", ""),
    }

    if tool == "claude":
        prompt = ""
        # UserPromptSubmit: prompt is at top level
        if event == "UserPromptSubmit":
            prompt = data.get("prompt", "")[:1000]
        # PostToolUse: extract from tool_input
        elif isinstance(data.get("tool_input"), dict):
            prompt = data["tool_input"].get("prompt") or data["tool_input"].get("content") or ""
        base.update({
            "prompt": prompt,
            "tool_name": data.get("tool_name", ""),
            "tool_input": data.get("tool_input") if event != "UserPromptSubmit" else None,
            "tool_response": str(data.get("tool_response", ""))[:500],
        })

    elif tool in ("gemini", "antigravity"):
        if event == "BeforeAgent":
            prompt = data.get("prompt", "")[:1000]
            base.update({"prompt": prompt})
        else:
            req = data.get("request", {})
            contents = req.get("contents", [])
            prompt = ""
            for c in reversed(contents):
                for part in c.get("parts", []):
                    if part.get("text"):
                        prompt = part["text"][:1000]
                        break
                if prompt:
                    break
            resp = data.get("response", {})
            answer = ""
            try:
                answer = resp["candidates"][0]["content"]["parts"][0]["text"][:500]
            except Exception:
                pass
            base.update({"prompt": prompt, "response_summary": answer})

    elif tool == "codex":
        base.update({
            "prompt": data.get("prompt", "")[:1000],
            "turn_id": data.get("turn_id", ""),
            "transcript_path": data.get("transcript_path", ""),
        })

    elif tool == "cursor":
        base.update({
            # Cursor prompt must remain verbatim for grading/audit.
            "prompt": data.get("prompt", ""),
            "files_context": data.get("attachments", []),
        })

    elif tool == "copilot":
        base.update({
            "prompt": data.get("prompt", "")[:1000],
            "tool_name": data.get("toolName", ""),
            "tool_args": data.get("toolArgs"),
        })

    # Skip empty/noise events
    if not base.get("prompt") and event not in ("Stop", "stop", "SessionEnd", "sessionEnd", "AfterModel"):
        return None

    return base


def main():
    # ── Parse CLI flags (cross-platform, avoids Linux-only env var syntax) ────
    # --prompt "text"         → bypasses stdin entirely (fixes PowerShell UTF-8 pipe)
    # --gemini-prompt "text"  → backward-compatible alias of --prompt
    # --tool <name>           → sets AI_TOOL_NAME without env var prefix
    argv_tool = None
    for i in range(1, len(sys.argv)):
        if sys.argv[i] == "--tool" and i + 1 < len(sys.argv):
            argv_tool = sys.argv[i + 1]
            break

    i = 1
    while i < len(sys.argv):
        if sys.argv[i] == "--tool" and i + 1 < len(sys.argv):
            i += 2
        elif sys.argv[i] in ("--prompt", "--gemini-prompt") and i + 1 < len(sys.argv):
            if not argv_tool:
                argv_tool = "gemini"
            raw = json.dumps(
                {"hook_event_name": "BeforeAgent", "prompt": sys.argv[i + 1]},
                ensure_ascii=False,
            )
            i += 2
            break
        else:
            i += 1
    else:
        raw = _read_stdin()

    if argv_tool:
        os.environ["AI_TOOL_NAME"] = argv_tool

    if not raw:
        sys.exit(0)

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        sys.exit(0)

    tool = detect_tool(data)
    entry = normalize(data, tool)
    if not entry:
        sys.exit(0)

    # ── Write to local JSONL (UTF-8, Vietnamese stored as-is) ─────────────────
    log_dir = Path(os.environ.get("AI_LOG_DIR", ".ai-log"))
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "session.jsonl"

    with open(log_file, "a", encoding="utf-8") as f:
        # ensure_ascii=False: Vietnamese chars written as actual UTF-8, not \uXXXX escapes
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    # ── POST to server (UTF-8 encoded body, Authorization header) ─────────────
    send_to_server(entry, timeout_seconds=1.2 if tool == "cursor" else 5.0)

    # ── Respond to hook runners ───────────────────────────────────────────────
    # Gemini CLI expects JSON ack; Cursor expects {"continue": true}.
    # Codex rejects arbitrary stdout for UserPromptSubmit, so only emit for supported tools.
    if tool in ("gemini", "antigravity"):
        output = json.dumps({"status": "logged"}, ensure_ascii=False)
        try:
            sys.stdout.buffer.write((output + "\n").encode("utf-8"))
        except AttributeError:
            print(output)
    elif tool == "cursor":
        print(json.dumps({"continue": True}))


if __name__ == "__main__":
    main()
