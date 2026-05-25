# AI20K-013: Xử Lý Đơn Từ Tự Động (Academic Document Workflow)
## TÀI LIỆU Bước: Auth Flow (Cơ chế Xác thực & Phân quyền)

**Người lập:** AI Software Design Engineer
**Phương thức:** Bearer Token (JSON Web Token) / OAuth2 Base

---

## 1. Kiến trúc Xác thực Tổng Quan (High-Level Auth Concept)

Hệ thống hoạt động với phân quyền mạnh (Role-based access control - RBAC) trong môi trường State-less (không dùng Session dính trên Server). Kiến trúc sử dụng **Next-Auth/Auth.js** (tại Frontend) điều phối xác thực cùng **FastAPI Security** (tại Backend).

- **Authentication (Xác thực người dùng là ai):** Chứng minh danh tính qua đăng nhập. Dự kiến sử dụng SS0 nội bộ của trường đại học hoặc hệ thống Account cục bộ (Email/Password).
- **Authorization (Phân quyền người dùng làm được gì):** Kiểm soát tính hợp lệ URL/Resource dựa vào `role` ghim trong JWT.

### Danh Sách Quyền (Roles)
1. `STUDENT` (Sinh viên): Chỉ tạo đơn, chỉnh sửa đơn của mình, track status của mình. IDOR gốc: `student_id == actor.id`.
2. `STAFF` (Nhân sự một cửa / Chuyên viên): Gom đơn thuộc quyền tiếp nhận của cơ quan mình. **BẮT BUỘC** ghim `dept_id`. Staff thường thao tác tiền xử lý, check lỗi hồ sơ và yêu cầu SV sửa lại (`NEEDS_UPDATE`).
3. `APPROVER` (Lãnh đạo / Ban giám hiệu): Xem context, phê duyệt / từ chối các đơn đã lên luồng duyệt cuối cùng. **BẮT BUỘC** ghim `dept_id`. Chỉ có role này mới được thao tác ở các bước cần quyền lãnh đạo.
4. `ADMIN` (Quản trị viên IT): Có quyền master, khai báo Phòng ban mới, cấu hình Workflow route, tạo Data User. (`dept_id` luôn null).

---

## 2. Thiết kế Luồng Đăng nhập (Authentication Flow)

```mermaid
sequenceDiagram
    participant User
    participant NextJS (Frontend)
    participant FastAPI (Backend)
    participant Database

    User->>NextJS (Frontend): Nhập Email & Password
    NextJS (Frontend)->>FastAPI (Backend): POST /api/v1/auth/login {credentials}
    FastAPI (Backend)->>Database: Truy vấn User + Verify Hash
    Database-->>FastAPI (Backend): User Data & Role
    FastAPI (Backend)->>FastAPI (Backend): Ký sinh AccessToken (30p) & RefreshToken (7d)
    FastAPI (Backend)-->>NextJS (Frontend): Trả về JSON {Tokens, Role}
    NextJS (Frontend)->>NextJS (Frontend): Lưu Token vào HTTP-Only Cookie (Bảo mật XSS)
    NextJS (Frontend)-->>User: Redirect về Dashboard tương ứng (Role)
```

---

## 3. Thiết kế Luồng Phân quyền Route (Authorization Guard)

Mọi Request chạm vào Endpoints chứa logic nghiệp vụ đặc thù phải thông qua Dependency Injection kiểm chứng Guard của FastAPI.

```mermaid
flowchart TD
    Req[Incoming HTTP Request] --> HasToken{Có Header Authorization?}
    HasToken -- Không --> 401[401 Unauthorized]
    HasToken -- Có --> DecodeToken[Giải mã JWT + Kiểm tra Exp]
    DecodeToken -- Hết hạn --> 401b[401 Token Expired]
    DecodeToken -- Hợp lệ --> ReadRole{Role trong Token là gì?}
    
    ReadRole -- STUDENT --> CheckOwner{Là đơn của bản thân?}
    CheckOwner -- Không --> 403[403 Forbidden]
    CheckOwner -- Có --> Allow[200 OK - Parse Controller]
    
    ReadRole -- STAFF --> CheckDept{Đơn nằm ở Department của Staff?}
    CheckDept -- Không --> 403b[403 Cross-dept violation]
    CheckDept -- Có --> Allow
    
    ReadRole -- ADMIN --> Allow
```

---

## 4. Chi Tiết Phương Pháp Tránh Cross-Department Khai Thác (XSS / IDOR / Role-Violation)

Hệ thống tuân thủ mô hình bảo mật Zero-Trust giữa các phòng ban. Để tránh trường hợp Nhân viên (STAFF) của "Phòng Đào tạo" can thiệp, gửi Request duyệt hồ sơ của sinh viên thuộc "Văn phòng Khoa CNTT" hoặc thao tác ở bước vượt quyền hạn, Backend ràng buộc qua hệ thống Guard Dependency:

1. **Department-Scoped Binding (Kẹp theo Phòng Ban):**
   Trong JWT Payload của STAFF và APPROVER luôn chứa `dept_id`. Mọi thao tác truy xuất chi tiết (`GET /documents/{id}`) hay danh sách sẽ bị filter nghiêm ngặt bằng điều kiện `current_dept_id == actor.dept_id`.

2. **Role-Step Matching (Cấp bậc Thẩm quyền):**
   Tại API `POST /documents/{document_id}/workflow-action`, Backend luôn kiểm tra Role cấu hình của bước hiện tại: 
   `if actor.role != workflow_steps[current_step_index].role: raise 403 Forbidden`
   (Ví dụ: Lãnh đạo APPROVER không làm việc của STAFF ở Bước 0, và STAFF không duyệt thay APPROVER ở Bước 1).

3. **Chống Overwrite (Pessimistic Locking):**
   `locked_by_id` đảm bảo rằng chỉ nhân sự nào đã gọi `/claim` thành công mới được Submit Form.

Nếu kết quả sai bất kỳ điều khoản nào, hệ thống chặn đứng bằng HTTP 403. Việc này đảm bảo tính biệt lập an toàn dữ liệu 100%.

### Sơ đồ xử lý Token Hết Hạn (Silent Refresh)

Hệ thống đảm bảo UX liền mạch cho sinh viên và thầy cô (Đang đọc form mà token hết hạn không bị out ngang):
1. Next.js Interceptor bắt HTTP Code `401 Expired` từ FastAPI backend.
2. Next.js tự động call route `POST /api/v1/auth/refresh` bằng Refresh Token (Lưu trong Cookie ẩn).
3. Backend cấp Access Token mới.
4. Next.js gán ngược lại Token vào Request gốc và tự động Refetch nối lại luồng làm việc mà user không nhận ra sự gián đoạn.
