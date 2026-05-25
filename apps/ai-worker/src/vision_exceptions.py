from __future__ import annotations


class VisionVerifyError(RuntimeError):
    error_code: str

    def __init__(self, message: str, *, error_code: str) -> None:
        super().__init__(message)
        self.error_code = error_code


class RetryableVisionVerifyError(VisionVerifyError):
    pass


class PermanentVisionVerifyError(VisionVerifyError):
    pass
