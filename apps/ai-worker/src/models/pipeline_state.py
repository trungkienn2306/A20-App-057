"""
PipelineState — "Hộp dữ liệu" truyền qua tất cả các stage.

Mỗi stage nhận vào 1 PipelineState, xử lý xong thì điền thêm field
của mình vào, rồi trả lại PipelineState đó cho stage tiếp theo.
"""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
import uuid


class EvidenceCheckResult(BaseModel):
    """Kết quả Stage 3: Kiểm tra minh chứng"""
    is_complete: bool
    missing_fields: list[str] = []
    issues: list[str] = []
    confidence: float = 0.0


class ExtractedData(BaseModel):
    """Kết quả Stage 4: Entity đã bóc tách"""
    full_name: Optional[str] = None
    student_id: Optional[str] = None
    faculty_mention: Optional[str] = None
    target_entities: dict = {}
    ai_recommendations: Optional[str] = None
    overall_confidence: float = 0.0


class PipelineState(BaseModel):
    # ── Dữ liệu đầu vào ──────────────────────────────────────────────
    image_path: str                              # Đường dẫn ảnh/PDF local
    doc_type_id: str                             # Loại đơn: "HOC_PHI", "BAO_LUU", v.v.
    doc_id: str = Field(default_factory=lambda: str(uuid.uuid4()))  # UUID để trace log

    # ── Stage 1: Pre-processing ───────────────────────────────────────
    preprocessed_image_path: Optional[str] = None   # Ảnh đã làm sạch

    # ── Stage 2: OCR ─────────────────────────────────────────────────
    ocr_raw_text: Optional[str] = None              # Văn bản thô Tesseract
    ocr_confidence: Optional[float] = None          # Độ tin cậy OCR (0–100)

    # ── Stage 3: Evidence Check ───────────────────────────────────────
    evidence_check: Optional[EvidenceCheckResult] = None

    # ── Stage 4: Entity Extraction ────────────────────────────────────
    extracted_data: Optional[ExtractedData] = None

    # ── Trạng thái tổng ──────────────────────────────────────────────
    status: str = "PENDING"
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
