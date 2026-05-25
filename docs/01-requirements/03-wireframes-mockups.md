# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước 3: Wireframes & Mockups

**Người báo cáo:** AI Software Design Engineer
**Dựa trên:** PRD - Product Requirements Document

---

## 1. Wireframes / Mockups (Mô tả giao diện)

> *Dưới đây là đặc tả chi tiết về bố cục giao diện (User Interface Layout). Các thành phần này có thể được hiện thực hóa thông qua các công cụ thiết kế chuyên nghiệp như Figma hoặc bộ thư viện UI Kit.*

### 1.1 Màn hình: Sinh viên — Trang chủ nộp đơn

```text
┌──────────────────────────────────────────────┐
│  LOGO         Academic Document Portal    👤  │
├──────────────────────────────────────────────┤
│                                              │
│   ┌────────────────────────────────────┐     │
│   │     📤 NỘP ĐƠN MỚI               │     │
│   │                                    │     │
│   │  ┌──────────┐   ┌──────────┐      │     │
│   │  │ 📷 Chụp  │   │ 📁 Upload│      │     │
│   │  │   ảnh    │   │   file   │      │     │
│   │  └──────────┘   └──────────┘      │     │
│   │                                    │     │
│   │  ── HOẶC ──                        │     │
│   │                                    │     │
│   │  ┌──────────────────────────┐      │     │
│   │  │ 📝 Điền form điện tử    │      │     │
│   │  │    (chọn loại đơn)      │      │     │
│   │  └──────────────────────────┘      │     │
│   └────────────────────────────────────┘     │
│                                              │
│   ┌────────────────────────────────────┐     │
│   │     📋 ĐƠN CỦA TÔI               │     │
│   │  ┌─────────────────────────────┐   │     │
│   │  │ #001 Xin xác nhận SV       │   │     │
│   │  │ ⏳ Đang chờ duyệt          │   │     │
│   │  │ Nộp: 03/04/2026            │   │     │
│   │  └─────────────────────────────┘   │     │
│   │  ┌─────────────────────────────┐   │     │
│   │  │ #002 Xin nghỉ phép         │   │     │
│   │  │ ✅ Đã duyệt                │   │     │
│   │  │ Nộp: 01/04/2026            │   │     │
│   │  └─────────────────────────────┘   │     │
│   └────────────────────────────────────┘     │
└──────────────────────────────────────────────┘
```

### 1.2 Màn hình: Sinh viên — Theo dõi trạng thái đơn (Detail)

```text
┌──────────────────────────────────────────────┐
│  ← Quay lại       Chi tiết đơn #001         │
├──────────────────────────────────────────────┤
│                                              │
│  Loại đơn: Xin xác nhận sinh viên           │
│  Ngày nộp: 03/04/2026, 14:30                │
│  Trạng thái: ⏳ Đang chờ phê duyệt         │
│                                              │
│  [YÊU CẦU BỔ SUNG - MÀU VÀNG]                │
│  Lý do: Ảnh chụp bị mờ phần con dấu. Vui     │
│  lòng chụp lại bản rõ nét hơn! (Phòng ĐT)    │
│  [🔘 NÚT: CHỈNH SỬA & NỘP LẠI (RESUBMIT)]    │
│                                              │
│  ── TIẾN TRÌNH ──                            │
│                                              │
│  ✅ Bước 1: Đã tiếp nhận      (03/04 14:31) │
│  │                                           │
│  ✅ Bước 2: AI phân loại OK   (03/04 14:31) │
│  │    → Loại: Xin xác nhận SV (98%)         │
│  │                                           │
│  ✅ Bước 3: Gửi Phòng CTSV    (03/04 14:32) │
│  │                                           │
│  ⏳ Bước 4: Chờ phê duyệt                   │
│  │    Người duyệt: Cô Trần Thị Hương        │
│  │                                           │
│  ○ Bước 5: Hoàn thành                       │
│                                              │
│  ── FILE ĐÍNH KÈM ──                        │
│  📎 don_xin_xac_nhan.jpg (xem)              │
│                                              │
│  ── THÔNG TIN TRÍCH XUẤT ──                 │
│  Họ tên: Nguyễn Minh Anh                    │
│  MSSV:   21110001                            │
│  Khoa:   Công nghệ Thông tin                │
│  Lý do:  Xin xác nhận đang là SV để vay vốn│
│                                              │
└──────────────────────────────────────────────┘
```

### 1.3 Màn hình: Nhân viên — Dashboard xử lý đơn

```text
┌──────────────────────────────────────────────────────────────┐
│  Academic Workflow Admin    Phòng Đào Tạo    Chào Cô Hương 👤│
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐    │
│  │ 📥 Mới   │  │ ⚙️ Đang  │  │ ⚠️ Quá   │  │ ✅ Xong  │    │
│  │   12     │  │ xử lý   │  │  hạn SLA │  │  hôm nay │    │
│  │          │  │   8     │  │    3     │  │   15     │    │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘    │
│                                                              │
│  ── BỘ LỌC ──                                               │
│  [Loại đơn ▼] [Khoa ▼] [Trạng thái ▼] [Từ ngày] [Đến ngày] │
│                                                              │
│  ── DANH SÁCH ĐƠN ──                                        │
│  ┌───┬──────────────┬─────────┬──────────┬────────┬────────┐│
│  │ # │ Loại đơn     │ SV      │ AI conf. │ Ngày   │ Action ││
│  ├───┼──────────────┼─────────┼──────────┼────────┼────────┤│
│  │ 1 │ Xác nhận SV  │ N.M.Anh │ 98%      │ 03/04  │ [Xem]  ││
│  │ 2 │ Bảo lưu      │ T.V.Bình│ 72% ⚠️   │ 03/04  │ [Xem]  ││
│  │ 3 │ Nghỉ phép    │ L.T.Chi │ 95%      │ 02/04  │ [Xem]  ││
│  └───┴──────────────┴─────────┴──────────┴────────┴────────┘│
│                                                              │
│  * ⚠️ = Chỉ số AI confidence < 80%, chuyển sang chế độ xác minh thủ công (Manual Review).       │
└──────────────────────────────────────────────────────────────┘
```

### 1.4 Màn hình: Nhân viên — Chi tiết xử lý đơn

```text
┌──────────────────────────────────────────────────────────────┐
│  ← Danh sách        Xử lý đơn #002                         │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─── FILE GỐC ──────────┐  ┌─── THÔNG TIN TRÍCH XUẤT ───┐ │
│  │                        │  │                             │ │
│  │   [Ảnh đơn scan]       │  │ Họ tên: [Trần Văn Bình   ] │ │
│  │   (zoom / rotate)      │  │ MSSV:   [21110042        ] │ │
│  │                        │  │ Khoa:   [CNTT      ▼     ] │ │
│  │                        │  │ Loại:   [Bảo lưu   ▼     ] │ │
│  │                        │  │ Lý do:  [Gia đình khó khăn] │ │
│  │                        │  │ Ngày:   [03/04/2026       ] │ │
│  │                        │  │                             │ │
│  │                        │  │ AI Confidence: 72% ⚠️       │ │
│  │                        │  │ [✏️ Sửa loại đơn]           │ │
│  └────────────────────────┘  └─────────────────────────────┘ │
│                                                              │
│  ── HÀNH ĐỘNG ──                                             │
│  [✅ Phê Duyệt (Approve)]  [🔄 Chuyển giao đơn vị khác]           │
│  [❌ Từ chối/Yêu cầu sửa (Mở Modal)]                            │
│                                                              │
│  ── HỘP THOẠI TỪ CHỐI (MODAL) ──                             │
│  Lý do từ chối (Bắt buộc):                                   │
│  [________________________________________________________]  │
│  Quy trình xử lý tiếp theo (Auto-route):                     │
│  ↳ Trả hồ sơ về sinh viên để bổ sung thông tin.              │
│  [GỬI TỪ CHỐI]   [HỦY BỎ]                                    │
└──────────────────────────────────────────────────────────────┘
```

### 1.5 Màn hình: Phê duyệt — Duyệt đơn (Mobile-friendly)

```text
┌──────────────────────────┐
│  📋 Đơn chờ duyệt (3)   │
├──────────────────────────┤
│                          │
│  #002 — Bảo lưu         │
│  SV: Trần Văn Bình      │
│  Khoa: CNTT              │
│  Lý do: Gia đình khó khăn│
│                          │
│  📎 Xem file gốc        │
│  📊 Xem bảng điểm SV    │
│                          │
│  Ghi chú:                │
│  ┌──────────────────────┐│
│  │ (nhập ghi chú...)    ││
│  └──────────────────────┘│
│                          │
│  ┌──────┐  ┌──────────┐ │
│  │  ✅  │  │    ❌    │ │
│  │ Duyệt│  │ Từ chối  │ │
│  └──────┘  └──────────┘ │
│                          │
└──────────────────────────┘
```
