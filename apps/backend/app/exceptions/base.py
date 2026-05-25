"""
Base application exception class.

All domain-level exceptions inherit from AppException so the
global error handler can catch and format them consistently.
"""


class AppException(Exception):
    """Base class for all application-level exceptions."""

    def __init__(self, status_code: int, error_code: str, message: str) -> None:
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        super().__init__(message)
