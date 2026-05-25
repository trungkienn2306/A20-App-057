# -*- coding: utf-8 -*-
"""
Preprocess Markdown: Tien xu ly anh + Chuyen sang Markdown

Gop 2 buoc thanh 1 module tien ich:
  1. preprocess           : Lam sach anh (OpenCV)
  2. VLLM_image_to_markdown: Chuyen anh -> Markdown (Gemini Vision)

Interface:
  run(file_path) -> tuple[str, float]   # (markdown_text, -1.0)

Chay test:
  cd apps/ai-worker
  py src/vision stages/preprocess_markdown.py <duong_dan_anh_hoac_pdf>
"""

import importlib
import os
import sys

_STAGES_DIR = os.path.dirname(__file__)
if _STAGES_DIR not in sys.path:
    sys.path.insert(0, _STAGES_DIR)

preprocess = importlib.import_module("preprocess")
vllm       = importlib.import_module("VLLM_image_to_markdown")


def run(file_path: str) -> tuple[str, float]:
    """
    Chay toan bo 2 buoc: Preprocess -> VLLM Image to Markdown.

    Args:
        file_path : duong dan file anh (jpg/png) hoac PDF

    Returns:
        (markdown_text, confidence)
        markdown_text : noi dung Markdown co cau truc
        confidence    : luon -1.0 (Gemini khong tra ve confidence)
    """
    pages    = preprocess.run(file_path)
    markdown = vllm.run(pages)
    return markdown


# ── CLI test ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    _BASE_DIR  = os.path.normpath(os.path.join(_STAGES_DIR, "..", ".."))
    INPUT_DIR  = os.path.join(_BASE_DIR, "data", "input")

    _inputs = [f for f in os.listdir(INPUT_DIR)
               if f.lower().endswith((".jpg", ".jpeg", ".png", ".pdf"))]
    if not _inputs:
        print(f"Chua co file nao trong {INPUT_DIR}")
        sys.exit(1)

    input_path = sys.argv[1] if len(sys.argv) >= 2 else os.path.join(INPUT_DIR, sorted(_inputs)[0])
    input_path = os.path.normpath(input_path)

    print(f"== Preprocess Markdown ==")
    print(f"  Input : {input_path}\n")

    markdown, _ = run(input_path)

    output_path = os.path.splitext(input_path)[0] + "_output.md"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(markdown)

    print(f"\n  -> Da luu Markdown ra: {output_path}")
    print(f"  -> {len(markdown)} ky tu")
    print("\nPreview (500 ky tu dau):")
    print("=" * 50)
    print(markdown[:500])
    if len(markdown) > 500:
        print(f"\n... (con {len(markdown) - 500} ky tu nua)")
