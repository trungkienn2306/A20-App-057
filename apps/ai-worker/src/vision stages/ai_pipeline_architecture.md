# AI Pipeline — Kiến trúc File & Thứ tự Build

**Phiên bản hiện tại:** `preprocess_markdown_verify.py` — dùng OpenAI `gpt-5` để đối chiếu trực tiếp tài liệu upload với tài liệu mẫu sau bước preprocess.

---

## Cấu trúc file

```
apps/ai-worker/src/
│
├── worker.py                       # Entry point Celery (kết nối chính)
│
├── vision stages/                  # Các module xử lý hình ảnh & LLM
│   ├── preprocess.py               # Stage 1: Tiền xử lý ảnh (OpenCV + document-scanner)
│   ├── VLLM_image_to_markdown.py   # Luồng cũ/legacy: ảnh -> Markdown
│   ├── LLM_verify_file.py          # Stage 2: OpenAI vision kiểm tra trực tiếp (image/PDF vs image/PDF)
│   │
│   ├── preprocess_markdown.py      # Luồng cũ/legacy: Stage 1 -> Markdown
│   └── preprocess_markdown_verify.py # Luồng hiện tại: Stage 1 -> verify trực tiếp với mẫu
│
├── document-scanner/               # Module phát hiện và cắt cạnh tài liệu (Hough Transform)
│   ├── doc_scanner/
│   │   ├── scanner.py              # Phát hiện góc tài liệu
│   │   ├── geometry.py             # Hình học, biến đổi phối cảnh
│   │   └── __init__.py
│   └── scan.py                     # CLI runner
│
├── config.py                       # API keys (OPENAI_API_KEY), cấu hình S3, Redis
│
└── utils/
    └── logger.py                   # Log đơn giản với correlation ID
```

---

## Mô tả từng Stage

### Stage 1 — Pre-processing (`preprocess.py`)

**Đầu vào:** `image_path` — đường dẫn ảnh hoặc PDF trên máy local

**Xử lý:**
1. Nếu PDF: chuyển mỗi trang sang ảnh BGR bằng PyMuPDF (200 DPI)
2. Phát hiện vùng tài liệu: Hough Transform + perspective correction
3. Grayscale → Denoise (Gaussian blur) → Binarization (adaptive threshold)

**Đầu ra:** `list[np.ndarray]` — danh sách ảnh đã xử lý (1 phần tử = 1 trang)

---

### Stage 2 — Direct Vision Verification (`LLM_verify_file.py`)

**Đầu vào:**
- `upload_pages: list[np.ndarray]`
- `sample_pages: list[np.ndarray]`

**Model:** OpenAI `gpt-5`

**Xử lý:**
1. Chuyển mỗi trang đã preprocess sang JPEG data URL.
2. Gửi toàn bộ bộ trang của `upload` và `sample` trong cùng một request tới model.
3. Model so sánh trực tiếp cấu trúc biểu mẫu, độ đầy đủ nội dung, và quyết định `accepted`.

**Đầu ra:**
```python
{
    "result": str,
    "accepted": bool,
    "OCR_upload_confidence": -1.0,
    "OCR_sample_confidence": -1.0,
}
```

---

## Các luồng xử lý (Pipelines)

### 1. Luồng Tạo Mẫu (`worker.process_sample`)
- **Dành cho:** Quản trị viên (Admin)
- **Luồng:** upload file mẫu -> lưu S3 -> `preprocess.py` để validate file đọc được
- **Mục đích:** xác nhận file mẫu gốc sẵn sàng để dùng cho bước verify trực tiếp.

### 2. Luồng Thẩm Định (`preprocess_markdown_verify.py`)
- **Dành cho:** Sinh viên (Student) & AI Worker
- **Luồng:** `preprocess.py` -> `LLM_verify_file.py`
- **Mục đích:** So sánh đơn sinh viên nộp với mẫu chuẩn để đưa ra kết quả duyệt tự động.

---

## Thứ tự Build & Test

| Bước | File | Cách test |
|------|------|-----------|
| 1 | `preprocess.py` | `python "src/vision stages/preprocess.py" <path_to_image>` |
| 2 | `LLM_verify_file.py` | `python "src/vision stages/LLM_verify_file.py" <upload_path> <sample_path>` |
| 3 | `preprocess_markdown_verify.py` | `python "src/vision stages/preprocess_markdown_verify.py" <upload_path> <sample_path>` |
| 4 | `worker.py` | Chạy Celery worker và đẩy task từ Backend |

---

## Lưu ý quan trọng

1. **Đường dẫn thư mục:** Lưu ý thư mục chứa các stage là `vision stages` (có khoảng trắng).
2. **Confidence:** Pipeline verify trực tiếp không dùng OCR confidence (luôn trả về `-1.0`).
3. **Environment:** Yêu cầu `OPENAI_API_KEY` trong file `.env` tại `apps/ai-worker`.
4. **Solo Pool:** Trên Windows, luôn chạy Celery với `-P solo` để tránh lỗi đa tiến trình.

---

## Retry, timeout & DLQ

Luồng OCR dùng `worker.py` làm ranh giới retry chính:

1. `LLM_verify_file.py` chỉ phân loại lỗi vision/LLM:
   - lỗi tạm thời như timeout/network/API/model JSON không hợp lệ -> retryable;
   - lỗi đầu vào cố định như upload/sample rỗng hoặc không encode được ảnh -> permanent.
2. `worker.py` xử lý retry/backoff bằng Celery với `CELERY_TASK_MAX_RETRIES` và `CELERY_TASK_RETRY_BACKOFF_SECONDS`.
3. Lỗi permanent đi thẳng DLQ; lỗi retryable chỉ vào DLQ sau khi hết retry.
4. Worker ghi job vào Redis DLQ tại `CELERY_DLQ_KEY` (mặc định `ai-worker:jobs:deadletter`) với `error_type` và `error_code`, không lưu raw exception text.
5. Riêng `worker.verify_document`, sau khi đã DLQ thì backend được patch `ai_error` để hồ sơ chuyển sang manual-review và không kẹt trạng thái chờ AI.

Thứ tự timeout kỳ vọng:

```text
OpenAI HTTP timeout derived from VERIFY_DOCUMENT_TIMEOUT_SECONDS < VERIFY_DOCUMENT_TIMEOUT_SECONDS < CELERY_TASK_SOFT_TIME_LIMIT_SECONDS < CELERY_TASK_TIME_LIMIT_SECONDS
```

---

## Chuẩn hóa biểu mẫu PDF cho RAG/e-form

Corpus biểu mẫu (PDF nguồn + artifact đã chuẩn hóa) được lưu trong repo để train RAG và tham chiếu e-form; pipeline tạo artifact chạy ngoài ứng dụng (không có job crawl/normalize trong runtime worker).

Đầu vào (nguồn):

- `apps/ai-worker/data/student-form-data/*.pdf`

Đầu ra (bốn lớp artifact, cùng stem với PDF):

- `apps/ai-worker/data/student-form-data-raw/*.raw.md`
- `apps/ai-worker/data/student-form-data-clean/*.clean.md`
- `apps/ai-worker/data/student-form-data-schema/*.schema.json`
- `apps/ai-worker/data/student-form-data-meta/*.meta.json`
- `apps/ai-worker/data/student-form-data-meta/_index.json`

Nguyên tắc dùng dữ liệu:

- RAG ưu tiên đọc `clean.md`.
- UI e-form (role admin) đọc `schema.json`.
- Audit/debug dùng `raw.md` và `meta.json`.

**Không ingest:** không đưa vào corpus các PDF danh sách sinh viên thật (stem kiểu `DANH-SACH-*`).
