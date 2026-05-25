# External API Swap Guide

**How to switch from Mock adapters to Real adapters**

No code changes are required. Swap is configuration-only.

---

## Checklist Before Swapping

- [ ] Real API credentials (base URL + API key) obtained from IT/vendor
- [ ] Credentials added to `.env` (never committed to Git)
- [ ] `SIS_ADAPTER=real` (or `HRM_ADAPTER=real`) set in `.env`
- [ ] Real adapter implementation completed in `real_adapter.py`
- [ ] Integration test run against staging environment
- [ ] Redis TTLs reviewed (adjust if real API data is more volatile)

---

## Step 1: Implement the Real Adapter

### SIS Real Adapter (`apps/backend/app/integrations/sis/real_adapter.py`)

Replace the `NotImplementedError` body with actual HTTP calls:

```python
import httpx
from app.integrations.base import (
    AdapterMode, EnrollmentStatus, IntegrationResult, StudentSISProfile
)

class SISRealAdapter:
    def __init__(self, base_url: str, api_key: str) -> None:
        self._base_url = base_url
        self._api_key = api_key

    @property
    def mode(self) -> AdapterMode:
        return AdapterMode.REAL

    async def get_student_profile(self, student_id: str) -> IntegrationResult[StudentSISProfile]:
        url = f"{self._base_url}/students/{student_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url, headers={"Authorization": f"Bearer {self._api_key}"})
            response.raise_for_status()
            raw = response.json()

        profile = StudentSISProfile(
            student_id=raw["mssv"],
            full_name=raw["fullName"],
            email=raw.get("email", ""),
            faculty=raw["faculty"],
            major=raw["major"],
            intake_year=raw.get("intakeYear", 0),
            gpa=float(raw["gpa"]),
            tuition_debt=int(raw.get("tuitionDebt", 0)),
            attendance_violation=bool(raw.get("attendanceViolation", False)),
            academic_warning=bool(raw.get("academicWarning", False)),
            enrollment_status=EnrollmentStatus(raw["enrollmentStatus"]),
            phone=raw.get("phone", ""),
        )
        return IntegrationResult.ok(profile, source=AdapterMode.REAL)
```

> **Note**: Adjust field names to match the actual SIS API response schema.
> The `IntegrationResult` wrapper must be returned — do not raise exceptions
> for known failures (e.g. 404 → return `.fail(...)`).

---

## Step 2: Set Environment Variables

In your `.env` file (never commit this):

```bash
# Switch SIS to real API
SIS_ADAPTER=real
SIS_BASE_URL=https://sis.university.edu.vn/api/v1
SIS_API_KEY=your-real-api-key-here

# Switch HRM to real API (when ready)
HRM_ADAPTER=real
HRM_BASE_URL=https://hrm.university.edu.vn/api/v1
HRM_API_KEY=your-hrm-api-key-here

# Switch SMS to real gateway (when ready)
SMS_ADAPTER=real
SMS_API_KEY=your-sms-gateway-key
SMS_SENDER_ID=UNIVERSITY
```

> **Independent switches**: Each adapter can be swapped independently.
> Run SIS on real while HRM stays on mock, for example.

---

## Step 3: Verify the Swap

Test the endpoint directly:

```bash
# 1. Get an auth token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"admin@university.edu.vn","password":"Admin123!"}' \
  | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# 2. Call the integration endpoint
curl -s http://localhost:8000/api/v1/integrations/mock/student-sis/SV2021001 \
  -H "Authorization: Bearer $TOKEN" | python -m json.tool

# 3. Confirm the "source" field is "real" not "mock"
# 4. Confirm "cached: false" on first call, "cached: true" on second call
```

---

## Step 4: Add httpx to Dependencies

The real adapter uses `httpx` for async HTTP. Add to requirements:

```bash
# In apps/backend/requirements.txt
httpx>=0.27.0
```

Then install:

```bash
cd apps/backend
pip install httpx
```

---

## Adding a New External System

To add a new system (e.g. CRM):

1. **Create the package**: `apps/backend/app/integrations/crm/`
2. **Add Protocol + dataclass** to `base.py`:
   ```python
   @dataclass
   class CRMAlumniProfile:
       alumni_id: str
       ...

   class CRMAdapterProtocol(Protocol):
       async def get_alumni_profile(self, alumni_id: str) -> IntegrationResult[CRMAlumniProfile]: ...
   ```
3. **Create `mock_adapter.py`** and `real_adapter.py`
4. **Add `crm_adapter` setting** to `config.py` and `.env.example`
5. **Add `get_crm_adapter()`** to `factory.py`
6. **Add `get_alumni_profile()`** to `service.py`
7. **Write tests** in `tests/unit/test_integration_layer.py`
8. **Update** `docs/CODEMAPS/integrations.md`

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| `NotImplementedError` in logs | `*_ADAPTER=real` but real adapter not implemented | Set back to `mock` or implement |
| `{"sis_error": "connection refused"}` in doc context | Redis or SIS down | Document still submitted; check SIS health |
| `source: mock` when expecting `real` | `.env` not reloaded | Restart uvicorn after `.env` change |
| Cache not populating | Redis not running | Start Redis with `docker-compose up -d` |
