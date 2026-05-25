# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước: Thiết Kế Luồng Xử Lý Trí Tuệ Nhân Tạo (AI Pipelines)

**Người lập:** AI Software Design Engineer
**Mục đích:** Đặc tả hệ thống Background Worker, luồng truyền dữ liệu (Data Pipeline) từ Frontend ↔ Backend ↔ AI Worker ↔ Database đối với quá trình xử lý ảnh và bóc tách ngôn ngữ.

---

## 1. Kiến trúc Tổng thể AI Pipeline (AI Architecture Context)

Hệ thống AI thực thi theo cơ chế bất đồng bộ (Asynchronous) hoàn toàn so với API máy chủ nhằm tránh tình trạng chiếm dụng tiểu trình xử lý (blocking thread) khi người dùng thực hiện tải tệp tin. Kiến trúc này dựa trên nền tảng **Message Broker (Redis)** và **Distributed Worker (Celery/Python)** để tối ưu hóa hiệu suất xử lý tác vụ dị bộ.

```mermaid
flowchart TD
    subgraph Frontend
        React[Next.js Web Portal]
    end

    subgraph Backend Core
        API[FastAPI Server]
    end

    subgraph Data Layer
        DB[(PostgreSQL)]
        S3[(S3 Object Storage)]
        Q[(Redis Queue)]
    end

    subgraph AI Pipeline (Celery Workers)
        W_Pre[1. Pre-Processing]
        W_OCR[2. OCR Engine]
        W_NLP[3. LLM/NLP Engine]
        W_EVI[3b. Evidence Check]
        W_CTX[4. Context Fetch]
    end

    React -- "Multipart Form (File)" --> API
    API -- "Lưu file" --> S3
    API -- "Record: PENDING_AI" --> DB
    API -- "Push Job (doc_id)" --> Q
    
    Q -- "Pop Job" --> W_Pre
    W_Pre -- "Clean Image" --> W_OCR
    W_OCR -- "Raw Text" --> W_NLP
    W_NLP -- "JSON Extracted" --> API
    
    API -- "Cập nhật status, OCR_text" --> DB
```

---

## 2. Chi tiết 4 Giai đoạn trong AI Pipeline

Mỗi tác vụ (Job) sau khi được tiếp nhận từ hàng đợi Celery sẽ được thực thi qua **4 Giai Đoạn (Stages)** dựa trên mô hình xử lý chuỗi liên kết (chained processing model).

### Giai đoạn 1: Image Pre-processing (Tiền xử lý ảnh)
Sinh viên thường chụp ảnh bằng điện thoại trong điều kiện thiếu sáng hoặc bị nghiêng lệch.
- **Tác vụ:**
  - **Căn chỉnh độ nghiêng (Deskewing):** Tự động hiệu chỉnh góc xoay của trang giấy về trục tọa độ thẳng đứng.
  - **Nhị phân hóa (Binarization):** Chuyển đổi tệp ảnh sang định dạng đa mức xám (Grayscale) và tăng cường độ tương phản văn bản.
  - **Giảm nhiễu (Noise Reduction):** Áp dụng các bộ lọc OpenCV nhằm loại bỏ biến dạng (denoising).
- **Kết quả đầu ra (Output):** Tệp tin hình ảnh đạt chuẩn để truyền vào bộ xử lý trích xuất văn bản (OCR parsing).

### Giai đoạn 2: Optical Character Recognition (Nhận diện ký tự quang học)
- **Engine áp dụng:** Khởi đầu sử dụng thư viện `Tesseract OCR` (Mã nguồn mở, tối ưu tiếng Việt bằng gói `vie.traineddata`). Nếu tỷ lệ sai phạm cao, kích hoạt fallback sang `Google Cloud Vision API`.
- **Tác vụ:** Quét toàn bộ hình ảnh, phát hiện các khối văn bản (Text Blocks).
- **Output (`ocr_raw_text`):** Một chuỗi văn bản thô (Plain Text) trích xuất được từ bức ảnh. Chuỗi này được lưu ngược về bảng `documents` trong Postgres dùng cho mục đích Log và Full-Text Search sau này.

### Giai đoạn 3: Kiểm tra minh chứng đã đủ hay chưa
- Mỗi loại đơn sẽ yêu cầu các số lượng/các loại minh chứng khác nhau. Dựa vào `doc_type_id` của đơn.
- **Engine áp dụng:** LLM (OpenAI GPT-4o-mini hoặc mô hình PhoBERT fine-tune). Trình gọi hàm thông qua `LangChain`.
- **Tác vụ:** LangChain nạp hệ thống Prompt: Cung cấp các trường thông tin cần có trong tài liệu minh chứng, LLM sẽ đọc văn bản thô (out put từ bước OCR) sau đó đối chiếu các trường thông tin xem đã đủ/đúng hay chưa
- **Đầu ra mong đợi:**
  - Chỉ ra các điểm còn thiếu, sai trong tài liệu minh chứng
  - Đưa ra chỉ số: Đánh giá xem tài liệu minh chứng đã đúng/đủ hay sai/thiếu
  - Đưa ra mức độ tin cậy cho cho đánh giá (confidence)

### Giai đoạn 3b: Evidence Check (Kiểm tra Minh chứng có hợp lệ real/fake)
- Mỗi loại minh chứng sẽ có thể có format khác nhau. Dựa vào `doc_type_id`.
- Kiểm tra format của minh chứng: Dùng Vision LLM (VD: GPT-4o Vision) nhận vào format mẫu sau đó đối chiếu với minh chứng được nộp lên. -> Trả ra kết quả là đúng format hay chưa?
- Kiểm tra real/fake: Phân tích ảnh chứng từ (VD: Giấy ra viện có mộc tròn không? Đơn xin hoãn thi có đủ trang không?). Đánh cờ báo lỗi "Missed Evidence" nếu phát hiện thiếu sót để Nhân viên nhắc SV bổ sung.

### Giai đoạn 4: Entity Extraction & Context Fetch (Bóc tách thực thể & Kéo Ngữ cảnh)
- **Cơ chế gọi hàm & Tích hợp dữ liệu ngữ cảnh (LLM Function Calling & Context Integration):** Tận dụng tính năng "Dữ liệu đầu ra có cấu trúc" (Structured Output) kết hợp với cơ chế gọi hàm (Function Calling) của OpenAI. Hệ thống sẽ kích hoạt lệnh truy vấn đến **Cổng tích hợp (Mock API Gateway)** nhằm thu thập dữ liệu ngữ cảnh (Vd: đối soát `student_id` để xác minh trạng thái học phí, tình trạng điểm danh). Dựa trên tập dữ liệu này, mô hình LLM sẽ thực hiện phân tích và chuẩn hóa dữ liệu đầu ra theo lược đồ (schema) Pydantic quy định.
- **Đầu ra Output JSON:**
```json
{
   "full_name": "Trần Lê Nhật Hoàng",
   "student_id": "20205566",
   "faculty_mention": "Công nghệ thông tin",
   "target_entities": {
        "reason": "Sốt xuất huyết, nhập viện",
        "date_missed": "04/04/2026"
   },
   "ai_recommendations": "Trạng thái hợp lệ. SV không nợ học phí, minh chứng y tế đủ mộc.",
   "overall_confidence": 0.92
}
```

---

## 3. Luồng kết nối lại với Database & Auto-Routing (Post-Processing)

Ngay sau khi hoàn tất quy trình thực thi chính, tiến trình Worker thực hiện các nghiệp vụ xử lý sau trích xuất (Post-processing) nhằm đồng bộ trạng thái lưu trữ và bàn giao cho lớp nghiệp vụ (Backend/Database layer).

```mermaid
sequenceDiagram
    participant Worker as AI Pipeline Worker
    participant DB as PostgreSQL (Database)
    participant Socket as Notification Service
    
    Worker->>Worker: Validate JSON qua Pydantic Model
    
    alt Confidence >= 80% (AI Tự tin)
        Worker->>DB: Scan mảng N-bước `workflow_steps` từ `document_types`
        DB-->>Worker: Lấy phòng ban ở Step 1 (Ví dụ: dept_pdtao)
        Worker->>DB: Update `Documents`: status='ROUTED_STEP_X', current_step_index=0, current_dept_id=dept_pdtao, extracted_data=JSON
        Worker->>Socket: Emit event: Báo Notification cho Staff Phòng Đào Tạo
    else Kết quả phân tích không đạt ngưỡng tin cậy (AI Uncertainty)
        Worker->>DB: Update `Documents`: status='PENDING_REVIEW_MANUAL', current_dept_id=NULL
        Worker->>Socket: Emit event: Chuyển giao hồ sơ vào hàng đợi xác minh thủ công (Manual Queue)
    end
```

---

## 4. Quản trị Ngoại lệ & Rủi ro AI (AI Exception Handling)

Để đảm bảo hệ thống không bị crash vòng lặp khi sinh viên tải lên ảnh "Tự sướng" hoặc ảnh bôi bẩn không có chữ:

1. **Hàng đợi xử lý lại (Dead Letter Queue - DLQ):** Trường hợp tác vụ thực thi thất bại hoặc hết thời gian phản hồi (Timeout) vượt quá số lần cấu hình, tác vụ sẽ được chuyển vào lưu trữ tại DLQ. Quản trị viên có thể thực hiện kích hoạt lại quy trình xử lý (Manual re-trigger) từ giao diện quản trị.
2. **Cơ chế dừng sớm dựa trên kết quả OCR (Early-Exit/Halt):** Tại giai đoạn trích xuất văn bản (OCR), nếu hàm kiểm tra xác định chiều dài văn bản không đạt ngưỡng yêu cầu (`len(raw_text) < 20 characters`), hệ thống sẽ kích hoạt cơ chế dừng sớm (Halt). Trạng thái hồ sơ tại cơ sở dữ liệu được cập nhật thành `INVALID_IMAGE_REJECTED` nhằm thông báo cho sinh viên về chất lượng tệp tin đầu vào không đạt yêu cầu, giúp tối ưu hóa tài nguyên xử lý cho các mô hình ngôn ngữ lớn (LLM).
3. **Xử lý ảo giác hệ thống (AI Hallucination):** Nhằm ngăn chặn trường hợp hệ thống phát sinh dữ liệu nhận dạng không chính xác, trường dữ liệu `extracted_data.student_id` sẽ được đối soát định danh tự động với mã sinh viên thực tế của tài khoản khởi tạo (thông qua JWT Token). Mọi sai lệch sẽ kích hoạt cảnh báo hệ thống (Security Alert).
4. **Kiểm soát gian lận (Fraud Detection - Giai đoạn 2):** Hệ thống tích hợp các thuật toán rà soát dữ liệu hình ảnh nâng cao (EXIF Metadata analysis hoặc Error Level Analysis - ELA) nhằm nhận diện các dấu hiệu can thiệp, chỉnh sửa tài liệu với mục đích vi phạm quy chế đào tạo.
