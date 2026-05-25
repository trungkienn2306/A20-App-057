# AI20K-013 — Problem → MVP Canvas (1-Pager)
## Academic Document Workflow

**Mã dự án:** AI20K-013  
**Ngày tạo:** 04/04/2026  
**Nguồn dữ liệu:** Bước 1 (Research Brief) + Bước 2 (PRD)

> **Nguyên tắc viết (Speaker Cheat Sheet):**
> 1. Bắt đầu bằng problem, không phải bằng sản phẩm.
> 2. Persona phải đủ hẹp mới ra được quyết định build.
> 3. MVP không bao giờ là bản mini của một hệ sinh thái.
> 4. AI chỉ là cách làm, không phải là giá trị cốt lõi.
> 5. Team làm product mạnh là team biết bỏ đúng thứ.

---

## [1] Target User — Ai là người dùng chính?

> *Cheat Sheet #02: Persona phải đủ hẹp mới ra được quyết định build.*

**Primary Persona (Thu hẹp tối đa):**

**Nhân viên Phòng Đào tạo** — Cô Trần Thị Hương, 38 tuổi, chuyên viên xử lý đơn từ tại một trường ĐH quy mô 15.000 SV. Mỗi kỳ cô xử lý hơn 5.000 đơn bằng tay, với 20% đơn bị gửi nhầm phòng. Cuối kỳ, cô dành hơn nửa ngày làm việc chỉ để trả lời SV hỏi "đơn em đến đâu rồi?".

**Secondary Persona:**

**Sinh viên** — Nguyễn Minh Anh, năm 3, khoa CNTT. Dùng smartphone là chủ yếu. Muốn nộp đơn mà không phải đến trường, và muốn biết đơn đang ở bước nào mà không phải gọi điện hỏi.

*→ Tại sao thu hẹp? Nếu Nhân viên Phòng ĐT (người xử lý trung tâm) không dùng, hệ thống không vận hành được. SV là người hưởng lợi, nhưng NV là người quyết định adoption. Build cho NV trước.*

---

## [2] Job-to-be-done — Công việc cần hoàn thành

> *Cheat Sheet #01: Bắt đầu bằng problem, không phải bằng sản phẩm.*

**Công việc cốt lõi (JTBD) của từng persona:**

**Nhân viên Phòng ĐT:**
- "Khi nhận được một tờ đơn (scan/ảnh/giấy), tôi cần **biết ngay đây là loại đơn gì, thông tin SV là ai, và đơn này thuộc trách nhiệm phòng/khoa nào** → để tôi xử lý nhanh mà không phải đọc kỹ, tìm kiếm tay, hoặc chuyển nhầm."

**Sinh viên:**
- "Khi tôi cần làm một thủ tục hành chính (xin phép, xác nhận, bảo lưu...), tôi cần **nộp đơn từ xa và biết chắc rằng đơn của mình đang được xử lý** → để tôi không phải nghỉ học lên trường nộp, và không phải lo lắng gọi hỏi liên tục."

*→ Lưu ý: JTBD không nhắc đến AI, OCR, hay bất kỳ technology nào. Đây là công việc thuần túy, technology-agnostic.*

---

## [3] Pain Point — Nỗi đau hiện tại

> *Cheat Sheet #01: Bắt đầu bằng problem — phải đau đủ lớn mới đáng build.*

| # | Pain Point | Ai đau? | Bằng chứng / Số liệu |
|---|---|---|---|
| P1 | **20% đơn bị gửi nhầm phòng/khoa** → xử lý lại từ đầu, SV chờ thêm 1-3 ngày | NV + SV | ~1.000 đơn/kỳ bị routing sai |
| P2 | **SV không biết đơn đang ở đâu** → gọi/đến hỏi liên tục, tạo áp lực ngược lên NV | SV + NV | NV mất ~30% thời gian trả lời câu hỏi trạng thái |
| P3 | **NV phải đọc thủ công + nhập tay** thông tin từ file scan/giấy vào hệ thống | NV | 5.000+ đơn/kỳ x nhập tay = ~1.200 giờ công/kỳ |
| P4 | **Mất trung bình 3 ngày xử lý 1 đơn** (thủ tục đơn giản như xác nhận SV) | SV | SV phải nghỉ học đi lấy giấy xác nhận |
| P5 | **Lãnh đạo không có data** để biết phòng nào chậm, loại đơn nào tồn đọng | Quản lý | 0% visibility → 0% khả năng cải tiến |

*→ Pain point lớn nhất (gốc rễ): Không có hệ thống tập trung → đơn giấy phân tán → không tracking được → routing sai → chậm trễ → mất lòng tin SV.*

---

## [4] Current Workaround — Hiện tại họ đang xoay xở thế nào?

> *Nếu workaround đã đủ tốt → không đáng build. Phải chứng minh workaround hiện tại KHÔNG thể scale.*

| Workaround hiện tại | Tại sao KHÔNG hiệu quả? |
|---|---|
| **Sổ tay + Excel** để ghi nhận và theo dõi đơn | Không search được, không alert được, phụ thuộc 1 người. Mất sổ = mất data. |
| **SV tự đến phòng nộp đơn giấy** | Mất thời gian, nhầm phòng thì quay lại. Mùa cao điểm phải xếp hàng hàng giờ. |
| **Gọi điện / Zalo hỏi trạng thái** | NV bị spam liên tục, mất 2h/ngày chỉ trả lời "đơn em đến đâu rồi". Không scale. |
| **Email nộp đơn scan/PDF** | Nằm trong inbox, dễ quên/lọt. Không có workflow tự động. NV phải mở từng file, đọc bằng mắt. |
| **Phần mềm quản lý ĐT (Edusoft/Unisoft)** | Chỉ quản lý học vụ, KHÔNG có module xử lý đơn từ. SV vẫn phải nộp giấy song song. |

*→ Kết luận: Không workaround nào giải quyết được "vòng lặp": nộp → nhầm → chờ → hỏi → chờ. Và không workaround nào scale được khi lượng đơn tăng 3-5x cuối kỳ.*

---

## [5] Problem Statement — Phát biểu vấn đề

> *Cheat Sheet #01 + #04: Bắt đầu bằng problem. AI chỉ là cách làm, không phải giá trị cốt lõi.*

> **"Phòng đào tạo các trường đại học xử lý hơn 5.000 đơn/kỳ bằng quy trình thủ công (giấy, email, Excel), dẫn đến 20% đơn bị gửi nhầm bộ phận và thời gian xử lý trung bình lên tới 3 ngày. Sinh viên không có cách nào theo dõi trạng thái đơn, phải liên tục gọi điện hoặc đến trường hỏi — tạo thêm áp lực cho nhân viên vốn đã quá tải. Chúng ta cần một hệ thống tập trung để nhận đơn, tự động phân loại + chuyển đúng nơi, và cho phép sinh viên tự theo dõi trạng thái — giảm thời gian xử lý xuống dưới 1 ngày và xóa bỏ nỗi đau 'nộp vào hộp đen'."**

*→ Lưu ý: Problem statement KHÔNG nhắc đến OCR, AI, hay bất kỳ technology cụ thể nào. Giá trị cốt lõi là "nhanh hơn, đúng hơn, minh bạch hơn" — AI chỉ là phương tiện để đạt mục tiêu đó.*

---

## [6] Core Outcome — Kết quả cốt lõi mong muốn

> *Cheat Sheet #04: AI chỉ là cách làm. Outcome mới là giá trị.*

**Kết quả cốt lõi (KHÔNG phải tính năng):**

| # | Core Outcome | Chỉ số mục tiêu | Hiện tại |
|---|---|---|---|
| O1 | **Đơn đến đúng nơi xử lý ngay lần đầu** | Tỷ lệ routing đúng > 98% | 80% (sai 20%) |
| O2 | **SV biết đơn mình đang ở đâu — bất cứ lúc nào** | 0 cuộc gọi hỏi trạng thái | >50% SV phải gọi hỏi |
| O3 | **Thời gian xử lý đơn giảm mạnh** | < 8 giờ / đơn | 3 ngày |
| O4 | **NV không phải nhập tay thông tin từ bản scan** | >90% thông tin tự động | 0% (100% nhập tay) |

*→ Đây mới là thứ ta "bán" cho trường đại học. Không ai mua "OCR engine" — họ mua "xử lý đơn nhanh gấp 9 lần, không nhầm phòng, SV không phàn nàn".*

---

## [7] MVP Features — Xây gì / KHÔNG xây gì?

> *Cheat Sheet #03: MVP không bao giờ là bản mini của một hệ sinh thái.*
> *Cheat Sheet #05: Team làm product mạnh là team biết bỏ đúng thứ.*

### What to build — Chỉ đủ để validate 4 Core Outcomes

| # | Feature | Phục vụ Outcome nào? | Lý do phải có |
|---|---|---|---|
| 1 | **Upload đơn (ảnh/scan/PDF) + E-Form** | O1, O3 | Điểm vào duy nhất — thay thế nộp giấy |
| 2 | **OCR trích xuất text tiếng Việt** | O4 | Nền tảng để classify + extract — không có thì NV vẫn nhập tay |
| 3 | **AI phân loại loại đơn (15+ loại)** | O1 | Giải quyết trực tiếp 20% sai routing |
| 4 | **Auto-extract thông tin (Tên, MSSV, Khoa)** | O4 | Giảm 90% công nhập liệu |
| 5 | **Auto-route đến đúng phòng/khoa** | O1 | Đơn tự chuyển đúng nơi |
| 6 | **SV Portal — Theo dõi trạng thái real-time** | O2 | Xóa bỏ "hộp đen" — SV tự xem |
| 7 | **Staff Dashboard + Xử lý đơn** | O3 | NV quản lý tập trung, xử lý nhanh |
| 8 | **Phê duyệt đơn (Approve/Reject)** | O3 | Quy trình business cốt lõi |
| 9 | **Email notification khi đổi trạng thái** | O2 | Giảm SV gọi hỏi |

### (What NOT to build) — v1

| # | Feature BỎ ĐI | Lý do bỏ (theo Cheat Sheet) |
|---|---|---|
| 1 | AI Chatbot hỗ trợ SV | **#03** — MVP không phải hệ sinh thái. Tracking portal đã đủ giảm câu hỏi. |
| 2 | Tích hợp SIS (kéo điểm/học phí SV) | **#03** — Phụ thuộc hệ thống trường, không kiểm soát được. Phase 2. |
| 3 | Chữ ký điện tử (E-Signature) | **#05** — Nice-to-have, approve/reject + ghi chú đã đủ cho v1. |
| 4 | Template builder (no-code) | **#05** — Admin config trực tiếp trong DB. No-code builder là luxury. |
| 5 | Analytics Dashboard nâng cao | **#05** — Staff Dashboard cơ bản đã đủ. Biểu đồ fancy build sau. |
| 6 | Offline/PWA mode | **#05** — Phức tạp, low priority. SV có 4G. |
| 7 | Multi-language (Anh/Việt) | **#05** — Focus tiếng Việt 100%. Anh ngữ build sau. |
| 8 | Blockchain audit trail | **#05** — Overkill. Database log thông thường là đủ. |
| 9 | Push notification (mobile) | **#05** — Email là đủ. Push cần build app/PWA riêng. |

*→ MVP = 9 features to build, 9 features to drop. Đúng tinh thần "biết bỏ đúng thứ".*

---

## [8] Validation Metric — Đo lường xác nhận MVP thành công

> *Không có metric → không biết thành hay bại. Đây là thước đo duy nhất để quyết định: tiếp tục build hay pivot?*

### Metrics cho giai đoạn Pilot (1-2 khoa, 4 tuần)

| # | Metric | Mục tiêu | Cách đo | Fail threshold |
|---|---|---|---|---|
| M1 | **AI Classification Accuracy** | > 90% (tuần 1), > 95% (tuần 4) | So sánh loại đơn AI classify vs. NV xác nhận thực tế | < 80% → AI chưa sẵn sàng |
| M2 | **Routing Accuracy** | > 95% đơn đến đúng phòng/khoa | Tỷ lệ đơn NV phải "chuyển phòng khác" | < 85% → routing engine cần fix |
| M3 | **Processing Time** | < 8 giờ/đơn (trung bình) | Timestamp: lúc nộp → lúc hoàn thành | > 24 giờ → chưa cải thiện đủ |
| M4 | **Status Inquiry Calls** | Giảm > 70% số cuộc gọi hỏi trạng thái | NV tự đếm hoặc log hệ thống điện thoại | Giảm < 30% → portal chưa đủ hữu ích |
| M5 | **NV Adoption Rate** | > 80% đơn mới được xử lý trên hệ thống | Tổng đơn trên hệ thống / Tổng đơn thực tế | < 50% → NV quay lại dùng Excel |
| M6 | **SV Submission Success** | > 90% SV nộp thành công lần đầu | Tỷ lệ upload thành công / tổng lượt thử | < 70% → UX có vấn đề |

### Quyết định sau Pilot

| Kết quả | Quyết định |
|---|---|
| **5-6/6 metrics đạt** | Scale lên toàn trường + Phase 2 features |
| **3-4/6 metrics đạt** | Fix issues, chạy pilot thêm 2-4 tuần |
| **< 3/6 metrics đạt** | Dừng lại, phỏng vấn user, xem xét pivot |

---

> **Tóm lại:** Tài liệu này phân tích dự án qua lens **"Problem → MVP"** chứ không phải **"Technology → Features"**. Giá trị cốt lõi là **xử lý đơn nhanh hơn, đúng hơn, minh bạch hơn** — AI (OCR, Classification) chỉ là phương tiện kỹ thuật để hiện thực hóa giá trị đó. MVP chỉ build đúng 9 thứ cần, và biết bỏ 9 thứ chưa cần.
