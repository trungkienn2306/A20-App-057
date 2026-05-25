# Langfuse Tracing Plan for Student/Admin Agents

## Context

| Item | Current state |
|---|---|
| Langfuse UI | Self-hosted Docker at `http://localhost:3001` |
| Target agents | `apps/ai-worker/src/agents/student_agent` and `apps/ai-worker/src/agents/admin_agent` |
| Deprecated scope | The legacy `apps/ai-worker/src/agents/chatbot` agent will be removed from the active chatbot path |
| Desired result | Student/admin agent runs show LangChain/LangGraph reasoning steps, LLM calls, and tool calls in Langfuse traces |
| Verification method | Use `langfuse-cli` to query Langfuse traces, not only visual UI inspection |

## Problem Analysis

| Finding | Evidence | Impact |
|---|---|---|
| Legacy chatbot has custom tracing | `apps/ai-worker/src/agents/chatbot/observability.py` wraps pipeline/node/LLM calls manually | Trace coverage is limited to the old chatbot pipeline |
| Student/admin agents are LangChain agents | `student_agent/agent.py` and `admin_agent/agent.py` call `create_agent(...)` and `agent.ainvoke(...)` | Langfuse should be attached through LangChain/LangGraph integration |
| Invoke configs do not include tracing callbacks | `_build_invoke_config(...)` only returns `recursion_limit` and `configurable.thread_id` | LangChain execution is invisible to Langfuse |
| Runtime configuration can silently disable tracing | `langfuse_public_key` defaults to empty and host defaults to cloud | Local Docker Langfuse requires explicit `.env` keys and host |
| Existing tests may be stale | `tests/unit/chatbot/test_observability.py` mocks APIs not matching the current tracer implementation | Removing legacy chatbot needs test cleanup/update |

## Target Architecture

| Layer | Decision |
|---|---|
| Primary tracing mechanism | Langfuse LangChain callback handler for LangChain/LangGraph agent execution |
| App-level tracing | Add a small shared helper to attach trace metadata/tags and optionally wrap router-level operations |
| Trace naming | Use distinct names: `student_agent.run`, `student_agent.resume`, `admin_agent.run`, `admin_agent.resume`, `staff_agent.run`, `staff_agent.resume` |
| Trace metadata | Include `agent_type`, `user_id`, `session_id`, `role`, `dept_id` when available |
| Sensitive data policy | Do not trace JWTs, API keys, full auth payloads, or unrestricted database result dumps |
| Legacy chatbot | Remove active routing/imports/tests for `apps/ai-worker/src/agents/chatbot` after student/admin tracing is verified |

## Implementation Plan

### Phase 1 — Prepare Langfuse Configuration

| Step | Action | Output |
|---|---|---|
| 1.1 | Confirm `apps/ai-worker/.env` has `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and `LANGFUSE_HOST=http://localhost:3001` | ai-worker can send events to local Langfuse |
| 1.2 | Confirm installed SDK supports LangChain callback integration; upgrade only if necessary | Dependency set supports tracing integration |
| 1.3 | Document required local verification env vars for `langfuse-cli` | Repeatable CLI verification |

### Phase 2 — Add Shared Agent Observability Helper

| Step | Action | Output |
|---|---|---|
| 2.1 | Create a shared helper for Langfuse callback creation and config enrichment | Single source of tracing setup |
| 2.2 | Helper should no-op when keys are missing or SDK import fails | No local-dev breakage |
| 2.3 | Helper should add callbacks, run names, tags, and metadata into LangChain invoke config | Agent executions become traceable |

Suggested helper responsibilities:

| Function | Responsibility |
|---|---|
| `get_langfuse_callback_handler()` | Lazily create Langfuse LangChain callback handler when configured |
| `build_traced_invoke_config(...)` | Merge recursion limit, thread id, callbacks, metadata, and tags |
| `flush_langfuse()` | Flush pending events in tests/shutdown paths if needed |

### Phase 3 — Instrument `student_agent`

| Step | Action | File |
|---|---|---|
| 3.1 | Replace `_build_invoke_config(...)` with traced config builder or enrich its return value | `apps/ai-worker/src/agents/student_agent/agent.py` |
| 3.2 | Add trace metadata to `run_agent(...)`: `agent_type=student_agent`, `user_id`, `session_id` | `student_agent/agent.py` |
| 3.3 | Add trace metadata to `resume_agent(...)`: include `approved` state as metadata only, not sensitive payload | `student_agent/agent.py` |
| 3.4 | Ensure direct form request path has a lightweight trace/span because it bypasses `agent.ainvoke(...)` | `student_agent/router.py` |

Expected student traces:

| Trace | Expected observations |
|---|---|
| `student_agent.run` | User message, model call, tool calls such as `get_my_documents`, `get_document_types`, `request_document_submission` |
| `student_agent.resume` | Resume decision and final model answer after form submit/cancel |
| `student_agent.direct_form_request` | Direct form detection and schema hydration path when no LangChain run occurs |

### Phase 4 — Instrument `admin_agent`

| Step | Action | File |
|---|---|---|
| 4.1 | Replace/enrich `_build_invoke_config(...)` with traced config builder | `apps/ai-worker/src/agents/admin_agent/agent.py` |
| 4.2 | Add role-aware trace names: `admin_agent.run` or `staff_agent.run` | `admin_agent/agent.py` |
| 4.3 | Add metadata: `agent_type`, `role`, `user_id`, `dept_id`, `session_id` | `admin_agent/agent.py` |
| 4.4 | Add resume trace metadata for approve/reject write-action flow | `admin_agent/agent.py` |

Expected admin/staff traces:

| Trace | Expected observations |
|---|---|
| `admin_agent.run` | LLM call, SQL toolkit calls, write-tool interrupt when applicable |
| `staff_agent.run` | LLM call, guarded SQL toolkit calls, row-filtered queries |
| `admin_agent.resume` / `staff_agent.resume` | HITL approval/rejection and final model response |

### Phase 5 — Remove Legacy `chatbot` Agent from Active Path

| Step | Action | Notes |
|---|---|---|
| 5.1 | Remove router registration for `src.agents.chatbot.router` | Keep API surface only if explicitly still needed; otherwise delete active route |
| 5.2 | Delete or quarantine legacy `apps/ai-worker/src/agents/chatbot` code | Avoid two chatbot implementations competing |
| 5.3 | Remove/update chatbot-specific tests | Especially stale `test_observability.py` |
| 5.4 | Update docs that still refer to legacy chatbot pipeline | Point docs to student/admin agents and Langfuse CLI verification |

## Verification Plan with `langfuse-cli`

### CLI Environment

Run from a shell with local Langfuse keys (required by `langfuse-cli` for Basic Auth):

```bash
export LANGFUSE_PUBLIC_KEY=pk-lf-...
export LANGFUSE_SECRET_KEY=sk-lf-...
export LANGFUSE_HOST=http://localhost:3001
```

If you do not export these, the CLI fails with auth errors (for example: `Missing --username for basic auth`).

Optional equivalent explicit flags:

```bash
npx --yes langfuse-cli --public-key "$LANGFUSE_PUBLIC_KEY" \
  --secret-key "$LANGFUSE_SECRET_KEY" \
  --host "$LANGFUSE_HOST" api traces list --limit 1
```

### Discover Available API Commands

```bash
npx --yes langfuse-cli --help
npx --yes langfuse-cli api --help
npx --yes langfuse-cli api __schema --json
npx --yes langfuse-cli api traces --help
npx --yes langfuse-cli api observations list --help
```

### Generate Test Traces

| Scenario | Trigger | Expected trace name |
|---|---|---|
| Student asks for own documents | Call `/api/v1/student-chat/message` with a student JWT | `student_agent.run` |
| Student requests form | Ask to submit a document type | `student_agent.run` or `student_agent.direct_form_request` |
| Student resumes form flow | Submit/cancel form result | `student_agent.resume` |
| Admin asks database question | Call `/api/v1/admin-chat/message` with admin JWT | `admin_agent.run` |
| Staff asks scoped question | Call `/api/v1/admin-chat/message` with staff JWT | `staff_agent.run` |
| Admin write action | Ask to create/update a department/document type | `admin_agent.run`, then `admin_agent.resume` |

### Query Traces

Concrete command sequence validated against `langfuse-cli` v3.0.1:

```bash
# 1) List recent traces
npx --yes langfuse-cli api traces list --limit 20 --json

# 2) Filter by expected run names
npx --yes langfuse-cli api traces list --name student_agent.run --limit 10 --json
npx --yes langfuse-cli api traces list --name student_agent.resume --limit 10 --json
npx --yes langfuse-cli api traces list --name admin_agent.run --limit 10 --json
npx --yes langfuse-cli api traces list --name admin_agent.resume --limit 10 --json
npx --yes langfuse-cli api traces list --name staff_agent.run --limit 10 --json
npx --yes langfuse-cli api traces list --name staff_agent.resume --limit 10 --json

# 3) Inspect one trace in detail (replace <trace-id>)
npx --yes langfuse-cli api traces get <trace-id> --fields core,io,observations,metrics --json

# 4) Inspect nested observations for that trace
npx --yes langfuse-cli api observations list --trace-id <trace-id> --limit 100 --fields basic,io,metadata,model,usage,metrics --json
```

Notes from verification:

| Command | Result |
|---|---|
| `npx --yes langfuse-cli api traces --help` | Works; available actions include `list` and `get` |
| `npx --yes langfuse-cli api traces list --name ...` | Works when auth env vars are set |
| `npx --yes langfuse-cli api traces list --name ... --curl` | Works and previews request URL |
| `npx --yes langfuse-cli api __schema` | Works; reports CLI/schema metadata |

### Acceptance Criteria

| Criterion | Pass condition |
|---|---|
| Student run trace exists | `langfuse-cli` returns at least one recent `student_agent.run` trace |
| Admin/staff run trace exists | `langfuse-cli` returns at least one recent `admin_agent.run` or `staff_agent.run` trace |
| Nested observations exist | Trace detail includes LLM generation and tool/span observations |
| Session grouping works | Trace includes `session_id` matching the API request session |
| User attribution works | Trace includes the authenticated `user_id` |
| No sensitive leakage | CLI output does not include JWTs, secrets, or full unrestricted DB dumps |
| Legacy chatbot inactive | No active app route depends on `apps/ai-worker/src/agents/chatbot` |

## Test Plan

| Test type | Command | Purpose |
|---|---|---|
| Unit tests | `pytest tests/unit -q` from `apps/ai-worker` | Validate config builder and no-op behavior |
| Integration smoke | API call against local ai-worker | Generate real traces |
| Langfuse CLI verification | `npx langfuse-cli api ...` | Confirm traces arrived in local Langfuse |
| Security check | Inspect trace payloads via CLI | Ensure sensitive data is excluded |

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Langfuse SDK v2/v3 API mismatch | Fetch current docs before implementation and pin compatible imports in tests |
| Callback handler import path differs by SDK version | Encapsulate import in helper and fail closed to no-op with warning |
| Direct form path bypasses LangChain | Add explicit app-level observation for that path |
| Removing legacy chatbot breaks registered routes | Remove imports/routes deliberately and run app startup tests |
| Trace payload leaks sensitive data | Whitelist metadata fields and avoid tracing auth headers/JWTs/raw credentials |

## Done Definition

| Item | Required |
|---|---|
| Student/admin agents instrumented | Yes |
| Legacy chatbot removed from active path | Yes |
| Tests updated | Yes |
| Langfuse CLI verification documented and executed | Yes |
| Recent traces visible via CLI | Yes |
