# Plan fix lỗi Student Agent `chat pipeline busy`

## Bối cảnh điều tra

| Hạng mục | Kết quả |
|---|---|
| Docker Postgres | `ai20k_postgres` đang chạy healthy trên `localhost:5432` |
| Alembic version | `0010_merge_heads` |
| `chat_sessions` schema | Đã có `agent_type`, `title`; không còn lỗi thiếu cột |
| Redis | Không có key `rate:student_chat*`, `student_hitl:*`, `student_form_suggestion:*` tồn đọng |
| Dữ liệu hồ sơ | Sinh viên test có 8 hồ sơ |
| `get_my_documents` | Chạy trực tiếp nhanh và trả danh sách hồ sơ thành công |

## Kết luận nguyên nhân

Lỗi hiện tại không nằm ở Docker database hay query danh sách đơn. `chat pipeline busy` phát sinh vì `student_agent/router.py` đang dùng `asyncio.timeout(PIPELINE_SEM_TIMEOUT_SECONDS = 12s)` bọc cả:

1. Thời gian chờ acquire semaphore.
2. Thời gian chạy `_invoke_agent(...)` hoặc `_resume_agent_after_form(...)`.

Vì vậy, nếu LLM/agent/tool pipeline chạy lâu hơn 12 giây, hệ thống cũng trả `chat pipeline busy`, dù pipeline không thật sự bận.

Admin agent đã có pattern đúng: tách timeout chờ semaphore và timeout chạy invoke.

## File cần sửa

| File | Mục đích |
|---|---|
| `apps/ai-worker/src/agents/student_agent/router.py` | Tách timeout semaphore và invoke cho student agent |
| `apps/ai-worker/tests/unit/student_agent/test_router_auth.py` | Thêm/chỉnh unit test cho busy thật và invoke timeout |

## Thiết kế fix

| Thành phần | Thay đổi |
|---|---|
| Timeout chờ semaphore | Giữ `PIPELINE_SEM_TIMEOUT_SECONDS = 12.0` |
| Timeout chạy agent | Thêm `PIPELINE_INVOKE_TIMEOUT_SECONDS = 45.0` |
| Busy thật | Chỉ xảy ra khi không acquire được `_PIPELINE_SEM` trong 12 giây |
| Invoke timeout | Xảy ra khi `_invoke_agent` / `_resume_agent_after_form` chạy quá 45 giây |
| Cleanup | Cancel invoke task khi timeout và release semaphore trong `finally` |
| UX | Giữ `chat pipeline busy` cho busy thật; invoke timeout trả message khác, không gây hiểu nhầm |

## Các bước triển khai

| Bước | Việc làm | File |
|---:|---|---|
| 1 | Thêm `import contextlib` | `student_agent/router.py` |
| 2 | Thêm `PIPELINE_INVOKE_TIMEOUT_SECONDS = 45.0` cạnh `PIPELINE_SEM_TIMEOUT_SECONDS` | `student_agent/router.py` |
| 3 | Thêm exception `PipelineBusyError` và `PipelineInvokeTimeoutError` | `student_agent/router.py` |
| 4 | Thêm helper `_run_pipeline_call(message, user, session_id)` để chạy `_invoke_agent` với timeout tách riêng | `student_agent/router.py` |
| 5 | Thêm helper `_run_resume_pipeline_call(session_id, user, approved)` hoặc generic helper nhận coroutine factory | `student_agent/router.py` |
| 6 | Thay REST `/message` đang dùng `asyncio.timeout(...)` bằng helper mới | `student_agent/router.py` |
| 7 | Thay WebSocket message đang dùng `asyncio.timeout(...)` bằng helper mới | `student_agent/router.py` |
| 8 | Thay WebSocket `form_result` đang dùng `asyncio.timeout(...)` bằng helper mới | `student_agent/router.py` |
| 9 | Log rõ hai trường hợp: semaphore busy và invoke timeout | `student_agent/router.py` |
| 10 | Thêm/chỉnh unit tests | `test_router_auth.py` |

## Pseudocode helper

```python
async def _run_pipeline_call(
    message: str,
    user: dict[str, Any],
    session_id: str,
) -> dict[str, Any]:
    acquired = False
    invoke_task: asyncio.Task[dict[str, Any]] | None = None
    try:
        await asyncio.wait_for(
            _PIPELINE_SEM.acquire(),
            timeout=PIPELINE_SEM_TIMEOUT_SECONDS,
        )
        acquired = True

        invoke_task = asyncio.create_task(_invoke_agent(message, user, session_id))
        return await asyncio.wait_for(
            invoke_task,
            timeout=PIPELINE_INVOKE_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        if not acquired:
            raise PipelineBusyError("pipeline busy") from exc
        if invoke_task is not None and not invoke_task.done():
            invoke_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await invoke_task
        raise PipelineInvokeTimeoutError("pipeline invoke timeout") from exc
    finally:
        if acquired:
            _PIPELINE_SEM.release()
```

Áp dụng tương tự cho `_resume_agent_after_form(...)`.

## Test cần có

| Test | Mục tiêu |
|---|---|
| Busy REST hiện có | Khi `_PIPELINE_SEM = asyncio.Semaphore(0)`, REST vẫn trả 503 busy |
| Busy WebSocket hiện có | Khi `_PIPELINE_SEM = asyncio.Semaphore(0)`, WebSocket vẫn trả `chat pipeline busy` |
| Busy form_result hiện có | Khi `_PIPELINE_SEM = asyncio.Semaphore(0)`, form_result vẫn trả `chat pipeline busy` |
| Invoke timeout REST | Mock `_invoke_agent` sleep quá timeout, assert không trả busy |
| Invoke timeout WebSocket | Mock `_invoke_agent` sleep quá timeout, assert error khác `chat pipeline busy` |
| Invoke timeout form_result | Mock `_resume_agent_after_form` sleep quá timeout, assert error khác `chat pipeline busy` |
| Cancel task | Slow coroutine nhận `asyncio.CancelledError`, xác nhận task bị cancel khi timeout |

## Verify checklist

| Thứ tự | Lệnh / bước | Kỳ vọng |
|---:|---|---|
| 1 | `cd apps/ai-worker && .venv/Scripts/pytest.exe tests/unit/student_agent/test_router_auth.py -q` | Router tests pass |
| 2 | `cd apps/ai-worker && .venv/Scripts/pytest.exe tests/unit/student_agent -q` | Student agent tests pass |
| 3 | Manual: hỏi `liệt kê các đơn em đang nộp` | Không còn báo `chat pipeline busy` do timeout 12s giả |
| 4 | Manual: gửi lại sau timeout | WebSocket vẫn hoạt động, không bị đóng kết nối |
| 5 | Regression: submit form rồi resume | Không bị busy giả khi resume lâu hơn 12s nhưng dưới 45s |

## Rủi ro và kiểm soát

| Rủi ro | Mức độ | Kiểm soát |
|---|---:|---|
| Semaphore không release gây deadlock | Cao | Dùng `acquired` và release trong `finally` |
| Task agent chạy ngầm sau timeout | Cao | `cancel()` task và await với `contextlib.suppress(asyncio.CancelledError)` |
| WebSocket bị đóng sau timeout | Trung bình | Catch riêng timeout, gửi JSON error rồi `continue` / `return` theo flow hiện tại |
| Test flaky do timeout quá sát | Trung bình | Dùng timeout nhỏ nhưng sleep đủ lớn, ví dụ timeout `0.01`, sleep `0.2` |
| Frontend hiển thị message gây hiểu nhầm | Thấp | Chỉ dùng `chat pipeline busy` cho semaphore busy thật |

## Success criteria

| Tiêu chí | Trạng thái mong muốn |
|---|---|
| Busy thật | `chat pipeline busy` chỉ xuất hiện khi không acquire được semaphore |
| Invoke timeout | Trả lỗi tạm thời khác busy |
| Timeout chạy agent | Có giới hạn riêng 45 giây |
| Cleanup | Task bị cancel và semaphore được release |
| Coverage | Có test cho REST, WebSocket message, WebSocket form_result |
| Manual flow | Câu `liệt kê các đơn em đang nộp` trả lời ổn định trong môi trường Docker hiện tại |
