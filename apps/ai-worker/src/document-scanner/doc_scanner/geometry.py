from functools import total_ordering
from typing import Union

import cv2
import numpy as np
import pandas as pd


def intersection_cartesian(L1: pd.DataFrame, L2: pd.DataFrame):
    """Compute cartesian coordinates of intersection points given two lists of lines in general form (Ax+By+C=0)."""
    if not {"A", "B", "C"}.issubset(set(L1.columns)) or not {"A", "B", "C"}.issubset(set(L2.columns)):
        raise ValueError("L1 and L2 should both contain columns A, B and C")
    d = L1["A"] * L2["B"] - L1["B"] * L2["A"]
    dx = L1["B"] * L2["C"] - L1["C"] * L2["B"]
    dy = L1["C"] * L2["A"] - L1["A"] * L2["C"]

    # Fix: Handle parallel lines (d == 0) to avoid ZeroDivisionError
    # We use numpy to handle potential array/series inputs gracefully
    x = np.where(d != 0, dx / d, np.nan)
    y = np.where(d != 0, dy / d, np.nan)

    return list(zip(x.tolist() if hasattr(x, "tolist") else [x],
                    y.tolist() if hasattr(y, "tolist") else [y]))


def points2line(p1, p2):
    """Compute Ax+By+C=0 given point(s) p1 and p2. Accepts single points or lists of points."""
    p1 = np.array(p1)
    p2 = np.array(p2)
    if p1.dtype == np.object_ or p2.dtype == np.object_:
        raise ValueError("p1 and p2 should be matrix-like")
    elif len(p1.shape) == 2 and len(p2.shape) == 2:
        if p1.shape[1] != 2 or p2.shape[1] != 2:
            raise ValueError("p1 and p2 should have exactly 2 columns")
    elif len(p1.shape) == 1 and len(p1) == 2 and len(p2) == 2:
        p1 = p1.reshape(-1, 2)
        p2 = p2.reshape(-1, 2)
    else:
        raise ValueError("Invalid p1 and p2")

    a = p1[:, 1] - p2[:, 1]
    b = p2[:, 0] - p1[:, 0]
    c = p1[:, 0] * p2[:, 1] - p2[:, 0] * p1[:, 1]
    return pd.DataFrame([a, b, c], index=["A", "B", "C"]).T


def find_y_on_lines(lines: np.array, x: np.array):
    """Find y values for given x values on lines in polar form."""
    if len(lines) == 0:
        return lines
    lines = np.array(lines)
    if lines.dtype == np.object_:
        raise ValueError("lines should be matrix-like")
    elif len(lines.shape) == 1:
        if len(lines) == 2:
            lines = lines.reshape(-1, 2)
        else:
            raise ValueError("line vector length should be 2")
    elif len(lines.shape) == 2:
        if lines.shape[1] != 2:
            raise ValueError("lines should have exactly 2 columns")
    else:
        raise ValueError("Invalid lines")

    x = np.array(x)
    if x.dtype == np.object_:
        raise ValueError("x should be matrix-like")
    rho = lines[:, 1].reshape(-1, 1)
    phi = lines[:, 0].reshape(-1, 1)
    y = (rho - x * np.cos(phi)) / np.sin(phi)
    return y


def find_points_on_lines(lines: np.array, x: np.array):
    """Find (x, y) points on lines in polar form for given x values."""
    if len(lines) == 0:
        return lines
    lines = np.array(lines)
    if len(lines.shape) == 1 and len(lines) == 2:
        lines = lines.reshape(-1, 2)
    x = np.array(x)
    y = find_y_on_lines(lines, x)
    points = []
    for ix in range(len(x)):
        pts = np.zeros((len(lines), 2))
        pts[:, 0] = x[ix]
        pts[:, 1] = y[:, ix]
        points.append(list(map(lambda p: tuple(p), pts.tolist())))
    return points


def interpolate_pixels_along_line(
    p1: Union[np.ndarray, tuple[int, int]], p2: Union[np.ndarray, tuple[int, int]], width: int = 2
):
    """Xiaolin Wu's line algorithm — returns all pixel coords along the line from p1 to p2."""
    if type(p1) is np.ndarray and type(p2) is np.ndarray:
        (x1, y1) = p1.flatten()
        (x2, y2) = p2.flatten()
    elif len(p1) == 2 and len(p2) == 2:
        (x1, y1) = p1
        (x2, y2) = p2
    else:
        raise TypeError("p1 and p2 must be tuple or ndarray")

    pixels = []
    steep = np.abs(y2 - y1) > np.abs(x2 - x1)

    if steep:
        x1, y1 = y1, x1
        x2, y2 = y2, x2

    if x1 > x2:
        x1, x2 = x2, x1
        y1, y2 = y2, y1

    dx = x2 - x1
    dy = y2 - y1
    gradient = dy / dx

    x_end = np.round(x1)
    y_end = y1 + (gradient * (x_end - x1))
    xpxl0 = x_end
    ypxl0 = np.round(y_end)
    if steep:
        pixels.extend([(ypxl0, xpxl0), (ypxl0 + 1, xpxl0)])
    else:
        pixels.extend([(xpxl0, ypxl0), (xpxl0, ypxl0 + 1)])

    interpolated_y = y_end + gradient

    x_end = np.round(x2)
    y_end = y2 + (gradient * (x_end - x2))
    xpxl1 = x_end
    ypxl1 = np.round(y_end)

    for x in np.arange(xpxl0 + 1, xpxl1):
        if steep:
            pixels.extend([(np.floor(interpolated_y) + i, x) for i in range(1 - width, width + 1)])
        else:
            pixels.extend([(x, np.floor(interpolated_y) + i) for i in range(1 - width, width + 1)])
        interpolated_y += gradient

    if steep:
        pixels.extend([(ypxl1, xpxl1), (ypxl1 + 1, xpxl1)])
    else:
        pixels.extend([(xpxl1, ypxl1), (xpxl1, ypxl1 + 1)])

    return list(map(lambda p: tuple(p), np.array(pixels, dtype=np.int_)))


def _order_points(pts):
    pts = np.array(pts)
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def four_point_transform(image, pts):
    """Perspective-warp image to a birds-eye view of the quadrilateral defined by pts."""
    rect = _order_points(pts)
    (tl, tr, br, bl) = rect

    widthA = np.sqrt(((br[0] - bl[0]) ** 2) + ((br[1] - bl[1]) ** 2))
    widthB = np.sqrt(((tr[0] - tl[0]) ** 2) + ((tr[1] - tl[1]) ** 2))
    maxWidth = max(int(widthA), int(widthB))

    heightA = np.sqrt(((tr[0] - br[0]) ** 2) + ((tr[1] - br[1]) ** 2))
    heightB = np.sqrt(((tl[0] - bl[0]) ** 2) + ((tl[1] - bl[1]) ** 2))
    maxHeight = max(int(heightA), int(heightB))

    dst = np.array([[0, 0], [maxWidth - 1, 0], [maxWidth - 1, maxHeight - 1], [0, maxHeight - 1]], dtype="float32")
    M = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(image, M, (maxWidth, maxHeight))


class Intersection:
    ORDER = ["top", "right", "bottom", "left"]
    ORIENTATION_ORDER = ["top-left", "top-right", "bottom-right", "bottom-left"]

    def __init__(self, intersection, line_v, line_h, x=None, image=None, along_length=50, width=3):
        if len(intersection) != 2:
            raise ValueError("intersection must be a tuple like (x, y)")
        elif len(line_v) != 2:
            raise ValueError("line_v must be a tuple like (phi, rho)")
        elif len(line_h) != 2:
            raise ValueError("line_h must be a tuple like (phi, rho)")

        self.intersection = intersection
        self.line_v = line_v
        self.line_h = line_h
        self._connectivity = None
        self._orientation = None
        self.along_length = along_length
        self.width = width

        if image is None and x is None:
            raise ValueError("Either x coordinates or image must be provided")
        elif image is not None:
            self.image = image
            self.x = image.shape[1]
        else:
            self.image = None
            self.x = x

        self.corners = self._corner_points()

    def _corner_points(self):
        x = self.x
        p_h = find_points_on_lines(self.line_h, x)
        p_h = list(map(tuple, np.array(p_h).reshape(-1, 2)))
        p_v = find_points_on_lines(self.line_v, x)
        p_v = list(map(tuple, np.array(p_v).reshape(-1, 2)))

        left, right = (p_h[0], p_h[1]) if p_h[0][0] < p_h[1][0] else (p_h[1], p_h[0])
        top, bottom = (p_v[0], p_v[1]) if p_v[0][1] > p_v[1][1] else (p_v[1], p_v[0])
        return top, right, bottom, left

    def connectivity(self, along_length=None, width=None):
        if along_length is not None:
            self.along_length = along_length
        if width is not None:
            self.width = width
        if self._connectivity is not None:
            return self._connectivity

        hits = [0] * 4
        longth = [0] * 4
        ends = [0] * 4
        for ix, point in enumerate(self.corners):
            point_arr = np.array(point).reshape(1, 2)
            center = np.array(self.intersection).reshape(1, 2)
            distance = np.linalg.norm(point_arr - center)
            ratio = self.along_length / distance
            ends[ix] = np.round((1 - ratio) * center + ratio * point_arr).astype(np.int_)
            pixels = interpolate_pixels_along_line(center, ends[ix], self.width)
            for pixel in pixels:
                try:
                    if self.image[pixel[1], pixel[0]] > 0:
                        hits[ix] += 1
                    longth[ix] += 1
                except IndexError:
                    pass
        self.hits = hits
        self.longth = longth
        self.ends = ends
        self._connectivity = tuple(np.array(hits) / np.array(longth))
        return self._connectivity

    def orientation(self):
        if self._orientation is not None:
            return self._orientation
        connectivity = self.connectivity()
        scores = []
        for v, h in ((0, 1), (0, 3), (2, 3), (2, 1)):
            c1, c2 = connectivity[v], connectivity[h]
            summation = c1 + c2
            scores.append(2 * (c1 * c2) / summation if summation != 0 else 0)
        self._orientation = scores
        return self._orientation

    def __repr__(self):
        return "Cross at: ({:.2f}, {:.2f})".format(*self.intersection)

    def summary(self, one_line=False, println=True):
        sep = "\t" if one_line else "\n"
        connectivity = self.connectivity()
        conn_str = ", ".join(f"{connectivity[i]:.4f}({self.hits[i]}/{self.longth[i]})" for i in range(4))
        orient_str = ", ".join(f"{s:.4f}" for s in self.orientation())
        summary = (
            f"Cross at: ({self.intersection[0]:.2f}, {self.intersection[1]:.2f}){sep}"
            f"Connectivity: {conn_str}{sep}"
            f"Orientation scores: {orient_str}"
        )
        if println:
            print(summary)
        else:
            return summary


@total_ordering
class Frame:
    ORIENTATION_ORDER = ["top-left", "top-right", "bottom-right", "bottom-left"]

    def __init__(self, top_left, top_right, bottom_right, bottom_left, image_shape=None):
        self.corners = (top_left, top_right, bottom_right, bottom_left)
        self._score = None
        self.image_shape = image_shape

    def __eq__(self, other):
        return self.score() == other.score()

    def __ne__(self, other):
        return self.score() != other.score()

    def __lt__(self, other):
        return self.score() < other.score()

    def __hash__(self):
        return hash(tuple(corner.intersection for corner in self.corners))

    def score(self, image_shape=None):
        if self._score is not None and image_shape == self.image_shape and image_shape:
            return self._score
        scores = [self.corners[i].orientation()[i] * self.relative_area(image_shape) for i in range(4)]
        self._score = sum(scores)
        return self._score

    def area(self):
        tl, tr, _, bl = self.corners
        a = np.abs(tl.intersection[1] - bl.intersection[1])
        b = np.abs(tl.intersection[0] - tr.intersection[0])
        return a * b * np.sin(np.abs(tl.line_h[0] - tl.line_v[0]))

    def relative_area(self, image_shape=None):
        if image_shape == self.image_shape and image_shape is not None:
            raise ValueError("Image area not set yet")
        elif image_shape is not None:
            self.image_shape = image_shape
        total_area = self.image_shape[0] * self.image_shape[1]
        return self.area() / total_area

    def coordinates(self):
        return tuple(corner.intersection for corner in self.corners)

    def __repr__(self):
        return "rectangle"

    def summary(self):
        lines = [f"{self.ORIENTATION_ORDER[i]}: {self.corners[i].summary(one_line=True, println=False)}" for i in range(4)]
        lines.append(f"Area: {self.area()}")
        print("\n".join(lines))
