"""
Domain-level exception classes.

Each exception maps to an RFC 7807 error_code and HTTP status.
"""

from app.exceptions.base import AppException


class NotFoundException(AppException):
    def __init__(self, resource: str = "Resource") -> None:
        super().__init__(
            status_code=404,
            error_code="DOC_NOT_FOUND",
            message=f"Không tìm thấy {resource}. Có thể đã bị thu hồi hoặc đường dẫn không hợp lệ.",
        )


class ForbiddenException(AppException):
    def __init__(self, detail: str = "") -> None:
        msg = "Bạn không có quyền truy cập vào khu vực hoặc chức năng này."
        if detail:
            msg = f"{msg} ({detail})"
        super().__init__(status_code=403, error_code="AUTH_FORBIDDEN_ROLE", message=msg)


class ResourceAlreadyClaimedException(AppException):
    def __init__(self, locked_by_name: str = "chuyên viên khác") -> None:
        super().__init__(
            status_code=409,
            error_code="RESOURCE_ALREADY_CLAIMED",
            message=(
                f"Hồ sơ hiện đang được {locked_by_name} thụ lý. "
                "Vui lòng chọn hồ sơ khác để tránh xung đột dữ liệu."
            ),
        )


class NotLockHolderException(AppException):
    def __init__(self) -> None:
        super().__init__(
            status_code=403,
            error_code="NOT_LOCK_HOLDER",
            message="Bạn không phải là người đang thụ lý hồ sơ này.",
        )


class DuplicateResourceException(AppException):
    def __init__(self, resource: str, field: str = "") -> None:
        detail = f" (trường: {field})" if field else ""
        super().__init__(
            status_code=409,
            error_code="RESOURCE_DUPLICATE",
            message=f"{resource} đã tồn tại trong hệ thống{detail}.",
        )


class WorkflowValidationException(AppException):
    def __init__(self, detail: str) -> None:
        super().__init__(
            status_code=422,
            error_code="WORKFLOW_INVALID",
            message=f"Cấu hình luồng xử lý không hợp lệ: {detail}",
        )


class CommentRequiredException(AppException):
    def __init__(self) -> None:
        super().__init__(
            status_code=422,
            error_code="COMMENT_REQUIRED",
            message="Nhận xét là bắt buộc khi từ chối hoặc yêu cầu bổ sung hồ sơ.",
        )

