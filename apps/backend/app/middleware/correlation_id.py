"""
Correlation ID middleware.

Reads X-Request-ID from incoming request header (or generates one if absent).
Injects it into:
  1. request.state.correlation_id  (available to route handlers)
  2. core.logging_config.correlation_id_ctx  (available to all loggers)
  3. response header X-Request-ID  (visible to clients for support tracing)
"""

import re
import uuid
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging_config import correlation_id_ctx

HEADER_NAME = "X-Request-ID"
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def _get_safe_request_id(raw_request_id: str | None) -> str:
    if raw_request_id and _REQUEST_ID_PATTERN.fullmatch(raw_request_id):
        return raw_request_id
    return str(uuid.uuid4())


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        cid = _get_safe_request_id(request.headers.get(HEADER_NAME))

        # Set on request state for handlers that need it explicitly
        request.state.correlation_id = cid

        # Inject into ContextVar so all loggers pick it up automatically
        token = correlation_id_ctx.set(cid)
        try:
            response: Response = await call_next(request)
        finally:
            # Always reset to avoid leaking state across requests in same thread
            correlation_id_ctx.reset(token)

        # Propagate to client so they can reference it in support tickets
        response.headers[HEADER_NAME] = cid
        return response
