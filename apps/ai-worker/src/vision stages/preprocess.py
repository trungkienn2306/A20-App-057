# -*- coding: utf-8 -*-
"""
Preprocess: Tien xu ly anh bang OpenCV (CamScanner-style)

Luong xu ly:
  [0] PDF -> anh (neu can)
  [1] Phat hien + cat vung tai lieu  (document-scanner: Hough Transform)
  [2] Grayscale
  [3] Giam nhieu
  [4] Binarize (threshold_local, skimage)

Chay test:
  cd apps/ai-worker
  python -m src.vision stages.preprocess <duong_dan_anh>
"""

import os
import sys
import cv2
import numpy as np
import fitz  # PyMuPDF
from skimage.filters import threshold_local

# -- Import doc_scanner (package nam o src/document-scanner/) ----------
_SCANNER_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "document-scanner"))
if _SCANNER_DIR not in sys.path:
    sys.path.insert(0, _SCANNER_DIR)

from doc_scanner import scan_document  # noqa: E402

_BASE_DIR  = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
INPUT_DIR  = os.path.join(_BASE_DIR, "data", "input")
OUTPUT_DIR = os.path.join(_BASE_DIR, "data", "output", "stage1")


# ── Stage functions ───────────────────────────────────────────────────

def detect_and_crop(img: np.ndarray) -> np.ndarray:
    # Phat hien vien tai lieu va cat perspective (Hough Transform).
    # Fallback: tra nguyen anh neu khong tim duoc 4 goc.
    ok, warped = scan_document(img)
    if ok:
        print(f"  [1] Phat hien tai lieu, cat con {warped.shape[1]}x{warped.shape[0]} px")
    else:
        print("  [1] Khong phat hien vien tai lieu, giu nguyen anh goc")
    return warped


def pdf_to_images(file_path: str) -> list[np.ndarray]:
    # Doc tung trang PDF, render thanh anh BGR o 200 DPI.
    # Tang DPI (300) neu chu nho bi mo; giam (150) neu can xu ly nhanh hon.
    doc = fitz.open(file_path)
    images = []
    for page in doc:
        pix = page.get_pixmap(dpi=200)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        images.append(cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
    print(f"  [0] PDF {len(images)} trang, render xong (200 DPI)")
    return images


# ── Entry point (dung cho pipeline) ──────────────────────────────────

def run(file_path: str) -> list[np.ndarray]:
    """
    Chay toan bo pipeline Stage 1.
    Input : duong dan file anh (jpg/png) hoac PDF nhieu trang
    Output: list anh da xu ly (np.ndarray BGR), moi phan tu la 1 trang
    """
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        raw_pages = pdf_to_images(file_path)
    else:
        img = cv2.imread(file_path)
        if img is None:
            raise ValueError(f"Khong doc duoc file: {file_path}")
        print(f"  Anh goc  : {img.shape[1]}x{img.shape[0]} px")
        raw_pages = [img]

    results = []
    for i, page in enumerate(raw_pages):
        print(f"  -- Trang {i + 1}/{len(raw_pages)} --")
        results.append(detect_and_crop(page))

    return results


# ── CLI test ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Lay anh dau tien trong data/input/ de test
    _inputs = [f for f in os.listdir(INPUT_DIR) if f.lower().endswith((".jpg", ".jpeg", ".png", ".pdf"))]
    if not _inputs:
        print(f"Chua co anh nao trong {INPUT_DIR}")
        sys.exit(1)
    TEST_IMAGE = os.path.join(INPUT_DIR, sorted(_inputs)[0])

    path = sys.argv[1] if len(sys.argv) > 1 else TEST_IMAGE
    path = os.path.normpath(path)

    print(f"== Preprocess ==")
    print(f"  input: {path}\n")

    result = run(path)

    print(f"\n== Mo anh de kiem tra ({len(result)} trang) ==")
    for i, page in enumerate(result):
        cv2.namedWindow(f"Preprocess - Trang {i + 1}", cv2.WINDOW_NORMAL)
        cv2.resizeWindow(f"Preprocess - Trang {i + 1}", 700, 800)
        cv2.imshow(f"Preprocess - Trang {i + 1}", page)
    cv2.waitKey(0)
    cv2.destroyAllWindows()
