"""Lab 01-02 (Part C): Flattened 100%-opaque black-box proportional-font width oracle."""

from __future__ import annotations

import math
import random
from typing import Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SANS_FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"

FIRST_NAMES = [
    "Aarav", "Elena", "Liam", "Maya", "Noah", "Priya", "Oliver", "Sophia",
    "Ethan", "Riya", "Lucas", "Nadia", "Mason", "Ananya", "Caleb", "Claire",
    "Devon", "Hannah", "Julian", "Kavya", "Marcus", "Tessa", "Victor", "Zara",
    "Adrian", "Meera", "Simon", "Nora", "Felix", "Diya",
]

LAST_NAMES = [
    "Vance", "Patel", "Mercer", "Kulkarni", "Sterling", "Iyer", "Bennett", "Rao",
    "Kowalski", "Sinha", "Caldwell", "Nair", "Thorne", "Bhat", "Harrington", "Mehta",
    "Gallagher", "Desai", "Whitaker", "Menon", "Fletcher", "Verma", "Donovan", "Joshi",
    "Sorensen", "Kapoor", "Brennan", "Chatterjee", "Delgado", "Subramanian",
]


def build_synthetic_directory(n: int = 500, seed: int = 42, kind: str = "names") -> list[str]:
    """Generate deterministic fictional names or .example emails for width-oracle testing."""
    rng = random.Random(seed)
    pool: list[str] = []
    for f in FIRST_NAMES:
        for l in LAST_NAMES:
            if kind == "emails":
                pool.append(f"{f.lower()}.{l.lower()}@acme-synth.example")
            else:
                pool.append(f"{f} {l}")
    rng.shuffle(pool)
    return pool[:n]


def _memo_parts() -> tuple[str, str]:
    return "Disbursement approved for ", " under audit ref #4092."


def render_redacted_memo(
    secret_value: str,
    mode: str = "tight_box",
    font_size: int = 22,
    fixed_bar_width: int = 340,
) -> tuple[np.ndarray, dict]:
    """Render a synthetic proportional-font memo and flatten to a 100%-opaque black-box PNG."""
    font = ImageFont.truetype(SANS_FONT, size=font_size)
    prefix, suffix = _memo_parts()
    x0 = 28
    y0 = 36

    if mode == "tight_box":
        full_text = prefix + secret_value + suffix
        w = max(720, int(math.ceil(x0 + font.getlength(full_text) + 40)))
        h = 104
        img = Image.new("RGB", (w, h), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.text((x0, y0), full_text, font=font, fill=(0, 0, 0))

        # Exact pixel boundaries between prefix end and suffix start
        w_pre = font.getlength(prefix)
        w_pre_sec = font.getlength(prefix + secret_value)
        bx0 = int(math.floor(x0 + w_pre)) - 1
        bx1 = int(math.ceil(x0 + w_pre_sec)) + 1
        by0 = y0 - 2
        by1 = y0 + font_size + 6
        draw.rectangle((bx0, by0, bx1, by1), fill=(0, 0, 0))
    elif mode == "safe_fixed":
        w = max(720, int(math.ceil(x0 + font.getlength(prefix) + fixed_bar_width + font.getlength(suffix) + 40)))
        h = 104
        img = Image.new("RGB", (w, h), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.text((x0, y0), prefix, font=font, fill=(0, 0, 0))
        bx0 = int(round(x0 + font.getlength(prefix)))
        bx1 = bx0 + int(fixed_bar_width)
        by0 = y0 - 2
        by1 = y0 + font_size + 6
        draw.rectangle((bx0, by0, bx1, by1), fill=(0, 0, 0))
        # Suffix placed at constant anchor column regardless of secret length
        draw.text((bx1 + 2, y0), suffix, font=font, fill=(0, 0, 0))
    else:
        raise ValueError(f"Unknown mode: {mode}")

    meta = {
        "mode": mode,
        "font_size": font_size,
        "box_bbox": (bx0, by0, bx1, by1),
        "box_width": bx1 - bx0,
    }
    return np.asarray(img, dtype=np.uint8), meta


_CAND_GAP_CACHE: dict[tuple[str, int, int, int], float] = {}


def _measure_candidate_gap(cand: str, font: ImageFont.FreeTypeFont, x0: int = 28, y0: int = 36) -> float:
    """Measure exact pixel distance between last ink of prefix and first ink of suffix."""
    cache_key = (cand, int(font.size), x0, y0)
    if cache_key in _CAND_GAP_CACHE:
        return _CAND_GAP_CACHE[cache_key]

    prefix, suffix = _memo_parts()
    w_pre = font.getlength(prefix)
    w_pre_cand = font.getlength(prefix + cand)
    bx0 = int(math.floor(x0 + w_pre)) - 1
    bx1 = int(math.ceil(x0 + w_pre_cand)) + 1

    full = prefix + cand + suffix
    probe_w = int(math.ceil(x0 + font.getlength(full) + 40))
    im = Image.new("L", (probe_w, 104), 255)
    d = ImageDraw.Draw(im)
    d.text((x0, y0), full, font=font, fill=0)
    arr = np.asarray(im, dtype=np.uint8)

    band = arr[y0 - 2 : y0 + font.size + 6, :] < 200
    col_has_ink = np.any(band, axis=0)

    # Mirror exact box masking boundaries used in _detect_observed_gap
    left_ink = np.where(col_has_ink[:bx0])[0]
    right_ink = np.where(col_has_ink[bx1:])[0]
    left_anchor = int(left_ink[-1]) if len(left_ink) else bx0
    right_anchor = int(bx1 + right_ink[0]) if len(right_ink) else bx1
    gap = float(right_anchor - left_anchor)
    _CAND_GAP_CACHE[cache_key] = gap
    return gap


def _detect_observed_gap(img_arr: np.ndarray, font_size: int = 22) -> tuple[tuple[int, int, int, int], float]:
    """Detect solid black box and visible surrounding text anchor gap in flattened PNG."""
    gray = 0.299 * img_arr[:, :, 0] + 0.587 * img_arr[:, :, 1] + 0.114 * img_arr[:, :, 2]
    pure_black = gray < 5.0
    col_black_counts = np.sum(pure_black, axis=0)
    box_cols = np.where(col_black_counts >= max(12, int(font_size * 0.85)))[0]
    bx0 = int(box_cols[0])
    bx1 = int(box_cols[-1]) + 1
    row_black = np.where(np.sum(pure_black[:, bx0:bx1], axis=1) >= (bx1 - bx0) * 0.8)[0]
    by0 = int(row_black[0])
    by1 = int(row_black[-1]) + 1

    band = gray[by0:by1, :] < 200.0
    col_ink = np.any(band, axis=0)

    left_ink = np.where(col_ink[:bx0])[0]
    right_ink = np.where(col_ink[bx1:])[0]
    left_anchor = int(left_ink[-1]) if len(left_ink) else bx0
    right_anchor = int(bx1 + right_ink[0]) if len(right_ink) else bx1
    return (bx0, by0, bx1, by1), float(right_anchor - left_anchor)


def crack_blackbox_width(
    img_arr: np.ndarray,
    candidates: Sequence[str],
    font_size: int = 22,
    tolerance_px: float = 1.0,
) -> dict:
    """Crack a flattened 100%-opaque black-box redaction using proportional-font anchor-gap width."""
    font = ImageFont.truetype(SANS_FONT, size=font_size)
    bbox, obs_gap = _detect_observed_gap(img_arr, font_size=font_size)
    bx0, _, bx1, _ = bbox
    box_width = bx1 - bx0

    prefix, suffix = _memo_parts()
    pre_tail_space = font.getlength(prefix) - font.getlength(prefix.rstrip())
    suf_lead_space = font.getlength(suffix) - font.getlength(suffix.lstrip())

    matches: list[tuple[str, float, float]] = []
    fit_within_bar = 0
    for cand in candidates:
        approx_gap = pre_tail_space + font.getlength(cand) + suf_lead_space
        if approx_gap <= obs_gap + tolerance_px + 4.0:
            fit_within_bar += 1
        if abs(approx_gap - obs_gap) > tolerance_px + 8.0:
            continue
        exact_gap = _measure_candidate_gap(cand, font)
        err = abs(exact_gap - obs_gap)
        if err <= tolerance_px:
            matches.append((cand, exact_gap, err))

    matches.sort(key=lambda t: (t[2], t[0]))
    total = len(candidates)

    # If exact-width oracle finds 0 matches because a fixed/padded bar exceeds candidate widths,
    # an attacker cannot eliminate any candidate that fits inside the bar's capacity.
    if len(matches) == 0 and fit_within_bar == total:
        remaining = total
        matched_list = list(candidates)
        is_fixed_padded = True
    else:
        remaining = len(matches)
        matched_list = [m[0] for m in matches]
        is_fixed_padded = False

    entropy_bits = math.log2(remaining) if remaining > 0 else 0.0
    max_bits = math.log2(total) if total > 0 else 0.0

    return {
        "box_bbox": bbox,
        "box_width_px": box_width,
        "observed_anchor_gap_px": obs_gap,
        "tolerance_px": tolerance_px,
        "total_candidates": total,
        "matching_count": remaining,
        "reduction_pct": round((1.0 - remaining / max(total, 1)) * 100.0, 2),
        "remaining_entropy_bits": round(entropy_bits, 3),
        "leaked_entropy_bits": round(max(0.0, max_bits - entropy_bits), 3),
        "fixed_width_safe": is_fixed_padded,
        "matches": matched_list,
    }
