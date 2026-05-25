from __future__ import annotations

import asyncio

_TRANSIENT_STATUS_CODES = {408, 429, 500, 502, 503, 504}
_TRANSIENT_ERROR_NAMES = (
    "Timeout",
    "TimeoutError",
    "ConnectError",
    "ConnectionError",
    "ReadTimeout",
    "RateLimitError",
    "ServiceUnavailable",
    "APIConnectionError",
)


def is_transient_error(exc: Exception) -> bool:
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, ConnectionError)):
        return True

    status_code = _extract_status_code(exc)
    if status_code in _TRANSIENT_STATUS_CODES:
        return True

    error_name = exc.__class__.__name__
    return any(token in error_name for token in _TRANSIENT_ERROR_NAMES)


def _extract_status_code(exc: Exception) -> int | None:
    for attr in ("status_code", "status"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value

    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None
