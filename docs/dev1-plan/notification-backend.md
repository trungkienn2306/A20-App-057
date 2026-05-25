# Plan: Notification Backend & Frontend Integration

**Feature:** Notification System (Phase 2 MVP)
**Branch:** feat/fix-sw-flow
**Date:** 2026-04-17
**Estimated effort:** ~50 phút

---

## Bối cảnh

Frontend đã có `NotificationBell.tsx` (311 dòng) hoàn chỉnh nhưng đang dùng mock data hardcode.
Backend có `notification_service.py` (69 dòng) là log stub, được gọi từ FSM sau mỗi state transition.

**Vấn đề:** Backend chưa có API endpoint, frontend chưa thể gọi API thật.

---

## Phạm vi Phase 2 (Scope)

Phase 2 **KHÔNG** bao gồm:
- Gửi email thật (SMTP/SendGrid)
- Push notification (FCM)
- Lưu notification vào database (persistence)
- Pagination

Phase 2 **BAO GỒM**:
- Endpoint `GET /api/v1/notifications` trả danh sách notification mock có cấu trúc đúng
- Endpoint `PATCH /api/v1/notifications/read-all` trả `{success: true}`
- Frontend gọi API thật thay vì mock data
- Tài liệu API cập nhật

---

## Kiến trúc

```
FSM transition
    └── notify_status_change() [notification_service.py - đã có]
            └── log stub (Phase 2)
            └── [Phase 3] email/push transport

Frontend NotificationBell
    ├── GET /api/v1/notifications  ← CẦN TẠO
    └── PATCH /api/v1/notifications/read-all  ← CẦN TẠO
```

Schema NotificationItem (khớp với frontend interface):
```json
{
  "id": "uuid",
  "type": "DOCUMENT_STATUS | DOCUMENT_APPROVED | DOCUMENT_REJECTED | NEEDS_UPDATE | SYSTEM",
  "title": "string",
  "body": "string",
  "is_read": false,
  "created_at": "ISO 8601",
  "doc_id": "uuid | null"
}
```

---

## Các bước thực hiện

### Bước 1 — Tạo schema Pydantic (5 phút)

**File:** `apps/backend/app/schemas/notification.py` (TẠO MỚI)

```python
import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel
from enum import Enum

class NotificationType(str, Enum):
    DOCUMENT_STATUS = "DOCUMENT_STATUS"
    DOCUMENT_APPROVED = "DOCUMENT_APPROVED"
    DOCUMENT_REJECTED = "DOCUMENT_REJECTED"
    NEEDS_UPDATE = "NEEDS_UPDATE"
    SYSTEM = "SYSTEM"

class NotificationItem(BaseModel):
    id: uuid.UUID
    type: NotificationType
    title: str
    body: str
    is_read: bool
    created_at: datetime
    doc_id: Optional[uuid.UUID] = None
```

---

### Bước 2 — Tạo endpoint router (20 phút)

**File:** `apps/backend/app/api/v1/notifications.py` (TẠO MỚI)

Endpoint 1: `GET /api/v1/notifications`
- Auth: `Depends(get_current_user)` — chỉ student/staff đã đăng nhập
- Response: `list[NotificationItem]`
- Phase 2: Trả mock list 3 notification có `is_read: False`
- Mỗi lần gọi trả dữ liệu mới (không cache)

Endpoint 2: `PATCH /api/v1/notifications/read-all`
- Auth: `Depends(get_current_user)`
- Response: `{"success": True}`
- Phase 2: No-op (không có DB để cập nhật)

Mock data phải dùng `created_at` động (datetime.utcnow() - timedelta) để timestamp không bị stale.

---

### Bước 3 — Đăng ký router (5 phút)

**File:** `apps/backend/app/api/v1/router.py` (CHỈNH SỬA)

Thêm vào cuối block `include_router`:
```python
from app.api.v1.notifications import router as notification_router
app_router.include_router(notification_router, prefix="/notifications", tags=["Notifications"])
```

---

### Bước 4 — Frontend bỏ mock, gọi API thật (15 phút)

**File:** `apps/frontend/src/components/layout/NotificationBell.tsx` (CHỈNH SỬA)

Hiện tại:
- Component dùng `MOCK_NOTIFICATIONS` khi API unavailable
- useQuery gọi `apiClient.get("/api/v1/notifications")` nhưng fallback về mock

Sau khi sửa:
- Giữ nguyên fallback logic (graceful degradation)
- Thêm error boundary nhỏ để log lỗi thật nếu API 500
- Không cần thay đổi TypeScript interface (đã khớp với Pydantic schema)

---

### Bước 5 — Kiểm tra thủ công (5 phút)

Checklist:
- [ ] `GET /api/v1/notifications` trả `200` với list 3 items
- [ ] `PATCH /api/v1/notifications/read-all` trả `200 {"success": true}`
- [ ] `GET /api/v1/notifications` trả `401` khi không có token
- [ ] Frontend NotificationBell hiển thị notifications từ API (không phải mock)
- [ ] Badge count đúng với số `is_read: false`
- [ ] Click "Đã đọc tất cả" gọi PATCH và làm mất badge

---

## Files thay đổi

| File | Action | Ghi chú |
|------|--------|---------|
| `apps/backend/app/schemas/notification.py` | TẠO | Pydantic schema |
| `apps/backend/app/api/v1/notifications.py` | TẠO | 2 endpoints |
| `apps/backend/app/api/v1/router.py` | SỬA | Thêm include_router |
| `apps/frontend/src/components/layout/NotificationBell.tsx` | SỬA nhỏ | Bỏ fallback mock cứng |
| `docs/current/api.md` | SỬA | Thêm section Notifications |
| `docs/current/missing-features.md` | SỬA | Đánh dấu item #2 đã xong |

---

## Không trong scope (để Phase 3)

- DB model `Notification` + migration Alembic
- SMTP transport thật
- FCM push notification
- Read/unread per-item (chỉ read-all)
- Pagination + infinite scroll
- WebSocket real-time push
