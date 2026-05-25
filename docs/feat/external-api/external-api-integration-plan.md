# Kế hoạch triển khai: External API Integration Layer

> **Trạng thái:** Chờ approve  
> **Ngày tạo:** 2026-04-20  
> **Branch:** feat/mock-api-and-update  
> **Cập nhật:** Mock data phải khớp seed_data.py; Phase 5 bổ sung viết tài liệu sau implement

---

## 1. Yêu cầu

### 1.1 Mục tiêu

Xây dựng một **External Integration Layer** cho phép hệ thống A20-App-057 gọi API từ các hệ thống bên ngoài (SIS, HRM, CRM, SMS, v.v.) theo kiến trúc **Adapter Pattern** — future-ready, dễ swap mock ↔ real khi có thông tin API thực.

### 1.2 Yêu cầu chức năng

| # | Yêu cầu | Ưu tiên |
|---|---------|---------|
| F1 | Adapter Pattern: mỗi hệ thống ngoài có 1 interface + 2 impl (Mock, Real) | 🔴 MUST |
| F2 | SIS Adapter: lấy thông tin học tập sinh viên theo `student_id` hoặc `email` | 🔴 MUST |
| F3 | Mock data: 2 sinh viên seed khớp `scripts/seed_data.py` + 8 sinh viên mở rộng, tổng ≥ 10 | 🔴 MUST |
| F4 | Redis cache: cache SIS response (TTL 10 phút) — tránh gọi lặp | 🔴 MUST |
| F5 | Pre-submission enrichment: gắn SIS context vào Document khi student submit | 🔴 MUST |
| F6 | Config: thêm env vars cho từng hệ thống ngoài | 🔴 MUST |
| F7 | Staff review: hiển thị SIS profile của sinh viên trong màn review | 🟡 SHOULD |
| F8 | HRM Adapter stub: interface cho HR data của staff (future) | 🟠 NICE |
| F9 | SMS Adapter stub: interface gửi SMS thông báo (future) | 🟠 NICE |

### 1.3 Yêu cầu phi chức năng

- Không phá vỡ workflow hiện tại (backward-compatible)
- Mock adapter mặc định = `ON` nếu `SIS_BASE_URL` không được set
- Lỗi external API không được crash document submission
- Response time SIS (mock): < 50ms; (real + cache hit): < 100ms

---

## 2. Kiến trúc tổng quan

```
┌─────────────────────────────────────────────────────────────┐
│                  EXTERNAL INTEGRATION LAYER                  │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│   FastAPI Route                                              │
│        │                                                     │
│        ▼                                                     │
│   ExternalIntegrationService  (orchestrator)                 │
│        │                                                     │
│        ├──► SISAdapter (Protocol/ABC)                        │
│        │       ├── MockSISAdapter      ← dùng ngay bây giờ  │
│        │       └── RealSISAdapter      ← swap khi có API    │
│        │                                                     │
│        ├──► HRMAdapter (Protocol/ABC)                        │
│        │       ├── MockHRMAdapter      ← stub               │
│        │       └── RealHRMAdapter      ← future             │
│        │                                                     │
│        └──► SMSAdapter (Protocol/ABC)                        │
│                ├── MockSMSAdapter      ← stub (log only)    │
│                └── RealSMSAdapter      ← future             │
│                                                              │
│   Redis Cache Layer  (TTL-based, per-adapter)               │
│        ↕                                                     │
│   mock_data/  (JSON files — sinh viên, staff mẫu)           │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

**Nguyên tắc:**
- `ExternalIntegrationService` inject adapter qua factory dựa trên config
- `ADAPTER_MODE=mock` (default) → dùng Mock; `ADAPTER_MODE=real` → dùng Real
- Mỗi adapter có thể override riêng: `SIS_ADAPTER=mock`, `HRM_ADAPTER=real`

---

## 3. Phân rã công việc theo Phase

### Phase 1 — Foundation (Backend Core) `[ưu tiên cao nhất]`

**Mục tiêu:** Xây dựng skeleton integration layer, mock SIS data.

**Files tạo mới:**
```
apps/backend/app/integrations/
├── __init__.py
├── base.py                    # Protocol/ABC definitions
├── cache.py                   # Redis cache wrapper (TTL-based)
├── factory.py                 # Adapter factory (mock vs real)
├── service.py                 # ExternalIntegrationService
├── sis/
│   ├── __init__.py
│   ├── adapter.py             # SISAdapter Protocol
│   ├── mock_adapter.py        # MockSISAdapter (đọc từ mock_data/)
│   └── real_adapter.py        # RealSISAdapter stub (NotImplemented)
├── hrm/
│   ├── __init__.py
│   ├── adapter.py             # HRMAdapter Protocol
│   └── mock_adapter.py        # MockHRMAdapter stub
└── sms/
    ├── __init__.py
    ├── adapter.py             # SMSAdapter Protocol
    └── mock_adapter.py        # MockSMSAdapter (log-only stub)

apps/backend/app/integrations/mock_data/
├── students.json              # ≥10 sinh viên mẫu (ánh xạ student_id → profile)
└── staff.json                 # ≥5 nhân viên mẫu (ánh xạ email → HRM data)
```

**Files sửa:**
```
apps/backend/app/core/config.py   # Thêm integration settings
apps/backend/.env.example         # Document env vars mới
```

---

### Phase 2 — Pre-submission Enrichment (Backend)

**Mục tiêu:** Gắn SIS data vào `external_context` của Document ngay khi student submit.

**Luồng:**
```
Student POST /documents/upload hoặc /e-form
    │
    ▼
document_service.create_document()
    │
    ├──► [NEW] ExternalIntegrationService.enrich_student_context(student_id)
    │        └──► SISAdapter.get_student_profile(student_id)
    │                 → cache check → mock/real API → cache write
    │                 → trả về StudentSISProfile
    │
    ├──► Ghi StudentSISProfile vào Document.external_context (JSONB)
    │
    └──► Tiếp tục queue job / FSM như hiện tại
```

**Files sửa:**
```
apps/backend/app/services/document_service.py   # Thêm enrichment call
apps/backend/app/schemas/document_schemas.py    # Thêm external_context vào response
```

**Error handling:**
- SIS call fail → log warning, `external_context = {"sis_error": "unavailable"}`, tiếp tục submit
- Không block document submission vì lỗi SIS

---

### Phase 3 — API Endpoints

**Mục tiêu:** Expose integration endpoints cho frontend và admin.

**Endpoints mới:**
```
GET  /api/v1/integrations/student-profile/{student_id}
     → Trả StudentSISProfile (từ cache hoặc mock/real)
     → Auth: STAFF, APPROVER, ADMIN

GET  /api/v1/integrations/student-profile/by-email/{email}
     → Lookup student_id từ DB → gọi SIS
     → Auth: STAFF, APPROVER, ADMIN

POST /api/v1/integrations/cache/invalidate/{student_id}
     → Xóa cache entry (admin only, dùng khi SIS data thay đổi)
     → Auth: ADMIN

GET  /api/v1/integrations/health
     → Kiểm tra trạng thái kết nối SIS, HRM, SMS
     → Auth: ADMIN
```

**Files tạo mới:**
```
apps/backend/app/api/v1/integrations.py   # Router mới
```

**Files sửa:**
```
apps/backend/app/main.py   # Register router mới
```

---

### Phase 4 — Frontend: Staff Review Enrichment Panel

**Mục tiêu:** Hiển thị SIS profile của sinh viên trong màn staff review.

**Component mới:**
```
apps/frontend/src/components/documents/StudentSISPanel.tsx
    → Hiển thị: faculty, major, gpa, enrollment_status,
                tuition_debt, academic_warning, attendance_violation
    → Badge màu: GPA < 2.0 → đỏ; tuition_debt > 0 → cam; warning → vàng
    → Loading skeleton khi fetch
    → Error state khi SIS unavailable

apps/frontend/src/services/integrations.ts
    → API client functions cho integration endpoints

apps/frontend/src/types/integrations.ts
    → TypeScript types cho SIS/HRM responses
```

**Files sửa:**
```
apps/frontend/src/app/staff/documents/[id]/page.tsx
    → Thêm StudentSISPanel vào sidebar của màn review
```

---

### Phase 5 — Docs & Tests

**Mục tiêu:** Đảm bảo chất lượng và **bắt buộc viết/cập nhật tài liệu sau implement** để AI agent khác hiểu được feature đã làm.

> **Quy tắc tài liệu:** Chỉ được tạo file tài liệu mới hoặc cập nhật 2 file đã có:
> - `docs/external-api-integration-plan.md`
> - `docs/external-api-integration-design.md`
>
> **Không được chỉnh sửa `CLAUDE.md`** — đây là rules chung của nhóm.

**Files tạo mới:**
```
apps/backend/tests/unit/integrations/
├── test_mock_sis_adapter.py
├── test_integration_cache.py
└── test_integration_service.py

docs/external-api-swap-guide.md           # Hướng dẫn swap mock → real (viết sau implement)
docs/CODEMAPS/integrations.md             # Codemap của integration layer cho AI agent đọc
```

**`docs/external-api-integration-design.md` — cập nhật sau implement:**
- Section 3 (Mock Data): bổ sung kết quả thực tế nếu có thay đổi so với thiết kế
- Section 5 (API Endpoints): bổ sung example response thực tế từ running server

**Nội dung bắt buộc trong `docs/CODEMAPS/integrations.md`** (viết sau khi implement xong):
```markdown
# Codemap: External Integration Layer

## Mục đích
[Mô tả ngắn gọn layer làm gì]

## Cấu trúc file
[Danh sách file + chức năng từng file]

## Cách thêm adapter mới (SMS, CRM, v.v.)
[Step-by-step instructions]

## Mock data
[Mô tả students.json, staff.json — cách xem, cách thêm]

## Swap mock → real
[Link tới swap-guide.md]

## API endpoints
[Danh sách endpoint + example response]

## Những điều AI agent cần biết khi đụng vào code này
[Các gotchas, edge cases, decisions quan trọng]
```

---

## 4. Danh sách files cụ thể

### Tạo mới (17 files)
| File | Loại |
|------|------|
| `apps/backend/app/integrations/__init__.py` | Python module |
| `apps/backend/app/integrations/base.py` | Protocol definitions |
| `apps/backend/app/integrations/cache.py` | Redis cache wrapper |
| `apps/backend/app/integrations/factory.py` | Adapter factory |
| `apps/backend/app/integrations/service.py` | Orchestration service |
| `apps/backend/app/integrations/sis/adapter.py` | SIS Protocol |
| `apps/backend/app/integrations/sis/mock_adapter.py` | Mock SIS |
| `apps/backend/app/integrations/sis/real_adapter.py` | Real SIS stub |
| `apps/backend/app/integrations/hrm/adapter.py` | HRM Protocol |
| `apps/backend/app/integrations/hrm/mock_adapter.py` | Mock HRM stub |
| `apps/backend/app/integrations/sms/adapter.py` | SMS Protocol |
| `apps/backend/app/integrations/sms/mock_adapter.py` | Mock SMS stub |
| `apps/backend/app/integrations/mock_data/students.json` | Mock SIS data — 2 SV từ seed_data.py + 8 SV mở rộng |
| `apps/backend/app/integrations/mock_data/staff.json` | Mock HRM data |
| `apps/backend/app/api/v1/integrations.py` | API router |
| `apps/frontend/src/services/integrations.ts` | Frontend API client |
| `apps/frontend/src/types/integrations.ts` | TypeScript types |
| `apps/frontend/src/components/documents/StudentSISPanel.tsx` | UI component |
| `docs/external-api-swap-guide.md` | Hướng dẫn swap (viết sau implement) |
| `docs/CODEMAPS/integrations.md` | Codemap cho AI agent (viết sau implement) |

### Sửa đổi (5 files)
| File | Thay đổi |
|------|---------|
| `apps/backend/app/core/config.py` | Thêm integration settings |
| `apps/backend/.env.example` | Document env vars mới |
| `apps/backend/app/main.py` | Register integration router |
| `apps/backend/app/services/document_service.py` | Thêm SIS enrichment |
| `apps/frontend/src/app/staff/documents/[id]/page.tsx` | Thêm SISPanel |

---

## 5. Dependencies & Risks

### Dependencies
- Redis phải chạy (đã có trong docker-compose ✅)
- `httpx` hoặc `aiohttp` để gọi real API (Phase 1 stub chưa cần)
- Adapter mock không cần external network

### Risks

| Level | Rủi ro | Giải pháp |
|-------|--------|-----------|
| 🟡 MEDIUM | SIS real API có auth khác nhau (OAuth2, API Key, mTLS) | RealAdapter nhận config linh hoạt qua `Settings` |
| 🟡 MEDIUM | student_id format khác nhau giữa hệ thống (MSSV vs UUID) | Normalize tại adapter layer, không ép buộc format |
| 🟠 LOW | Cache stale khi SIS data thay đổi trong ngày | TTL 10 phút + manual invalidate endpoint |
| 🟠 LOW | Mock data không đủ đa dạng cho testing | Viết ≥ 10 profiles với edge cases (nợ học phí, warning, v.v.) |
| 🟢 LOW | Breaking change nếu `external_context` schema thay đổi | Dùng versioned key: `external_context.sis.v1` |

---

## 6. Estimated Complexity

| Phase | Backend | Frontend | Tests | Total |
|-------|---------|----------|-------|-------|
| Phase 1 — Foundation | 3-4h | — | 1h | **4-5h** |
| Phase 2 — Enrichment | 1-2h | — | 0.5h | **1.5-2.5h** |
| Phase 3 — Endpoints | 1h | — | 0.5h | **1.5h** |
| Phase 4 — Frontend UI | — | 2-3h | — | **2-3h** |
| Phase 5 — Docs/Tests | — | — | 2h | **2h** |
| **TOTAL** | | | | **11-13h** |

**Độ phức tạp tổng: MEDIUM**

---

## 7. Thứ tự triển khai & commit plan

```
Commit 1: feat: add integration base protocols and adapter factory
Commit 2: feat: add mock SIS adapter with seed-aligned student profiles
Commit 3: feat: add Redis cache layer for integration responses
Commit 4: feat: enrich document external_context on submission
Commit 5: feat: add integration API endpoints for staff access
Commit 6: feat: add StudentSISPanel to staff document review
Commit 7: test: add unit tests for SIS mock adapter and cache
Commit 8: docs: add integration codemap and swap guide for AI agents
```

---

**⏳ WAITING FOR APPROVAL** — Reply `yes` để bắt đầu triển khai từ Phase 1.
