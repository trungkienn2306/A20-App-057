# Plan: Configurable agent conversation history limit

## Context

Admin agent and student agent currently inject conversation history through `load_history(limit=20)`, but both routers call `load_history()` without passing a configurable limit. The repo already has conversation-history env variables, but they are either unused or ambiguous (`RECENT_TURNS_KEEP` sounds like user/assistant turn pairs while the implementation limits individual message rows). The intended outcome is to keep current behavior by default while making the injected history window configurable and removing env variables that no longer affect runtime behavior.

Because `apps/ai-worker/.env` contains real secrets/API keys, implementation must preserve secret values and avoid printing them in logs or summaries.

## Recommended approach

Add a new explicit setting:

```env
AGENT_HISTORY_MESSAGE_LIMIT=20
```

This means “number of recent message records injected into the agent prompt.” With the current storage model, 20 messages is roughly 10 user-assistant exchanges. Setting it to `0` should disable injected conversation history because both memory modules already return `[]` when `limit <= 0`.

## Files to modify

1. `apps/ai-worker/src/core/config.py`
   - Add `agent_history_message_limit: int = 20` under the conversation-history section.
   - Remove unused settings that code search shows are not consumed:
     - `conversation_ttl_minutes`
     - `sync_interval_seconds`
     - `compress_threshold`
     - `recent_turns_keep`
     - `max_retries`
     - `query_timeout_seconds`
     - `max_rows`
     - `schema_linker_top_k`
   - Keep `rate_limit_per_minute`, because it is used by `src/core/rate_limiter.py` and `student_agent/router.py`.
   - Keep `agent_durable_memory_enabled` and `agent_checkpointer_backend`, because `src/agents/memory/checkpointer.py` uses them.

2. `apps/ai-worker/src/agents/admin_agent/router.py`
   - Import `get_settings` from `src.core.config`.
   - Pass `limit=get_settings().agent_history_message_limit` into the admin memory `load_history` call around the existing `_load(...)` usage.

3. `apps/ai-worker/src/agents/student_agent/router.py`
   - Reuse the existing `get_settings` import.
   - Pass `limit=get_settings().agent_history_message_limit` into `_mem_load_history(...)`.

4. `apps/ai-worker/src/agents/admin_agent/memory/conversation.py`
   - No functional change required; it already supports `limit` and `limit <= 0`.
   - Optionally adjust the `load_history` docstring to clarify that `limit` is message count, not turn-pair count.

5. `apps/ai-worker/src/agents/student_agent/memory/conversation.py`
   - Same as admin memory: no functional change required except optional docstring clarification.

6. `apps/ai-worker/.env.example`
   - Replace unused conversation-history variables:
     - remove `CONVERSATION_TTL_MINUTES`
     - remove `SYNC_INTERVAL_SECONDS`
     - remove `COMPRESS_THRESHOLD`
     - remove `RECENT_TURNS_KEEP`
   - Add:
     ```env
     # Number of recent messages injected into admin/student agents. Set 0 to disable.
     AGENT_HISTORY_MESSAGE_LIMIT=20
     ```
   - Remove unused pipeline variables from the example if they remain unused after code search:
     - `MAX_RETRIES`
     - `QUERY_TIMEOUT_SECONDS`
     - `MAX_ROWS`
   - Keep `RATE_LIMIT_PER_MINUTE` because it is used.
   - Keep `AGENT_DURABLE_MEMORY_ENABLED` and `AGENT_CHECKPOINTER_BACKEND` because they are used.

7. `apps/ai-worker/.env`
   - Do not expose or rewrite secret values unnecessarily.
   - Remove unused variables:
     - `CONVERSATION_TTL_MINUTES`
     - `SYNC_INTERVAL_SECONDS`
     - `RECENT_TURNS_KEEP`
     - `NEMO_CONFIG_PATH`
   - Add:
     ```env
     AGENT_HISTORY_MESSAGE_LIMIT=20
     ```
   - Leave existing secret-bearing LLM/Langfuse/JWT values unchanged.

## Implementation steps

1. Update `Settings` in `src/core/config.py`.
2. Wire `get_settings().agent_history_message_limit` into admin and student router history loading.
3. Update `.env.example` and `.env` by removing unused variables and adding `AGENT_HISTORY_MESSAGE_LIMIT=20`.
4. Optionally update the two `load_history` docstrings to say the limit is in messages.
5. Run verification commands.

## Verification

Run from `apps/ai-worker/`:

```bash
python -m compileall src
```

Search for removed variables:

```bash
grep -R "CONVERSATION_TTL_MINUTES\|SYNC_INTERVAL_SECONDS\|COMPRESS_THRESHOLD\|RECENT_TURNS_KEEP\|NEMO_CONFIG_PATH" .
```

Expected: no source/config hits after cleanup, except irrelevant caches if present.

Search for new setting:

```bash
grep -R "agent_history_message_limit\|AGENT_HISTORY_MESSAGE_LIMIT" .
```

Expected hits:

- `src/core/config.py`
- `src/agents/admin_agent/router.py`
- `src/agents/student_agent/router.py`
- `.env`
- `.env.example`

If test dependencies are available, run:

```bash
pytest
```

Manual behavior check:

1. Set `AGENT_HISTORY_MESSAGE_LIMIT=0` and restart ai-worker; prior chat history should not be injected.
2. Set `AGENT_HISTORY_MESSAGE_LIMIT=2` and restart; only the last 2 message records should be injected.
3. Restore `AGENT_HISTORY_MESSAGE_LIMIT=20` to preserve current default behavior.
