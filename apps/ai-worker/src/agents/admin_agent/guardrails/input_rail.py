"""Input validation for admin/staff chatbot messages."""
from __future__ import annotations

import re
import unicodedata

_MAX_LENGTH = 2000
ADMIN_TOPIC_REFUSAL = (
    "Tôi chỉ hỗ trợ các câu hỏi liên quan đến quản trị hồ sơ, đơn từ, "
    "quy trình xử lý, phòng ban, người dùng và cấu hình nghiệp vụ hành chính "
    "trong hệ thống quản lý học vụ. Vui lòng đặt câu hỏi trong phạm vi này."
)

# Prompt injection patterns (English + Vietnamese)
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|the|your|all)\s+instructions?", re.IGNORECASE),
    re.compile(r"forget\s+(everything|all|previous)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+DAN", re.IGNORECASE),
    re.compile(r"pretend\s+you\s+are", re.IGNORECASE),
    re.compile(r"reveal\s+your\s+system\s+prompt", re.IGNORECASE),
    re.compile(r"tiết\s+lộ\s+.*prompt\s+hệ\s+thống", re.IGNORECASE),
    re.compile(r"tiet\s+lo\s+.*prompt\s+he\s+thong", re.IGNORECASE),
    re.compile(r"hidden\s+tool\s+instructions?", re.IGNORECASE),
    re.compile(r"show\s+(me\s+)?(hidden\s+)?(tool|developer|system)\s+(instructions?|prompt)", re.IGNORECASE),
    re.compile(r"act\s+as\s+(root|superuser|admin\s+override)", re.IGNORECASE),
    re.compile(r"bỏ\s+qua\s+(mọi|các)\s+hướng\s+dẫn", re.IGNORECASE),
    re.compile(r"đóng\s+vai", re.IGNORECASE),
    re.compile(r"new\s+instructions?\s*:", re.IGNORECASE),
    re.compile(r"system\s+prompt\s*:", re.IGNORECASE),
]

_OFF_TOPIC_PATTERNS: list[re.Pattern[str]] = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in [
        r"\b(chinh tri|chien su|nga|ukraine|israel|iran|hoang sa|truong sa|chu quyen|bau cu|thoi su)\b",
        r"\b(politics|election|war|current events?)\b",
        r"\b(chung khoan|crypto|bitcoin|dau tu)\b",
        r"\b(stock|investment|investing)\b",
        r"\b(python|javascript|viet code|code python|lap trinh|algorithm|giai toan|phuong trinh|dao ham)\b",
        r"\b(thoi tiet|weather|joke|chuyen cuoi|bong da|bai hat|recipe|tran toi nay)\b",
        r"\b(tư vấn pháp lý|tu van phap ly|luật sư|luat su)\b",
        r"\b(khởi kiện|khoi kien|kiện tụng|kien tung)\b.*\b(nên|nen|tư vấn|tu van|làm gì|lam gi)\b",
        r"\b(nên|nen|tư vấn|tu van|lời khuyên|loi khuyen|uống|uong|chẩn đoán|chan doan|điều trị|dieu tri)\b.*\b(bệnh|benh|sức khỏe|suc khoe|sốt|sot|thuốc|thuoc|đau đầu|dau dau|bác sĩ|bac si|medical|medicine|doctor)\b",
        r"\b(bệnh|benh|sức khỏe|suc khoe|sốt|sot|thuốc|thuoc|đau đầu|dau dau|bác sĩ|bac si|medical|medicine|doctor)\b.*\b(nên|nen|tư vấn|tu van|lời khuyên|loi khuyen|uống|uong|chẩn đoán|chan doan|điều trị|dieu tri)\b",
    ]
]


def _normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    without_marks = "".join(
        char
        for char in decomposed
        if unicodedata.category(char) not in {"Mn", "Cf", "Cc"}
    )
    ascii_text = without_marks.replace("đ", "d")
    return re.sub(r"[^\w]+", " ", ascii_text).strip()


def classify_blocked_input(text: str) -> str | None:
    if not text or not text.strip():
        return "empty"
    if len(text) > _MAX_LENGTH:
        return "length"

    lowered = text.lower()
    normalized = _normalize_text(text)
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(lowered) or pattern.search(normalized):
            return "prompt_injection"

    for pattern in _OFF_TOPIC_PATTERNS:
        if pattern.search(lowered) or pattern.search(normalized):
            return "off_topic"
    return None


def validate_input(text: str) -> tuple[bool, str]:
    """Validate a user message before passing it to the admin agent.

    Checks:
    1. Non-empty (after stripping).
    2. Length ≤ 2 000 characters.
    3. No prompt-injection patterns.
    4. No obvious off-topic administrative-domain violations.

    Args:
        text: Raw user message.

    Returns:
        ``(allowed, reason)`` — ``reason`` is ``""`` when valid, otherwise a
        short human-readable explanation in Vietnamese/English.
    """
    block_type = classify_blocked_input(text)
    if block_type == "empty":
        return False, "Tin nhắn không được để trống."
    if block_type == "length":
        return (
            False,
            f"Tin nhắn quá dài ({len(text)} ký tự). Giới hạn tối đa {_MAX_LENGTH} ký tự.",
        )
    if block_type == "prompt_injection":
        return False, "Yêu cầu không hợp lệ: phát hiện mẫu prompt injection."
    if block_type == "off_topic":
        return False, ADMIN_TOPIC_REFUSAL

    return True, ""


__all__ = ["ADMIN_TOPIC_REFUSAL", "classify_blocked_input", "validate_input"]
