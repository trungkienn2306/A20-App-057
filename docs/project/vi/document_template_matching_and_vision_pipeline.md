# So khớp tài liệu mẫu và pipeline vision

## Mục đích

Tài liệu này mô tả cách hệ thống đối chiếu hồ sơ sinh viên tải lên với file mẫu do quản trị viên cấu hình, đồng thời giải thích cách tổ chức pipeline vision trong `apps/ai-worker/src/vision stages`.

## Tóm tắt tính năng

Mỗi loại hồ sơ có thể gắn một file mẫu. Khi sinh viên nộp hồ sơ scan cho loại hồ sơ đã có sample sẵn sàng, backend sẽ đẩy một job verify bất đồng bộ. AI worker preprocess cả file upload lẫn file mẫu, so khớp trực tiếp bằng OpenAI `gpt-5`, rồi trả về quyết định chấp nhận/từ chối cùng phần phân tích dễ đọc.

Nếu loại hồ sơ chưa có sample sẵn sàng, backend không chặn việc nộp hồ sơ. Hồ sơ sẽ được chuyển sang luồng review thủ công.

## Các thành phần chính

| Thành phần | Trách nhiệm |
|---|---|
| Admin | Upload và quản lý file mẫu cho từng loại hồ sơ. |
| Student | Nộp tài liệu PDF/ảnh để được thẩm định. |
| Backend | Lưu file, đẩy job, và lưu kết quả verify. |
| AI worker Celery | Validate file mẫu và chạy job verify tài liệu. |
| OpenAI `gpt-5` | So sánh bộ trang của tài liệu nộp và tài liệu mẫu ở bước vision trực tiếp. |

## Luồng tổng thể

```mermaid
flowchart TD
    Admin[Admin] -->|Upload file mẫu| Backend[Backend API]
    Backend -->|Lưu file mẫu gốc| S3[(S3 / MinIO)]
    Backend -->|Enqueue ai_worker.process_sample| Queue[(Redis / Celery queue)]
    Queue --> SampleWorker[AI worker Celery]
    SampleWorker -->|Tải sample| S3
    SampleWorker -->|Chạy preprocess.py| Preprocess[Tiền xử lý trang]
    Preprocess -->|Sample đọc được| SampleCallback[Internal callback]
    SampleCallback -->|Đánh dấu sample sẵn sàng| DocType[Trạng thái sample của loại hồ sơ]

    Student[Sinh viên] -->|Upload PDF / ảnh| Backend
    Backend -->|Lưu file upload| S3
    Backend -->|Tạo document record| Document[(Bản ghi hồ sơ)]
    DocType -->|Sample sẵn sàng| VerifyDecision{Có sample sẵn sàng?}
    Document --> VerifyDecision
    VerifyDecision -->|Có| VerifyQueue[Enqueue ai_worker.verify_document]
    VerifyQueue --> Queue
    Queue --> VerifyWorker[AI worker Celery]
    VerifyWorker -->|Tải upload + sample| S3
    VerifyWorker -->|Chạy preprocess_markdown_verify.py| VerifyPipeline[Preprocess + verify vision trực tiếp]
    VerifyPipeline -->|preprocess.py| Preprocess
    VerifyPipeline -->|LLM_verify_file.py với gpt-5| VisionModel[So khớp mẫu trực tiếp]
    VisionModel --> VerifyCallback[Internal callback của document]
    VerifyCallback -->|accepted + ai_result| Backend
    Backend -->|Cập nhật trạng thái hồ sơ| Document
    VerifyDecision -->|Không| ManualReview[Chuyển sang review thủ công]
    Backend --> ManualReview
    VerifyWorker -->|Dead-letter / fallback ai_error| ManualReview
```

### 1. Luồng chuẩn bị file mẫu

1. Admin upload file mẫu cho một loại hồ sơ.
2. Backend lưu file gốc vào S3/MinIO.
3. Backend enqueue `ai_worker.process_sample`.
4. `apps/ai-worker/src/worker.py` tải file mẫu về máy worker.
5. Worker chạy `preprocess.py` để xác nhận file mẫu có thể decode và preprocess thành danh sách trang.
6. Nếu preprocess thành công, worker gọi internal callback của backend cho document type.
7. File mẫu được đánh dấu sẵn sàng để dùng ở bước verify tài liệu sau này.

Luồng này validate chính file mẫu gốc. Pipeline hiện tại không cần sample markdown legacy để ra quyết định verify lúc runtime.

### 2. Luồng verify hồ sơ sinh viên

1. Sinh viên upload tài liệu PDF, JPEG hoặc PNG.
2. Backend lưu file và tạo document record.
3. Nếu loại hồ sơ có sample sẵn sàng, backend enqueue `ai_worker.verify_document`.
4. Worker tải cả file upload và file mẫu từ S3/MinIO.
5. `preprocess_markdown_verify.py` điều phối bước preprocess và verify trực tiếp.
6. `preprocess.py` chuyển file upload và sample thành các ảnh trang đã được làm sạch.
7. `LLM_verify_file.py` gửi cả hai bộ trang sang OpenAI `gpt-5` để so khớp biểu mẫu và độ đầy đủ nội dung. Khi có text-layer precheck từ PDF và request vision tới OpenAI lỗi tạm thời, worker trả về kết quả degraded không chấp nhận từ precheck thay vì retry toàn bộ job verify.
8. Worker gọi internal document endpoint của backend với `accepted` và `ai_result`.
9. Backend cập nhật trạng thái hồ sơ. Nếu job bị dead-letter, worker gửi `ai_error` để hồ sơ rơi về manual review.

## Các stage trong `apps/ai-worker/src/vision stages`

Tên thư mục có chứa khoảng trắng và đây là chủ đích, vì `worker.py` nạp động thư mục này qua `sys.path`.

| File | Vai trò |
|---|---|
| `preprocess.py` | Stage 1 tiền xử lý cho đầu vào PDF/ảnh. Chuyển trang, dò biên tài liệu, sửa phối cảnh, grayscale, khử nhiễu và nhị phân hóa. |
| `LLM_verify_file.py` | Stage 2 so khớp vision trực tiếp. Encode các trang đã xử lý và yêu cầu OpenAI `gpt-5` so sánh tài liệu nộp với tài liệu mẫu. |
| `preprocess_markdown_verify.py` | Entry point verify hiện tại. Chạy preprocess trước rồi so khớp trực tiếp với mẫu. |
| `preprocess_markdown.py` | Helper legacy cho luồng preprocess sang markdown, còn giữ lại cho các workflow/thử nghiệm cũ. |
| `VLLM_image_to_markdown.py` | Luồng legacy chuyển ảnh sang markdown. |
| `ai_pipeline_architecture.md` | Ghi chú cục bộ về cấu trúc stage và thứ tự chạy pipeline. |

## Chi tiết từng stage

### Stage 1: preprocessing

`preprocess.py` xử lý cả PDF và file ảnh.

- Với PDF, từng trang được render thành ảnh.
- Bộ document scanner cố gắng xác định vùng tài liệu.
- Bước sửa phối cảnh căn lại trang.
- Ảnh được làm sạch để phục vụ so khớp trực quan ở bước sau.

Đầu ra: `list[np.ndarray]`, mỗi phần tử là một ảnh trang đã xử lý.

### Stage 2: verify vision trực tiếp

`LLM_verify_file.py` nhận các trang upload đã xử lý và các trang sample đã xử lý.

- Mỗi trang được encode thành payload ảnh.
- Hai bộ trang được gửi trong cùng một request.
- Model đánh giá mức độ khớp biểu mẫu và độ đầy đủ nội dung.
- Contract kết quả hiện tại gồm:

```python
{
    "result": str,
    "accepted": bool,
    "OCR_upload_confidence": -1.0,
    "OCR_sample_confidence": -1.0,
}
```

Hai trường confidence luôn là `-1.0` vì luồng verify trực tiếp này không dùng điểm OCR confidence riêng.

## Điểm tích hợp runtime

### Tích hợp với backend

Một số hành vi backend liên quan:

- Upload sample sẽ kích hoạt validate sample bất đồng bộ.
- Upload scan của sinh viên chỉ kích hoạt verify bất đồng bộ khi đã có sample sẵn sàng.
- Internal callback được dùng để cập nhật sample readiness và kết quả AI của document.
- Callback trùng lặp được xử lý idempotent nhờ cơ chế job-state của worker.

### Tích hợp với AI worker

`apps/ai-worker/src/worker.py` là ranh giới runtime cho các việc sau:

- nạp động thư mục `vision stages`
- tải file từ S3/MinIO
- áp hạn chót thời gian chạy
- phân loại lỗi retry hay lỗi cố định
- theo dõi job-state trong Redis
- xử lý dead-letter
- patch backend để fallback

## Mô hình độ tin cậy

Luồng verify phân biệt lỗi theo việc retry có giúp ích hay không.

| Loại lỗi | Cách xử lý |
|---|---|
| Lỗi tạm thời từ OpenAI model/network sau khi đã có PDF text precheck | Trả về kết quả degraded không chấp nhận từ text precheck, vẫn giữ kiểm tra chữ ký. |
| Lỗi tạm thời khác từ model/network/timeout/process | Retry với exponential backoff có giới hạn. |
| Lỗi đầu vào vision cố định như trang rỗng hoặc file không đọc được | Bỏ qua retry và đưa thẳng vào dead-letter queue. |
| Verify hết số lần retry | Dead-letter job và patch `ai_error` về backend để hồ sơ chuyển sang manual review. |

Một số điểm runtime quan trọng:

- Verify document bị giới hạn bởi `VERIFY_DOCUMENT_TIMEOUT_SECONDS`.
- Celery dùng late ack, prefetch 1 và retry có giới hạn.
- Bản ghi dead-letter được đẩy vào `CELERY_DLQ_KEY`.
- Luồng process sample chỉ kiểm tra file mẫu gốc có preprocess được hay không; nó không tạo markdown runtime cho quyết định verify hiện tại.

## Ràng buộc vận hành

- Thư mục `vision stages` có khoảng trắng trong tên và không nên đổi tên tuỳ tiện vì `worker.py` import từ đúng vị trí đó.
- Trên Windows, Celery nên chạy với `-P solo`.
- AI worker cần `OPENAI_API_KEY` hoặc key của LLM provider đang chọn, cùng với cấu hình callback nội bộ và S3.

## File liên quan

| Path | Mục đích |
|---|---|
| `apps/ai-worker/src/worker.py` | Entry point Celery và điều phối retry/dead-letter. |
| `apps/ai-worker/src/vision stages/preprocess.py` | Stage tiền xử lý vision. |
| `apps/ai-worker/src/vision stages/LLM_verify_file.py` | Stage so khớp trực tiếp upload-vs-sample. |
| `apps/ai-worker/src/vision stages/preprocess_markdown_verify.py` | Entry point verify hiện tại. |
| `apps/ai-worker/src/vision stages/ai_pipeline_architecture.md` | Ghi chú cài đặt pipeline tại chỗ. |
| `docs/project/vi/architecture_documentation.md` | Ngữ cảnh kiến trúc toàn hệ thống. |
| `docs/project/en/ai_worker_runbook.md` | Chi tiết vận hành, retry, DLQ và rollback. |
