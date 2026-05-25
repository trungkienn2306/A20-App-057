# Kế hoạch sửa lỗi Admin Agent match sai loại hồ sơ

## Bối cảnh

Admin Agent hiện có thể trả lời quy trình cho “đơn xin học bổng” dù loại hồ sơ này không tồn tại trong hệ thống. Tool `get_document_type_process_by_name` đang tìm gần đúng bằng nhiều điều kiện `LIKE ... OR ...`, nên “Đơn xin nghỉ học” có thể bị chọn vì trùng các từ chung như “xin” và “học”.

## Mục tiêu

- Không trả quy trình của loại hồ sơ khác khi user hỏi một loại hồ sơ chưa được cấu hình.
- Vẫn hỗ trợ tìm gần đúng cho các câu hỏi tự nhiên như “quy trình khiếu nại điểm thi”.
- Bắt agent bám đúng tên loại hồ sơ do tool trả về, không tự đổi nhãn theo câu hỏi của user.

## Phạm vi thay đổi

| Nhóm sửa | Nội dung |
|---|---|
| #1 Siết matching | Loại bỏ từ khóa quá chung và yêu cầu match đủ term quan trọng. |
| #2 Relevance scoring | Tính điểm phù hợp cho candidate và đặt ngưỡng tối thiểu. |
| #3 Grounding check | Cập nhật prompt/tool contract để agent không trình bày sai tên loại hồ sơ. |

## Plan chi tiết

### 1. Siết matching trong `get_document_type_process_by_name`

**File dự kiến:** `apps/ai-worker/src/agents/admin_agent/tools/read_tools.py`

Thay đổi:

- Bổ sung stopwords cho các từ quá chung trong truy vấn loại hồ sơ:
  - `xin`
  - `giấy`
  - `mẫu`
  - `cấp`
  - `đăng`
  - `ký`
  - `đăng ký`
- Giữ lại các term phân biệt nghiệp vụ, ví dụ:
  - `học bổng`
  - `nghỉ học`
  - `khiếu nại`
  - `điểm thi`
  - `xác nhận sinh viên`
- Không chấp nhận candidate chỉ match một term chung.

Ví dụ kỳ vọng:

| Query | Kết quả mong muốn |
|---|---|
| `Quy trình xử lý đơn xin học bổng` | Không tìm thấy loại hồ sơ phù hợp. |
| `Quy trình xử lý đơn xin nghỉ học` | Trả workflow của `Đơn xin nghỉ học`. |
| `Quy trình khiếu nại điểm thi` | Trả workflow của `Khiếu nại điểm thi`. |

### 2. Thêm relevance scoring sau khi query DB

**File dự kiến:** `apps/ai-worker/src/agents/admin_agent/tools/read_tools.py`

Thêm helper nhỏ để tính score candidate dựa trên `name` và `description`:

| Điều kiện | Ý nghĩa |
|---|---|
| Exact phrase trong `name` | Score cao nhất. |
| Tất cả significant terms xuất hiện trong `name` | Chấp nhận. |
| Tất cả significant terms xuất hiện trong `name + description` | Có thể chấp nhận. |
| Chỉ match một phần term | Loại nếu thiếu term phân biệt. |
| Không có significant terms sau khi lọc stopword | Trả thông báo cần tên loại hồ sơ rõ hơn. |

Luồng đề xuất:

1. Tạo danh sách significant terms từ query.
2. Query DB bằng điều kiện rộng để lấy candidate tiềm năng.
3. Tính score từng candidate trong Python.
4. Lọc candidate dưới ngưỡng.
5. Sort theo score giảm dần.
6. Nếu không còn candidate, trả:

```text
Không tìm thấy loại hồ sơ phù hợp với '<query>'.
```

7. Nếu candidate tốt nhất không đủ chắc chắn, trả thông báo không tìm thấy hoặc yêu cầu user nói rõ hơn.
8. Nếu có nhiều candidate hợp lệ, vẫn có thể trả danh sách gợi ý nhưng không tự chọn candidate yếu.

### 3. Grounding check trong system prompt

**File dự kiến:** `apps/ai-worker/src/agents/admin_agent/prompts/system.py`

Bổ sung rule vào `tool_usage_guidance` hoặc `response_instructions`:

```xml
<rule>When answering workflow questions, use the document type name returned by the tool. If the returned document type name differs materially from the user-requested type, do not present it as the requested type; say no matching configured document type was found or ask the user to confirm.</rule>
```

Mục tiêu:

- Nếu tool trả `Loại hồ sơ phù hợp: Đơn xin nghỉ học`, agent không được viết “Quy trình xử lý đơn xin học bổng được mô tả như sau”.
- Agent phải nói rõ:

```text
Tôi không tìm thấy loại hồ sơ “Đơn xin học bổng” trong hệ thống. Loại gần nhất tìm được là “Đơn xin nghỉ học”; bạn có muốn xem quy trình của loại này không?
```

Tuy nhiên, nếu đã sửa scoring tốt thì trường hợp này nên hiếm xảy ra.

## Test plan

### Unit tests cho read tool

**File dự kiến:** `apps/ai-worker/tests/unit/admin_agent/test_read_tools.py`

Thêm các test:

1. `test_get_document_type_process_by_name_does_not_match_scholarship_to_leave`
   - DB mock chỉ có `Đơn xin nghỉ học`.
   - Query: `Quy trình xử lý đơn xin học bổng`.
   - Kỳ vọng: trả `Không tìm thấy loại hồ sơ phù hợp`.

2. `test_get_document_type_process_by_name_matches_leave_request`
   - DB mock có `Đơn xin nghỉ học`.
   - Query: `Quy trình xử lý đơn xin nghỉ học`.
   - Kỳ vọng: trả workflow của `Đơn xin nghỉ học`.

3. `test_get_document_type_process_by_name_prefers_exact_phrase`
   - DB mock có nhiều loại hồ sơ gần giống.
   - Query khớp exact phrase với một loại.
   - Kỳ vọng: chọn candidate exact phrase.

4. `test_get_document_type_process_by_name_rejects_partial_generic_match`
   - Candidate chỉ trùng từ chung như `xin` hoặc một từ không đủ phân biệt.
   - Kỳ vọng: không tìm thấy.

### Unit tests cho prompt

**File dự kiến:** `apps/ai-worker/tests/unit/admin_agent/test_agent.py`

Thêm hoặc cập nhật test để kiểm tra prompt có rule grounding:

- Có nhắc `document type name returned by the tool`.
- Có nhắc không trình bày loại hồ sơ trả về như loại user yêu cầu nếu khác đáng kể.

## Verification

Chạy test mục tiêu:

```bash
cd apps/ai-worker
.venv/Scripts/python -m pytest tests/unit/admin_agent/test_read_tools.py tests/unit/admin_agent/test_agent.py
```

Nếu môi trường dùng shell POSIX:

```bash
cd apps/ai-worker
.venv/bin/python -m pytest tests/unit/admin_agent/test_read_tools.py tests/unit/admin_agent/test_agent.py
```

## Rủi ro và cách giảm thiểu

| Rủi ro | Cách giảm thiểu |
|---|---|
| Matching quá chặt làm miss query tự nhiên | Giữ exact phrase, all-term, và name+description scoring thay vì exact-only. |
| Từ tiếng Việt có dấu/không dấu match không đều | Dùng normalization hiện có hoặc thêm normalize helper nếu cần. |
| Nhiều loại hồ sơ gần giống | Trả danh sách gợi ý hoặc yêu cầu user xác nhận thay vì chọn bừa. |
| Agent vẫn diễn đạt sai | Prompt grounding rule + test prompt để giảm rủi ro. |

## Tiêu chí hoàn thành

- Query `Quy trình xử lý đơn xin học bổng` không còn trả workflow của `Đơn xin nghỉ học` khi học bổng chưa tồn tại.
- Query các loại hồ sơ có thật vẫn trả đúng workflow.
- Agent không tự đổi tên loại hồ sơ tool trả về thành tên loại user hỏi.
- Unit tests liên quan pass.
