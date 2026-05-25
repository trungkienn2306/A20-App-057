# AI20K-013 — BƯỚC 1: RESEARCH BRIEF
## Xử Lý Đơn Từ Tự Động — Academic Document Workflow

| Mục | Nội dung |
|---|---|
| **Mã dự án** | AI20K-013 |
| **Lĩnh vực** | A. Đại học |
| **Loại giải pháp** | Workflow Automation + AI (OCR, Classification) |
| **Ngày tạo** | 04/04/2026 |
| **Phiên bản** | v1.0 |

---

## Mục lục

1. [Bối cảnh và Tổng quan vấn đề](#1-bối-cảnh-và-tổng-quan-vấn-đề)
2. [User Persona — Ai là người dùng chính?](#2-user-persona--ai-là-người-dùng-chính)
3. [Problem Statement — Vấn đề cốt lõi](#3-problem-statement--vấn-đề-cốt-lõi)
4. [Competitor Analysis — Phân tích đối thủ](#4-competitor-analysis--phân-tích-đối-thủ)
5. [Gap Analysis — Khoảng trống thị trường](#5-gap-analysis--khoảng-trống-thị-trường)
6. [Điểm khác biệt đề xuất của hệ thống](#6-điểm-khác-biệt-đề-xuất-của-hệ-thống)
7. [Kết luận và Hướng đi](#7-kết-luận-và-hướng-đi)

---

## 1. Bối cảnh và Tổng quan vấn đề

### 1.1 Thực trạng xử lý đơn từ tại các trường đại học

Tại hầu hết các trường đại học (đặc biệt tại Việt Nam), quy trình xử lý đơn từ sinh viên vẫn mang tính **thủ công (manual), phân tán (decentralized) và thiếu tính minh bạch (untransparent)**:

| Chỉ số | Giá trị hiện trạng |
|---|---|
| **Khối lượng đơn/kỳ** | ~5.000+ hồ sơ (xin nghỉ học, xác nhận, bảng điểm, bảo lưu, v.v.) |
| **Tỷ lệ định tuyến (routing) sai đơn vị** | ~20% |
| **Thời gian xử lý trung bình** | 3 ngày/đơn |
| **Số loại đơn phổ biến** | 15+ loại |
| **Tỷ lệ sinh viên truy vấn trạng thái hồ sơ** | Cao (ước tính >50%) |
| **Phương thức nộp đơn** | Giấy, PDF qua email, đến trực tiếp phòng ban |

### 1.2 Quy trình xử lý đơn hiện tại (AS-IS)

```mermaid
flowchart TD
    A[SV viết/in đơn giấy] --> B[Nộp trực tiếp tại phòng ban]
    B --> C{Đúng phòng ban?}
    C -->|Không - 20%| D[Chuyển hướng SV đến phòng khác]
    D --> B
    C -->|Đúng| E[Nhân viên tiếp nhận, ghi sổ]
    E --> F[Chuyển đơn đến người phê duyệt]
    F --> G{Phê duyệt?}
    G -->|Từ chối| H[Thông báo SV - thường qua ĐT]
    G -->|Đồng ý| I[Xử lý nghiệp vụ]
    I --> J[Trả kết quả cho SV]
    J --> K[Lưu trữ hồ sơ giấy]

    style D fill:#ff6b6b,color:#fff
    style K fill:#ffa94d,color:#fff
```

### 1.3 Các loại đơn từ phổ biến tại đại học

| # | Loại đơn | Mô tả | Tần suất |
|---|---|---|---|
| 1 | Đơn xin phép nghỉ học | Xin nghỉ có lý do (ốm, việc gia đình) | Rất cao |
| 2 | Đơn xin xác nhận sinh viên | Xác nhận đang là SV để vay vốn, miễn nghĩa vụ | Rất cao |
| 3 | Đơn xin cấp bảng điểm (Transcript) | Bảng điểm tiếng Việt/Anh | Cao |
| 4 | Đơn bảo lưu kết quả học tập | Tạm dừng học 1-2 kỳ | Trung bình |
| 5 | Đơn xin chuyển ngành/chuyên ngành | Thay đổi ngành học | Thấp |
| 6 | Đơn xin miễn/hoãn học phần | Miễn học phần đã hoàn thành tương đương | Trung bình |
| 7 | Đơn khiếu nại điểm | Phúc khảo, kiểm tra lại kết quả | Trung bình |
| 8 | Đơn xin gia hạn nộp hồ sơ/đồ án | Đề nghị gia hạn thời gian nộp bài | Cao |
| 9 | Đơn xin học lại/thi lại | Đăng ký học lại học phần rớt | Cao |
| 10 | Đơn xin cấp giấy giới thiệu | Giới thiệu đi thực tập, liên hệ cơ quan | Trung bình |
| 11 | Đơn xin rút học phần | Rút môn đã đăng ký sau deadline | Thấp |
| 12 | Đơn xin hỗ trợ tài chính/học bổng | Miễn giảm học phí, xét học bổng | Trung bình |
| 13 | Đơn xin xác nhận hoàn thành chương trình | Xác nhận đủ điều kiện tốt nghiệp | Cao (cuối kỳ) |
| 14 | Đơn xin cấp lại thẻ SV | Mất/hỏng thẻ sinh viên | Thấp |
| 15 | Đơn xin chuyển trường | Chuyển đến/đi trường khác | Rất thấp |

---

## 2. User Persona — Ai là người dùng chính?

### 2.1 Persona 1: Sinh viên (Primary User)

| Thuộc tính | Mô tả |
|---|---|
| **Tên đại diện** | Nguyễn Minh Anh — SV năm 3, Khoa CNTT |
| **Tuổi** | 20-22 |
| **Quy mô** | ~10,000-30,000 SV/trường |
| **Thiết bị sử dụng** | Smartphone (chủ yếu), laptop |
| **Kỹ năng công nghệ** | Trung bình-Cao (Gen Z, quen dùng app) |
| **Mục tiêu** | Tối ưu hóa quy trình nộp hồ sơ (remote submission), theo dõi trạng thái tiến độ (workflow status), và nhận kết quả trực tuyến. |
| **Điểm nghẽn (Pain points)** | - Thiếu thông tin về đơn vị tiếp nhận hồ sơ phù hợp. |
| | - Bất tiện trong việc di chuyển trực tiếp đến trường để nộp hồ sơ. |
| | - Thiếu cơ chế theo dõi trạng thái hồ sơ theo thời gian thực. |
| | - Thời gian xử lý kéo dài (3-5 ngày). |
| | - Cần bổ sung tài liệu minh chứng nhiều lần do thiếu hướng dẫn. |
| **Hành vi** | Ưu tiên các dịch vụ tự phục vụ (self-service) thông qua ứng dụng di động. |
| **Trích dẫn (Quote)** | *"Quy trình nộp đơn xác nhận kéo dài cả tuần do sai lệch về đơn vị tiếp nhận, gây ảnh hưởng đến kế hoạch cá nhân."* |

### 2.2 Persona 2: Nhân viên Phòng Đào tạo / Phòng Công tác SV

| Thuộc tính | Mô tả |
|---|---|
| **Tên đại diện** | Trần Thị Hương — Chuyên viên Phòng Đào tạo |
| **Tuổi** | 30-45 |
| **Quy mô** | 5-15 nhân viên/phòng |
| **Thiết bị sử dụng** | PC bàn, hệ thống quản lý đào tạo (nếu có) |
| **Kỹ năng công nghệ** | Trung bình (quen Excel, Word, email) |
| **Mục tiêu** | Tối ưu hóa hiệu suất xử lý, giảm thiểu sai sót định tuyến (routing errors), giảm tải khối lượng công việc. |
| **Điểm nghẽn (Pain points)** | - Tỷ lệ hồ sơ định tuyến sai bộ phận cao (~20%). |
| | - Thiếu hệ thống quản lý tập trung (sử dụng phương thức thủ công/Excel). |
| | - Khối lượng truy vấn thông tin trạng thái từ sinh viên lớn. |
| | - Áp lực công việc tăng cao trong các đợt cao điểm (lượng hồ sơ tăng 3-5 lần). |
| | - Khó khăn trong việc truy xuất dữ liệu lịch sử hồ sơ. |
| **Hành vi** | Xử lý hồ sơ theo lô (batch processing), ưu tiên theo thời gian tiếp nhận (FIFO). |
| **Trích dẫn (Quote)** | *"Phần lớn thời gian trong đợt cao điểm dành cho việc giải đáp thắc mắc về tình trạng hồ sơ, gây ảnh hưởng đến các nghiệp vụ chuyên môn khác."* |

### 2.3 Persona 3: Lãnh đạo Khoa / Người phê duyệt

| Thuộc tính | Mô tả |
|---|---|
| **Tên đại diện** | PGS.TS Lê Văn Đức — Phó Trưởng Khoa |
| **Tuổi** | 40-55 |
| **Quy mô** | 1-3 người phê duyệt/khoa |
| **Thiết bị sử dụng** | Laptop, smartphone |
| **Kỹ năng công nghệ** | Thấp-Trung bình |
| **Mục tiêu** | Phê duyệt hồ sơ kịp thời, có đầy đủ dữ liệu hỗ trợ ra quyết định (Decision Support Data). |
| **Điểm nghẽn (Pain points)** | - Rủi ro thất lạc hoặc bỏ sót hồ sơ giấy. |
| | - Thiếu dữ liệu ngữ cảnh (contextual data) khi phê duyệt (điểm số, lịch sử hồ sơ học vụ). |
| | - Khó khăn trong việc kiểm soát khối lượng hồ sơ đang chờ xử lý. |
| | - Thiếu thông tin đối soát dẫn đến sai sót trong phê duyệt. |
| **Hành vi** | Thường thực hiện phê duyệt tập trung vào các khung giờ cố định. |
| **Trích dẫn (Quote)** | *"Việc thiếu dữ liệu học vụ đồng bộ tại thời điểm phê duyệt dẫn đến khó khăn trong việc đánh giá tính hợp lệ của hồ sơ sinh viên."* |

### 2.4 Persona 4: Quản trị hệ thống IT (Admin)

| Thuộc tính | Mô tả |
|---|---|
| **Tên đại diện** | Phạm Quốc Bảo — Kỹ sư CNTT, Trung tâm CNTT trường |
| **Tuổi** | 28-40 |
| **Quy mô** | 2-5 người/trường |
| **Kỹ năng công nghệ** | Cao |
| **Mục tiêu** | Triển khai và vận hành hệ thống ổn định; tích hợp dữ liệu đồng bộ với SIS/LMS. |
| **Điểm nghẽn (Pain points)** | - Kiến trúc hệ thống cũ thiếu khả năng kết nối (API). |
| | - Dữ liệu bị phân tán (Data Silos). |
| | - Khó khăn trong việc trích xuất các báo cáo phân tích tổng hợp. |
| | - Đảm bảo tính bảo mật và toàn vẹn dữ liệu cá nhân là yêu cầu tiên quyết. |
| **Trích dẫn (Quote)** | *"Sự phụ thuộc vào cấu hình mã nguồn mỗi khi phát sinh loại biểu mẫu mới gây cản trở tính linh hoạt của hệ thống."* |

### 2.5 Persona 5: Ban Giám hiệu / Quản lý cấp cao

| Thuộc tính | Mô tả |
|---|---|
| **Tên đại diện** | TS. Nguyễn Thanh Sơn — Phó Hiệu trưởng |
| **Tuổi** | 45-60 |
| **Quy mô** | 2-5 người/trường |
| **Kỹ năng công nghệ** | Thấp-Trung bình |
| **Mục tiêu** | Thủ đắc cái nhìn tổng thể về hiệu suất xử lý hồ sơ, nâng cao chỉ số hài lòng của sinh viên (CSAT). |
| **Điểm nghẽn (Pain points)** | - Thiếu bảng điều khiển quản trị (Executive Dashboard) tổng thể. |
| | - Khó khăn trong việc đánh giá hiệu suất của từng đơn vị tiếp nhận. |
| | - Các phản hồi tiêu cực từ người học ảnh hưởng đến uy tín nhà trường. |
| | - Thiếu dữ liệu định lượng phục vụ cải tiến quy trình nghiệp vụ. |
| **Trích dẫn (Quote)** | *"Việc thiếu hụt dữ liệu thống kê trực quan gây khó khăn trong việc nhận diện các nút thắt cổ chai (bottlenecks) trong quy trình hành chính."* |

---

## 3. Problem Statement — Vấn đề cốt lõi

### 3.1 Phát biểu vấn đề (Problem Statement)

> **Bộ phận quản lý đào tạo** tại các cơ sở giáo dục đại học đối mặt với khối lượng xử lý trung bình trên **5.000 hồ sơ/kỳ**. Hiện trạng ghi nhận **20% hồ sơ bị định tuyến sai (misrouted)**, khiến thời gian chờ đợi trung bình của sinh viên kéo dài đến **3 ngày** kèm theo nhu cầu truy vấn thông tin trạng thái liên tục. Quy trình hiện hành dựa trên **tài liệu giấy thủ công**, thiếu **tính minh bạch về tiến độ (tracking transparency)**, và không có cơ chế **phân loại/điều hướng tự động (automated routing)**. Hệ quả dẫn đến sự quá tải của đội ngũ nhân sự, trải nghiệm người dùng không tối ưu và thiếu hụt dữ liệu phân tích quản trị.

### 3.2 Phân tích nguyên nhân gốc (Root Cause Analysis)

```mermaid
flowchart LR
    subgraph Nguyen_nhan_goc["Nguyen nhan goc"]
        R1[Quy trinh thu cong<br>100% giay to]
        R2[Khong co he thong<br>phan loai tu dong]
        R3[Thieu SOP ro rang<br>cho tung loai don]
        R4[Du lieu phan tan<br>nhieu silo]
    end

    subgraph He_qua["He qua"]
        E1[20% routing sai]
        E2[3 ngay xu ly/don]
        E3[SV hoi lai lien tuc]
        E4[Nhan vien qua tai]
        E5[Mat ho so/kho tra cuu]
        E6[Khong co data de<br>toi uu quy trinh]
    end

    R1 --> E1
    R1 --> E2
    R2 --> E1
    R3 --> E1
    R4 --> E5
    R4 --> E6
    E1 --> E3
    E2 --> E3
    E4 --> E2
```

### 3.3 Tác động kinh doanh (Business Impact)

| Tác động | Ước tính |
|---|---|
| **Thời gian lãng phí do routing sai** | ~1.000 đơn x 1 ngày = **1.000 ngày công SV/kỳ** |
| **Thời gian nhân viên trả lời trạng thái** | ~30% thời gian làm việc (~2h/ngày x 5 NV x 120 ngày = **1.200 giờ/kỳ**) |
| **Chi phí in ấn, lưu trữ giấy** | ~5.000 đơn x 3 trang/đơn x chi phí in/lưu = **tiết kiệm đáng kể nếu số hóa** |
| **Rủi ro mất hồ sơ** | Không thể ước lượng, nhưng ảnh hưởng nghiêm trọng khi xảy ra |
| **Sự hài lòng SV** | Giảm, ảnh hưởng uy tín, tuyển sinh |

---

## 4. Competitor Analysis — Phân tích đối thủ

### 4.1 Tổng quan các sản phẩm trên thế giới

Dưới đây là 6 sản phẩm/nền tảng lớn đang được các trường đại học trên thế giới sử dụng cho workflow đơn từ:

---

### 4.2 Phân tích chi tiết từng đối thủ

#### A. Kuali Build

| Tiêu chí | Chi tiết |
|---|---|
| **Loại** | No-code workflow automation platform |
| **Đối tượng** | Chuyên biệt cho higher education |
| **Khách hàng tiêu biểu** | UC San Diego, Duke University, Indiana University |
| **Điểm mạnh** | - No-code, kéo thả — NV không cần kỹ thuật có thể tự tạo form/workflow |
| | - Thiết kế chuyên biệt cho giáo dục (change of major, travel requests, parking permits) |
| | - Quản lý workspace phân tán (mỗi khoa/phòng tự quản lý) |
| | - Mobile responsive |
| | - Support team được đánh giá cao |
| **Điểm yếu** | - **Reporting hạn chế** — cần tool bên thứ 3 cho phân tích nâng cao |
| | - **Tích hợp phức tạp** với hệ thống legacy |
| | - **Không có OCR/AI classification** tự động từ ảnh/scan |
| | - Không có bản miễn phí |
| **Bài học rút ra** | No-code là key differentiator cho adoption. Thiếu AI/OCR là gap lớn khi SV nộp đơn scan/ảnh |

#### B. DocuWare

| Tiêu chí | Chi tiết |
|---|---|
| **Loại** | Document Management System (DMS) + Workflow |
| **Đối tượng** | Đa ngành (giáo dục, y tế, tài chính) |
| **Điểm mạnh** | - **Quản lý tài liệu toàn diện** — lưu trữ, tìm kiếm full-text, audit trail |
| | - **Bảo mật mạnh** — FERPA compliance, access control chi tiết |
| | - **E-Forms** với conditional logic |
| | - Tích hợp tốt với Microsoft 365 |
| | - Scalable cloud-based |
| **Điểm yếu** | - **Learning curve cao** cho cấu hình phức tạp |
| | - **Chi phí triển khai lớn** (đặc biệt cho trường nhỏ) |
| | - **Không chuyên biệt cho education** — cần customize nhiều |
| | - Workflows phức tạp cần support chuyên gia |
| **Bài học rút ra** | Full-text search và audit trail rất cần thiết. Generic solution = cần adaptation lớn cho workflow giáo dục cụ thể |

#### C. Ellucian Banner

| Tiêu chí | Chi tiết |
|---|---|
| **Loại** | Student Information System (SIS) + Workflow module |
| **Đối tượng** | Trường đại học (Bắc Mỹ chủ yếu) |
| **Khách hàng** | 1,500+ trường ĐH toàn cầu |
| **Điểm mạnh** | - **SIS + Workflow tích hợp sẵn** — dữ liệu SV luôn available |
| | - **Event-driven triggers** — tự động khởi tạo workflow khi có thay đổi DB |
| | - **BPMN workflow modeler** chuẩn |
| | - Ethos API cho tích hợp đa hệ thống |
| **Điểm yếu** | - **Legacy architecture** — kiến trúc cũ, khó deploy AI/ML mới |
| | - **SaaS hạn chế** so với on-premise (mất quyền truy cập DB trực tiếp) |
| | - **Dynamic forms kém** — không handle conditional logic phức tạp |
| | - **Không xử lý email reply** — phải quay lại portal |
| | - Technical debt khi customize nặng |
| **Bài học rút ra** | Tích hợp SIS là must-have để có context SV khi xử lý đơn. Kiến trúc legacy là rào cản lớn cho AI integration |

#### D. Salesforce Education Cloud

| Tiêu chí | Chi tiết |
|---|---|
| **Loại** | CRM + Student Lifecycle Management |
| **Đối tượng** | Trường đại học (toàn cầu) |
| **Điểm mạnh** | - **360-degree student profile** — nhìn toàn bộ lịch sử SV |
| | - **AI-powered (Agentforce)** — chatbot hỗ trợ SV 24/7, tự động tóm tắt case |
| | - **Proactive intervention** — cảnh báo SV at-risk trước khi có vấn đề |
| | - **Self-service portal** mạnh mẽ |
| | - **Care Plans** cá nhân hóa |
| | - Pre-built automation templates |
| **Điểm yếu** | - **Chi phí rất cao** — license + implementation partner |
| | - **Learning curve lớn** — cần training chuyên sâu |
| | - **Quá phức tạp** cho trường nhỏ/vừa |
| | - Không phải SIS — cần tích hợp với hệ thống số liệu SV riêng |
| | - **Không có OCR/document classification** từ scan/ảnh |
| **Bài học rút ra** | AI chatbot + proactive alerts = game changer trong UX. Student 360-degree view là gold standard. Overkill cho bài toán đơn giản chỉ xử lý đơn từ |

#### E. Classter

| Tiêu chí | Chi tiết |
|---|---|
| **Loại** | All-in-one Student Management System |
| **Đối tượng** | K-12 đến Higher Education |
| **Điểm mạnh** | - **All-in-one**: Admissions, Academic, Finance, Communication |
| | - **Customizable** — cấu hình field, backend linh hoạt |
| | - **Automated notifications** đa kênh |
| | - Support tốt (onboarding, implementation) |
| | - Giá cả hợp lý hơn Salesforce/Ellucian |
| **Điểm yếu** | - **Onboarding phức tạp** do feature set rộng |
| | - **Reporting chưa đủ linh hoạt** cho data-driven decisions |
| | - **Thiếu AI/OCR** — chưa có intelligent document processing |
| | - Một số tính năng cần custom development |
| **Bài học rút ra** | All-in-one giúp giảm silo dữ liệu. "Jack of all trades" có thể làm mỗi thứ không sâu |

#### F. FlowForma vs Laserfiche

| Tiêu chí | FlowForma | Laserfiche |
|---|---|---|
| **Focus** | No-code process automation | Enterprise Content Management (ECM) |
| **Approach** | Business-user friendly, kéo thả | Complex, cần kỹ thuật |
| **Integration** | Microsoft 365 / SharePoint | SIS/ERP (Banner, Colleague, Jenzabar) |
| **Document Control** | Cơ bản, focus vào workflow | Nâng cao — "digital vault", retention policies |
| **Best For** | Tự động hóa nhanh quy trình phòng ban | Quản trị tài liệu toàn campus, compliance cao |
| **AI** | Có agentic AI mới để build/optimize process | Hạn chế |
| **Điểm yếu** | Document management yếu | Phức tạp, learning curve lớn |

---

### 4.3 Bảng so sánh tổng hợp tính năng

| Tính năng | Kuali Build | DocuWare | Ellucian Banner | Salesforce Edu | Classter | He thong moi (de xuat) |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **No-code form builder** | Co | Han che | Khong | Han che | Han che | Co |
| **OCR tu scan/anh** | Khong | Han che | Khong | Khong | Khong | Co |
| **AI classify loai don** | Khong | Khong | Khong | Han che | Khong | Co |
| **Auto-extract thong tin** | Khong | Han che | Khong | Khong | Khong | Co |
| **Auto-route den dung phong** | Co | Co | Co | Co | Co | Co |
| **Student portal real-time** | Han che | Khong | Han che | Co | Co | Co |
| **SIS integration** | Han che | Han che | Co | Han che | Co | Co |
| **Mobile-first** | Co | Han che | Khong | Co | Han che | Co |
| **AI chatbot ho tro** | Khong | Khong | Khong | Co | Khong | Phase 2 |
| **Analytics dashboard** | Han che | Co | Han che | Co | Han che | Co |
| **Chi phi** | Trung binh | Cao | Rat cao | Rat cao | Trung binh | Thap |
| **Phu hop VN** | Han che | Han che | Khong | Khong | Han che | Co |

---

## 5. Gap Analysis — Khoảng trống thị trường

### 5.1 Những gì đối thủ làm tốt (Best Practices)

1. **Conditional routing** dựa trên loại đơn → tất cả đều có
2. **Notification tự động** qua email → standard feature
3. **Self-service portal** cho SV → Salesforce, Classter dẫn đầu
4. **No-code form builder** → Kuali Build, FlowForma nổi bật
5. **360-degree student view** → Salesforce là best-in-class
6. **Audit trail và compliance** → DocuWare, Laserfiche mạnh nhất

### 5.2 Những gì đối thủ CHƯA làm tốt (Gaps)

| Gap | Mô tả | Tác động |
|---|---|---|
| **OCR + AI Classification** | Không product nào có khả năng nhận scan/ảnh đơn từ, tự động phân loại 15+ loại, extract thông tin chính | SV vẫn phải chọn form đúng, điền lại thông tin, dễ sai sót |
| **Auto-extract thông tin từ đơn scan** | Tên SV, MSSV, yêu cầu, ngày nộp — chưa ai tự động trích xuất | Nhân viên phải nhập tay, chậm, sai sót |
| **Localization Việt Nam** | Không sản phẩm nào hỗ trợ tiếng Việt natively, nghiệp vụ ĐH VN | Adoption barrier rất lớn |
| **Chi phí phù hợp ĐH VN** | Hầu hết giải pháp quốc tế có chi phí rất cao | Ngoài tầm ngân sách nhiều trường VN |
| **Offline/low-bandwidth support** | Chưa xét đến internet không ổn định ở một số vùng | Accessibility issue |

### 5.3 Kết luận Gap Analysis

> **Không có giải pháp nào trên thị trường kết hợp được 3 yếu tố:**
> 1. **OCR + AI** để xử lý đơn scan/chụp ảnh, classify + extract tự động
> 2. **Workflow automation** chuyên biệt cho nghiệp vụ ĐH Việt Nam
> 3. **Chi phí hợp lý** + **giao diện Tiếng Việt** cho adoption nhanh

---

## 6. Điểm khác biệt đề xuất của hệ thống

### 6.1 Unique Value Proposition (UVP)

> **"Tiếp nhận hồ sơ dưới mọi định dạng số hóa (scan/ảnh/PDF) -> Hệ thống AI tự động phân loại biểu mẫu, trích xuất dữ liệu và định tuyến (routing) đến đơn vị có thẩm quyền xử lý. Người dùng có thể theo dõi tiến độ theo thời gian thực (real-time tracking) trên đa nền tảng."**

### 6.2 Điểm khác biệt cốt lõi (Core Differentiators)

```mermaid
mindmap
  root((He thong AI Document Workflow))
    AI-First
      OCR scan/anh don
      AI classify 15+ loai don
      Auto-extract thong tin chinh
      Goi y routing thong minh
    Student-Centric
      Mobile-first portal
      Real-time tracking
      Push notification
      Self-service hoan toan
    Vietnam-Ready
      Tieng Viet native
      Nghiep vu DH VN
      Chi phi phu hop
      Ho tro nhieu dinh dang don VN
    Smart Automation
      Auto-route den dung phong/khoa
      Escalation rules tu dong
      SLA tracking cho tung don
      Analytics dashboard real-time
```

### 6.3 So sánh WITH vs WITHOUT hệ thống

| Tiêu chí | WITHOUT (Hiện tại) | WITH (Hệ thống mới) |
|---|---|---|
| **Nộp hồ sơ** | Trực tiếp tại đơn vị tiếp nhận (Physical submission) | Chụp ảnh/Số hóa qua cổng thông tin (Digital submission) |
| **Phân loại hồ sơ** | Phân loại thủ công | Tự động phân loại bằng AI (>95% accuracy) |
| **Định tuyến (Routing)** | Thủ công (Tỷ lệ sai sót cao) | Tự động hóa định tuyến (Precision < 2% error) |
| **Trích xuất dữ liệu** | Nhập liệu thủ công (Manual entry) | OCR & AI trích xuất tự động |
| **Theo dõi trạng thái** | Truy vấn qua kênh vật lý/điện thoại | Theo dõi thời gian thực (Real-time tracking) |
| **Thời gian xử lý** | ~3 ngày công tác | < 1 ngày công tác (Target: 4-8 giờ) |
| **Báo cáo quản trị** | Thiếu dữ liệu thống kê | Bảng điều khển quản trị thời gian thực (Real-time Dashboard) |
| **Lưu trữ** | Hồ sơ giấy, lưu kho vật lý | Dữ liệu số, có khả năng truy vấn (Searchable), Nhật ký hệ thống (Audit trail) |

---

## 7. Kết luận và Hướng đi

### 7.1 Tổng kết

- **Vấn đề thực tiễn**: Khối lượng xử lý >5.000 hồ sơ/kỳ bằng phương thức thủ công dẫn đến 20% sai sót định tuyến và thời gian chờ đợi kéo dài.
- **Khoảng trống thị trường**: Thiếu hụt giải pháp tích hợp OCR/AI chuyên sâu cho nghiệp vụ giáo dục tại Việt Nam.
- **Phân khúc người dùng**: Cả 5 nhóm đối tượng đều có các điểm nghẽn (Pain points) rõ ràng và nhu cầu cấp thiết về chuyển đổi số.
- **Phân tích cạnh tranh**: Các giải pháp quốc tế mạnh về quy trình nhưng thiếu khả năng xử lý tài liệu thông minh (AI document processing) phù hợp với đặc thù ngôn ngữ và nghiệp vụ Việt Nam.

### 7.2 Khuyến nghị hướng đi

| Ưu tiên | Hướng đi | Lý do |
|---|---|---|
| **P0** | Xây dựng OCR + AI classify engine | Đây là core differentiator, chưa ai làm tốt |
| **P0** | Student portal với real-time tracking | Pain point lớn nhất của SV |
| **P1** | Auto-routing engine | Giảm 20% sai routing, impact trực tiếp |
| **P1** | Admin dashboard | Nhân viên cần công cụ quản lý đơn tập trung |
| **P2** | Analytics và reporting | Ban giám hiệu cần data để ra quyết định |
| **P2** | Tích hợp SIS | Cung cấp context SV cho người phê duyệt |
| **P3** | AI chatbot hỗ trợ SV | Nice-to-have, tăng trải nghiệm |

### 7.3 Rủi ro cần lưu ý

| Rủi ro | Mức độ | Giải pháp đề xuất |
|---|---|---|
| OCR tiếng Việt chưa chính xác cao | Cao | Fine-tune mô hình trên dataset đơn từ VN thực tế |
| Kháng cự thay đổi từ nhân viên | Trung bình | Onboarding từng bước, chạy song song giai đoạn đầu |
| Tích hợp hệ thống cũ khó khăn | Trung bình | Thiết kế API-first, hỗ trợ import CSV/Excel giai đoạn đầu |
| Hạ tầng IT trường yếu | Trung bình | Cloud-first deployment, hỗ trợ low-bandwidth |

---

> **Tài liệu này là output của Bước 1. Tiếp theo: Bước 2 — Chi tiết hóa yêu cầu, PRD + Wireframes + Feature Priority Matrix.**
