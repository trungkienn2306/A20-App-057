"""
Structured logging configuration.

Log format: [LOG_LEVEL] [TIMESTAMP] [MODULE_NAME] [X-REQUEST-ID] - MESSAGE
"""

import logging
import sys
from contextvars import ContextVar

# ── Correlation ID context var ─────────────────────────────────────────────
correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="-")


class CorrelationIdFilter(logging.Filter):
    """Injects the current request's correlation ID into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id_ctx.get("-")
        return True


class StandardFormatter(logging.Formatter):
    """
    Format: [LEVEL] [TIMESTAMP] [MODULE] [CORRELATION_ID] - MESSAGE
    Matches the project-wide log standard defined in QA docs.
    """

    fmt = "[%(levelname)s] [%(asctime)s] [%(name)s] [%(correlation_id)s] - %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    def format(self, record: logging.LogRecord) -> str:
        formatter = logging.Formatter(self.fmt, datefmt=self.datefmt)
        return formatter.format(record)


def setup_logging(log_level: str = "INFO") -> None:
    """Configure root logger for the application."""
    level = getattr(logging, log_level.upper(), logging.INFO)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StandardFormatter())
    handler.addFilter(CorrelationIdFilter())

    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    # Avoid adding duplicate handlers on reload
    if not root_logger.handlers:
        root_logger.addHandler(handler)

    # Quiet noisy libraries
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger with correlation-id filter already attached."""
    logger = logging.getLogger(name)
    if not any(isinstance(f, CorrelationIdFilter) for f in logger.filters):
        logger.addFilter(CorrelationIdFilter())
    return logger
