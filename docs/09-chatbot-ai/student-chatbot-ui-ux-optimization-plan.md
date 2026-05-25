# Student Chatbot UI/UX Optimization Plan

## Scope

Plan này tập trung triển khai 3 hướng tối ưu UI/UX cho student chatbot:

1. Guided chat flow với quick actions.
2. Form-first UX với form card trong chat.
3. Status/error transparency để trạng thái và lỗi rõ ràng hơn.

Mục tiêu là biến student chatbot từ giao diện chat tự do thành assistant có hướng dẫn, giúp sinh viên hoàn thành tác vụ học vụ nhanh hơn và ít lỗi hơn.

## Goals

- Sinh viên vào chatbot thấy ngay các hành động phổ biến.
- Luồng nộp đơn bắt đầu từ chọn loại đơn thay vì phải tự gõ prompt.
- Form hiển thị như một tác vụ chính trong chat, có validation và CTA rõ ràng.
- Submit thành công có confirmation rõ ràng.
- Lỗi network, rate limit, timeout, form submit fail đều có thông điệp dễ hiểu và hành động phục hồi.
- Không tạo duplicate hồ sơ khi retry.

## Non-goals

- Không thay đổi database schema trong MVP.
- Không thêm chức năng lưu nháp nếu backend chưa hỗ trợ.
- Không refactor toàn bộ chatbot architecture nếu chưa cần.
- Không thay đổi luồng submit e-form hiện tại ngoài các chỉnh sửa cần thiết cho UI/UX.

## Current Touchpoints

| Area | File | Notes |
|---|---|---|
| Chatbot page | `apps/frontend/src/app/student/chatbot/page.tsx` | Tạo session chatbot cho student. |
| Chat UI | `apps/frontend/src/app/student/chatbot/_components/ChatWindow.tsx` | Render messages, input, form pending/submitting states. |
| Chat hook | `apps/frontend/src/app/student/chatbot/_components/useStudentChat.ts` | Quản lý WebSocket, streaming, form action, submit state. |
| Inline form | `apps/frontend/src/app/student/chatbot/_components/FormWidget.tsx` | Render schema form và submit e-form. |
| Document type service | `apps/frontend/src/services/documentTypes.ts` | Có thể dùng để lấy danh sách loại đơn. |
| Document submit service | `apps/frontend/src/services/documents.ts` | Có `submitEForm()` cho e-form submission. |
| AI worker WebSocket | `apps/ai-worker/src/agents/student_agent/router.py` | Emit `stream`, `form_action`, `done`, `error`. |
| Student agent tools | `apps/ai-worker/src/agents/student_agent/tools/read_tools.py`, `apps/ai-worker/src/agents/student_agent/tools/form_tools.py` | Hỗ trợ đọc hồ sơ, loại đơn, quy trình và request form. |

## Proposed UX Flow

```text
Student opens chatbot
→ Sees greeting + quick actions
→ Clicks “Nộp đơn mới”
→ Sees document type picker
→ Selects document type
→ Chatbot opens inline form card
→ Student fills form
→ Submit
→ Success card with document reference/link
```

For non-form questions:

```text
Student opens chatbot
→ Clicks “Tra cứu hồ sơ của tôi” or types a question
→ Chatbot streams response
→ Status panel explains current state
→ Recoverable errors show retry/help actions
```

## Phase 1 — Guided Chat Flow / Quick Actions

### Objective

Hiển thị các hành động phổ biến ngay khi sinh viên mở chatbot để giảm việc phải tự nghĩ prompt.

### Quick Actions

| Action | Behavior |
|---|---|
| Tra cứu hồ sơ của tôi | Gửi message: “Liệt kê các hồ sơ gần đây của tôi”. |
| Nộp đơn mới | Mở document type picker trong chat. |
| Xem các loại đơn | Gửi message: “Cho tôi xem các loại hồ sơ đang mở”. |
| Xem quy trình xử lý | Gửi message: “Tôi muốn xem quy trình xử lý của một loại hồ sơ”. |

### Implementation

#### 1. Add `QuickActions` component

Create:

```text
apps/frontend/src/app/student/chatbot/_components/QuickActions.tsx
```

Responsibilities:

- Render 3-4 action chips/cards.
- Accept callbacks from parent.
- Disable actions while chatbot is sending, streaming, form pending, or submitting.
- Keep layout responsive for mobile.

Suggested props:

```ts
type QuickActionsProps = {
  disabled?: boolean
  onSendPrompt: (message: string) => void
  onStartNewForm: () => void
}
```

#### 2. Mount quick actions in `ChatWindow`

Update:

```text
apps/frontend/src/app/student/chatbot/_components/ChatWindow.tsx
```

Render quick actions when:

- `messages.length === 0`
- chat state is idle
- no pending form is active

Also render a smaller quick action group after recoverable errors if useful.

#### 3. Reuse existing send path

Update:

```text
apps/frontend/src/app/student/chatbot/_components/useStudentChat.ts
```

Ensure quick actions call the same `sendMessage()` path as manually typed messages.

### Verification

```bash
cd apps/frontend
npm test
npm run type-check
```

Manual checks:

- Open `/student/chatbot`.
- Quick actions appear in empty state.
- “Tra cứu hồ sơ của tôi” sends the expected message.
- “Nộp đơn mới” opens the document type picker.
- Actions are disabled while streaming/submitting.

## Phase 2 — Form-first UX in Chat

### Objective

Make form submission the primary guided task in the chat, not a secondary text-based interaction.

### Implementation

#### 1. Add `DocumentTypePickerCard`

Create:

```text
apps/frontend/src/app/student/chatbot/_components/DocumentTypePickerCard.tsx
```

Responsibilities:

- Fetch document types via `fetchDocumentTypes()`.
- Show active/e-form-capable document types when the data supports filtering.
- Show loading, empty, and error states.
- Allow simple search/filter by document type name.
- Show useful metadata when available:
  - name
  - description
  - SLA
  - number of fields
  - required field count

Suggested behavior:

```text
Click “Nộp đơn mới”
→ Show DocumentTypePickerCard
→ User selects a document type
→ Send a clear form request message to the agent
```

Suggested prompt sent after selection:

```text
Tôi muốn nộp [Tên loại đơn] với document_type_id = [id]. Vui lòng mở biểu mẫu tương ứng.
```

#### 2. Optional WebSocket protocol improvement

If prompt-based form opening is unreliable, add a structured WebSocket message:

```json
{
  "type": "request_form",
  "document_type_id": "..."
}
```

Potential backend touchpoint:

```text
apps/ai-worker/src/agents/student_agent/router.py
```

This should be treated as a follow-up enhancement, not required for the first UI MVP.

#### 3. Upgrade `FormWidget` to a stronger form card

Update:

```text
apps/frontend/src/app/student/chatbot/_components/FormWidget.tsx
```

or extract:

```text
apps/frontend/src/app/student/chatbot/_components/InlineFormCard.tsx
```

Desired card structure:

| Section | Content |
|---|---|
| Header | Document type name and “Đang điền biểu mẫu”. |
| Metadata | Required field count, total field count, SLA if available. |
| Body | Current form fields. |
| Validation summary | List of required/malformed fields after submit attempt. |
| Actions | “Nộp đơn”, “Chọn loại đơn khác”, “Hủy”. |
| Submit state | Disable submit button and show “Đang nộp...”. |

Do not add “Lưu nháp” unless backend supports draft persistence.

#### 4. Add success card after e-form submit

Update:

```text
apps/frontend/src/app/student/chatbot/_components/useStudentChat.ts
apps/frontend/src/app/student/chatbot/_components/ChatWindow.tsx
```

After `submitEForm()` succeeds:

- Store returned document ID/status if available.
- Clear pending form.
- Send `form_result` back to the agent as currently required.
- Render a confirmation card immediately.

Suggested success card content:

```text
Nộp đơn thành công
Mã hồ sơ: [document id]
Trạng thái: [status]
[Xem hồ sơ của tôi]
```

If there is no document detail route, link to:

```text
/student/documents
```

### Verification

```bash
cd apps/frontend
npm test
npm run type-check
npm run test:e2e -- 08-student-chatbot.spec.ts
```

Manual checks:

- Click “Nộp đơn mới”.
- Document type picker loads correctly.
- Select a document type.
- Inline form card appears.
- Submit with missing required fields shows validation summary.
- Submit with valid data shows success card.
- Form submit failure keeps form data and lets user retry manually.

## Phase 3 — Status and Error Transparency

### Objective

Make chatbot state understandable and recoverable. Avoid generic messages like “Có lỗi xảy ra” when the UI can provide better guidance.

### Implementation

#### 1. Introduce structured client-side error model

Update:

```text
apps/frontend/src/app/student/chatbot/_components/useStudentChat.ts
```

Replace or wrap `error: string | null` with a structured model:

```ts
type ChatError = {
  message: string
  code?: string
  source: 'network' | 'auth' | 'rate_limit' | 'form' | 'agent' | 'unknown'
  retryable: boolean
}
```

Status examples:

| State | User-facing text |
|---|---|
| Connecting | Đang kết nối chatbot... |
| Sending | Đang gửi yêu cầu... |
| Streaming | Chatbot đang trả lời... |
| Form pending | Vui lòng hoàn tất biểu mẫu. |
| Submitting | Đang nộp hồ sơ... |
| Success | Nộp hồ sơ thành công. |
| Reconnecting | Mất kết nối, đang thử kết nối lại... |
| Rate limited | Bạn gửi yêu cầu quá nhanh, vui lòng thử lại sau. |
| Timeout | Chatbot phản hồi quá lâu, bạn có thể gửi lại yêu cầu. |
| Form error | Chưa thể nộp biểu mẫu, vui lòng kiểm tra lại thông tin. |

#### 2. Add `ChatStatusPanel`

Create:

```text
apps/frontend/src/app/student/chatbot/_components/ChatStatusPanel.tsx
```

Responsibilities:

- Show current connection/processing/form/submission state.
- Show errors with friendly messages.
- Provide recovery actions when safe.

Recovery action matrix:

| Error | UI Action |
|---|---|
| Network disconnected | “Thử kết nối lại”. |
| Timeout | “Gửi lại câu gần nhất”. |
| Rate limit | Disable input temporarily; show wait message. |
| Auth expired | “Đăng nhập lại”. |
| Form submit fail | Keep form and allow manual submit again. |
| Form expired | “Mở lại biểu mẫu”. |

#### 3. Add retry support safely

Update:

```text
apps/frontend/src/app/student/chatbot/_components/useStudentChat.ts
```

Expose:

```ts
retryLastMessage(): void
reconnectNow(): void
```

Rules:

- Save last user text message after send.
- Only allow retry when chat state is idle or recoverable error state.
- Do not auto-retry form submission.
- Disable retry while streaming/submitting.
- Avoid duplicate assistant placeholder messages when retrying.

#### 4. Optional AI-worker error metadata

Update if needed:

```text
apps/ai-worker/src/agents/student_agent/router.py
```

Current error payload can remain compatible, but add optional fields:

```json
{
  "type": "error",
  "detail": "Bạn gửi yêu cầu quá nhanh, vui lòng thử lại sau.",
  "code": "RATE_LIMITED",
  "retryable": true,
  "suggested_actions": ["wait", "retry"]
}
```

Suggested error codes:

| Code | Meaning |
|---|---|
| `AUTH_INVALID` | Invalid or expired auth. |
| `RATE_LIMITED` | User is sending too many requests. |
| `PIPELINE_BUSY` | Agent pipeline is busy. |
| `PIPELINE_TIMEOUT` | Agent response timed out. |
| `FORM_EXPIRED` | HITL form action expired. |
| `EMPTY_MESSAGE` | Empty message submitted. |
| `UNKNOWN_ERROR` | Fallback error. |

Frontend must still support old payloads that only contain `detail`.

### Verification

Frontend:

```bash
cd apps/frontend
npm test
npm run type-check
```

AI worker, if touched:

```bash
cd apps/ai-worker
source .venv/bin/activate
pytest tests/unit/student_agent/
```

Manual checks:

- Stop/restart ai-worker and verify reconnect messaging.
- Simulate rate limit and verify friendly message.
- Simulate timeout and verify retry action.
- Fail form submit and verify form data is preserved.
- Confirm retry does not duplicate e-form submissions.

## Testing Plan

| Test Type | Location | Coverage |
|---|---|---|
| Unit hook tests | `apps/frontend/src/app/student/chatbot/_components/useStudentChat.test.tsx` | WebSocket state, error model, retry, form action, submit success/fail. |
| Component tests | `apps/frontend/src/app/student/chatbot/_components/*.test.tsx` | Quick actions, document type picker, status panel, form validation UI. |
| E2E tests | `apps/frontend/e2e/08-student-chatbot.spec.ts` | Guided flow, form flow, success state, recoverable errors. |
| AI-worker tests | `apps/ai-worker/tests/unit/student_agent/` | Error metadata and form action metadata if protocol changes. |

Minimum commands before marking complete:

```bash
cd apps/frontend
npm run type-check
npm test
npm run test:e2e -- 08-student-chatbot.spec.ts
```

If ai-worker changes are included:

```bash
cd apps/ai-worker
source .venv/bin/activate
pytest tests/unit/student_agent/
```

## Implementation Order

| Priority | Work Item | Reason |
|---|---|---|
| 1 | Add quick actions in empty state | High UX value, low implementation risk. |
| 2 | Add document type picker for “Nộp đơn mới” | Makes the main student task guided. |
| 3 | Upgrade form card UX | Improves task completion and reduces form mistakes. |
| 4 | Add success card after submit | Gives immediate confirmation. |
| 5 | Add structured status/error panel | Makes failures understandable and recoverable. |
| 6 | Add ai-worker error metadata | Improves frontend classification without text parsing. |
| 7 | Add/expand E2E and accessibility checks | Stabilizes release quality. |

## Risks and Mitigations

| Risk | Level | Mitigation |
|---|---|---|
| Agent does not open form after document type selection | Medium | Send prompt with both document type name and ID; if unreliable, add structured `request_form` WS message. |
| Duplicate document submission on retry | High | Never auto-retry form submit; disable submit while submitting; retry only by explicit user action. |
| Error classification depends on text parsing | Medium | Add optional `code` and `retryable` metadata from ai-worker; keep frontend fallback. |
| Form schema fields vary by document type | Medium | Reuse existing `FormWidget`/field rendering logic; add tests for required fields and file upload fields. |
| Chat UI becomes cluttered | Low | Show quick actions only in empty/error/idle states; keep form card focused. |
| Technical error details leak to users | Medium | Show user-friendly messages in UI; log technical detail server-side/dev-only. |

## Definition of Done

- [ ] Student chatbot empty state shows clear quick actions.
- [ ] “Nộp đơn mới” opens a document type picker.
- [ ] Selecting a document type can open the corresponding inline form.
- [ ] Inline form card has clear title, validation, submit state, and cancel/change-type actions.
- [ ] Successful submission shows a confirmation card with document reference or documents link.
- [ ] Network, rate limit, timeout, auth, and form submit errors show friendly messages.
- [ ] Recoverable errors provide safe recovery actions.
- [ ] Form submission is never auto-retried.
- [ ] Frontend unit tests pass.
- [ ] Frontend type-check passes.
- [ ] Student chatbot E2E flow passes.
- [ ] AI-worker tests pass if protocol changes are made.
