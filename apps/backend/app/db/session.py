"""
DB session re-export for backward compatibility.

All code should prefer importing from app.core.db directly.
This module exists so Dev 2 files that import from app.db.session still work.
"""

from app.core.db import AsyncSessionLocal, get_session  # noqa: F401

__all__ = ["get_session", "AsyncSessionLocal"]
