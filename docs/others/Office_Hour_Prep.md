# AI20K-013 — Office Hour Preparation
## Buổi trao đổi với Mentor: Academic Document Workflow

**Ngày chuẩn bị:** 05/04/2026  
**Mục tiêu buổi họp:** Làm rõ phạm vi bài toán, tài nguyên, và phương án triển khai cho dự án xử lý đơn từ tự động.  
**Thời lượng dự kiến:** 15-20 phút  
**Tài liệu tham chiếu:** Research Brief (Bước 1) + PRD (Bước 2)

---

## Tóm tắt dự án (30 giây — để mentor nắm context)

> Dự án **Academic Document Workflow** giải quyết bài toán: Phòng Đào tạo các trường ĐH xử lý **5.000+ đơn/kỳ** bằng quy trình thủ công (giấy, email), dẫn đến **20% đơn bị gửi nhầm phòng ban** và **SV mất trung bình 3 ngày** chờ kết quả mà không biết đơn đang ở đâu. Hệ thống đề xuất sẽ tự động nhận đơn (ảnh/scan/e-form), dùng OCR + AI classify để phân loại và chuyển đúng nơi xử lý, đồng thời cho SV theo dõi trạng thái real-time.

### Các use case chính của dự án (để mentor nắm nhanh)

| # | Use Case | Mô tả ngắn | Độ phức tạp |
|---|---|---|---|
| UC1 | **SV nộp đơn xin xác nhận sinh viên** | SV chụp ảnh đơn → AI nhận diện loại đơn "Xác nhận SV" → auto-route đến Phòng ĐT → Trưởng phòng duyệt → SV nhận kết quả | Thấp (1 cấp duyệt, không cần minh chứng) |
| UC2 | **SV nộp đơn xin nghỉ phép có lý do** | SV upload đơn xin phép nghỉ + đính kèm giấy khám bệnh → AI classify "Đơn xin phép nghỉ" + phát hiện có file đính kèm → route đến Cố vấn học tập → duyệt | Trung bình (cần minh chứng đi kèm) |
| UC3 | **SV nộp đơn bảo lưu kết quả** | SV điền e-form bảo lưu → route đến Phòng ĐT → Phó Trưởng Khoa duyệt → Phòng ĐT xác nhận lần cuối | Cao (2 cấp duyệt, multi-level approval) |
| UC4 | **SV nộp đơn chuyển ngành** | SV nộp đơn + bảng điểm → route đến Trưởng Khoa cũ duyệt → Trưởng Khoa mới duyệt → Phòng ĐT xử lý | Rất cao (3 cấp duyệt, cần context bảng điểm) |
| UC5 | **NV phòng ĐT xử lý hàng loạt đơn xác nhận SV** | Cuối kỳ có 50 đơn xác nhận SV cùng loại → NV xem dashboard → bulk approve | Trung bình (xử lý batch) |

---

## Câu hỏi 1: Các use cases cụ thể hơn trong bài toán

**Context cho mentor:**  
Em đã khảo sát và liệt kê được **15 loại đơn phổ biến** (xin phép nghỉ, xác nhận SV, transcript, bảo lưu, chuyển ngành, khiếu nại điểm...) và xác định **3 nhóm user chính** (Sinh viên, Nhân viên Phòng ĐT, Người phê duyệt). Tuy nhiên em chưa chắc mình đã bao phủ hết các use case thực tế — đặc biệt là các **edge case** hoặc các **luồng nghiệp vụ phức tạp**. Em xin nêu ra 3 edge case cụ thể mà em đang phân vân:

**Edge Case 1 — Đơn cần kèm minh chứng (giấy tờ đi kèm):**
- **Ví dụ cụ thể:** *Đơn xin nghỉ phép dài hạn* (cần kèm giấy khám bệnh/giấy xuất viện), *Đơn xin miễn học phần* (cần kèm bảng điểm từ trường cũ hoặc chứng chỉ quốc tế), *Đơn xin hỗ trợ tài chính* (cần kèm giấy xác nhận hộ nghèo/giấy chứng nhận hoàn cảnh gia đình).
- **Câu hỏi chưa giải đáp được:** Khi SV nộp đơn kèm minh chứng, hệ thống nên xử lý theo **hướng nào**?
  - **(A) AI validate giấy tờ đi kèm tự động:** Hệ thống dùng OCR đọc giấy khám bệnh, kiểm tra xem có đúng là giấy khám bệnh không, có đủ thông tin (tên bệnh viện, ngày khám, chẩn đoán) không → nếu thiếu thì tự động yêu cầu SV bổ sung.
  - **(B) Chỉ kiểm tra "có đính kèm hay không":** Hệ thống validate: loại đơn này cần 2 giấy tờ đi kèm → SV chỉ upload 1 → cảnh báo "Thiếu giấy tờ". Nhưng **không validate nội dung** giấy tờ → để NV Phòng ĐT đọc và kiểm tra.
  - **(C) Hoàn toàn để NV xử lý:** Hệ thống không can thiệp, NV tự kiểm tra số lượng và nội dung giấy tờ đính kèm.
- **Em đang nghiêng về hướng (B) cho MVP** — vì validate nội dung giấy tờ y tế/pháp lý rất phức tạp và rủi ro sai cao, nhưng check "có đính kèm đủ file không" thì đơn giản và hữu ích ngay.

**Edge Case 2 — Multi-step Approval Workflow (Luồng phê duyệt nhiều bước)**

Đây không chỉ là edge case — **đây là bài toán kiến trúc cốt lõi** ảnh hưởng đến toàn bộ hệ thống. Em cần hỏi mentor để làm rõ.

- **Bản chất vấn đề:** Mỗi loại đơn có một "hành trình phê duyệt" (approval roadmap) riêng, đi qua các phòng ban khác nhau, với số bước khác nhau. Nếu không xác định rõ roadmap này → hệ thống không thể:
  - ✅ Tự động chuyển đơn sang đúng người duyệt tiếp theo
  - ✅ Hiển thị đúng stepper trên Student Portal (SV cần thấy "đơn em đang ở bước 2/4")
  - ✅ Tự động cập nhật trạng thái khi approver bấm "Duyệt"

- **Nhưng để define được roadmap → cần xác định PHẠM VI trước:**

  | Phạm vi | Hệ quả cho Multi-step Workflow |
  |---|---|
  | **Riêng VinUni** | Em có thể khảo sát trực tiếp quy trình VinUni → define chính xác roadmap cho từng loại đơn → hard-code luồng phê duyệt cụ thể. Ví dụ: "Đơn bảo lưu ở VinUni đi qua đúng 2 bước: Phó Khoa → Phòng ĐT." |
  | **Nhiều trường ĐH** | Mỗi trường có quy trình khác nhau (cùng Đơn bảo lưu nhưng trường A cần 2 cấp, trường B cần 3 cấp) → **bắt buộc phải thiết kế workflow engine configurable** (admin tự cấu hình chuỗi phê duyệt cho từng loại đơn). Effort lớn hơn nhiều. |

- **Ví dụ minh họa — khi đã biết phạm vi (giả sử VinUni):**

  ```
  Đơn xác nhận SV (2 bước):
  ┌──────┐    ┌────────────────┐    ┌──────────┐
  │ Nộp  │ →  │ Phòng ĐT duyệt│ →  │ Hoàn thành│
  └──────┘    └────────────────┘    └──────────┘
  SV thấy:   [✅ Đã nộp] → [⏳ Chờ duyệt] → [✅ Hoàn thành]

  Đơn chuyển ngành (4 bước):
  ┌──────┐    ┌────────────┐    ┌────────────┐    ┌──────────┐    ┌──────────┐
  │ Nộp  │ →  │ Trưởng Khoa│ →  │ Trưởng Khoa│ →  │ Phòng ĐT │ →  │ Hoàn thành│
  │      │    │ cũ duyệt   │    │ mới duyệt  │    │ xử lý    │    │          │
  └──────┘    └────────────┘    └────────────┘    └──────────┘    └──────────┘
  SV thấy:   [✅ Nộp] → [✅ Khoa cũ OK] → [⏳ Chờ Khoa mới] → [○ Phòng ĐT] → [○ Xong]
  ```

- **Chuỗi câu hỏi cần hỏi mentor (theo thứ tự logic):**

  1. **Xác định phạm vi:** "Hệ thống này thiết kế riêng cho VinUni hay cần phục vụ nhiều trường?" → *Câu hỏi này quyết định mọi thứ phía sau.*
  2. **Nếu riêng VinUni:** "Em có thể lấy được quy trình phê duyệt cụ thể của từng loại đơn ở VinUni không? (Ví dụ: Đơn bảo lưu đi qua những phòng ban nào, ai ký?)"
  3. **Nếu nhiều trường:** "Em có cần thiết kế workflow engine (cho phép admin cấu hình chuỗi phê duyệt riêng cho từng loại đơn) không? Hay giữ đơn giản cho MVP?"
  4. **Về cập nhật trạng thái:** "Khi Trưởng Khoa cũ bấm 'Duyệt', trạng thái đơn sẽ tự động chuyển sang bước tiếp theo (Chờ Trưởng Khoa mới) — hệ thống tự chuyển dựa trên roadmap đã cấu hình. Em hiểu đúng không, hay anh có cách tiếp cận khác?"

- **Tại sao câu hỏi này quan trọng:** Nếu không làm rõ → Student Portal hiển thị sai (SV không biết đơn đang ở bước mấy), auto-routing không hoạt động đúng (đơn không tự chuyển sang người duyệt tiếp), và NV vẫn phải chuyển đơn bằng tay → **chưa giải quyết được vấn đề gốc**.

**Edge Case 3 — Đơn bị trả lại yêu cầu bổ sung:**
- **Ví dụ cụ thể:** SV nộp *Đơn xin miễn học phần* nhưng thiếu bảng điểm chứng minh → NV yêu cầu SV upload thêm → SV bổ sung → đơn quay lại queue xử lý.
- **Vấn đề:** Đơn bị "bounce" qua lại giữa SV và NV bao nhiêu lần thì nên giới hạn? Trạng thái "Cần bổ sung" có SLA riêng không?

**Câu hỏi cụ thể cho mentor:**
- Với **Edge Case 1** (đơn kèm minh chứng): Anh khuyên em nên theo hướng **(A)**, **(B)** hay **(C)** cho MVP? Em nghiêng về (B) — anh thấy có hợp lý không?
- Với **Edge Case 2 + 3** (multi-level approval + đơn trả lại): Anh có kinh nghiệm thiết kế luồng phê duyệt nhiều cấp trong thực tế không? Có "best practice" nào em nên follow?
- Ngoài 3 edge case trên, anh có thể gợi ý thêm những **use case hoặc nghiệp vụ nào** mà em có thể bỏ sót không?
- Với MVP, anh khuyên em nên **tập trung vào bao nhiêu loại đơn** là đủ để validate? (Em đang dự kiến chọn 3-5 loại đơn phổ biến nhất cho pilot)

---

## Câu hỏi 2: Nếu VinUni không phản hồi thì xử lý thế nào?

**Context cho mentor:**  
Để thiết kế hệ thống chính xác, em cần biết rõ **nghiệp vụ thực tế** của đơn vị sử dụng: các loại đơn cụ thể, quy trình xử lý hiện tại (ai nhận → ai duyệt → bao lâu), các bộ phận liên quan, và các pain point thực sự. Em đã xây dựng Research Brief dựa trên nghiên cứu tổng quát về ĐH Việt Nam, nhưng nếu không có input trực tiếp từ phía VinUni (hoặc đơn vị sử dụng), em sẽ gặp rủi ro thiết kế sai nghiệp vụ.

**Câu hỏi cụ thể:**
- Trong trường hợp bên VinUni **không trả lời hoặc chậm phản hồi** các câu hỏi liên quan đến nghiệp vụ (các loại đơn thực tế, bộ phận xử lý, vấn đề họ đang gặp), thì em nên:
  - **Tự giả định (assume)** dựa trên research rồi validate sau?
  - Hay **chờ đợi** cho đến khi có câu trả lời?
  - Hay có **cách nào khác** để thu thập thông tin mà không cần đợi phản hồi chính thức? (ví dụ: quan sát trực tiếp, phỏng vấn SV đã từng nộp đơn, xem mẫu đơn công khai trên website trường...)
- Anh có kinh nghiệm gì khi **stakeholder không responsive** trong giai đoạn thu thập yêu cầu?

---

## Câu hỏi 3: Phạm vi thiết kế — riêng VinUni hay generic?

**Context cho mentor:**  
Em đang phân vân giữa 2 hướng thiết kế:
- **(A) Thiết kế riêng cho VinUni:** Tối ưu cho nghiệp vụ cụ thể của VinUni, nhưng hạn chế về khả năng mở rộng sang trường khác.
- **(B) Thiết kế generic (cấu hình được):** Hệ thống có thể config loại đơn, luồng phê duyệt, phòng ban — áp dụng cho nhiều trường. Nhưng effort design lớn hơn.

Ngoài ra, nếu thiết kế riêng cho VinUni, em cần xác định **quy mô người dùng** để sizing hạ tầng đúng (VinUni là trường nhỏ ~1.000-2.000 SV, rất khác với trường 30.000 SV).

**Câu hỏi cụ thể:**
- Anh khuyên em nên theo hướng **(A)** hay **(B)**?
- Nếu theo hướng (A) — riêng VinUni, anh có biết **quy mô cụ thể** không ạ? (số SV, số phòng ban liên quan, số loại đơn thực tế)
- Việc chọn hướng này có ảnh hưởng đến **tiêu chí đánh giá dự án** không?

---

## Câu hỏi 4: Tài nguyên được cấp để triển khai

**Context cho mentor:**  
Dự án có thành phần AI là core (OCR tiếng Việt + NLP Classification + Entity Extraction). Để build các thành phần này, em cần xác định rõ tài nguyên vì nó quyết định trực tiếp **phương án kỹ thuật**:

| Tài nguyên | Nếu được cấp → phương án | Nếu KHÔNG có → phương án |
|---|---|---|
| **API Key (GPT/Gemini/Claude)** | Dùng LLM API cho classify + extract (nhanh, chính xác cao) | Phải dùng open-source model (tốn effort hơn) |
| **GPU (để train model)** | Fine-tune PhoBERT hoặc model riêng cho tiếng Việt | Chỉ dùng pre-trained, hạn chế accuracy |
| **Cloud (hosting)** | Deploy lên cloud, accessible mọi nơi | Deploy local/self-hosted, hạn chế scalability |

**Câu hỏi cụ thể:**
- Em có được cấp **API key** (ví dụ OpenAI, Google Gemini, hoặc service AI nào) để bắt đầu build phần AI không ạ?
- Em có được cấp **GPU** (hoặc thời gian trên GPU cluster) nếu cần train/fine-tune model không?
- Em có được cung cấp **tài khoản cloud** (GCP, AWS, Azure...) để deploy hệ thống không?
- Nếu không được cấp, em nên **tự lo tài nguyên** hay **đề xuất giải pháp khác** (dùng free tier, dùng Colab, hoặc chuyển sang hướng rule-based)?

---

## Câu hỏi 5: Open-source model hay dùng API thương mại?

**Context cho mentor:**  
Đây là quyết định kiến trúc quan trọng ảnh hưởng đến cost, accuracy, và timeline:

| Tiêu chí | Open-source (PhoBERT, Qwen, Llama) | API thương mại (GPT, Gemini, Claude) |
|---|---|---|
| **Chi phí** | Miễn phí license, tốn GPU train | Trả per-request, không cần GPU |
| **Accuracy tiếng Việt** | Cần fine-tune, ban đầu có thể thấp | Cao sẵn (đặc biệt GPT-4, Gemini) |
| **Customization** | Toàn quyền, fine-tune theo data trường | Hạn chế, chỉ prompt engineering |
| **Privacy** | Data không ra ngoài | Data gửi lên server bên thứ 3 |
| **Time to MVP** | Lâu hơn (cần train, deploy) | Nhanh hơn (call API là chạy) |

Em đang **nghiêng về phương án hybrid**: Dùng API thương mại cho MVP (ra sản phẩm nhanh), rồi chuyển dần sang open-source model đã fine-tune khi có data thực.

**Câu hỏi cụ thể:**
- Theo anh, với timeline của khóa học, em nên **ưu tiên tốc độ ra MVP** (dùng API) hay **ưu tiên ownership** (tự train model)?
- Nếu dùng API thương mại, **data privacy** có phải là concern lớn trong bài toán này không? (vì data là thông tin SV)
- Phương án hybrid có hợp lý không, hay anh có đề xuất khác?

---

## Câu hỏi 6: Kinh nghiệm thu thập use case & xây dựng sản phẩm

**Context cho mentor:**  
Em nhận ra bước **thu thập yêu cầu người dùng** là phần khó nhất — khó hơn cả code. Trong Research Brief, em đã tự xây dựng 5 User Personas và 15 loại đơn dựa trên nghiên cứu thị trường, nhưng em không chắc độ chính xác so với thực tế. Em cũng gặp khó khăn trong việc **phân biệt "user muốn gì" vs "user thực sự cần gì"**.

**Câu hỏi cụ thể:**
- Anh có **tips hoặc framework** nào khi phỏng vấn user để lấy use case không? (ví dụ: cách đặt câu hỏi mở, cách tránh leading questions...)
- Khi build sản phẩm liên quan đến **workflow automation** hoặc **document processing**, anh có gặp bài học nào đáng nhớ không? (những sai lầm phổ biến, những thứ tưởng đơn giản nhưng phức tạp...)
- Anh thường dùng công cụ/phương pháp gì để **validate use case** trước khi code? (Prototype giấy? User interview? A/B test?)

---

## Câu hỏi 7: Tư vấn / Góp ý chung về chủ đề

**Context cho mentor:**  
Em đã hoàn thành Research Brief (Bước 1) và PRD (Bước 2), bao gồm: phân tích 6 đối thủ quốc tế, xác định gap thị trường (thiếu OCR/AI cho scan tiếng Việt), thiết kế 20 User Stories, 10 Core Features, wireframes 5 màn hình, và Feature Priority Matrix. Em cũng đã làm MVP Canvas theo framework Problem → MVP.

**Câu hỏi mở:**
- Nhìn tổng quan, anh thấy hướng đi của dự án có **missing gì lớn** không?
- Có **rủi ro nào** mà em chưa nhìn thấy?
- Nếu anh là người build dự án này, anh sẽ **bắt đầu từ đâu** trong tuần đầu tiên?
- Có **lời khuyên nào** anh muốn chia sẻ cho em khi làm dự án kiểu product + AI engineering này?

---

## Checklist chuẩn bị trước buổi Office Hour

- [ ] Đọc lại tài liệu Research Brief + PRD để trả lời nếu mentor hỏi ngược
- [ ] Mở sẵn MVP Canvas (1-Pager) để trình bày tổng quan nhanh nếu cần
- [ ] Chuẩn bị notepad/doc để ghi chép feedback của mentor
- [ ] Ưu tiên hỏi câu **2, 3, 4** trước (ảnh hưởng trực tiếp đến hướng đi)
- [ ] Nếu hết thời gian, câu **6, 7** có thể hỏi qua chat/email sau

---

> **Ghi chú:** Sau buổi office hour, cập nhật lại tài liệu này với phần **"Feedback từ Mentor"** cho mỗi câu hỏi để làm tư liệu cho các bước tiếp theo.
