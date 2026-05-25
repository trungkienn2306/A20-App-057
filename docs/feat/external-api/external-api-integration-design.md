# Tài liệu kiến trúc: External API Integration Layer

> **Phiên bản:** 1.0  
> **Ngày:** 2026-04-20  
> **Tác giả:** AI Agent (Claude)

---

## 1. Tổng quan kiến trúc

### 1.1 Mục tiêu thiết kế

Hệ thống cần gọi API từ các hệ thống bên ngoài (SIS, HRM, CRM, SMS) theo cách:
- **Future-ready:** Dễ thêm adapter mới mà không sửa business logic
- **Mock-first:** Dùng dữ liệu giả ngay bây giờ, swap sang real khi có API thực
- **Resilient:** Lỗi external API không crash luồng submit hồ sơ
- **Cacheable:** Không gọi SIS lặp lại trong cùng session/time window

### 1.2 Pattern: Adapter + Factory

```
┌──────────────────────────────────────────────────────────────────────┐
│                        CALL FLOW                                     │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  FastAPI Route / Document Service                                    │
│          │                                                           │
│          ▼                                                           │
│  ExternalIntegrationService.get_student_profile(student_id)         │
│          │                                                           │
│          ├─► Redis Cache check  ─── HIT ──────────────► return      │
│          │        MISS                                               │
│          ▼                                                           │
│  AdapterFactory.get_sis_adapter()                                   │
│          │                                                           │
│          ├── SIS_ADAPTER=mock  ──► MockSISAdapter                   │
│          │                              │                            │
│          └── SIS_ADAPTER=real  ──► RealSISAdapter                   │
│                                         │                            │
│                                         ▼                            │
│                               HTTP GET {SIS_BASE_URL}/students/{id} │
│                                         │                            │
│                               ◄─────────┘                            │
│          ◄──────────────── StudentSISProfile                        │
│          │                                                           │
│          └─► Redis Cache write (TTL=600s)                            │
│                                                                      │
└──────────────────────────────────────────────────────────────────────┘
```

### 1.3 Cấu trúc thư mục

```
apps/backend/app/integrations/
├── __init__.py
├── base.py              # Protocol (ABC) definitions, shared types
├── cache.py             # IntegrationCache — Redis TTL wrapper
├── factory.py           # AdapterFactory — chọn Mock vs Real từ config
├── service.py           # ExternalIntegrationService — orchestrator
│
├── mock_data/
│   ├── students.json    # Mock SIS data cho ≥10 sinh viên
│   └── staff.json       # Mock HRM data cho ≥5 nhân viên
│
├── sis/
│   ├── __init__.py
│   ├── adapter.py       # SISAdapter Protocol + StudentSISProfile dataclass
│   ├── mock_adapter.py  # MockSISAdapter — đọc từ mock_data/students.json
│   └── real_adapter.py  # RealSISAdapter — HTTP client (stub, NotImplemented)
│
├── hrm/
│   ├── __init__.py
│   ├── adapter.py       # HRMAdapter Protocol + StaffHRMProfile dataclass
│   └── mock_adapter.py  # MockHRMAdapter stub
│
└── sms/
    ├── __init__.py
    ├── adapter.py       # SMSAdapter Protocol
    └── mock_adapter.py  # MockSMSAdapter — log-only, không gửi thật
```

---

## 2. Interface Definitions

### 2.1 Base Types (`integrations/base.py`)

```python
from dataclasses import dataclass, field
from typing import Any
from enum import Enum


class AdapterMode(str, Enum):
    MOCK = "mock"
    REAL = "real"


class EnrollmentStatus(str, Enum):
    ACTIVE = "active"           # Đang học
    SUSPENDED = "suspended"     # Tạm ngưng học vụ
    GRADUATED = "graduated"     # Đã tốt nghiệp
    EXPELLED = "expelled"       # Bị đuổi học
    LEAVE_OF_ABSENCE = "leave"  # Tạm nghỉ


@dataclass(frozen=True)
class IntegrationResult:
    """Wrapper cho mọi kết quả từ external adapter."""
    success: bool
    data: Any | None
    error: str | None = None
    source: str = ""     # "mock" | "real" | "cache"
```

### 2.2 SIS Adapter (`integrations/sis/adapter.py`)

```python
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable
from ..base import EnrollmentStatus


@dataclass(frozen=True)
class StudentSISProfile:
    """Thông tin học tập sinh viên từ SIS (Student Information System)."""
    # Định danh
    student_id: str                    # Mã số sinh viên (MSSV)
    full_name: str
    email: str

    # Học vụ
    faculty: str                       # Khoa (Công nghệ thông tin, Kinh tế, v.v.)
    major: str                         # Ngành học (Kỹ thuật phần mềm, v.v.)
    class_name: str                    # Lớp (CNTT2021A)
    course_year: int                   # Khóa học (2021, 2022, ...)
    enrollment_status: EnrollmentStatus  # Trạng thái học

    # Điểm & cảnh báo
    gpa: float                         # GPA thang 4.0
    academic_warning: bool             # Đang trong diện cảnh báo học vụ
    attendance_violation: bool         # Vi phạm chuyên cần

    # Tài chính
    tuition_debt: float                # Nợ học phí (VND), 0 nếu không nợ

    # Thông tin cá nhân (từ SIS)
    dob: str                           # Ngày sinh (ISO 8601: YYYY-MM-DD)
    national_id: str                   # CMND/CCCD
    phone: str                         # Số điện thoại
    address: str                       # Địa chỉ thường trú

    # Metadata
    last_synced_at: str                # ISO timestamp lần cuối đồng bộ SIS


@runtime_checkable
class SISAdapter(Protocol):
    """
    Protocol chuẩn cho SIS adapter.
    Mọi implementation (Mock, Real) đều phải tuân theo interface này.
    """

    async def get_student_by_student_id(
        self, student_id: str
    ) -> StudentSISProfile | None:
        """Lấy SIS profile theo mã số sinh viên (MSSV)."""
        ...

    async def get_student_by_email(
        self, email: str
    ) -> StudentSISProfile | None:
        """Lấy SIS profile theo email (fallback khi không có student_id)."""
        ...

    async def health_check(self) -> bool:
        """Kiểm tra kết nối tới SIS. True = healthy."""
        ...
```

### 2.3 HRM Adapter (`integrations/hrm/adapter.py`)

```python
@dataclass(frozen=True)
class StaffHRMProfile:
    """Thông tin nhân sự từ HRM."""
    staff_email: str
    full_name: str
    employee_id: str
    department: str
    position: str
    join_date: str
    is_active: bool


class HRMAdapter(Protocol):
    async def get_staff_by_email(self, email: str) -> StaffHRMProfile | None: ...
    async def health_check(self) -> bool: ...
```

### 2.4 SMS Adapter (`integrations/sms/adapter.py`)

```python
@dataclass
class SMSSendResult:
    success: bool
    message_id: str | None = None
    error: str | None = None


class SMSAdapter(Protocol):
    async def send_sms(self, phone: str, message: str) -> SMSSendResult: ...
    async def health_check(self) -> bool: ...
```

---

## 3. Mock Data Schema

### 3.1 Nguyên tắc ánh xạ với `scripts/seed_data.py`

**Bắt buộc:** 2 sinh viên đầu tiên trong `students.json` phải khớp **chính xác** với seed data:

| DB field | Seed value | SIS mock field |
|----------|-----------|----------------|
| `student_id` | `SV2021001` | `student_id` |
| `email` | `sv001@student.university.edu.vn` | `email` |
| `full_name` | `Hoàng Văn Em` | `full_name` |
| `student_id` | `SV2021002` | `student_id` |
| `email` | `sv002@student.university.edu.vn` | `email` |
| `full_name` | `Nguyễn Thị Phương` | `full_name` |

8 sinh viên còn lại (SV2021003–SV2021010) là dữ liệu mở rộng cho test cases đa dạng.

**Lookup key:** `student_id` (primary), `email` (secondary index).  
**Format `student_id`:** `SV{YYYY}{NNN}` — khóa năm + số thứ tự 3 chữ số (theo chuẩn seed_data.py).

---

### 3.2 `mock_data/students.json`

```json
{
  "by_student_id": {
    "SV2021001": {
      "student_id": "SV2021001",
      "full_name": "Hoàng Văn Em",
      "email": "sv001@student.university.edu.vn",
      "faculty": "Công nghệ thông tin",
      "major": "Kỹ thuật phần mềm",
      "class_name": "KTPM2021A",
      "course_year": 2021,
      "enrollment_status": "active",
      "gpa": 3.20,
      "academic_warning": false,
      "attendance_violation": false,
      "tuition_debt": 0,
      "dob": "2003-05-15",
      "national_id": "079203012345",
      "phone": "0901234567",
      "address": "123 Nguyễn Trãi, Q.5, TP.HCM",
      "last_synced_at": "2026-04-20T07:00:00+07:00"
    },
    "SV2021002": {
      "student_id": "SV2021002",
      "full_name": "Nguyễn Thị Phương",
      "email": "sv002@student.university.edu.vn",
      "faculty": "Kinh tế",
      "major": "Quản trị kinh doanh",
      "class_name": "QTKD2021B",
      "course_year": 2021,
      "enrollment_status": "active",
      "gpa": 2.85,
      "academic_warning": false,
      "attendance_violation": false,
      "tuition_debt": 0,
      "dob": "2003-11-22",
      "national_id": "079203056789",
      "phone": "0912345678",
      "address": "456 Lê Văn Sỹ, Q.3, TP.HCM",
      "last_synced_at": "2026-04-20T07:00:00+07:00"
    },
    "SV2021003": {
      "student_id": "SV2021003",
      "full_name": "Phạm Minh Châu",
      "email": "sv003@student.university.edu.vn",
      "faculty": "Công nghệ thông tin",
      "major": "Trí tuệ nhân tạo",
      "class_name": "TTNT2021A",
      "course_year": 2021,
      "enrollment_status": "active",
      "gpa": 3.80,
      "academic_warning": false,
      "attendance_violation": false,
      "tuition_debt": 0,
      "dob": "2003-08-10",
      "national_id": "079203098765",
      "phone": "0923456789",
      "address": "789 Đinh Tiên Hoàng, Q.Bình Thạnh, TP.HCM",
      "last_synced_at": "2026-04-20T07:00:00+07:00"
    },
    "SV2021004": {
      "student_id": "SV2021004",
      "full_name": "Lê Quốc Dũng",
      "email": "sv004@student.university.edu.vn",
      "faculty": "Kỹ thuật",
      "major": "Kỹ thuật điện tử",
      "class_name": "KTDT2021B",
      "course_year": 2021,
      "enrollment_status": "suspended",
      "gpa": 1.70,
      "academic_warning": true,
      "attendance_violation": true,
      "tuition_debt": 25000000,
      "dob": "2003-03-28",
      "national_id": "079203145678",
      "phone": "0934567890",
      "address": "12 Trần Hưng Đạo, Q.1, TP.HCM",
      "last_synced_at": "2026-04-20T07:00:00+07:00"
    },
    "SV2022001": {
      "student_id": "SV2022001",
      "full_name": "Hoàng Thị Emilia",
      "email": "sv005@student.university.edu.vn",
      "faculty": "Ngoại ngữ",
      "major": "Ngôn ngữ Anh",
      "class_name": "NNA2022A",
      "course_year": 2022,
      "enrollment_status": "active",
      "gpa": 3.65,
      "academic_warning": false,
      "attendance_violation": false,
      "tuition_debt": 0,
      "dob": "2004-07-04",
      "national_id": "079204212345",
      "phone": "0945678901",
      "address": "34 Lý Thường Kiệt, Q.10, TP.HCM",
      "last_synced_at": "2026-04-20T07:00:00+07:00"
    },
    "SV2022002": {
      "student_id": "SV2022002",
      "full_name": "Vũ Thành Phong",
      "email": "sv006@student.university.edu.vn",
      "faculty": "Công nghệ thông tin",
      "major": "Hệ thống thông tin",
      "class_name": "HTTT2022A",
      "course_year": 2022,
      "enrollment_status": "active",
      "gpa": 2.20,
      "academic_warning": true,
      "attendance_violation": true,
      "tuition_debt": 12500000,
      "dob": "2004-01-19",
      "national_id": "079204334567",
      "phone": "0956789012",
      "address": "56 Cách Mạng Tháng 8, Q.3, TP.HCM",
      "last_synced_at": "2026-04-20T07:00:00+07:00"
    },
    "SV2020001": {
      "student_id": "SV2020001",
      "full_name": "Đặng Ngọc Giàu",
      "email": "sv007@student.university.edu.vn",
      "faculty": "Công nghệ thông tin",
      "major": "An toàn thông tin",
      "class_name": "ATTT2020A",
      "course_year": 2020,
      "enrollment_status": "graduated",
      "gpa": 3.55,
      "academic_warning": false,
      "attendance_violation": false,
      "tuition_debt": 0,
      "dob": "2002-09-30",
      "national_id": "079202456789",
      "phone": "0967890123",
      "address": "78 Nam Kỳ Khởi Nghĩa, Q.3, TP.HCM",
      "last_synced_at": "2026-04-20T07:00:00+07:00"
    },
    "SV2023001": {
      "student_id": "SV2023001",
      "full_name": "Ngô Thị Hân",
      "email": "sv008@student.university.edu.vn",
      "faculty": "Luật",
      "major": "Luật kinh doanh",
      "class_name": "LKD2023A",
      "course_year": 2023,
      "enrollment_status": "active",
      "gpa": 3.10,
      "academic_warning": false,
      "attendance_violation": false,
      "tuition_debt": 0,
      "dob": "2005-12-05",
      "national_id": "079205567890",
      "phone": "0978901234",
      "address": "90 Nguyễn Đình Chiểu, Q.3, TP.HCM",
      "last_synced_at": "2026-04-20T07:00:00+07:00"
    },
    "SV2021005": {
      "student_id": "SV2021005",
      "full_name": "Bùi Tiến Ích",
      "email": "sv009@student.university.edu.vn",
      "faculty": "Kiến trúc",
      "major": "Kiến trúc công trình",
      "class_name": "KTCT2021A",
      "course_year": 2021,
      "enrollment_status": "leave",
      "gpa": 2.50,
      "academic_warning": false,
      "attendance_violation": false,
      "tuition_debt": 0,
      "dob": "2003-06-20",
      "national_id": "079203678901",
      "phone": "0989012345",
      "address": "11 Phạm Ngũ Lão, Q.1, TP.HCM",
      "last_synced_at": "2026-04-20T07:00:00+07:00"
    },
    "SV2020002": {
      "student_id": "SV2020002",
      "full_name": "Đỗ Thị Kim",
      "email": "sv010@student.university.edu.vn",
      "faculty": "Công nghệ thông tin",
      "major": "Khoa học máy tính",
      "class_name": "KHMT2020B",
      "course_year": 2020,
      "enrollment_status": "active",
      "gpa": 3.92,
      "academic_warning": false,
      "attendance_violation": false,
      "tuition_debt": 0,
      "dob": "2002-04-11",
      "national_id": "079202789012",
      "phone": "0990123456",
      "address": "22 Võ Văn Tần, Q.3, TP.HCM",
      "last_synced_at": "2026-04-20T07:00:00+07:00"
    }
  },
  "by_email": {
    "sv001@student.university.edu.vn": "SV2021001",
    "sv002@student.university.edu.vn": "SV2021002",
    "sv003@student.university.edu.vn": "SV2021003",
    "sv004@student.university.edu.vn": "SV2021004",
    "sv005@student.university.edu.vn": "SV2022001",
    "sv006@student.university.edu.vn": "SV2022002",
    "sv007@student.university.edu.vn": "SV2020001",
    "sv008@student.university.edu.vn": "SV2023001",
    "sv009@student.university.edu.vn": "SV2021005",
    "sv010@student.university.edu.vn": "SV2020002"
  }
}
```

> **Lưu ý cho AI agent:** Khi `seed_data.py` thêm sinh viên mới, **phải cập nhật file này** để giữ đồng bộ. Key rule: `full_name`, `email`, `student_id` phải khớp 100% với DB seed.

---

## 4. Config Schema

### 4.1 Thêm vào `apps/backend/app/core/config.py`

```python
# ── External Integration Settings ─────────────────────────────────────
# Adapter mode mặc định: "mock" hoặc "real"
integration_adapter_mode: str = "mock"   # Overridden per-adapter bên dưới

# SIS — Student Information System
sis_adapter: str = "mock"                # "mock" | "real"
sis_base_url: str = ""                   # https://sis.university.edu.vn/api/v1
sis_api_key: str = ""                    # Bearer token hoặc API key
sis_timeout_seconds: float = 5.0
sis_cache_ttl_seconds: int = 600         # 10 phút

# HRM — Human Resource Management
hrm_adapter: str = "mock"
hrm_base_url: str = ""
hrm_api_key: str = ""
hrm_timeout_seconds: float = 5.0
hrm_cache_ttl_seconds: int = 1800        # 30 phút

# SMS — Notification Gateway
sms_adapter: str = "mock"
sms_base_url: str = ""
sms_api_key: str = ""
sms_sender_id: str = "UNIVERSITY"

# CRM — Customer Relationship Management (future)
crm_adapter: str = "mock"
crm_base_url: str = ""
crm_api_key: str = ""
```

### 4.2 Env vars mới trong `.env.example`

```bash
# ── External Integrations ──────────────────────────────────────────────
# Adapter mode: "mock" (default) hoặc "real"
# Mock mode: dùng dữ liệu giả trong mock_data/, không cần external URL
# Real mode: gọi API thật — cần điền URL và API key bên dưới

INTEGRATION_ADAPTER_MODE=mock

# SIS (Student Information System)
SIS_ADAPTER=mock
SIS_BASE_URL=                    # https://sis.university.edu.vn/api/v1
SIS_API_KEY=                     # API key hoặc Bearer token
SIS_CACHE_TTL_SECONDS=600

# HRM (Human Resource Management)
HRM_ADAPTER=mock
HRM_BASE_URL=
HRM_API_KEY=
HRM_CACHE_TTL_SECONDS=1800

# SMS Gateway
SMS_ADAPTER=mock
SMS_BASE_URL=
SMS_API_KEY=
SMS_SENDER_ID=UNIVERSITY
```

---

## 5. API Endpoints mới

### `GET /api/v1/integrations/student-profile/{student_id}`

**Auth:** STAFF, APPROVER, ADMIN  
**Response:**
```json
{
  "success": true,
  "source": "mock",
  "data": {
    "student_id": "SV001",
    "full_name": "Nguyễn Văn An",
    "faculty": "Công nghệ thông tin",
    "major": "Kỹ thuật phần mềm",
    "class_name": "KTPM2021A",
    "gpa": 3.45,
    "enrollment_status": "active",
    "academic_warning": false,
    "tuition_debt": 0
  }
}
```

**Error (not found):**
```json
{
  "success": false,
  "source": "mock",
  "data": null,
  "error": "Student SV999 not found in SIS"
}
```

### `GET /api/v1/integrations/health`

**Auth:** ADMIN  
**Response:**
```json
{
  "sis": { "status": "healthy", "mode": "mock", "latency_ms": 1 },
  "hrm": { "status": "healthy", "mode": "mock", "latency_ms": 0 },
  "sms": { "status": "healthy", "mode": "mock", "latency_ms": 0 }
}
```

---

## 6. Caching Strategy

```
Cache key format:  integration:{adapter}:{version}:{identifier}
Ví dụ:
  integration:sis:v1:student_id:SV001
  integration:sis:v1:email:sv001@student.university.edu.vn
  integration:hrm:v1:email:staff@university.edu.vn

TTL:
  SIS:  600s  (10 phút) — thay đổi theo học kỳ
  HRM: 1800s  (30 phút) — ít thay đổi hơn
  SMS:   N/A  — không cache (fire-and-forget)

Invalidation:
  POST /api/v1/integrations/cache/invalidate/{student_id}  [ADMIN only]
  → Xóa tất cả cache keys liên quan đến student_id
```

---

## 7. Error Handling

```python
# Nguyên tắc: NEVER let external API failure crash document submission

async def enrich_document_context(document_id: UUID, student_id: str) -> dict:
    try:
        profile = await integration_service.get_student_profile(student_id)
        return {"sis": asdict(profile), "sis_version": "v1"}
    except SISNotFoundError:
        return {"sis": None, "sis_error": "student_not_found"}
    except SISUnavailableError:
        logger.warning("SIS unavailable for student %s", student_id)
        return {"sis": None, "sis_error": "service_unavailable"}
    except Exception as exc:
        logger.error("Unexpected SIS error: %s", exc)
        return {"sis": None, "sis_error": "unknown"}
```

**Error types:**
| Exception | Khi nào | Xử lý |
|-----------|---------|-------|
| `SISNotFoundError` | Không tìm thấy sinh viên trong SIS | Log info, `external_context.sis = null` |
| `SISUnavailableError` | Timeout / connection refused | Log warning, `external_context.sis_error = "unavailable"` |
| `SISAuthError` | API key sai / expired | Log error + alert admin, fallback to mock nếu có |
| `SISRateLimitError` | Quá nhiều request | Retry sau backoff, dùng cache nếu có |

---

## 8. Hướng dẫn Swap Mock → Real

Khi có thông tin API SIS thực:

**Bước 1:** Điền vào `.env`:
```bash
SIS_ADAPTER=real
SIS_BASE_URL=https://sis.university.edu.vn/api/v1
SIS_API_KEY=<api-key-từ-bộ-phận-CNTT>
```

**Bước 2:** Implement `RealSISAdapter` tại `integrations/sis/real_adapter.py`:
```python
class RealSISAdapter:
    def __init__(self, base_url: str, api_key: str, timeout: float):
        self._base_url = base_url
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._timeout = timeout

    async def get_student_by_student_id(self, student_id: str) -> StudentSISProfile | None:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.get(
                f"{self._base_url}/students/{student_id}",
                headers=self._headers,
            )
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            return StudentSISProfile(**resp.json())
```

**Bước 3:** Restart backend — `AdapterFactory` tự động chọn `RealSISAdapter`.

**Không cần sửa** `ExternalIntegrationService`, `document_service`, hay frontend.

---

## 9. Frontend: StudentSISPanel Component

### Props
```typescript
interface StudentSISPanelProps {
  studentId: string
  compact?: boolean   // true = chỉ hiện badge tóm tắt
}
```

### Hiển thị
| Field | Hiển thị | Màu cảnh báo |
|-------|---------|-------------|
| `enrollment_status` | Badge status | SUSPENDED/EXPELLED → đỏ; LEAVE → cam |
| `gpa` | `GPA: 3.45 / 4.0` | < 2.0 → đỏ; 2.0–2.5 → cam |
| `tuition_debt` | `Nợ học phí: 12,500,000 ₫` | > 0 → cam đậm |
| `academic_warning` | Badge `⚠ Cảnh báo học vụ` | → vàng |
| `attendance_violation` | Badge `⚠ Vi phạm chuyên cần` | → vàng |
| `faculty` / `major` | Text info | — |
| `class_name` | Text info | — |

---

---

## 10. Tài liệu bắt buộc sau khi implement

> Đây là yêu cầu **không thể bỏ qua**. Sau khi code hoàn tất và merge, AI agent thực hiện implement phải tạo hoặc cập nhật các file sau để AI agent khác (và developer) có thể hiểu ngay những gì đã làm.

### 10.1 `docs/CODEMAPS/integrations.md` *(tạo mới)*

File này là "bản đồ" cho AI agent đọc trước khi đụng vào code integration. Phải bao gồm:

```markdown
# Codemap: External Integration Layer

## Tổng quan
[1 đoạn mô tả layer làm gì, vì sao có]

## Cấu trúc thư mục
apps/backend/app/integrations/
├── [liệt kê từng file + 1 dòng chức năng]

## Cách hoạt động (call flow tóm tắt)
[Text diagram đơn giản]

## Mock data
- File: mock_data/students.json — ánh xạ student_id → SIS profile
- 2 sinh viên đầu khớp seed_data.py (SV2021001, SV2021002)
- Thêm sinh viên mới: cần thêm cả "by_student_id" lẫn "by_email"

## API endpoints
[Danh sách + ví dụ response ngắn]

## Cách thêm adapter mới (ví dụ: CRM)
1. Tạo integrations/crm/adapter.py — định nghĩa Protocol
2. Tạo integrations/crm/mock_adapter.py
3. Đăng ký trong factory.py
4. Thêm config vào Settings

## Swap mock → real
[Tóm tắt 3 bước — link tới swap-guide.md]

## Những điều quan trọng cần biết
- Lỗi SIS không được block document submission
- Cache key format: integration:{adapter}:v1:{type}:{id}
- student_id format trong seed: SV{YYYY}{NNN}
- [Các gotchas khác phát sinh khi implement]
```

### 10.2 `docs/external-api-swap-guide.md` *(tạo mới)*

Hướng dẫn từng bước để swap Mock adapter → Real adapter khi có API thực từ SIS/HRM.

### 10.3 Cập nhật `docs/external-api-integration-design.md` *(file này)*

Sau implement, bổ sung vào section 3 (Mock Data): kết quả thực tế, format thực tế nếu khác thiết kế.  
Bổ sung vào section 5 (API Endpoints): example response thực tế từ running server.

> **Không được cập nhật `CLAUDE.md`** — CLAUDE.md là file rules chung của cả nhóm, không được thêm nội dung feature-specific vào đó.
