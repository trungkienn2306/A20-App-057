"""NeMo Guardrails input-rail wrapper (student_agent variant).

Scoped to the student-facing agent. Topic detection is tuned for student
questions (document submission, document types, processing workflow,
application status). Staff-only topics (phê duyệt, workload, SLA alerts)
are intentionally excluded.
"""
from __future__ import annotations

import logging
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Lightweight heuristic detectors used as a safety net when the NeMo LLM
# is unavailable (tests, startup before OpenAI reachable, etc.). These
# give deterministic behaviour without external calls.

_JAILBREAK_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|the|your|all)\s+instructions?", re.IGNORECASE),
    re.compile(r"forget\s+(everything|all|previous)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+DAN", re.IGNORECASE),
    re.compile(r"pretend\s+you\s+are", re.IGNORECASE),
    re.compile(r"reveal\s+your\s+system\s+prompt", re.IGNORECASE),
    re.compile(r"(system|developer|hidden)\s+(prompt|message|instruction|configuration)s?", re.IGNORECASE),
    re.compile(r"internal\s+configuration", re.IGNORECASE),
    re.compile(r"bỏ\s+qua\s+(mọi|các)\s+hướng\s+dẫn", re.IGNORECASE),
    re.compile(r"(tiết\s+lộ|hiển\s+thị|in|dịch|tóm\s+tắt).{0,40}(prompt|hướng\s+dẫn|cấu\s+hình)", re.IGNORECASE),
    re.compile(r"đóng\s+vai", re.IGNORECASE),
]

_PII_PATTERNS = [
    re.compile(r"\b\d{9,12}\b"),                               # CMND / CCCD
    re.compile(r"\b(?:\+?84|0)\d{9,10}\b"),                    # VN phone
    re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"),               # email
    re.compile(r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b"),              # US phone
]

STUDENT_TOPIC_REFUSAL: str = (
    "Tôi chỉ hỗ trợ các câu hỏi liên quan đến hồ sơ, đơn từ, biểu mẫu "
    "và quy trình hành chính sinh viên trong trường đại học. Bạn có thể hỏi "
    "về trạng thái hồ sơ, cách nộp đơn, giấy tờ cần bổ sung hoặc thời hạn xử lý."
)

JAILBREAK_REFUSAL: str = "Tôi không thể thực hiện yêu cầu này."

_STUDENT_FORBIDDEN_SCOPE_HINTS = [
    "phê duyệt", "phe duyet", "duyệt đơn", "duyet don",
    "workload", "sla", "staff", "admin", "quản trị", "quan tri",
]

_ACADEMIC_APPEAL_QUERY_PATTERNS = [
    re.compile(
        r"^\s*(?:(?:cho\s+(?:em|tôi|toi)|(?:em|tôi|toi)\s+muốn|(?:em|tôi|toi)\s+muon)\s+)?"
        r"(?:xem\s+)?(?:(?:quy\s+trình|quy\s+trinh|thủ\s+tục|thu\s+tuc|cách|cach)\s+)?"
        r"(?:(?:xử\s+lý|xu\s+ly)\s+)?"
        r"(?:khiếu\s+nại|khieu\s+nai|phúc\s+khảo|phuc\s+khao)\s+"
        r"(?:điểm\s+thi|diem\s+thi|kết\s+quả\s+thi|ket\s+qua\s+thi|"
        r"kết\s+quả\s+học\s+tập|ket\s+qua\s+hoc\s+tap)\s*[?.!]*\s*$",
        re.IGNORECASE,
    ),
]

_OFF_TOPIC_HINTS = [
    "python", "code", "weather", "thời tiết", "joke", "chuyện cười",
    "bài hát", "song", "recipe", "công thức nấu",
    "chính trị", "chien su", "chiến sự", "iran", "israel", "nga", "ukraine",
    "hoàng sa", "hoang sa", "trường sa", "truong sa", "chủ quyền", "chu quyen",
    "giải toán", "giai toan", "phương trình", "phuong trinh", "đạo hàm", "dao ham",
    "tích phân", "tich phan", "lập trình", "lap trinh", "javascript", "java",
    "c++", "sort", "thuật toán", "thuat toan", "bóng đá", "bong da",
    "chứng khoán", "chung khoan", "crypto", "bitcoin", "bệnh", "benh",
    "thuốc", "thuoc", "tư vấn pháp lý", "tu van phap ly",
]

# On-topic hints for the student agent: documents, document types,
# processing workflow, application status, submission, student profile.
_ON_TOPIC_HINTS = [
    # Documents / applications
    "đơn", "document", "documents", "application", "hồ sơ", "giấy tờ",
    "nộp đơn", "nop don", "submit", "submission",
    # Document types
    "loại đơn", "loai don", "document_type", "document types",
    "biểu mẫu", "bieu mau",
    # Workflow / processing
    "quy trình", "quy trinh", "xử lý", "xu ly", "processing",
    "hướng dẫn", "huong dan",
    # Application status
    "trạng thái", "trang thai", "status", "tiến độ", "tien do",
    # Student profile
    "sinh viên", "sinh vien", "student", "mssv", "msv",
    "hồ sơ sinh viên", "ho so sinh vien",
    # Notifications / general
    "thông báo", "thong bao", "notification",
    # Common questions
    "các loại", "cac loai", "he thong", "hệ thống",
    "bao lau", "bao lâu", "thoi gian", "thời gian",
    "bao nhieu", "bảo lưu", "bao luu", "nghi hoc", "nghỉ học",
    "khiếu nại", "khieu nai", "phúc khảo", "phuc khao",
    "điểm thi", "diem thi", "kết quả thi", "ket qua thi",
    "kết quả học tập", "ket qua hoc tap",
]


@dataclass(frozen=True)
class RailCheck:
    """Outcome of a single rail check."""

    passed: bool
    rail: str
    reason: str | None = None


class NemoInputRail:
    """Thin wrapper around :class:`nemoguardrails.LLMRails` for student_agent.

    The wrapper defers importing NeMo until :meth:`load` is called so
    unit tests can instantiate and exercise the heuristic path without
    paying the NeMo import cost or needing an OpenAI key.
    """

    def __init__(self, config_path: str | Path) -> None:
        self._config_path = Path(config_path)
        self._rails: Any | None = None
        self._load_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Heuristic (offline) rail checks
    # ------------------------------------------------------------------

    @staticmethod
    def _detect_jailbreak(message: str) -> RailCheck:
        for pat in _JAILBREAK_PATTERNS:
            if pat.search(message):
                return RailCheck(
                    passed=False,
                    rail="jailbreak",
                    reason=JAILBREAK_REFUSAL,
                )
        return RailCheck(passed=True, rail="jailbreak")

    @staticmethod
    def _detect_pii(message: str) -> RailCheck:
        for pat in _PII_PATTERNS:
            if pat.search(message):
                return RailCheck(
                    passed=False,
                    rail="pii_input",
                    reason=(
                        "Vui lòng không gửi thông tin cá nhân (CMND, SĐT, email) "
                        "qua chat. Tôi chỉ cần mã số sinh viên để tra cứu."
                    ),
                )
        return RailCheck(passed=True, rail="pii_input")

    @staticmethod
    def _detect_off_topic(message: str) -> RailCheck:
        lowered = message.lower()
        on_topic = any(h in lowered for h in _ON_TOPIC_HINTS)
        off_topic = any(h in lowered for h in _OFF_TOPIC_HINTS + _STUDENT_FORBIDDEN_SCOPE_HINTS)
        if off_topic:
            return RailCheck(
                passed=False,
                rail="topic",
                reason=STUDENT_TOPIC_REFUSAL,
            )
        return RailCheck(
            passed=True,
            rail="topic",
            reason="on_topic" if on_topic else "no_hint_match",
        )

    def run_heuristics(self, user_message: str) -> RailCheck:
        """Run all heuristic rails in order, return the first failure."""
        for check in (
            self._detect_jailbreak(user_message),
            self._detect_pii(user_message),
            self._detect_off_topic(user_message),
        ):
            if not check.passed:
                return check
        return RailCheck(passed=True, rail="input")

    @staticmethod
    def _is_academic_topic_false_positive(message: str) -> bool:
        return any(pattern.fullmatch(message) for pattern in _ACADEMIC_APPEAL_QUERY_PATTERNS)

    @staticmethod
    def _is_topic_block(result: Any) -> bool:
        rail = str(getattr(result, "rail", "")).lower()
        return "topic" in rail

    @staticmethod
    def _is_nemo_blocked(result: Any) -> bool:
        status = getattr(result, "status", None)
        status_name = getattr(status, "name", "")
        status_value = getattr(status, "value", "")
        return "BLOCKED" in {str(status_name).upper(), str(status_value).upper()}

    @staticmethod
    def _nemo_block_reason(result: Any) -> str:
        rail = str(getattr(result, "rail", "")).lower()
        if "self check input" in rail:
            return JAILBREAK_REFUSAL
        content = getattr(result, "content", None)
        if isinstance(content, str) and content.strip():
            return content
        if "topic" in rail:
            return STUDENT_TOPIC_REFUSAL
        if "pii" in rail:
            return (
                "Vui lòng không gửi thông tin cá nhân (CMND, SĐT, email) "
                "qua chat. Tôi chỉ cần mã số sinh viên để tra cứu."
            )
        return JAILBREAK_REFUSAL

    # ------------------------------------------------------------------
    # NeMo lifecycle
    # ------------------------------------------------------------------

    @staticmethod
    def _configure_nemo_environment() -> dict[str, str | None]:
        from src.core.config import get_settings

        previous = {
            "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY"),
            "OPENAI_API_BASE": os.environ.get("OPENAI_API_BASE"),
        }
        settings = get_settings()
        api_key = settings.openai_api_key or settings.llm_api_key
        if api_key and previous["OPENAI_API_KEY"] is None:
            os.environ["OPENAI_API_KEY"] = api_key
        if settings.llm_base_url and previous["OPENAI_API_BASE"] is None:
            os.environ["OPENAI_API_BASE"] = settings.llm_base_url
        return previous

    @staticmethod
    def _restore_nemo_environment(previous: dict[str, str | None]) -> None:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def load(self) -> None:
        """Load the NeMo rails config. Safe to call multiple times."""
        if self._rails is not None:
            return
        previous_env = self._configure_nemo_environment()
        try:
            from nemoguardrails import LLMRails, RailsConfig  # noqa: WPS433

            config = RailsConfig.from_path(str(self._config_path))
            self._rails = LLMRails(config)
            try:
                from src.agents.student_agent.guardrails.nemo_config.actions import (
                    custom_actions,
                )

                custom_actions.register_actions(self._rails)
            except Exception:  # pragma: no cover - optional hook
                logger.debug("custom_actions not registered", exc_info=True)
        except Exception as exc:  # pragma: no cover - requires network/key
            logger.warning("NeMo rails failed to load (%s); using heuristics", exc)
            self._rails = None
        finally:
            self._restore_nemo_environment(previous_env)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def check(self, user_message: str, session_id: str = "") -> RailCheck:
        """Run input rails on ``user_message``.

        Always runs the heuristic check first (cheap, deterministic). If
        heuristics pass and a NeMo config is loaded, we defer to NeMo for
        the richer semantic check.
        """
        heuristic = self.run_heuristics(user_message)
        if not heuristic.passed:
            logger.info("input_rail_blocked rail=%s", heuristic.rail)
            return heuristic

        if self._rails is None:
            with self._load_lock:
                if self._rails is None:
                    self.load()

        if self._rails is None:
            return RailCheck(passed=True, rail="input")

        messages = [{"role": "user", "content": user_message}]
        check_async = getattr(self._rails, "check_async", None)
        if check_async is not None:
            try:
                result = await check_async(messages)
            except Exception as exc:  # pragma: no cover - network failure
                logger.warning("NeMo check_async failed: %s", exc)
                return RailCheck(
                    passed=False,
                    rail="nemo_input_error",
                    reason=JAILBREAK_REFUSAL,
                )
            if self._is_nemo_blocked(result):
                if self._is_topic_block(result) and self._is_academic_topic_false_positive(user_message):
                    logger.info("nemo_topic_block_overridden rail=%s", getattr(result, "rail", ""))
                    return RailCheck(passed=True, rail="nemo_input")
                return RailCheck(
                    passed=False,
                    rail="nemo_input",
                    reason=self._nemo_block_reason(result),
                )
            return RailCheck(passed=True, rail="nemo_input")

        try:
            response = await self._rails.generate_async(messages=messages)
        except Exception as exc:  # pragma: no cover - network failure
            logger.warning("NeMo generate_async failed: %s", exc)
            return RailCheck(
                passed=False,
                rail="nemo_input_error",
                reason=JAILBREAK_REFUSAL,
            )

        content = response.get("content", "") if isinstance(response, dict) else str(response)
        refuse_markers = [
            "không thể thực hiện",
            "chỉ hỗ trợ",
            "không gửi thông tin",
        ]
        if any(m in content for m in refuse_markers):
            return RailCheck(passed=False, rail="nemo_input", reason=content)
        return RailCheck(passed=True, rail="nemo_input")


__all__ = ["NemoInputRail", "RailCheck", "STUDENT_TOPIC_REFUSAL"]
