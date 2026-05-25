"""Test script: pipe JSON to claude_hook.py and check if log is created."""
import subprocess, json, os, sys

payload = json.dumps({
    "hook_event_name": "UserPromptSubmit",
    "prompt": "test hook"
})

result = subprocess.run(
    [sys.executable, "scripts/claude_hook.py"],
    input=payload,
    text=True,
    encoding="utf-8",
    capture_output=True,
    cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

print("Return code:", result.returncode)
if result.stdout:
    print("stdout:", result.stdout)
if result.stderr:
    print("stderr:", result.stderr)

log_path = ".ai-log/session.jsonl"
if os.path.exists(log_path):
    print("\n✅ Log file created!")
    with open(log_path, encoding="utf-8") as f:
        print(f.read())
else:
    print("\n❌ Log file NOT created.")
