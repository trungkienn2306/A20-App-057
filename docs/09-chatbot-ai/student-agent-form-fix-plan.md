# Plan Fix: Student Agent hiển thị sai biểu mẫu

## 1. Requirements Restatement

Student agent hiện đang mở biểu mẫu sai/rỗng sau khi sinh viên xác nhận muốn nộp đơn khiếu nại điểm thi.

Mục tiêu fix:

- Khi user hỏi vấn đề như `em bị sai điểm thi, cần làm gì`, agent vẫn trả lời hướng dẫn và hỏi xác nhận trước khi mở form.
- Khi user xác nhận `có`, agent phải mở đúng biểu mẫu tương ứng với loại hồ sơ thật trong `document_types`.
- Frontend không được nhận `show_form` payload thiếu `doc_type_name` hoặc `form_schema`.
- Nếu không resolve được loại hồ sơ, backend phải trả thông báo lỗi/hỏi lại rõ ràng thay vì hiển thị form rỗng.

## 2. Evidence từ Langfuse CLI

Hai trace mới nhất của `student_agent.run` cho cùng session:

| Trace | Input | Output / Tool call | Nhận xét |
|---|---|---|---|
| `77f15564fef4fc05908eb91c8c59a39c` | `em bị sai điểm thi, cần làm gì` | Agent hỏi user có muốn mở biểu mẫu khiếu nại điểm thi không | Đúng hành vi: không mở form ngay, hỏi xác nhận trước |
| `25c6c1a85ba74506bed3a707a2536606` | `có` | Tool call `request_document_submission({"doc_type_id": "khiếu nại điểm thi"})` | Sai: `doc_type_id` là tên tự nhiên, không phải ID thật |

Frontend screenshot cho thấy widget form có:

- Tiêu đề biểu mẫu trống.
- Message: `Biểu mẫu này không yêu cầu thông tin bổ sung.`
- Điều này khớp với payload dạng:

```json
{
  "action": "show_form",
  "doc_type_id": "khiếu nại điểm thi",
  "doc_type_name": "",
  "form_schema": {}
}
```

## 3. Root Cause

Root cause chính: agent không có/không dùng ID thật của `document_types` khi gọi tool mở form.

Chi tiết theo code path:

1. `apps/ai-worker/src/agents/student_agent/prompts/system.py`
   - Prompt yêu cầu dùng `doc_type_id`, nhưng chưa đủ chặt để bắt model chỉ dùng ID thật từ lookup tools.

2. `apps/ai-worker/src/agents/student_agent/tools/read_tools.py`
   - `get_document_type_process_by_name()` tìm đúng loại hồ sơ theo tên gần đúng.
   - Nhưng output hiện chỉ nhấn mạnh tên/quy trình, không expose rõ `id` để model dùng trong `request_document_submission`.

3. `apps/ai-worker/src/agents/student_agent/tools/form_tools.py`
   - `load_document_submission_payload()` chỉ query:

   ```sql
   WHERE id = :doc_type_id
   ```

   - Khi nhận `doc_type_id = "khiếu nại điểm thi"`, DB không match ID thật.

4. `apps/ai-worker/src/agents/student_agent/agent.py`
   - `_extract_form_payload()` fallback từ HITL interrupt tạo payload tối thiểu với `form_schema: {}` nếu tool chưa chạy hoặc chưa có output đầy đủ.

5. `apps/ai-worker/src/agents/student_agent/router.py`
   - `_hydrate_form_payload()` chỉ hydrate tốt khi `doc_type_id` là ID thật.
   - Với natural-language name, hydration không đủ mạnh để resolve lại theo tên.

## 4. Files cần thay đổi

| File | Mục đích |
|---|---|
| `apps/ai-worker/src/agents/student_agent/tools/read_tools.py` | Trả kèm `document_types.id` trong lookup theo tên/quy trình |
| `apps/ai-worker/src/agents/student_agent/tools/form_tools.py` | Cân nhắc helper resolve form payload theo ID hoặc tên gần đúng |
| `apps/ai-worker/src/agents/student_agent/router.py` | Harden `_hydrate_form_payload()` để không trả form rỗng |
| `apps/ai-worker/src/agents/student_agent/prompts/system.py` | Siết tool contract: `doc_type_id` phải là ID thật |
| `apps/ai-worker/tests/...` | Thêm regression tests cho luồng này |

## 5. Implementation Plan

### Phase 1: Viết regression tests trước

Mục tiêu: tái hiện bug hiện tại bằng tests.

Tests đề xuất:

1. `read_tools` test
   - Given document type `Khiếu nại điểm thi` có ID thật.
   - When gọi `get_document_type_process_by_name("khiếu nại điểm thi")`.
   - Then output phải chứa `Mã loại hồ sơ: <id>` hoặc format tương đương rõ ràng.

2. `router` hydration test
   - Given payload:

   ```python
   {
       "action": "show_form",
       "doc_type_id": "khiếu nại điểm thi",
       "doc_type_name": "",
       "form_schema": {},
   }
   ```

   - When `_hydrate_form_payload(payload, user_id)` chạy.
   - Then trả về payload có ID thật, `doc_type_name`, `form_schema` từ DB.

3. Unknown document type test
   - Given natural-language `doc_type_id` không match loại hồ sơ nào.
   - Then không trả form rỗng; trả lỗi/hỏi lại rõ ràng.

### Phase 2: Expose document type ID trong lookup tools

Sửa `get_document_type_process_by_name()` để output có ID rõ ràng.

Format đề xuất:

```text
Loại hồ sơ phù hợp: Khiếu nại điểm thi
Mã loại hồ sơ: <uuid>
Quy trình xét duyệt: Khiếu nại điểm thi
...
```

Nếu có nhiều match, mỗi match nên hiển thị `name (mã <id>)` như hiện tại đã làm một phần.

Lợi ích:

- Model có dữ liệu đúng để gọi `request_document_submission`.
- Giữ behavior hiện tại cho workflow questions.

### Phase 3: Harden hydration ở backend

Sửa `_hydrate_form_payload()` trong `router.py` theo logic:

1. Nếu payload đã có `doc_type_name` và `form_schema.fields` hợp lệ → return payload.
2. Lấy `doc_type_id_or_name = payload["doc_type_id"]`.
3. Thử `load_document_submission_payload(user_id, doc_type_id_or_name)` như hiện tại.
4. Nếu không tìm được bằng ID và input không giống ID thật, resolve theo tên/cụm từ:
   - Query `document_types` theo `name`/`description` gần đúng.
   - Chỉ chấp nhận match rõ ràng; nếu nhiều match mơ hồ thì trả message yêu cầu user chọn loại hồ sơ.
5. Nếu resolve được, gọi `load_document_submission_payload(user_id, resolved_id)`.
6. Nếu vẫn fail, trả error payload thay vì `show_form` rỗng.

Important invariant:

- Frontend chỉ nhận `show_form` khi payload có ít nhất:
  - `doc_type_id` thật
  - `doc_type_name` non-empty
  - `form_schema` dict từ DB

### Phase 4: Tighten prompt/tool contract

Sửa `STUDENT_SYSTEM_PROMPT`:

- Bổ sung rule:
  - `request_document_submission.doc_type_id` MUST be the exact document type ID returned by `get_document_types` or `get_document_type_process_by_name`.
  - NEVER pass a natural-language document name as `doc_type_id`.
  - If only a name is known, first call a lookup tool to obtain the ID.

Ví dụ rule ngắn:

```xml
<rule>When calling request_document_submission, doc_type_id must be the exact ID shown as "Mã loại hồ sơ". Never pass a document type name or phrase.</rule>
```

### Phase 5: Validate end-to-end

Manual flow cần verify:

1. Start services nếu chưa chạy.
2. Gửi trong student chatbot:
   - `em bị sai điểm thi, cần làm gì`
   - Agent hỏi xác nhận mở biểu mẫu.
   - `có`
3. Verify frontend hiển thị:
   - Tên biểu mẫu đúng: `Khiếu nại điểm thi` hoặc tên thực tế trong DB.
   - Fields đúng theo `form_schema.fields`.
   - Không còn message `Biểu mẫu này không yêu cầu thông tin bổ sung` trừ khi schema thật sự không có fields.
4. Verify Langfuse trace mới:
   - Tool call `request_document_submission` dùng ID thật, không dùng `khiếu nại điểm thi`.
   - Output/action có `show_form` với payload đầy đủ.

## 6. Validation Commands

Chạy trong `apps/ai-worker/`:

```bash
source .venv/bin/activate
pytest tests/unit/ -k "student_agent or form"
pytest tests/unit/test_langfuse_tracing.py
```

Nếu có test path riêng cho student agent sau khi thêm:

```bash
pytest tests/unit/agents/student_agent/
```

Kiểm tra Langfuse bằng CLI:

```bash
set -a; [ -f apps/ai-worker/.env ] && . apps/ai-worker/.env; set +a
LANGFUSE_HOST=${LANGFUSE_HOST:-http://localhost:3001} \
  npx langfuse-cli api traces list \
  --name student_agent.run \
  --limit 2 \
  --order-by timestamp.desc \
  --fields core,io,observations,metrics \
  --json
```

Với self-hosted v3, `observations` v2 có thể trả `501`; dùng legacy endpoint:

```bash
LANGFUSE_HOST=${LANGFUSE_HOST:-http://localhost:3001} \
  npx langfuse-cli api legacy-observations-v1s list \
  --trace-id <trace_id> \
  --type GENERATION \
  --limit 10 \
  --json
```

## 7. Risks và Mitigations

| Risk | Mức độ | Mitigation |
|---|---:|---|
| Resolve theo tên chọn sai loại hồ sơ khi nhiều loại gần giống nhau | Medium | Chỉ auto-resolve khi match rõ; nếu nhiều match, hỏi user chọn |
| Prompt fix không đủ vì model vẫn có thể truyền tên | Medium | Backend hydration là lớp phòng thủ bắt buộc |
| Form schema rỗng thật sự trong DB bị hiểu nhầm là lỗi | Low | Chỉ block form rỗng khi `doc_type_name` thiếu hoặc resolve fail; nếu DB schema thật rỗng thì vẫn cho phép |
| Test DB fixture không có loại hồ sơ khiếu nại điểm thi | Low | Tạo fixture tối thiểu trong test thay vì phụ thuộc seed data |

## 8. Rollback Plan

Nếu fix gây regression:

1. Revert prompt change trước nếu agent tool selection xấu đi.
2. Revert backend name-resolution branch trong `_hydrate_form_payload()`.
3. Giữ lại test để mô tả expected behavior, hoặc mark xfail tạm thời nếu cần điều tra tiếp.

Không cần migration DB.

## 9. Acceptance Criteria

- Với flow `em bị sai điểm thi, cần làm gì` → `có`, frontend mở đúng form khiếu nại điểm thi.
- Không còn form widget trống title/schema do payload fallback.
- `request_document_submission` trong Langfuse trace dùng ID thật hoặc backend resolve được trước khi gửi frontend.
- Unknown/ambiguous document type không render form rỗng; trả message yêu cầu chọn/nhập rõ hơn.
- Unit/regression tests mới pass.
