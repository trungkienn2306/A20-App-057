# Gemini Logging Rules & Guidelines

This document outlines the mandatory rules for using Gemini AI agents within this repository, specifically regarding automated prompt logging and submission.

## 1. AI Prompt Logging (Mandatory & Automatic)

Prompts are **automatically logged** via hooks configured in [settings.json](file:///e:/Project-AI-Thuc-Chien/A20-App-057/.gemini/settings.json).

- **Logging Mechanism**: The agent calls `scripts/log_hook.py` before and after model interactions.
- **Antigravity Rule**: As a Gemini-based agent, **Antigravity** MUST follow the hook configuration in `.gemini/settings.json`. The environment automatically executes `AI_TOOL_NAME=gemini python scripts/log_hook.py` during the session.
- **Log Destination**: All interactions are saved locally to `.ai-log/session.jsonl`.
- **Server Submission (Opt-in)**:
    1. **Immediate**: `log_hook.py` only POSTs when `AI_LOG_UPLOAD_ENABLED=true`.
    2. **Pre-push**: `python scripts/submit_log.py` should respect the same opt-in policy.
- **Mandatory Manual Rule (for Antigravity)**: Should the automatic hook be unreliable, the Antigravity agent MUST manually execute the following command to force-log the USER's prompt to the server:
    ```powershell
    python scripts/log_hook.py --tool antigravity --prompt "Nội dung prompt của user"
    ```
- **Manual Work**: You **do not** need to manually update bất kỳ file prompt log markdown nào (như `PROMPT_LOG.md`).


- **Data Integrity**: Ensure your environment supports UTF-8 to prevent mangling Vietnamese characters in logs (handled automatically by `log_hook.py`).

## 2. Infrastructure & Setup

Before performing any tasks, ensure the logging infrastructure is active:

1. **One-time Setup**: Run `bash scripts/setup_hooks.sh` to install the git pre-push hook. This ensures logs are submitted to the instructor's server when you push code.
2. **Environment**: Ensure `.env` is configured (copy from `.env.example`).

## 3. Rules for AI Agents

- **PR Safety**: **MUST NOT** create a Pull Request without first ensuring `bash scripts/setup_hooks.sh` has been run.
- **PR Documentation**: Every PR **must** include a clear description with:
  ```markdown
  ## Summary
  <description of changes>

  ## Changes
  - <list of changed files>
  ```
- **Git Hygiene**: **DO NOT** commit `.ai-log/*.jsonl` files. They are for local tracking and automatic submission only; they should remain gitignored.
- **Backend Execution**: Use the `.venv` in `apps/backend/` for backend-related commands to ensure all dependencies and hooks are correctly resolved.

## 4. Configuration Reference

The logging behavior is controlled by:
- **Hook Config**: [.gemini/settings.json](file:///e:/Project-AI-Thuc-Chien/A20-App-057/.gemini/settings.json)
- **Log Hook Script**: [scripts/log_hook.py](file:///e:/Project-AI-Thuc-Chien/A20-App-057/scripts/log_hook.py)
- **Local Logs**: `.ai-log/session.jsonl` (Gitignored)

## 5. Server Submission Rule

The submission rule is enforced by the Git hook installed via `scripts/setup_hooks.sh`:
- **Hook Location**: `.git/hooks/pre-push`
- **Command**: `python scripts/submit_log.py`
- **Behavior**: This script reads `.ai-log/session.jsonl`, packages all entries, and POSTs them to the `AI_LOG_SERVER` defined in your `.env`. If the server is down, the push is **NOT** blocked, but you are responsible for ensuring logs are submitted eventually.

## 6. Dual-Path Sync Consistency

To maintain a reliable audit trail and ensure grading accuracy, the following synchronization rule is mandatory:

- **Local-First Rule**: Any logging activity targeting the remote server (via automated hooks or manual execution) **MUST** be reflected in the local `.ai-log/session.jsonl` file.
- **Ground Truth**: The local `session.jsonl` file serves as the definitive record (Ground Truth) of all AI interactions within this repository.
- **Manual Verification**: If you manually force-log a prompt to the server, you should verify that it successfully appended to the local `.ai-log/session.jsonl` to ensure consistency.
- **Handling Failures**: In the event of a network failure during server submission, the local log MUST still be updated. The `scripts/submit_log.py` script (pre-push) will handle eventual submission of these local entries.

## 7. Universal Logging Rule (Strict)

To ensure 100% audit coverage and grading compliance:

- **No Exceptions (Local Logging)**: The Antigravity agent **MUST** log every single prompt received from the user into local `.ai-log/session.jsonl`, regardless of content/length.
- **Immediate Logging**: Every interaction must be recorded locally. External submission is optional and requires explicit opt-in (`AI_LOG_UPLOAD_ENABLED=true`).
- **Manual Fallback**: If the automatic tool-integrated logging fails or is bypassed for any reason, the agent must manually execute the `log_hook.py` command for that specific prompt.

