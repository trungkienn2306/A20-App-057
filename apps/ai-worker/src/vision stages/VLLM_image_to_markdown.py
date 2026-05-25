# -*- coding: utf-8 -*-
"""
VLLM Image to Markdown: Chuyen anh tai lieu sang Markdown co cau truc
su dung Gemini 2.5 Pro (Vision LLM).

Dau vao : list[np.ndarray]  - danh sach anh (BGR, output cua Stage 1)
Dau ra  : str               - noi dung Markdown giu nguyen cau truc layout

Interface giong stage2_ocr.py:
  - image_to_markdown(img)  -> str       (xu ly 1 anh)
  - run(pages)              -> (str, float)  (xu ly nhieu trang, tra ve (markdown, -1.0))

Cai dat:
  pip install google-genai opencv-python Pillow

Chay vi du:
  cd apps/ai-worker
  py src/vision stages/VLLM_image_to_markdown.py <duong_dan_anh_hoac_pdf>
"""

import base64
import os
import sys

import cv2
import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Load .env tu goc project
load_dotenv(os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", ".env")))

# ── Config ────────────────────────────────────────────────────────────

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL   = "gemini-2.5-flash"

# So ky tu toi thieu de ket qua hop le
MIN_TEXT_LENGTH = 20

PROMPT = """
Bạn là công cụ trích xuất nội dung tài liệu. Hãy chuyển toàn bộ nội dung trong ảnh sang định dạng Markdown.

Yêu cầu:
- Giữ nguyên CẤU TRÚC và BỐ CỤC của tài liệu gốc
- Tiêu đề -> dùng ## hoặc ###
- Bảng biểu -> dùng Markdown table (| col | col |)
- Danh sách -> dùng - hoặc 1. 2. 3.
- Trường điền thông tin (ví dụ: "Họ tên: ___") -> giữ nguyên dòng, điền [TRỐNG] nếu để trắng
- Chữ in đậm/gạch chân quan trọng -> dùng **text**
- Chữ ký:
  + Ô/vùng chữ ký để trống -> ghi [CHỮ KÝ - TRỐNG]
  + Ô/vùng chữ ký đã có chữ ký -> ghi [CHỮ KÝ - ĐÃ KÝ]
  + Giữ nguyên nhãn bên cạnh (ví dụ: "Ký tên", "Xác nhận của", "Người làm đơn") nếu có
  + Các mục có chỉ dẫn như "(đề nghị ghi ý kiến, ký và ghi rõ họ tên)", "(ký, ghi rõ họ tên)", "(ký tên, đóng dấu)" mà phần bên dưới trống -> thêm [CHỮ KÝ - TRỐNG] ngay sau chỉ dẫn đó
  + Các mục có chỉ dẫn tương tự mà phần bên dưới đã có chữ ký/nội dung -> thêm [CHỮ KÝ - ĐÃ KÝ] ngay sau chỉ dẫn đó
- KHÔNG thêm giải thích, KHÔNG bỏ sót nội dung nào
- Chỉ trả về nội dung Markdown, không có ```markdown``` wrapper
""".strip()


# ── Core ──────────────────────────────────────────────────────────────

def _get_client() -> genai.Client:
    if not GEMINI_API_KEY:
        raise ValueError(
            "Thieu GEMINI_API_KEY. "
            "Dat bien moi truong: set GEMINI_API_KEY=<key> "
            "hoac lay key tai https://aistudio.google.com"
        )
    return genai.Client(api_key=GEMINI_API_KEY)


def image_to_markdown(img: np.ndarray) -> str:
    """
    Chuyen mot anh (np.ndarray BGR) sang Markdown co cau truc layout.

    Args:
        img : np.ndarray BGR (output cua OpenCV / Stage 1)

    Returns:
        str : noi dung Markdown
    """
    client = _get_client()

    # Resize neu anh qua lon: giam token input, tang toc do response
    h, w = img.shape[:2]
    if max(h, w) > 1920:
        scale = 1920 / max(h, w)
        img = cv2.resize(img, (int(w * scale), int(h * scale)))

    # Encode anh sang JPEG base64
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise RuntimeError("Khong the encode anh sang JPEG")
    image_b64 = base64.standard_b64encode(buf.tobytes()).decode("utf-8")

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[
            types.Part.from_bytes(data=base64.b64decode(image_b64), mime_type="image/jpeg"),
            types.Part.from_text(text=PROMPT),
        ],
        # Gioi han thinking budget xuong toi thieu (2.5-pro bat buoc thinking, min=1024)
        config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_budget=1024)
        ),
    )

    return response.text.strip()


def run(pages: list[np.ndarray]) -> tuple[str, float]:
    """
    Entry point cho pipeline. Xu ly danh sach anh, ghep ket qua theo thu tu trang.

    Args:
        pages : list[np.ndarray] - cac trang anh tu Stage 1

    Returns:
        (markdown_text, confidence)
        markdown_text : noi dung Markdown cua toan bo tai lieu
        confidence    : luon tra ve -1.0 (Gemini khong cung cap confidence score)

    Raises:
        ValueError neu tong so ky tu nhan duoc < MIN_TEXT_LENGTH
    """
    all_pages_md = []

    for i, page in enumerate(pages):
        print(f"  [VLLM] Xu ly trang {i + 1}/{len(pages)}...")
        md = image_to_markdown(page)
        print(f"         -> {len(md)} ky tu Markdown")
        all_pages_md.append(md)

    # Ghep cac trang, them phan cach ro rang
    if len(all_pages_md) > 1:
        separator = "\n\n---\n\n"  # Markdown horizontal rule giua cac trang
        markdown_text = separator.join(all_pages_md)
    else:
        markdown_text = all_pages_md[0] if all_pages_md else ""

    if len(markdown_text.strip()) < MIN_TEXT_LENGTH:
        raise ValueError(
            f"Tai lieu khong hop le: chi nhan duoc {len(markdown_text.strip())} ky tu "
            f"(can toi thieu {MIN_TEXT_LENGTH})"
        )

    # Gemini khong tra ve confidence score -> tra -1.0 de tuong thich voi pipeline
    return markdown_text, -1.0



if __name__ == "__main__":
    import importlib

    _STAGES_DIR = os.path.dirname(__file__)
    if _STAGES_DIR not in sys.path:
        sys.path.insert(0, _STAGES_DIR)

    stage1 = importlib.import_module("preprocess")

    input_path = r"D:\VIN AI Action\A20-App-057\apps\ai-worker\data\input\18_Xin thoi hoc.pdf"  # <- paste duong dan tai lieu

    if len(sys.argv) >= 2:
        input_path = os.path.normpath(sys.argv[1])

    print("=" * 50)
    print(f"VLLM Image to Markdown")
    print(f"  Model : {GEMINI_MODEL}")
    print(f"  Input : {input_path}")
    print("=" * 50 + "\n")

    # Stage 1: tien xu ly anh
    print("-- Stage 1: Tien xu ly anh --")
    pages = stage1.run(input_path)
    print(f"  -> {len(pages)} trang\n")

    # Gemini Vision: chuyen anh -> Markdown
    print("-- VLLM: Image to Markdown --")
    markdown, _ = run(pages)

    # Luu ra file .md ben canh file input
    output_path = os.path.splitext(input_path)[0] + "_output.md"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(markdown)

    print(f"\n  -> Da luu Markdown ra: {output_path}")
    print("Preview (500 ky tu dau):")
    print("=" * 50)
    print(markdown[:500])
    if len(markdown) > 500:
        print(f"\n... (con {len(markdown) - 500} ky tu nua)")
