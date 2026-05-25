# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước 3: Feature Priority Matrix (MoSCoW)

**Người báo cáo:** AI Software Design Engineer
**Dựa trên:** PRD - Product Requirements Document

---

## 1. Feature Priority Matrix (MoSCoW)

### 1.1 Ma trận phân loại

| Loại | Tính năng | Lý do |
|---|---|---|
| **MUST have** | Upload đơn (ảnh/scan/PDF) | Đây là điểm vào duy nhất của hệ thống cho SV |
| **MUST have** | OCR trích xuất text tiếng Việt | Core AI — không có thì không khác gì web form thường |
| **MUST have** | AI Classify loại đơn (15+ loại) | Core differentiator so với tất cả đối thủ |
| **MUST have** | Auto-extract thông tin (Tên, MSSV, Khoa) | Giảm 90% công nhập liệu tay cho NV |
| **MUST have** | Auto-route đến đúng phòng/khoa | Giải quyết ngay vấn đề 20% routing sai |
| **MUST have** | SV Portal theo dõi trạng thái | Pain point #1 của sinh viên |
| **MUST have** | Bảng quản trị tiếp nhận hồ sơ (Staff Dashboard) | Giải quyết vấn đề ưu tiên xử lý hồ sơ (Priority Management) |
| **MUST have** | Phê duyệt đơn (approve/reject) | Quy trình business cốt lõi |
| **MUST have** | Luồng rẽ nhánh từ chối động (Dynamic Rejection Routing) | Xử lý linh hoạt khi đơn bị lỗi, trả về đúng người/bước |
| **MUST have** | Phân quyền theo phòng ban (Department-Scoped RBAC) | Bảo mật cốt lõi, IDOR prevention |
| **MUST have** | E-Form cho SV điền trực tiếp | Phương thức nộp thay thế khi không có bản scan |
| **MUST have** | Hệ thống thông báo tự động (Automated Notification) | Tăng tính minh bạch và giảm tần suất truy vấn trực tiếp |
| | | |
| **SHOULD have** | Push notification mobile | Tăng trải nghiệm, không bắt buộc nếu đã có email |
| **SHOULD have** | Hiệu đính dữ liệu (Manual Correction) | Cần thiết trong giai đoạn tối ưu hóa độ chính xác của AI |
| **SHOULD have** | Dữ liệu ngữ cảnh sinh viên (Contextual Data) | Hỗ trợ ra quyết định phê duyệt (Decision Support) |
| **SHOULD have** | Phê duyệt trên thiết bị di động (Mobile Approval) | Tăng tính linh hoạt cho người phê duyệt (Approver mobility) |
| **SHOULD have** | Lọc/tìm kiếm đơn nâng cao | Hiệu quả khi lượng đơn lớn |
| **SHOULD have** | Báo cáo thống kê cơ bản | Lãnh đạo cần data |
| | | |
| **COULD have** | AI Chatbot hỗ trợ SV | Giảm tải thêm cho NV, chưa cấp bách |
| **COULD have** | Chữ ký điện tử (E-Signature) | Nâng cấp compliance, chưa bắt buộc |
| **COULD have** | Tích hợp SIS trực tiếp | Phụ thuộc hệ thống hiện tại của trường |
| **COULD have** | Template builder (no-code) | Linh hoạt nhưng chưa cần ở MVP |
| | | |
| **WON'T have (v1)** | Offline/PWA mode | Phức tạp triển khai, ưu tiên thấp |
| **WON'T have (v1)** | Multi-language (Anh/Việt) | Focus tiếng Việt trước |
| **WON'T have (v1)** | Blockchain audit trail | Quá mức cần thiết cho phase đầu |

### 1.2 Ma trận Impact vs Effort

```text
           Effort thấp ◄──────────────────► Effort cao
     ┌──────────────────────────────────────────────┐
     │                                              │
  I  │  🎯 QUICK WINS         │  ⭐ BIG BETS       │ Impact
  m  │  • SV Portal tracking  │  • OCR Engine      │ cao
  p  │  • Email notification  │  • AI Classify     │
  a  │  • Staff Dashboard     │  • Auto-extract    │
  c  │                        │  • Auto-route      │
  t  │                        │  • Dynamic Reject  │
     │                        │  • Dept-Scoped RBAC│
     │────────────────────────┼─────────────────────│
     │                        │                     │
  ▼  │  📌 FILL-INS           │  🚫 AVOID (v1)     │ Impact
     │  • Feedback rating     │  • Blockchain      │ thấp
     │  • Multi-language      │  • Offline/PWA     │
     │                        │  • AI Chatbot      │
     │                        │                     │
     └──────────────────────────────────────────────┘
```
