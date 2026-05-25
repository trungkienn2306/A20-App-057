# Fix Plan: Security & Performance Issues

## Context

Sau khi PR review, có 4 vấn đề cần fix trong backend FastAPI:

1. **[SECURITY] Insecure JWT Secret** – `config.py` có default `jwt_secret_key` hardcoded. Nếu production không set env var, app vẫn khởi động với secret đã biết → attacker forge được token.
2. **[PERFORMANCE] OOM / Race Condition** – `documents.py` dùng `await file.read()` đọc toàn bộ file vào RAM trước khi validate size → 10MB limit chỉ check SAU KHI file đã load xong.
3. **[PERFORMANCE] Blocking I/O** – `storage_service.py` dùng `boto3` (synchronous) trong `async def`, block FastAPI event loop.
4. **[CORRECTNESS] Implicit Commit on GET** – `db.py` `get_session()` luôn `await session.commit()` kể cả GET requests → unexpected side effects.

## Environment Setup

- **Virtual env:** `F:\A20-App-057\apps\backend\.venv\` (Python 3.12.6)
- **Activate:** `.venv\Scripts\activate` (Windows)
- **Run commands with:** `.venv\Scripts\python` or `.venv\Scripts\pip`
- **Root .env:** `F:\A20-App-057\.env` (config hiện tại)
- **Root .env.example:** `F:\A20-App-057\.env.example` (template cần update)
- **Backend `.env` riêng:** Không tồn tại – config load từ root `.env` qua `pydantic-settings`

---

## Files to Modify

| File | Issue |
|------|-------|
| `apps/backend/app/core/config.py` | JWT secret hardcoded default |
| `apps/backend/app/core/db.py` | Implicit commit on all requests |
| `apps/backend/app/services/storage_service.py` | Blocking boto3 → aioboto3 |
| `apps/backend/app/api/v1/endpoints/documents.py` | Full file read trước validate + thêm explicit commit |
| `apps/backend/tests/test_storage_service.py` | Update mock cho aioboto3 |
| `apps/backend/tests/test_upload_endpoint.py` | Update test cho streaming validation |
| `apps/backend/requirements.txt` | Thêm `aioboto3` |
| `.env.example` (root) | Cập nhật comment JWT_SECRET_KEY rõ hơn |

---

## Fix 1: Insecure JWT Secret (`config.py`)

**Problem:** Default value `"change-me-in-production-min-32-chars-required"` là known string. `field_validator` hiện tại chỉ check độ dài.

**Solution:** Thêm `model_validator(mode="after")` để check cross-field: nếu `environment == "production"` mà `jwt_secret_key` vẫn là default → raise ValueError, app không khởi động.

```python
from pydantic import model_validator

_INSECURE_JWT_DEFAULT = "change-me-in-production-min-32-chars-required"

@model_validator(mode="after")
def validate_production_secrets(self) -> "Settings":
    if self.is_production and self.jwt_secret_key == _INSECURE_JWT_DEFAULT:
        raise ValueError(
            "JWT_SECRET_KEY must be explicitly set in production. "
            "The application refuses to start with the default insecure value."
        )
    return self
```

**Update `.env.example`:** Đổi comment JWT section thành rõ ràng hơn:
```
# REQUIRED in production: must differ from default, min 32 chars
JWT_SECRET_KEY=your-super-secret-jwt-key-change-in-production-min-32-chars
```

---

## Fix 2: Remove Implicit Commit from GET (`db.py`)

**Problem:** `get_session()` auto-commit sau mỗi request kể cả GET.

**Solution:** Bỏ `await session.commit()` khỏi `get_session()`. Chỉ giữ rollback on exception.

```python
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: yield an async DB session.
    
    NOTE: Callers are responsible for calling session.commit() explicitly.
    This prevents unintended side effects on read-only (GET) requests.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
```

**Impact on `documents.py`:** Upload endpoint hiện dùng `session.flush()` rồi làm gì đó với kết quả. Cần thêm `await session.commit()` ở cuối happy path (sau khi queue enqueue thành công), thay vì dựa vào auto-commit.

---

## Fix 3: Blocking boto3 → aioboto3 (`storage_service.py` + `requirements.txt`)

**Problem:** `boto3.client().put_object()` và `delete_object()` là synchronous calls trong `async def` → block event loop.

**Step 1:** Thêm vào `requirements.txt`:
```
aioboto3==13.2.0
```
Cài bằng: `.venv\Scripts\pip install aioboto3==13.2.0`

**Step 2:** Refactor `StorageService` – thay `boto3.client(...)` bằng `aioboto3.Session().client(...)` dùng async context manager:

```python
import aioboto3  # thay vì import boto3

async def upload_file(self, student_id: int, filename: str, content: bytes, content_type: str) -> str:
    self._validate_file(filename, content_type, content)
    object_key = self._generate_object_key(student_id, filename)
    
    session = aioboto3.Session()
    async with session.client(
        "s3",
        endpoint_url=self._settings.s3_endpoint_url,
        aws_access_key_id=self._settings.s3_access_key_id,
        aws_secret_access_key=self._settings.s3_secret_access_key,
        region_name=self._settings.s3_region,
    ) as client:
        await client.put_object(
            Bucket=self._settings.s3_bucket_name,
            Key=object_key,
            Body=content,
            ContentType=content_type,
        )
    return f"{self._settings.s3_endpoint_url}/{self._settings.s3_bucket_name}/{object_key}"

async def delete_file(self, object_key: str) -> None:
    session = aioboto3.Session()
    async with session.client(
        "s3",
        endpoint_url=self._settings.s3_endpoint_url,
        aws_access_key_id=self._settings.s3_access_key_id,
        aws_secret_access_key=self._settings.s3_secret_access_key,
        region_name=self._settings.s3_region,
    ) as client:
        await client.delete_object(
            Bucket=self._settings.s3_bucket_name,
            Key=object_key,
        )
```

**Test update (`test_storage_service.py`):** Mock `aioboto3.Session` thay vì `boto3.client`. Dùng `AsyncMock` cho context manager:

```python
from unittest.mock import AsyncMock, MagicMock, patch

@pytest.mark.asyncio
async def test_upload_success(storage_service, valid_pdf_content):
    mock_client = AsyncMock()
    mock_session = MagicMock()
    mock_session.client.return_value.__aenter__ = AsyncMock(return_value=mock_client)
    mock_session.client.return_value.__aexit__ = AsyncMock(return_value=False)
    
    with patch("app.services.storage_service.aioboto3.Session", return_value=mock_session):
        url = await storage_service.upload_file(...)
    
    mock_client.put_object.assert_awaited_once()
```

---

## Fix 4: Validate File Size Before Full Read (`documents.py`)

**Problem:** `file_content = await file.read()` load toàn bộ file vào RAM.

**Solution:** Thêm helper function đọc theo chunks, reject sớm khi vượt limit:

```python
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB – must match StorageService

async def _read_with_size_limit(file: UploadFile, max_bytes: int = MAX_UPLOAD_BYTES) -> bytes:
    """Read UploadFile in chunks; raise HTTP 413 if size exceeds max_bytes."""
    chunks: list[bytes] = []
    total = 0
    async for chunk in file:
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File size exceeds the {max_bytes // (1024 * 1024)} MB limit.",
            )
        chunks.append(chunk)
    return b"".join(chunks)
```

Trong `upload_document` endpoint thay:
```python
# BEFORE
file_content = await file.read()

# AFTER
file_content = await _read_with_size_limit(file)
```

`StorageService.upload_file()` vẫn check size (defense-in-depth), nhưng giờ file sẽ bị reject sớm trước khi đầy RAM.

**Test update:** Thêm test case cho file stream vượt 10MB được reject ngay khi đang đọc (HTTP 413 được raise từ helper, không phải từ StorageService).

---

## Fix Order & Commit Strategy

Mỗi fix là 1 commit riêng:

| # | Commit type | Message | Files |
|---|-------------|---------|-------|
| 1 | `fix` | `enforce jwt secret not default in production` | `config.py`, `.env.example` |
| 2 | `fix` | `remove implicit commit from get_session` | `db.py`, `documents.py` |
| 3 | `fix` | `use aioboto3 for non-blocking s3 operations` | `requirements.txt`, `storage_service.py`, `test_storage_service.py` |
| 4 | `fix` | `validate file size before reading into memory` | `documents.py`, `test_upload_endpoint.py` |

---

## Verification

```bash
# Từ F:\A20-App-057\apps\backend\

# 1. Cài aioboto3 vào .venv
.venv\Scripts\pip install aioboto3==13.2.0

# 2. Chạy toàn bộ tests
.venv\Scripts\pytest tests/ -v --cov=app --cov-report=term-missing

# 3. Verify coverage >= 80%
.venv\Scripts\pytest tests/ --cov=app --cov-fail-under=80
```

Manual checks:
- Set `ENVIRONMENT=production` + giữ default `JWT_SECRET_KEY` → app phải lỗi startup
- Upload file > 10MB → HTTP 413 trả về sớm (không OOM)
- Upload file hợp lệ → không block event loop (aioboto3 async)
- GET request không tạo DB commit không cần thiết
