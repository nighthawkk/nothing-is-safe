"""Lab 01-02 (Part B): Translucent alpha-highlighter compositing and contrast-stretch reversal."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFont

MONO_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def render_highlighter_fixture(
    secret: str = "PASS-9914-ALPHA",
    width: int = 560,
    height: int = 120,
    font_size: int = 30,
) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Render a synthetic white-paper text card and return (rgb_array, secret_bbox)."""
    img = Image.new("RGB", (width, height), (252, 252, 253))
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(MONO_FONT, size=font_size)
    prefix = "Secret: "
    x0 = 26
    y0 = 42
    draw.text((x0, y0), prefix + secret, font=font, fill=(18, 22, 28))

    px0 = int(x0 + font.getlength(prefix) - 4)
    px1 = int(x0 + font.getlength(prefix + secret) + 6)
    py0 = y0 - 4
    py1 = y0 + font_size + 8
    return np.asarray(img, dtype=np.uint8), (px0, py0, px1, py1)


def apply_alpha_highlighter(
    img_arr: np.ndarray,
    bbox: tuple[int, int, int, int],
    alpha: float = 0.96,
    ink_rgb: tuple[int, int, int] = (0, 0, 0),
) -> np.ndarray:
    """Composite a translucent marker stroke inside bbox onto an 8-bit uint8 image."""
    out = img_arr.copy()
    x0, y0, x1, y1 = bbox
    x0 = max(0, x0)
    y0 = max(0, y0)
    x1 = min(out.shape[1], x1)
    y1 = min(out.shape[0], y1)

    roi = out[y0:y1, x0:x1].astype(np.float64)
    ink = np.array(ink_rgb, dtype=np.float64).reshape(1, 1, 3)
    blended = (1.0 - float(alpha)) * roi + float(alpha) * ink
    out[y0:y1, x0:x1] = np.clip(np.round(blended), 0, 255).astype(np.uint8)
    return out


def _detect_dark_box(img_arr: np.ndarray) -> tuple[int, int, int, int]:
    gray = 0.299 * img_arr[:, :, 0] + 0.587 * img_arr[:, :, 1] + 0.114 * img_arr[:, :, 2]
    dark = gray < 70.0
    if not np.any(dark):
        return 0, 0, img_arr.shape[1], img_arr.shape[0]
    ys, xs = np.where(dark)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def _otsu_threshold(norm_0_255: np.ndarray) -> float:
    hist, _ = np.histogram(norm_0_255.ravel(), bins=256, range=(0, 256))
    total = norm_0_255.size
    sum_total = float(np.dot(np.arange(256), hist))
    sum_b = 0.0
    w_b = 0
    max_var = -1.0
    thresh = 127.0
    for t in range(256):
        w_b += int(hist[t])
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * int(hist[t])
        m_b = sum_b / w_b
        m_f = (sum_total - sum_b) / w_f
        var_between = w_b * w_f * (m_b - m_f) ** 2
        if var_between > max_var:
            max_var = var_between
            thresh = float(t)
    return thresh


def recover_alpha_highlighter(
    img_arr: np.ndarray,
    bbox: tuple[int, int, int, int] | None = None,
    ref_arr: np.ndarray | None = None,
) -> tuple[np.ndarray, dict]:
    """Stretch residual quantized contrast inside a dark marker box to reveal masked text."""
    if bbox is None:
        bbox = _detect_dark_box(img_arr)
    x0, y0, x1, y1 = bbox
    roi = img_arr[y0:y1, x0:x1].astype(np.float64)
    lum = 0.299 * roi[:, :, 0] + 0.587 * roi[:, :, 1] + 0.114 * roi[:, :, 2]

    # Measure exact 8-bit dynamic range surviving inside the dark stroke
    max_ch_delta = int(np.max(roi.max(axis=(0, 1)) - roi.min(axis=(0, 1))))
    lum_min = float(np.min(lum))
    lum_max = float(np.max(lum))
    lum_delta = lum_max - lum_min

    out_stretched = img_arr.copy()
    if max_ch_delta == 0 or lum_delta <= 1e-6:
        info = {
            "bbox": bbox,
            "delta_levels": 0,
            "recoverable": False,
            "binary_accuracy": 0.0,
        }
        return out_stretched, info

    norm = np.clip((lum - lum_min) / lum_delta, 0.0, 1.0) * 255.0
    thresh = _otsu_threshold(norm)
    binary_roi = np.where(norm >= thresh, 255, 0).astype(np.uint8)
    stretched_rgb = np.repeat(np.clip(np.round(norm), 0, 255).astype(np.uint8)[:, :, None], 3, axis=2)

    out_stretched[y0:y1, x0:x1] = stretched_rgb

    bin_acc = None
    if ref_arr is not None:
        ref_roi = ref_arr[y0:y1, x0:x1]
        ref_gray = 0.299 * ref_roi[:, :, 0] + 0.587 * ref_roi[:, :, 1] + 0.114 * ref_roi[:, :, 2]
        ref_bin = np.where(ref_gray >= 128.0, 255, 0).astype(np.uint8)
        bin_acc = float(np.mean(binary_roi == ref_bin))

    info = {
        "bbox": bbox,
        "delta_levels": max_ch_delta,
        "lum_min": round(lum_min, 2),
        "lum_max": round(lum_max, 2),
        "recoverable": True,
        "binary_accuracy": bin_acc,
    }
    return out_stretched, info
