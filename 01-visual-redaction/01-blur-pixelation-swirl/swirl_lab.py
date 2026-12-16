"""Lab 01-01 (Part A): Bijective polar swirl distortion and blind parameter recovery."""

from __future__ import annotations

import math
from typing import Tuple

import numpy as np
from scipy.ndimage import map_coordinates, sobel


def _default_geometry(
    shape: Tuple[int, ...],
    radius: float | None = None,
    center: Tuple[float, float] | None = None,
) -> tuple[float, float, float]:
    h, w = shape[:2]
    cx = (w - 1) / 2.0 if center is None else float(center[0])
    cy = (h - 1) / 2.0 if center is None else float(center[1])
    rad = min(h, w) * 0.46 if radius is None else float(radius)
    return cx, cy, rad


def apply_swirl(
    img_arr: np.ndarray,
    strength: float = 2.5,
    radius: float | None = None,
    center: Tuple[float, float] | None = None,
    order: int = 1,
    quantize_uint8: bool = True,
) -> np.ndarray:
    """Apply a polar swirl distortion theta' = theta + strength * (1 - r/R)^2 for r < R."""
    h, w = img_arr.shape[:2]
    cx, cy, rad = _default_geometry(img_arr.shape, radius=radius, center=center)

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    dx = xx - cx
    dy = yy - cy
    r = np.hypot(dx, dy)

    mask = r < rad
    theta = np.arctan2(dy, dx)
    # Backward map: pixel at (r, theta) pulls from (r, theta - delta)
    delta = np.zeros_like(r)
    delta[mask] = strength * (1.0 - r[mask] / rad) ** 2
    src_theta = theta - delta

    src_x = np.where(mask, cx + r * np.cos(src_theta), xx)
    src_y = np.where(mask, cy + r * np.sin(src_theta), yy)
    coords = np.array([src_y, src_x])

    if img_arr.ndim == 2:
        out = map_coordinates(img_arr.astype(np.float64), coords, order=order, mode="nearest")
    else:
        channels = [
            map_coordinates(img_arr[:, :, c].astype(np.float64), coords, order=order, mode="nearest")
            for c in range(img_arr.shape[2])
        ]
        out = np.stack(channels, axis=2)

    if quantize_uint8:
        return np.clip(np.round(out), 0, 255).astype(np.uint8)
    return out


def invert_swirl(
    swirled_arr: np.ndarray,
    strength: float,
    radius: float | None = None,
    center: Tuple[float, float] | None = None,
    order: int = 1,
    quantize_uint8: bool = True,
) -> np.ndarray:
    """Analytically invert a swirl distortion using -strength (r is invariant)."""
    return apply_swirl(
        swirled_arr,
        strength=-float(strength),
        radius=radius,
        center=center,
        order=order,
        quantize_uint8=quantize_uint8,
    )


def _axis_alignment_score(
    img_gray: np.ndarray,
    disk_mask: np.ndarray,
) -> float:
    """Score how strongly edges align to horizontal/vertical axes + text-line projections."""
    gx = sobel(img_gray, axis=1, mode="nearest")
    gy = sobel(img_gray, axis=0, mode="nearest")
    gx2 = gx * gx
    gy2 = gy * gy
    mag2 = gx2 + gy2

    # Dimensionless cos^2(2*phi) = (gx^2 - gy^2)^2 / (gx^2 + gy^2)^2 over genuine edges
    # Avoids un-interpolated magnitude bias at s = 0 while peaking sharply at 0/90 deg.
    edge_mask = disk_mask & (mag2 > 64.0)
    if np.any(edge_mask):
        cos2_2phi = ((gx2[edge_mask] - gy2[edge_mask]) ** 2) / (mag2[edge_mask] ** 2 + 1e-9)
        grad_score = float(np.mean(cos2_2phi))
    else:
        grad_score = 0.0

    # Row/col projection variance spikes when text baselines & box edges snap straight.
    masked_vals = np.where(disk_mask, img_gray, np.mean(img_gray[disk_mask]))
    row_var = float(np.var(np.mean(masked_vals, axis=1)))
    col_var = float(np.var(np.mean(masked_vals, axis=0)))
    return grad_score + 0.004 * (row_var + col_var)


def blind_estimate_swirl(
    swirled_arr: np.ndarray,
    search_range: Tuple[float, float] = (-4.5, 4.5),
    steps: int = 73,
    radius: float | None = None,
    center: Tuple[float, float] | None = None,
) -> tuple[float, np.ndarray]:
    """Recover unknown swirl strength without prior knowledge of theta, returning (est_strength, recovered)."""
    if swirled_arr.ndim == 3:
        gray = (
            0.299 * swirled_arr[:, :, 0]
            + 0.587 * swirled_arr[:, :, 1]
            + 0.114 * swirled_arr[:, :, 2]
        ).astype(np.float64)
    else:
        gray = swirled_arr.astype(np.float64)

    h, w = gray.shape
    cx, cy, rad = _default_geometry(gray.shape, radius=radius, center=center)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    r = np.hypot(xx - cx, yy - cy)
    disk_mask = r < rad

    # Coarse grid search over candidate original swirl strengths `s` (unswirling with -s).
    lo, hi = float(search_range[0]), float(search_range[1])
    candidates = np.linspace(lo, hi, steps)
    best_s = 0.0
    best_score = -math.inf

    for s in candidates:
        cand = apply_swirl(gray, strength=-float(s), radius=rad, center=(cx, cy), order=1, quantize_uint8=False)
        sc = _axis_alignment_score(cand, disk_mask)
        if sc > best_score:
            best_score = sc
            best_s = float(s)

    # Fine refinement around best_s using golden-section search
    step_w = (hi - lo) / max(steps - 1, 1)
    a = max(lo, best_s - step_w)
    b = min(hi, best_s + step_w)
    phi = (math.sqrt(5.0) - 1.0) / 2.0

    def eval_s(val: float) -> float:
        cand = apply_swirl(gray, strength=-float(val), radius=rad, center=(cx, cy), order=1, quantize_uint8=False)
        return _axis_alignment_score(cand, disk_mask)

    c = b - phi * (b - a)
    d = a + phi * (b - a)
    fc = eval_s(c)
    fd = eval_s(d)
    for _ in range(14):
        if fc < fd:
            a = c
            c = d
            fc = fd
            d = a + phi * (b - a)
            fd = eval_s(d)
        else:
            b = d
            d = c
            fd = fc
            c = b - phi * (b - a)
            fc = eval_s(c)

    refined_s = (a + b) / 2.0
    recovered = invert_swirl(swirled_arr, strength=refined_s, radius=rad, center=(cx, cy), order=1, quantize_uint8=True)
    return float(refined_s), recovered
