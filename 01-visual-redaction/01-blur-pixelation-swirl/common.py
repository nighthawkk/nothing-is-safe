"""Shared rendering, font geometry, and image fidelity utilities for Lab 01-01."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

MONO_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
MONO_REGULAR_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
SANS_FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
SANS_BOLD_FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"

DEFAULT_CHARSET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-"


def load_font(path: str = MONO_FONT, size: int = 36) -> ImageFont.FreeTypeFont:
    p = Path(path)
    if p.exists():
        return ImageFont.truetype(str(p), size=size)
    return ImageFont.load_default()


def get_mono_metrics(
    font_size: int = 36,
    font_path: str = MONO_FONT,
    charset: str = DEFAULT_CHARSET,
) -> tuple[ImageFont.FreeTypeFont, float, int, int]:
    """Return (font, advance_x, box_height, y_offset) for deterministic strip rendering."""
    font = load_font(font_path, font_size)
    adv = float(font.getlength("M"))
    # Measure overall vertical extent across the full charset so height is invariant to string content.
    probe = Image.new("L", (font_size * 4, font_size * 3), 255)
    draw = ImageDraw.Draw(probe)
    min_top = 10**6
    max_bot = -10**6
    for ch in charset:
        bbox = draw.textbbox((0, 0), ch, font=font)
        min_top = min(min_top, bbox[1])
        max_bot = max(max_bot, bbox[3])
    y_offset = -min_top
    box_height = max_bot - min_top + 4
    return font, adv, int(box_height), int(y_offset)


def render_token_strip(
    text: str,
    font_size: int = 36,
    pad: int = 24,
    font_path: str = MONO_FONT,
    fg: int = 0,
    bg: int = 255,
    channels: int = 3,
) -> np.ndarray:
    """Render a deterministic token strip matching FreeType character advances."""
    font, adv, box_h, y_off = get_mono_metrics(font_size=font_size, font_path=font_path)
    width = int(math.ceil(pad * 2 + len(text) * adv))
    height = int(pad * 2 + box_h)
    img = Image.new("L", (width, height), bg)
    draw = ImageDraw.Draw(img)
    draw.text((pad, pad + y_off), text, font=font, fill=fg)
    arr = np.asarray(img, dtype=np.uint8)
    if channels == 3:
        return np.repeat(arr[:, :, None], 3, axis=2)
    return arr


def render_document_card(
    secret_lines: Sequence[str] = ("SYNTH-KEY: 9F4A-77C2-B8E1", "ACCT-REF: DEMO-4092-ALPHA"),
    title: str = "SYNTHETIC CREDENTIAL FIXTURE",
    width: int = 640,
    height: int = 320,
) -> np.ndarray:
    """Render a rich synthetic document/UI card for swirl and visual showcase demos."""
    img = Image.new("RGB", (width, height), (246, 248, 251))
    draw = ImageDraw.Draw(img)

    # Top header bar + subtle horizontal guide lines
    draw.rectangle((0, 0, width, 54), fill=(26, 36, 54))
    hdr_font = load_font(SANS_BOLD_FONT, 20)
    body_font = load_font(SANS_FONT, 17)
    code_font = load_font(MONO_FONT, 28)

    draw.text((24, 15), title, font=hdr_font, fill=(240, 244, 248))
    draw.rectangle((20, 72, width - 20, height - 20), fill=(255, 255, 255), outline=(196, 204, 216), width=2)
    draw.text((40, 90), "Status: INTERNAL TEST PATTERN (NON-SENSITIVE)", font=body_font, fill=(75, 85, 99))
    draw.line((40, 122, width - 40, 122), fill=(224, 229, 236), width=2)

    y = 142
    for idx, line in enumerate(secret_lines):
        draw.rectangle((40, y - 6, width - 40, y + 40), fill=(249, 250, 252), outline=(218, 224, 234), width=1)
        draw.text((54, y), line, font=code_font, fill=(15, 23, 42))
        y += 58

    draw.text((40, height - 48), "Checklist: Verify redaction destroys mathematical invertibility.", font=body_font, fill=(100, 116, 139))
    return np.asarray(img, dtype=np.uint8)


def to_gray_float(arr: np.ndarray) -> np.ndarray:
    f = arr.astype(np.float64)
    if f.ndim == 3:
        return 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2]
    return f


def psnr(ref: np.ndarray, est: np.ndarray, data_range: float = 255.0) -> float:
    ref_f = ref.astype(np.float64)
    est_f = est.astype(np.float64)
    mse = float(np.mean((ref_f - est_f) ** 2))
    if mse <= 1e-12:
        return 99.0
    return float(10.0 * math.log10((data_range ** 2) / mse))


def ssim_gray(ref: np.ndarray, est: np.ndarray, data_range: float = 255.0) -> float:
    """Compute Wang et al. (2004) windowed SSIM on luminance."""
    x = to_gray_float(ref)
    y = to_gray_float(est)
    c1 = (0.01 * data_range) ** 2
    c2 = (0.03 * data_range) ** 2
    sigma = 1.5

    mu_x = gaussian_filter(x, sigma=sigma, mode="reflect")
    mu_y = gaussian_filter(y, sigma=sigma, mode="reflect")

    mu_x2 = mu_x * mu_x
    mu_y2 = mu_y * mu_y
    mu_xy = mu_x * mu_y

    sigma_x2 = gaussian_filter(x * x, sigma=sigma, mode="reflect") - mu_x2
    sigma_y2 = gaussian_filter(y * y, sigma=sigma, mode="reflect") - mu_y2
    sigma_xy = gaussian_filter(x * y, sigma=sigma, mode="reflect") - mu_xy

    num = (2.0 * mu_xy + c1) * (2.0 * sigma_xy + c2)
    den = (mu_x2 + mu_y2 + c1) * (sigma_x2 + sigma_y2 + c2)
    ssim_map = num / np.maximum(den, 1e-12)
    return float(np.mean(ssim_map))


def char_accuracy(truth: str, pred: str) -> float:
    n = max(len(truth), len(pred), 1)
    matches = sum(a == b for a, b in zip(truth, pred))
    return float(matches / n)
