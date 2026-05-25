# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước: Thiết Kế UI/UX (Scholar Modern Design System)

**Người lập:** AI Software Design Engineer
**Tiêu chuẩn:** The Digital Chancellor (Quyền uy, Hiện đại, Học thuật)

---

## 1. Triết Lý Thiết Kế (Core Design Principles)

Thiết kế của hệ thống không đi theo lối mòn của các cổng thông tin (portal) truyền thống cứng nhắc, mà áp dụng triết lý **"The Digital Chancellor" (Học thuật Kỹ thuật số)**. 

1. **Thẩm mỹ Học thuật (Institutional Elegance):** Lược bỏ hoàn toàn các đường viền cứng nhắc (The "No-Line" Rule). Sử dụng bất đối xứng có chủ đích (Intentional Asymmetry) và không gian trắng rộng rãi để hệ thống trông như một tạp chí học thuật cao cấp và đáng tin cậy.
2. **Quy trình tương tác AI (Human-in-the-Loop - HITL):** Mặc dù giao diện mang tính học thuật cao, trải nghiệm tác vụ (Task Experience) bên dưới vẫn được tối ưu hóa cho tốc độ xác thực của con người với AI thông qua thị giác và thao tác điều hướng focus nhanh gọn.
3. **Ghost Border & Glassmorphism:** Kết hợp khéo léo hiệu ứng thẻ nổi bật với nền kính mờ (Glassmorphism) để phân tầng không gian thay vì dùng đường kẻ.

---

## 2. Hệ Thống Design Token (Design Variables)

### 2.1 Bảng Màu (Tonal Depth & Layering)
Sự chuyển đổi không gian (Depth) được định nghĩa qua sự dịch chuyển dải màu (Color steps) thay vì bóng đổ (Drop-shadow) thông thường:
- **Primary (Sự quyền uy):** `primary` (#003669 - Xanh Hải Quân đạm) và `primary_container` (#134D8B) làm nền tảng cốt lõi thiết lập sự trưởng thành và chuyên nghiệp.
- **Secondary (The Gold Standard):** `secondary` (#735C00 - Vàng học thuật) được sử dụng điểm xuyết cho "Khoảnh khắc xuất sắc" (Moments of Excellence) - CTA chính, badge, hoặc cột mốc hành trình quan trọng nhất.
- **Xếp chồng bề mặt (Surface Stacking):**
  - Khối nền cơ sở: `surface` (#F6F9FF)
  - Lớp bề mặt ngăn cách: `surface_container_low` (#F0F4FA)
  - Thẻ tương tác nổi bật (Cards): `surface_container_lowest` (#FFFFFF)

### 2.2 Kiểu Chữ (Editorial Authority Typography)
Hệ thống tạo ra sự phân tầng tương phản cao (High-contrast pairing) giữa "Tính Tự Sự" của văn bản và "Dữ Liệu" cốt lõi:
- **Heading (Noto Serif):** Phông chữ đại diện cho "Tiếng nói thẩm quyền". Kích thước `display-lg` hoặc `headline-md` được sử dụng cho Tiêu đề trang, với khoảng cách chữ rộng (tracking) và độ cao dòng nhằm tạo cảm giác về một trường đại học danh giá.
- **Body & Data (Inter / Montserrat):** Phông chữ làm việc chính. Đảm bảo trực quan với mật độ hiển thị cao (`label-md`) cho Dashboard và form biểu mẫu. Đi kèm màu sắc `on_surface_variant` hoặc `on_background` (#171C21). Tuyệt đối chặn việc dùng màu đen tuyền.

---

## 3. Quy Tắc Giao Diện Cốt Lõi (Strict UI Rules)

1. **The "No-Line" Rule (Luật không đường kẻ):** NGHIÊM CẤM sử dụng đường kẻ line `1px solid` để chia cách các khối Sidebar hay Main View. Mọi ranh giới phải được phân định bằng độ chênh lệch nền màu (ví dụ: `surface` xếp kề `surface_container_low`). Một thẻ (Card) sẽ có hiệu ứng thị giác tự "nâng lên" vì nó mang sắc trắng phản quang hơn background bảo bọc nó.
2. **Ghost Border (Viền ma ảnh):** Trường hợp bắt buộc (nhằm phục vụ tiêu chuẩn Accessiblity), đường chỉ viền được thiết lập tối đa opacity 15% của màu `outline_variant`.
3. **The Glass & Gradient Base:** Nút bấm Call-to-action (CTAs) chính luôn mang dải Gradient (Từ `primary` sang `primary_container`, góc 135 độ). Các thành phần nổi bọt (Modal, Toast, Navigation Dropdown) sử dụng `backdrop-blur` độ mờ 12px đến 20px trên nền `surface_container_lowest`. Thêm **Ambient Shadows** (Phát sáng 4% opacity màu `on_surface`, 32px blur, 8px Y-offset) cho bóng nổi.
4. **Bo viền (Roundedness):** Không lạm dụng bo tròn góc dạng bầu dục (Pill-shaped) cho toàn bộ UI. Tuân thủ kích cỡ bo góc `md` (0.375rem) hoặc `lg` (0.5rem) cho thẻ thông tin và Input. Chỉ nhãn Tag/Chip trạng thái mới bo viền Pill. Không gian trống (Margin) cần đẩy mạnh thêm 8px ở hầu hết các bố cục.

---

## 4. Thiết Kế Các Thành Phần Trọng Tâm (Core Components)

### 4.1 Form Nhập Liệu & Inputs
- Các trường Input dùng nền `surface_container_high` (không có box-outline), kèm theo thanh gạch dưới đáy `primary` dày 2px sẽ bừng sáng (expand) khi active_focus. 
- Tiêu đề nhãn label dùng `label-md` trong màu `on_surface_variant`, và chuyển tone `primary` mượt mà khi di chuột vào vùng thao tác.

### 4.2 Tải File ("The Vault" Style Upload)
- Khu vực Upload sử dụng viền gạch đứt Ghost Border chìm. Nền vùng kéo/thả chuột tự động chớp đổi màu `primary_fixed` được bao phủ lớp tảng Glassmorphism trong suốt, định dạng tính bảo mật uy tín khi nộp thông tin mật.

### 4.3 Data Dashboards & Thành Phần Cảnh Báo
- **Thẻ nội dung (Cards):** Chống phân cách khối văn bản bằng Line Divider. Phân rã khối văn bản, số lượng Header nhờ vào việc mở rộng không gian đứng (Vertical white space `24px - 32px`).
- **Thanh Tiến Trình (The Academic Journey):** Thay thế đường nối thanh mảnh bằng thanh màu track dày cộm 4px gán màu `surface_container_highest`. Dấu mốc hiện tại trổ màu Vàng Học thuật `secondary`. Mốc đã vượt qua phủ `primary`. Label các trạm được trình bày xen kẽ (Asymmetrical style) có chủ ý.
- **Chip & Filter Tags:** Kích cỡ bo góc hệ `lg`. Nền default `surface_container_high` chữ `on_surface`, khi người dùng Click focus chọn sẽ thắp sáng màu `primary` có chữ `on_primary`. Thay thế mã màu thanh Progress charts dạng cảnh báo lỗi bằng `tertiary (#73000b)`.

---

## 5. Trải Nghiệm Theo Vai Trò (User Roles UX)

### 5.1 Sinh Viên (Digital Journey - Mobile Optimized)
- Trang chính hướng thẳng vào hệ thống nộp biểu mẫu động (E-Forms) thay vì chờ load danh sách dài. Biểu mẫu thiết kế dễ cuộn tay trên di động.
- Quá trình trạng thái hồ sơ bị trả về có cờ báo Amber chóp động nhắc bổ sung văn bản đính kèm "Banner Cảnh báo Vàng" ngay trên đỉnh trang để sinh viên dễ dàng tìm thấy mà không cần lội trang.

### 5.2 Nhân Viên & Quản Lý (The Chancellor's Desk - Desktop Oriented)
- **Split-Screen Panel Tập Trung:** Màn hình giải quyết hồ sơ bố trí hiển thị chia đôi (Trái: PDF inline zoom, Phải: Extraction Form Data + HitL verification). Phá bỏ khung menu sidebar cứng thành các mảng nền chuyển sắc (gradient fading base).
- **Vi Hiệu Ứng Phản Hồi (Micro-Animations & Visual State):** Hiệu ứng di chuyển tab, chọn nút, hover luôn có hàm chuyển dịch `ease-in-out 300ms`. Quá trình lưu hay duyệt AI OCR chèn thêm thiết lập mờ dần khối thẻ tải (Skeleton loading) dạng nhịp đều thay cho con xoay tròn Loading truyền thống.
- **Routing Decision Dialog:** Màn kiểm duyệt và từ chối luôn cung cấp một giao diện UI phụ hiển thị đích đến trực quan (Target Routing Board). Báo cho văn thư biết lệnh action `on_reject` của họ sẽ điều hướng hồ sơ trả về cho ban giám hiệu khác hay phòng ban nào, mang lại cảm giác nắm bắt hoàn toàn luồng tài liệu ảo của họ.
