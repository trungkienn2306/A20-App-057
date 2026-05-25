"""Windows-compatible wrapper for log_hook.py — sets AI_TOOL_NAME before running."""
import os
import sys
import io

# Always run from project root so .ai-log path resolves correctly
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(project_root)

os.environ["AI_TOOL_NAME"] = "claude"

# Force UTF-8 on stdin (fixes PowerShell/Windows encoding issues)
if hasattr(sys.stdin, "buffer"):
    sys.stdin = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", errors="replace")

# Run log_hook.py in the same process (stdin is preserved)
hook_path = os.path.join(os.path.dirname(__file__), "log_hook.py")
with open(hook_path, encoding="utf-8") as f:
    exec(f.read(), {"__file__": hook_path, "__name__": "__main__"})
