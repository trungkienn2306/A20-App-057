# Chatbot Tool Cache Implementation Plan

## Requirements Restatement

Apply Redis-backed caching to the four lowest-risk chatbot data paths:

1. Student `get_document_types` result.
2. Student form payload lookup by document type.
3. Student/Admin document type workflow process lookup.
4. Department-name lookup by department IDs used when formatting workflow steps.

The goal is to reduce repeated database reads during admin/student chatbot interactions without caching final LLM answers, without weakening authorization, and without introducing stale user-specific data leaks.

## Current Observations

- Redis is already available in the AI worker via `apps/ai-worker/src/core/redis.py`.
- Conversation history and HITL form state already use Redis, so no new infrastructure is required.
- The safest cache targets are metadata-style reads from `document_types` and `departments`.
- Student-owned or admin operational data should remain uncached for this phase unless a very short TTL is later justified.

## Non-Goals

- Do not cache final chatbot answers.
- Do not cache agent instances or LangGraph checkpoints.
- Do not cache document detail, approval history, or write-action confirmation payloads.
- Do not add a new cache service outside Redis.
- Do not change chatbot API response shapes.

## Proposed Cache Design

### Cache helper

Create `apps/ai-worker/src/core/cache.py` with small Redis wrappers:

- `cache_get_text(key: str) -> str | None`
- `cache_set_text(key: str, value: str, ttl_seconds: int) -> None`
- `cache_get_json(key: str) -> Any | None`
- `cache_set_json(key: str, value: Any, ttl_seconds: int) -> None`
- Optional `cache_delete_patterns(patterns: list[str]) -> None` for later invalidation.

Behavior:

- Redis errors are logged and treated as cache misses.
- Stored JSON uses `ensure_ascii=False`.
- Keys use a `chatbot:*:v1:*` namespace so future schema changes can bust cache by version.

### Configuration

Add settings in `apps/ai-worker/src/core/config.py`:

- `chatbot_cache_enabled: bool = True`
- `chatbot_metadata_cache_ttl_seconds: int = 600`
- `chatbot_department_cache_ttl_seconds: int = 1800`

Use metadata TTL for document type/form/workflow cache and department TTL for department-name lookup.

## Implementation Phases

### Phase 1: Shared cache helper

Files:

- `apps/ai-worker/src/core/cache.py`
- `apps/ai-worker/src/core/config.py`

Steps:

1. Add cache config fields to `Settings`.
2. Implement text/JSON Redis helper functions using `get_redis()`.
3. Ensure helper returns misses when caching is disabled or Redis fails.

Verification:

- Add/extend unit tests for cache helper behavior with fake Redis or monkeypatched Redis.
- Verify JSON round trip preserves Vietnamese text.

### Phase 2: Cache student `get_document_types`

File:

- `apps/ai-worker/src/agents/student_agent/tools/read_tools.py`

Target:

- `get_document_types(limit: int = 20)`.

Key:

```text
chatbot:student:v1:document_types:{safe_limit}
```

Steps:

1. Compute `safe_limit` first.
2. Check text cache before executing SQL.
3. Store final formatted string after successful DB formatting.
4. Do not cache DB error strings.

Verification:

- Unit test: first call hits DB, second call returns cached string.
- Unit test: empty result can be cached because it is valid metadata state.

### Phase 3: Cache form payload by document type

File:

- `apps/ai-worker/src/agents/student_agent/tools/form_tools.py`

Target:

- `load_document_submission_payload(user_id: str, doc_type_id: str)`.

Key:

```text
chatbot:student:v1:form_payload:{doc_type_id}
```

Important safety rule:

- Cache the metadata payload without `user_id`.
- Add `user_id` back only when returning to caller.

Steps:

1. Before SQL lookup, read JSON cache by `doc_type_id`.
2. If cache hit has `action == "show_form"`, return `{**cached_payload, "user_id": user_id}`.
3. After successful DB lookup and validation, cache payload without `user_id`.
4. Do not cache error payloads for missing/inactive/not-allowed document types in this phase.

Verification:

- Unit test: cached payload for user A does not leak user A into user B response.
- Unit test: inactive or missing type is not cached.

### Phase 4: Cache document type workflow process

Files:

- `apps/ai-worker/src/agents/student_agent/tools/read_tools.py`
- `apps/ai-worker/src/agents/admin_agent/tools/read_tools.py`

Targets:

- `get_document_type_process(doc_type_id: str)` in both agents.

Key:

```text
chatbot:common:v1:doc_type_process:{doc_type_id}
```

Steps:

1. Check text cache before DB query.
2. Store formatted workflow string after successful formatting.
3. Use the same key namespace for admin and student because this is public metadata.
4. Do not cache tool-step error strings.

Verification:

- Unit test for cache hit skips DB.
- Unit test verifies admin/student functions can share cached workflow output.

### Phase 5: Cache department names by ID set

Files:

- `apps/ai-worker/src/agents/student_agent/tools/read_tools.py`
- `apps/ai-worker/src/agents/admin_agent/tools/read_tools.py`

Targets:

- `_fetch_departments_by_ids(dept_ids: list[str])` in both files.

Key:

```text
chatbot:common:v1:departments:{sha256(sorted_unique_ids)}
```

Steps:

1. Normalize input to sorted unique string IDs.
2. Hash the joined IDs to avoid long Redis keys.
3. Check JSON cache before DB query.
4. Store `{dept_id: dept_name}` map after successful DB query.
5. Return `{}` directly for empty input.

Verification:

- Unit test: input order does not change cache key.
- Unit test: Vietnamese department names round-trip through JSON cache.

### Phase 6: Optional write-tool invalidation

Files:

- `apps/ai-worker/src/agents/admin_agent/tools/write_tools.py`

This phase can be included now or deferred because TTLs are short.

Recommended invalidation points:

- After `create_document_type`, `update_document_type`, `configure_workflow`:
  - delete `chatbot:student:v1:document_types:*`
  - delete `chatbot:student:v1:form_payload:*`
  - delete `chatbot:common:v1:doc_type_process:*`
- After `create_department`, `update_department`:
  - delete `chatbot:common:v1:departments:*`
  - delete `chatbot:common:v1:doc_type_process:*`

Risk:

- Redis `SCAN` pattern invalidation is slightly more code and should be best-effort only.

Recommendation:

- Implement TTL-only first unless product requires immediate freshness after admin changes.

## Test Plan

Run from `apps/ai-worker/`:

```bash
source .venv/bin/activate
pytest tests/unit
```

Add focused tests if existing test structure allows:

- `tests/unit/core/test_cache.py`
- `tests/unit/student_agent/test_tool_cache.py`
- `tests/unit/admin_agent/test_tool_cache.py`

Minimum behavioral checks:

1. Cache miss executes DB path and stores value.
2. Cache hit returns stored value without DB path.
3. Redis failure falls back to DB path.
4. Form payload cache does not leak `user_id`.
5. Error strings are not cached.

## Risks and Mitigations

| Risk | Level | Mitigation |
|---|---|---|
| Stale document type/workflow metadata after admin updates | Medium | Short TTL; optional write-tool invalidation |
| Cross-user leakage from form payload cache | High | Never cache `user_id`; add it only on return |
| Redis outage causing chatbot failure | Medium | Fail open as cache miss |
| Caching tool error text hides recovery | Medium | Cache only successful formatted outputs |
| Duplicate cache logic in admin/student read tools | Low | Start simple; extract shared helper later only if repetition grows |

## Estimated Complexity

Medium-low.

- Cache helper/config: 1-2 hours.
- Four cache integrations: 2-4 hours.
- Tests: 2-3 hours.
- Total: 5-9 hours.

## Recommended Implementation Order

1. Add `core/cache.py` and config.
2. Add tests for helper.
3. Cache student `get_document_types`.
4. Cache form payload safely without `user_id`.
5. Cache workflow process in student/admin tools.
6. Cache department lookup in student/admin tools.
7. Run unit tests.
8. Manually test student chatbot direct form request and admin/student workflow query.

## Approval Needed

Proceed with this plan only after explicit confirmation.
