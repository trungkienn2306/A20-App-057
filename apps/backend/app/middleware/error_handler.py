"""
Global exception → RFC 7807 error response handler.

All exceptions bubble up here and are translated into a structured JSON
response that the frontend can interpret. Stack traces NEVER reach the client.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.exceptions.base import AppException

logger = logging.getLogger(__name__)


def _rfc7807(error_code: str, message: str, status_code: int) -> dict:
    """Build a RFC 7807-compliant error envelope."""
    return {
        "error_code": error_code,
        "message": message,
        "status_code": status_code,
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
    }


async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """Handle domain-level application exceptions."""
    logger.warning(
        "AppException [%s] %s — path=%s",
        exc.error_code,
        exc.message,
        request.url.path,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=_rfc7807(exc.error_code, exc.message, exc.status_code),
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """Handle FastAPI/Starlette HTTP exceptions."""
    # If detail is already our RFC 7807 dict, pass through
    if isinstance(exc.detail, dict) and "error_code" in exc.detail:
        body = exc.detail
        body.setdefault("timestamp", datetime.now(tz=timezone.utc).isoformat())
        return JSONResponse(status_code=exc.status_code, content=body)

    error_code = _status_to_code(exc.status_code)
    message = str(exc.detail) if exc.detail else _status_to_message(exc.status_code)
    logger.warning("HTTPException %s %s — path=%s", exc.status_code, message, request.url.path)
    return JSONResponse(
        status_code=exc.status_code,
        content=_rfc7807(error_code, message, exc.status_code),
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Handle Pydantic validation failures — returns 422 with field-level detail."""
    errors = exc.errors()
    # Extract a human-readable summary
    first = errors[0] if errors else {}
    loc = " → ".join(str(l) for l in first.get("loc", []))
    msg = first.get("msg", "Validation failed")
    friendly = f"Dữ liệu không hợp lệ: {loc} — {msg}" if loc else f"Dữ liệu không hợp lệ: {msg}"

    logger.warning("Validation error on %s: %s", request.url.path, errors)
    body = _rfc7807("VALIDATION_ERROR", friendly, status.HTTP_422_UNPROCESSABLE_ENTITY)
    body["detail"] = errors  # include full field errors for frontend
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content=body)


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all for unexpected server errors — hides internals from client."""
    cid = getattr(request.state, "correlation_id", "-")
    logger.error(
        "Unhandled exception [%s] on %s: %s",
        cid,
        request.url.path,
        exc,
        exc_info=True,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=_rfc7807(
            "SYS_INTERNAL_ERROR",
            f"Hệ thống gặp sự cố. Vui lòng thử lại sau. (ID: {cid})",
            500,
        ),
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _status_to_code(status_code: int) -> str:
    return {
        400: "BAD_REQUEST",
        401: "AUTH_INVALID_TOKEN",
        403: "AUTH_FORBIDDEN_ROLE",
        404: "DOC_NOT_FOUND",
        409: "CONFLICT",
        415: "UNSUPPORTED_MEDIA_TYPE",
        422: "VALIDATION_ERROR",
        429: "SYS_RATE_LIMIT",
        503: "SYS_DATABASE_DOWN",
    }.get(status_code, f"HTTP_{status_code}")


def _status_to_message(status_code: int) -> str:
    return {
        400: "Yêu cầu không hợp lệ.",
        401: "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại để tiếp tục.",
        403: "Bạn không có quyền truy cập vào khu vực hoặc chức năng này.",
        404: "Không tìm thấy tài nguyên yêu cầu.",
        409: "Xung đột dữ liệu.",
        429: "Thao tác quá nhanh. Xin vui lòng đợi 1 phút trước khi thử lại.",
        503: "Hệ thống đang bảo trì. Vui lòng thử lại sau ít phút.",
    }.get(status_code, "Đã xảy ra lỗi.")
