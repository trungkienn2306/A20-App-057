# WebSocket Security Gap Note (Admin Chat)

## Status
- Current status: **Known gap, deferred fix**
- Decision: **Document now, implement later**

## Gap 1: Query-token auth is still accepted
Current admin WS endpoint still accepts JWT via URL query string (`?token=...`) as a deprecated fallback.

### Why this is a security gap
Tokens in URL can be leaked through:
- access logs / reverse proxy logs
- browser history
- monitoring / tracing systems
- copied URLs during debugging

### Target hardening
- Remove `?token` auth path completely.
- Accept auth only via first WS message (`{"type":"auth","token":"..."}`) or a safer gateway-managed mechanism.

## Gap 2: WS message size limit is weaker than REST
REST validates message length, but WS path currently has weaker/implicit bounds.

### Why this is a security gap
Large payloads can increase compute cost and degrade availability.

### Target hardening
- Enforce explicit WS max message length (same policy as REST).
- Return clear error and close policy for repeated violations.

## Suggested follow-up tasks
1. Remove query-token support from admin/student WS routers.
2. Add WS message length guard.
3. Add regression tests for:
   - reject query-token auth
   - require first-message auth
   - reject oversized WS message

## Note
This file is a tracking note only; no implementation in this step.
