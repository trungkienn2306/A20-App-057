# AI20K-014: Admin Dynamic User-Department Configuration for Workflow Routing

## 1. Objective

Thiết kế và triển khai chức năng để `ADMIN` quản lý/cấu hình động thông tin người dùng liên quan tới phân quyền duyệt đơn theo phòng ban, đồng thời giữ ổn định workflow core hiện tại.

## 2. Business Rules (Locked)

- `STUDENT` luôn có `dept_id = NULL`.
- `STAFF` và `APPROVER` bắt buộc có `dept_id` hợp lệ.
- `ADMIN` có thể để `dept_id = NULL`.
- Khi `ADMIN` thay đổi `dept_id` của `STAFF/APPROVER`, hiệu lực phân quyền theo phòng ban áp dụng ở lần `login`/`refresh token` tiếp theo (không revoke token tức thì).

## 3. Scope

### 3.1 Backend

- Enforce rule role-phong-ban nhất quán ở create/update user.
- Nếu chuyển role sang `STUDENT`, backend phải tự normalize `dept_id = NULL` trước khi lưu DB.
- Nếu chuyển role sang `STAFF/APPROVER` mà thiếu `dept_id`, trả lỗi validation rõ ràng.
- Không thay đổi routing algorithm của FSM (`workflow_steps[*].dept_id` vẫn là nguồn route chính).

### 3.2 Frontend (Admin Users)

- Form cập nhật user phải phản ứng theo role:
  - chọn `STUDENT` => clear/disable chọn phòng ban.
  - chọn `STAFF/APPROVER` => bắt buộc chọn phòng ban.
- Hiển thị cảnh báo UX: thay đổi phòng ban có hiệu lực sau login/refresh token.

## 4. Workflow Core Compatibility Constraints

- Không thay đổi các guard cốt lõi đang dùng cho queue/claim/action:
  - kiểm tra quyền theo `user.role`.
  - kiểm tra phạm vi theo `user.dept_id` so với `document.current_dept_id`.
  - kiểm tra role-step matching theo `workflow_steps[current_step].role`.
- Không thay đổi schema `workflow_steps` hiện hành ngoài các trường cần cho tính năng khác.

## 5. Data Consistency Expectations

- DB phải không còn trường hợp `STUDENT` có `dept_id` khác `NULL` sau khi update.
- Dữ liệu user cũ không hợp lệ cần được xử lý bởi migration/script chuẩn hóa (nếu phát hiện).
- Token cũ có thể giữ claim cũ cho tới khi refresh/login; đây là hành vi chấp nhận được theo quyết định nghiệp vụ hiện tại.

## 6. Test Matrix

- `STAFF -> STUDENT`: update thành công, DB lưu `dept_id = NULL`.
- `STUDENT -> APPROVER` không truyền `dept_id`: bị reject validation.
- `APPROVER` đổi `dept_id`: update thành công, queue/action theo phòng ban mới sau lần refresh/login.
- Regression: claim/unclaim/workflow-action không bị phá đối với hồ sơ đang chạy.

## 7. Status

- Trạng thái tài liệu: `Planned / Approved for implementation`.
- Tài liệu này là nguồn tham chiếu cho AI agents khi triển khai tính năng quản lý động user-department gắn workflow.
