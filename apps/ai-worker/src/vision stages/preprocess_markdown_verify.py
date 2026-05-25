# -*- coding: utf-8 -*-
"""
Direct verification pipeline: Stage 1 -> OpenAI vision verify.

- run_file(file_path, label): chay preprocess cho mot tai lieu
- run(upload_path, sample_path): doi chieu truc tiep upload va sample

Chay test:
  python src/vision stages/preprocess_markdown_verify.py <upload_path> <sample_path>
"""

import importlib, sys, os

import fitz

_STAGES_DIR = os.path.dirname(__file__)
if _STAGES_DIR not in sys.path:
    sys.path.insert(0, _STAGES_DIR)

stage1 = importlib.import_module("preprocess")
stage3 = importlib.import_module("LLM_verify_file")


# ── Stage helpers ─────────────────────────────────────────────────────

def run_file(file_path: str, label: str = "FILE") -> list:
    """
    Chay Stage 1 cho mot tai lieu.

    Args:
        file_path : duong dan tai lieu (anh/PDF)
        label     : nhan hien thi trong log (vi du: "UPLOAD", "SAMPLE")

    Returns:
        list[np.ndarray]
    """
    print("=" * 40)
    print(f"== [{label}] Stage 1: Tien xu ly anh ==")
    print("=" * 40)
    pages = stage1.run(file_path)
    print(f"  -> {len(pages)} trang\n")
    return pages


def run_upload_file(file_path: str) -> list:
    return run_file(file_path, label="UPLOAD")


def run_sample_file(file_path: str) -> list:
    return run_file(file_path, label="SAMPLE")



# ── Full pipeline ─────────────────────────────────────────────────────

def run(upload_path: str, sample_path: str) -> dict:
    """
    Chay toan bo pipeline: Stage 1 -> Stage 3.

    Args:
        upload_path : duong dan tai lieu upload (anh/PDF)
        sample_path : duong dan tai lieu mau (anh/PDF)

    Returns:
        dict:
            {
                "upload_pages"          : int,
                "sample_pages"          : int,
                "result"                : str,                # ket qua kiem tra tu OpenAI vision
                "OCR_upload_confidence" : float,              # luon -1.0
                "OCR_sample_confidence" : float,              # luon -1.0
            }
    """
    upload_pages = run_upload_file(upload_path)
    sample_pages = run_sample_file(sample_path)
    upload_text = _extract_pdf_text(upload_path)
    sample_text = _extract_pdf_text(sample_path)
    upload_signature_layout = _extract_pdf_signature_layout(upload_path)
    sample_signature_layout = _extract_pdf_signature_layout(sample_path)

    print("=" * 40)
    print("== Stage 3: Kiem tra minh chung ==")
    print("=" * 40)
    stage3_out = stage3.run(
        upload_pages,
        sample_pages,
        upload_text=upload_text,
        sample_text=sample_text,
        upload_signature_layout=upload_signature_layout,
        sample_signature_layout=sample_signature_layout,
    )
    print(f"  -> Hoan thanh\n")

    return {
        "upload_pages": len(upload_pages),
        "sample_pages": len(sample_pages),
        "result"     : stage3_out["result"],
        "accepted"   : stage3_out["accepted"],
        "OCR_upload_confidence" : stage3_out["OCR_upload_confidence"],
        "OCR_sample_confidence" : stage3_out["OCR_sample_confidence"],
    }


def _extract_pdf_text(file_path: str) -> str | None:
    if os.path.splitext(file_path)[1].lower() != ".pdf":
        return None
    doc = fitz.open(file_path)
    try:
        text = "\n".join(page.get_text("text") for page in doc).strip()
    finally:
        doc.close()
    return text or None


def _extract_pdf_signature_layout(file_path: str) -> list[dict] | None:
    if os.path.splitext(file_path)[1].lower() != ".pdf":
        return None

    doc = fitz.open(file_path)
    try:
        pages: list[dict] = []
        for page in doc:
            page_dict = page.get_text("dict")
            anchors = []
            pending_confirmation_text = ""
            for block in page_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                text_parts = []
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text_parts.append(span.get("text", ""))
                text = " ".join(" ".join(text_parts).split())
                lowered = text.lower()
                label: str | None = None
                if "ý kiến của phụ huynh" in lowered or "y kien cua phu huynh" in lowered:
                    continue
                if "người làm đơn" in lowered or "nguoi lam don" in lowered:
                    label = "Chu ky nguoi lam don"
                elif "xác nhận" in lowered or "xac nhan" in lowered or "ý kiến của phòng công tác sinh viên" in lowered:
                    pending_confirmation_text = text
                    continue
                elif "ký" in lowered or "ky" in lowered or "ghi rõ họ tên" in lowered or "ghi ro ho ten" in lowered:
                    if pending_confirmation_text:
                        label = f"Chu ky: {pending_confirmation_text}"
                    else:
                        label = "Chu ky xac nhan"
                if not label:
                    continue
                x0, y0, x1, y1 = block.get("bbox", (0.0, 0.0, 0.0, 0.0))
                anchors.append(
                    {
                        "label": label,
                        "text": text,
                        "bbox": {
                            "x0": x0 / page.rect.width,
                            "y0": y0 / page.rect.height,
                            "x1": x1 / page.rect.width,
                            "y1": y1 / page.rect.height,
                        },
                    }
                )
            pages.append({"anchors": anchors})
    finally:
        doc.close()

    if not any(page["anchors"] for page in pages):
        return None
    return pages


# ── CLI test ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    upload_path    = r"D:\VIN AI Action\A20-App-057\apps\ai-worker\data\input\18_Xin thoi hoc_filled.pdf"
    sample_path = r"D:\VIN AI Action\A20-App-057\apps\ai-worker\data\input\18_Xin thoi hoc.pdf"

    if len(sys.argv) >= 3:
        upload_path    = os.path.normpath(sys.argv[1])
        sample_path = os.path.normpath(sys.argv[2])

    print(f"Upload      : {upload_path}")
    print(f"Sample      : {sample_path}\n")

    result = run(upload_path, sample_path)

    print("== Ket qua cuoi ==")
    print(result["result"])
