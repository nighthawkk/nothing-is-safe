"""Pillar 3: Resilience of visual redaction attacks under real-world JPEG and WebP lossy compression."""

from __future__ import annotations

import io
import json
import random
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

AUDIT_DIR = Path(__file__).resolve().parent
TRACK_DIR = AUDIT_DIR.parent
LAB1_DIR = TRACK_DIR / "01-blur-pixelation-swirl"
LAB2_DIR = TRACK_DIR / "02-blackbox-pdf-highlighter"
LAB3_DIR = TRACK_DIR / "03-acropalypse-png-crop"

for d in (LAB1_DIR, LAB2_DIR, LAB3_DIR):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import acropalypse_recover  # type: ignore[import-not-found]
import blur_lab  # type: ignore[import-not-found]
import buggy_cropper  # type: ignore[import-not-found]
import common  # type: ignore[import-not-found]
import depix_lab  # type: ignore[import-not-found]
import highlighter  # type: ignore[import-not-found]

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789-"

CODECS: list[tuple[str, dict[str, Any]]] = [
    ("png_lossless", {"label": "PNG (Lossless)", "fmt": "PNG"}),
    ("jpeg_q95_444", {"label": "JPEG Q=95 (4:4:4)", "fmt": "JPEG", "quality": 95, "subsampling": 0}),
    ("jpeg_q95_420", {"label": "JPEG Q=95 (4:2:0)", "fmt": "JPEG", "quality": 95, "subsampling": 2}),
    ("jpeg_q85_420", {"label": "JPEG Q=85 (4:2:0)", "fmt": "JPEG", "quality": 85, "subsampling": 2}),
    ("jpeg_q75_420", {"label": "JPEG Q=75 (4:2:0)", "fmt": "JPEG", "quality": 75, "subsampling": 2}),
    ("webp_q85", {"label": "WebP Q=85", "fmt": "WEBP", "quality": 85}),
    ("webp_q75", {"label": "WebP Q=75", "fmt": "WEBP", "quality": 75}),
]


def roundtrip_codec(arr: np.ndarray, spec: dict[str, Any]) -> tuple[np.ndarray, int]:
    """Encode RGB uint8 image via real PNG/JPEG/WebP encoder and decode back to RGB uint8."""
    im = Image.fromarray(arr.astype(np.uint8), mode="RGB")
    buf = io.BytesIO()
    fmt = spec["fmt"]
    if fmt == "PNG":
        im.save(buf, format="PNG", compress_level=6)
    elif fmt == "JPEG":
        im.save(buf, format="JPEG", quality=int(spec["quality"]), subsampling=int(spec["subsampling"]))
    elif fmt == "WEBP":
        im.save(buf, format="WEBP", quality=int(spec["quality"]))
    else:
        raise ValueError(fmt)
    n_bytes = len(buf.getvalue())
    buf.seek(0)
    with Image.open(buf) as dec:
        return np.asarray(dec.convert("RGB"), dtype=np.uint8), n_bytes


def detect_grid_compression_tolerant(img_arr: np.ndarray, min_b: int = 3, max_b: int = 16) -> tuple[int, int, int]:
    """Detect mosaic grid period via peak boundary-to-interior jump prominence under lossy compression."""
    gray = common.to_gray_float(img_arr)
    col_jumps = np.mean(np.abs(np.diff(gray, axis=1)), axis=0)
    row_jumps = np.mean(np.abs(np.diff(gray, axis=0)), axis=1)

    def _peak(jumps: np.ndarray) -> dict[int, tuple[float, int]]:
        scores: dict[int, tuple[float, int]] = {}
        idxs = np.arange(len(jumps))
        for b in range(min_b, max_b + 1):
            best_s = -1.0
            best_off = 0
            for off in range(b):
                bnd = ((idxs + 1) % b) == off
                if not np.any(bnd) or np.all(bnd):
                    continue
                m_bnd = float(np.mean(jumps[bnd]))
                m_int = float(np.mean(jumps[~bnd]))
                ratio = m_bnd / max(m_int, 1e-4)
                if ratio > best_s:
                    best_s = ratio
                    best_off = off
            scores[b] = (best_s, best_off)
        return scores

    cx = _peak(col_jumps)
    ry = _peak(row_jumps)
    # Score candidates preferring largest divisor multiple if ratio is within 90% of peak
    combined = {}
    for b in range(min_b, max_b + 1):
        combined[b] = cx[b][0] + ry[b][0]
    best_b = max(combined, key=lambda k: (combined[k], k))
    return best_b, cx[best_b][1], ry[best_b][1]


def bench_highlighter_compression() -> list[dict[str, Any]]:
    ref, bbox = highlighter.render_highlighter_fixture()
    x0, y0, x1, y1 = bbox
    ibbox = (x0 + 6, y0 + 6, x1 - 6, y1 - 6)
    ref_int = ref[ibbox[1] : ibbox[3], ibbox[0] : ibbox[2]].astype(np.float64)
    ref_lum = 0.299 * ref_int[:, :, 0] + 0.587 * ref_int[:, :, 1] + 0.114 * ref_int[:, :, 2]
    true_ink = ref_lum < 180.0

    alphas = [0.80, 0.90, 0.95, 0.97, 0.98, 0.99, 0.995, 0.998]
    rows: list[dict[str, Any]] = []
    for alpha in alphas:
        masked = highlighter.apply_alpha_highlighter(ref, bbox, alpha=alpha)
        for key, spec in CODECS:
            comp, nbytes = roundtrip_codec(masked, spec)
            _, info = highlighter.recover_alpha_highlighter(comp, bbox=bbox, ref_arr=ref)
            iroi = comp[ibbox[1] : ibbox[3], ibbox[0] : ibbox[2]].astype(np.float64)
            int_delta = int(np.max(iroi.max(axis=(0, 1)) - iroi.min(axis=(0, 1))))
            ilum = 0.299 * iroi[:, :, 0] + 0.587 * iroi[:, :, 1] + 0.114 * iroi[:, :, 2]
            lum_span = float(ilum.max() - ilum.min())
            if int_delta == 0 or lum_span <= 1e-6:
                ink_f1 = 0.0
            else:
                norm = (ilum - float(ilum.min())) / lum_span * 255.0
                th = highlighter._otsu_threshold(norm)
                pred_ink = norm < th
                tp = int(np.sum(pred_ink & true_ink))
                fp = int(np.sum(pred_ink & ~true_ink))
                fn = int(np.sum(~pred_ink & true_ink))
                ink_f1 = (2.0 * tp) / max(2 * tp + fp + fn, 1)
            rows.append({
                "alpha": alpha,
                "alpha_pct": round(alpha * 100.0, 2),
                "codec": key,
                "codec_label": spec["label"],
                "encoded_bytes": nbytes,
                "delta_levels": int(info["delta_levels"]),
                "interior_delta_levels": int_delta,
                "recoverable": bool(info["recoverable"]),
                "binary_accuracy_pct": round(float(info["binary_accuracy"] or 0.0) * 100.0, 2),
                "ink_f1_pct": round(ink_f1 * 100.0, 2),
            })
    return rows


def bench_blur_compression() -> list[dict[str, Any]]:
    rng = random.Random(404)
    tokens = ["".join(rng.choice(ALPHABET) for _ in range(8)) for _ in range(10)]
    strips = [common.render_token_strip(tok, font_size=36, pad=24) for tok in tokens]
    sigmas = [2.0, 3.0, 4.0, 5.0]
    rows: list[dict[str, Any]] = []

    for sigma in sigmas:
        blurred_strips = [blur_lab.apply_gaussian_blur(st, sigma=sigma) for st in strips]
        for key, spec in CODECS:
            accs, exact = [], 0
            for tok, bl in zip(tokens, blurred_strips):
                comp, _ = roundtrip_codec(bl, spec)
                pred, _, _ = blur_lab.decode_blurred_text_beam(comp, sigma=sigma, beam_width=12)
                accs.append(common.char_accuracy(tok, pred))
                if pred == tok:
                    exact += 1
            rows.append({
                "sigma": sigma,
                "codec": key,
                "codec_label": spec["label"],
                "char_acc_pct": round(float(np.mean(accs)) * 100.0, 2),
                "exact_token_pct": round(exact / len(tokens) * 100.0, 1),
            })
    return rows


def bench_depix_compression() -> list[dict[str, Any]]:
    rng = random.Random(505)
    tokens = ["".join(rng.choice(ALPHABET) for _ in range(8)) for _ in range(10)]
    strips = [common.render_token_strip(tok, font_size=36, pad=24) for tok in tokens]
    blocks = [4, 6, 8, 10]
    rows: list[dict[str, Any]] = []

    for b in blocks:
        pix_strips = [depix_lab.apply_pixelation(st, block_size=b, offset_x=2 % b, offset_y=1 % b) for st in strips]
        ox_true, oy_true = 2 % b, 1 % b
        for key, spec in CODECS:
            strict_grid, tol_grid, accs, exact = 0, 0, [], 0
            for tok, px in zip(tokens, pix_strips):
                comp, _ = roundtrip_codec(px, spec)
                sb, sox, soy = depix_lab.detect_pixel_grid(comp)
                if (sb, sox, soy) == (b, ox_true, oy_true):
                    strict_grid += 1
                tb, tox, toy = detect_grid_compression_tolerant(comp, min_b=3, max_b=14)
                if (tb, tox, toy) == (b, ox_true, oy_true):
                    tol_grid += 1
                # Decode using tolerant grid detector
                pred, _, _ = depix_lab.decode_pixelated_text_beam(comp, block_size=tb, offset_x=tox, offset_y=toy, beam_width=16)
                accs.append(common.char_accuracy(tok, pred))
                if pred == tok:
                    exact += 1
            rows.append({
                "block_size": b,
                "codec": key,
                "codec_label": spec["label"],
                "strict_grid_pct": round(strict_grid / len(tokens) * 100.0, 1),
                "tolerant_grid_pct": round(tol_grid / len(tokens) * 100.0, 1),
                "char_acc_pct": round(float(np.mean(accs)) * 100.0, 2),
                "exact_token_pct": round(exact / len(tokens) * 100.0, 1),
            })
    return rows


def bench_acropalypse_reencoding() -> list[dict[str, Any]]:
    orig_im = buggy_cropper.generate_synthetic_screenshot()
    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)
        orig_p = tmp / "orig.png"
        vuln_p = tmp / "vuln.png"
        orig_p.write_bytes(buggy_cropper.save_png_bytes(orig_im, idat_chunk_size=32768))
        buggy_cropper.vulnerable_inplace_crop(orig_p, vuln_p, crop_box=(0, 0, 640, 168))
        raw_vuln = vuln_p.read_bytes()

        with Image.open(vuln_p) as im:
            rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)

        out_rows = []
        # 1. Lossless file passthrough
        a_pass = acropalypse_recover.audit_png_trailing(raw_vuln)
        out_rows.append({
            "pipeline": "Raw PNG passthrough (no re-encode)",
            "file_bytes": len(raw_vuln),
            "trailing_bytes": a_pass["trailing_bytes"],
            "vulnerable": a_pass["is_vulnerable"],
        })
        # 2. Server PNG re-encode
        buf_png = io.BytesIO()
        Image.fromarray(rgb).save(buf_png, format="PNG", compress_level=6)
        a_png = acropalypse_recover.audit_png_trailing(buf_png.getvalue())
        out_rows.append({
            "pipeline": "Fresh PNG re-encode (server sanitize)",
            "file_bytes": len(buf_png.getvalue()),
            "trailing_bytes": a_png["trailing_bytes"],
            "vulnerable": a_png["is_vulnerable"],
        })
        # 3. JPEG Q=85 / WebP Q=85 re-encode
        for name, fmt, q in (("JPEG Q=85 transcode", "JPEG", 85), ("WebP Q=85 transcode", "WEBP", 85)):
            buf = io.BytesIO()
            Image.fromarray(rgb).save(buf, format=fmt, quality=q)
            b = buf.getvalue()
            if fmt == "JPEG":
                eoi = b.rfind(b"\xff\xd9")
                trail = len(b) - (eoi + 2) if eoi != -1 else 0
            else:
                trail = 0
            out_rows.append({
                "pipeline": name,
                "file_bytes": len(b),
                "trailing_bytes": trail,
                "vulnerable": trail > 0,
            })
        return out_rows


def run_all() -> dict[str, Any]:
    return {
        "codecs": [{"key": k, "label": v["label"]} for k, v in CODECS],
        "highlighter_matrix": bench_highlighter_compression(),
        "gaussian_blur_compression": bench_blur_compression(),
        "depix_compression": bench_depix_compression(),
        "acropalypse_reencoding": bench_acropalypse_reencoding(),
    }


if __name__ == "__main__":
    print(json.dumps(run_all(), indent=2))
