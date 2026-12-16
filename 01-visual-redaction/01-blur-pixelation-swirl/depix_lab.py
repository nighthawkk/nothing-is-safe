"""Lab 01-01 (Part C): Mosaic pixelation grid detection and Depix-style linear block-matching solver."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from common import DEFAULT_CHARSET, MONO_FONT, get_mono_metrics, to_gray_float


def _grid_boundaries(length: int, block_size: int, offset: int) -> list[tuple[int, int]]:
    off = offset % block_size
    edges = [0]
    pos = off if off > 0 else block_size
    while pos < length:
        edges.append(pos)
        pos += block_size
    edges.append(length)
    return [(edges[i], edges[i + 1]) for i in range(len(edges) - 1) if edges[i + 1] > edges[i]]


def apply_pixelation(
    img_arr: np.ndarray,
    block_size: int = 6,
    offset_x: int = 0,
    offset_y: int = 0,
    quantize_uint8: bool = True,
) -> np.ndarray:
    """Apply deterministic aligned mosaic pixelation (block box-averaging)."""
    h, w = img_arr.shape[:2]
    b = max(2, int(block_size))
    y_spans = _grid_boundaries(h, b, int(offset_y))
    x_spans = _grid_boundaries(w, b, int(offset_x))

    f = img_arr.astype(np.float64)
    out = np.empty_like(f)

    for y0, y1 in y_spans:
        for x0, x1 in x_spans:
            if f.ndim == 2:
                out[y0:y1, x0:x1] = np.mean(f[y0:y1, x0:x1])
            else:
                out[y0:y1, x0:x1, :] = np.mean(f[y0:y1, x0:x1, :], axis=(0, 1))

    if quantize_uint8:
        return np.clip(np.round(out), 0, 255).astype(np.uint8)
    return out


def _best_axis_period(jump_profile: np.ndarray, min_b: int, max_b: int) -> tuple[int, int]:
    """Recover exact (block_size, phase) from 1D boundary jump profile."""
    total_energy = float(np.sum(jump_profile))
    if total_energy <= 1e-6:
        return min_b, 0

    best_b = min_b
    best_off = 0
    found_clean = False
    fallback_ratio = 1.0

    # Check largest block size first so divisors (e.g. b=3 dividing b=6) don't mask true b=6.
    for b in range(max_b, min_b - 1, -1):
        for off in range(b):
            # Boundary indices are x where (x + 1) % b == off (diff[i] is |arr[i+1] - arr[i]|)
            interior_mask = np.ones(len(jump_profile), dtype=bool)
            # Boundaries occur at indices idx where idx + 1 === off (mod b)
            b_idxs = np.arange(len(jump_profile))
            is_boundary = ((b_idxs + 1) % b) == off
            interior_mask[is_boundary] = False
            interior_energy = float(np.sum(jump_profile[interior_mask]))
            ratio = interior_energy / total_energy
            if ratio < 1e-3:
                return b, off
            if not found_clean and ratio < fallback_ratio:
                fallback_ratio = ratio
                best_b = b
                best_off = off
    return best_b, best_off


def detect_pixel_grid(
    img_arr: np.ndarray,
    min_b: int = 3,
    max_b: int = 20,
) -> tuple[int, int, int]:
    """Estimate (block_size, offset_x, offset_y) from horizontal/vertical pixel constancy."""
    gray = to_gray_float(img_arr)
    col_jumps = np.mean(np.abs(np.diff(gray, axis=1)), axis=0)
    row_jumps = np.mean(np.abs(np.diff(gray, axis=0)), axis=1)

    bx, off_x = _best_axis_period(col_jumps, min_b=min_b, max_b=max_b)
    by, off_y = _best_axis_period(row_jumps, min_b=min_b, max_b=max_b)

    if bx == by:
        return bx, off_x, off_y
    # Re-evaluate combined error for candidate sizes {bx, by}
    candidates = []
    for b in (bx, by):
        for ox in range(b):
            ix = np.ones(len(col_jumps), dtype=bool)
            ix[((np.arange(len(col_jumps)) + 1) % b) == ox] = False
            ex = float(np.sum(col_jumps[ix])) / max(float(np.sum(col_jumps)), 1e-6)
            for oy in range(b):
                iy = np.ones(len(row_jumps), dtype=bool)
                iy[((np.arange(len(row_jumps)) + 1) % b) == oy] = False
                ey = float(np.sum(row_jumps[iy])) / max(float(np.sum(row_jumps)), 1e-6)
                candidates.append((ex + ey, -b, b, ox, oy))
    candidates.sort()
    _, _, best_b, best_ox, best_oy = candidates[0]
    return best_b, best_ox, best_oy


_DEPIX_PATCH_CACHE: dict[tuple, tuple] = {}


def _get_depix_glyph_patches(
    h: int,
    w: int,
    b: int,
    ox: int,
    oy: int,
    charset: str,
    font_size: int,
    pad: int,
    font_path: str,
    n_chars: int,
):
    key = (h, w, b, ox, oy, charset, font_size, pad, font_path, n_chars)
    if key in _DEPIX_PATCH_CACHE:
        return _DEPIX_PATCH_CACHE[key]

    y_spans = _grid_boundaries(h, b, oy)
    x_spans = _grid_boundaries(w, b, ox)
    n_by = len(y_spans)
    n_bx = len(x_spans)
    y_starts = np.array([y0 for y0, _ in y_spans], dtype=np.intp)
    y_heights = np.array([y1 - y0 for y0, y1 in y_spans], dtype=np.float64)[:, None]

    font, adv, _, y_off = get_mono_metrics(font_size=font_size, font_path=font_path, charset=charset)

    pos_block_ranges: list[tuple[int, int]] = []
    pos_block_patches: list[list[np.ndarray]] = []
    pos_mean_patches: list[np.ndarray] = []

    for pos in range(n_chars):
        x_char = pad + pos * adv
        char_x0 = max(0.0, x_char - 2.0)
        char_x1 = min(float(w), x_char + adv + 2.0)

        bx0 = 0
        while bx0 < n_bx and x_spans[bx0][1] <= char_x0:
            bx0 += 1
        bx1 = bx0
        while bx1 < n_bx and x_spans[bx1][0] < char_x1:
            bx1 += 1
        pos_block_ranges.append((bx0, bx1))

        px0 = x_spans[bx0][0] if bx0 < bx1 else 0
        px1 = x_spans[bx1 - 1][1] if bx0 < bx1 else 1
        x_rel_starts = np.array([x_spans[xi][0] - px0 for xi in range(bx0, bx1)], dtype=np.intp)
        x_widths = np.array([x_spans[xi][1] - x_spans[xi][0] for xi in range(bx0, bx1)], dtype=np.float64)[None, :]
        area_mat = y_heights * x_widths

        patches_for_pos: list[np.ndarray] = []
        acc = np.zeros((n_by, max(0, bx1 - bx0)), dtype=np.float64)

        for ch in charset:
            im = Image.new("L", (px1 - px0, h), 255)
            draw = ImageDraw.Draw(im)
            draw.text((x_char - px0, pad + y_off), ch, font=font, fill=0)
            ink_ch = (255.0 - np.asarray(im, dtype=np.float64)) / 255.0
            if bx1 > bx0:
                y_sum = np.add.reduceat(ink_ch, y_starts, axis=0)
                blk = np.add.reduceat(y_sum, x_rel_starts, axis=1) / area_mat
            else:
                blk = np.zeros((n_by, 0), dtype=np.float64)
            patches_for_pos.append(blk)
            acc += blk

        pos_block_patches.append(patches_for_pos)
        pos_mean_patches.append(acc / len(charset))

    bundle = (y_spans, x_spans, pos_block_ranges, pos_block_patches, pos_mean_patches)
    _DEPIX_PATCH_CACHE[key] = bundle
    return bundle


def decode_pixelated_text_beam(
    pixelated_strip: np.ndarray,
    block_size: int | None = None,
    offset_x: int | None = None,
    offset_y: int | None = None,
    charset: str = DEFAULT_CHARSET,
    font_size: int = 36,
    pad: int = 24,
    font_path: str = MONO_FONT,
    beam_width: int = 24,
    n_chars: int | None = None,
) -> tuple[str, list[tuple[str, float]], dict]:
    """Invert deterministic mosaic pixelation using linear block-sum beam search."""
    if block_size is None or offset_x is None or offset_y is None:
        det_b, det_ox, det_oy = detect_pixel_grid(pixelated_strip)
        b = det_b if block_size is None else int(block_size)
        ox = det_ox if offset_x is None else int(offset_x)
        oy = det_oy if offset_y is None else int(offset_y)
    else:
        b = int(block_size)
        ox = int(offset_x)
        oy = int(offset_y)

    ink_obs = np.clip((255.0 - to_gray_float(pixelated_strip)) / 255.0, 0.0, 1.0)
    h, w = ink_obs.shape

    y_spans = _grid_boundaries(h, b, oy)
    x_spans = _grid_boundaries(w, b, ox)
    n_by = len(y_spans)
    n_bx = len(x_spans)

    y_starts = np.array([y0 for y0, _ in y_spans], dtype=np.intp)
    x_starts = np.array([x0 for x0, _ in x_spans], dtype=np.intp)
    y_heights = np.array([y1 - y0 for y0, y1 in y_spans], dtype=np.float64)[:, None]
    x_widths = np.array([x1 - x0 for x0, x1 in x_spans], dtype=np.float64)[None, :]
    obs_blocks = np.add.reduceat(np.add.reduceat(ink_obs, y_starts, axis=0), x_starts, axis=1) / (y_heights * x_widths)

    _, adv, _, _ = get_mono_metrics(font_size=font_size, font_path=font_path, charset=charset)
    if n_chars is None:
        n_chars = max(1, int(round((w - 2 * pad - 0.4) / adv)))

    _, _, pos_block_ranges, pos_block_patches, pos_mean_patches = _get_depix_glyph_patches(
        h, w, b, ox, oy, charset, font_size, pad, font_path, n_chars
    )

    beam: list[tuple[float, str, np.ndarray]] = [(0.0, "", np.zeros((n_by, n_bx), dtype=np.float64))]

    for pos in range(n_chars):
        bx0, bx1 = pos_block_ranges[pos]
        eval_bx_end = n_bx if pos == n_chars - 1 else bx1

        future_blk = np.zeros((n_by, eval_bx_end), dtype=np.float64)
        if pos + 1 < n_chars:
            fbx0, fbx1 = pos_block_ranges[pos + 1]
            if fbx0 < eval_bx_end:
                c_end = min(fbx1, eval_bx_end)
                future_blk[:, fbx0:c_end] += pos_mean_patches[pos + 1][:, : c_end - fbx0]

        next_beam: list[tuple[float, str, tuple]] = []
        patches = pos_block_patches[pos]
        obs_sub = obs_blocks[:, :eval_bx_end]
        c_end = min(bx1, eval_bx_end)
        patch_w = max(0, c_end - bx0)

        for _, prefix, b_canvas in beam:
            res_base = (b_canvas[:, :eval_bx_end] + future_blk) - obs_sub
            res_sq = res_base * res_base
            total_outer_sse = float(np.sum(res_sq)) - float(np.sum(res_sq[:, bx0:c_end]))
            res_win = res_base[:, bx0:c_end]
            norm_denom = float(n_by * eval_bx_end)

            for c_idx, ch in enumerate(charset):
                if patch_w > 0:
                    d_win = res_win + patches[c_idx][:, :patch_w]
                    sse = total_outer_sse + float(np.sum(d_win * d_win))
                else:
                    sse = total_outer_sse
                next_beam.append((sse / norm_denom, prefix + ch, (b_canvas, c_idx)))

        next_beam.sort(key=lambda item: item[0])
        rebuilt: list[tuple[float, str, np.ndarray]] = []
        for mse, cand_str, (prev_canvas, c_idx) in next_beam[:beam_width]:
            new_canvas = prev_canvas.copy()
            if bx1 > bx0:
                new_canvas[:, bx0:bx1] += patches[c_idx]
            rebuilt.append((mse, cand_str, new_canvas))
        beam = rebuilt

    candidates = [(s, float(m)) for m, s, _ in beam]
    best_str, best_mse = candidates[0]
    info = {
        "detected_block_size": b,
        "detected_offset_x": ox,
        "detected_offset_y": oy,
        "residual_block_mse": best_mse,
    }
    return best_str, candidates, info
