import cv2
import numpy as np
from PIL import Image

from .scanner import scanner

__version__ = "0.0.3"
__author__ = "Guoli Lyu"
__license__ = "MIT"

__all__ = ["scanner", "scan_document"]


def scan_document(image: np.ndarray) -> tuple[bool, np.ndarray]:
    """
    Phát hiện và cắt vùng tài liệu khỏi ảnh nền bằng Hough Transform.

    Input : BGR image (np.ndarray, 3 channel, full resolution)
    Output: (success, warped_image)
            - success=True  → trả ảnh đã perspective-transform
            - success=False → trả ảnh gốc nguyên vẹn (không crash)

    Chiến lược:
      1. Thử kênh intensity (V của HSV) — đủ khi nền tối, tài liệu sáng
      2. Fallback kênh saturation (S) — dùng khi ảnh có màu rõ
    """
    h, w = image.shape[:2]
    short = min(h, w)
    scale = short / 500  # thu nhỏ cạnh ngắn xuống 500px để tăng tốc

    small = cv2.resize(image, (0, 0), fx=1 / scale, fy=1 / scale, interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)

    for channel in (hsv[:, :, 2], hsv[:, :, 1]):  # intensity → saturation fallback
        s = scanner(channel)
        s.scan()
        if s.corners is not None:
            warped = s.warp(image, scale=scale)
            if h < w:  # ảnh nằm ngang → xoay về dọc
                warped = np.array(Image.fromarray(warped).rotate(-90, expand=True))
            return True, warped

    return False, image
