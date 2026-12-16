"""Pillar 2: Pinned open-source redaction tool source audit & faithful upstream algorithm attacks."""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

AUDIT_DIR = Path(__file__).resolve().parent
TRACK_DIR = AUDIT_DIR.parent
LAB1_DIR = TRACK_DIR / "01-blur-pixelation-swirl"
if str(LAB1_DIR) not in sys.path:
    sys.path.insert(0, str(LAB1_DIR))

import common  # type: ignore[import-not-found]
import depix_lab  # type: ignore[import-not-found]

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789-"

OSS_SOURCE_AUDIT: list[dict[str, Any]] = [
    {
        "tool": "Flameshot",
        "repo": "flameshot-org/flameshot",
        "commit": "b7919345ab5bc48651cbd5a5b6acc525f298ec5d",
        "date": "2026-12-16",
        "mechanisms": [
            {
                "feature": "PixelateTool (default: useInsecurePixelate=false)",
                "file": "src/tools/pixelate/pixelatetool.cpp",
                "lines": "101-222",
                "default_params": "std::mt19937(42), normal_distribution noise, outer 1-px fringe interpolation only",
                "verdict": "SAFE (interior un-sampled)",
            },
            {
                "feature": "PixelateTool (optional: useInsecurePixelate=true)",
                "file": "src/tools/pixelate/pixelatetool.cpp",
                "lines": "78-100",
                "default_params": "size<=1 -> repeated QGraphicsBlurEffect(r=10,12); size>1 -> Qt::SmoothTransformation scale",
                "verdict": "VULNERABLE (invertible blur/mosaic)",
            },
            {
                "feature": "MarkerTool",
                "file": "src/tools/marker/markertool.cpp",
                "lines": "58-74",
                "default_params": "QPainter::CompositionMode_Multiply, opacity=0.35",
                "verdict": "VULNERABLE (translucent contrast leak)",
            },
        ],
    },
    {
        "tool": "ShareX ImageEditor",
        "repo": "ShareX/ShareX",
        "commit": "9a806cad31da045b8d474f406a2ddc20280a86df",
        "date": "2026-11-30",
        "mechanisms": [
            {
                "feature": "PixelateAnnotation",
                "file": "ShareX.ImageEditor/Core/Annotations/Effects/PixelateAnnotation.cs",
                "lines": "40, 47-59",
                "default_params": "Amount=10 (SKFilterMode.Linear downscale -> SKFilterMode.Nearest upscale)",
                "verdict": "VULNERABLE (linear box projection)",
            },
            {
                "feature": "BlurAnnotation",
                "file": "ShareX.ImageEditor/Core/Annotations/Effects/BlurAnnotation.cs",
                "lines": "40, 47-55",
                "default_params": "Amount=10 (blurSigma=10 Skia Gaussian blur)",
                "verdict": "VULNERABLE (linear convolution; high sigma)",
            },
            {
                "feature": "HighlightAnnotation",
                "file": "ShareX.ImageEditor/Core/Annotations/Effects/HighlightAnnotation.cs",
                "lines": "39",
                "default_params": "FillColor=#FFFF00 translucent highlight blend",
                "verdict": "VULNERABLE (translucent overlay)",
            },
        ],
    },
    {
        "tool": "ksnip / kImageAnnotator",
        "repo": "ksnip/kImageAnnotator",
        "commit": "4bd6c3afb39b3397b18ce5c8823c31b32551f949",
        "date": "2026-12-15",
        "mechanisms": [
            {
                "feature": "AnnotationPixelate",
                "file": "src/annotations/items/AnnotationPixelate.cpp & src/backend/Config.cpp",
                "lines": "43-50 / Config L669-672",
                "default_params": "defaultObfuscateFactor()=10 -> width*(0.5/factor) Qt::SmoothTransformation downscale",
                "verdict": "VULNERABLE (linear downscale)",
            },
            {
                "feature": "AnnotationBlur (ImageBlurrer)",
                "file": "src/annotations/misc/ImageBlurrer.cpp",
                "lines": "29-111",
                "default_params": "defaultObfuscateFactor()=10 -> getAlpha(r)=abs(r-21)=11; 4-pass separable EMA IIR",
                "verdict": "VULNERABLE (linear separable IIR)",
            },
        ],
    },
    {
        "tool": "Mozilla PDF.js",
        "repo": "mozilla/pdf.js",
        "commit": "79cabe3657648676ceaeb76d3677fd1abff73e77",
        "date": "2026-12-15",
        "mechanisms": [
            {
                "feature": "InkEditor / HighlightEditor",
                "file": "src/display/editor/ink.js & highlight.js",
                "lines": "28-49",
                "default_params": "Draws InkAnnotationElement / HighlightAnnotationElement over intact PDF text stream",
                "verdict": "VULNERABLE (overlay / unexcised text)",
            }
        ],
    },
    {
        "tool": "pdf-redact-tools",
        "repo": "firstlookmedia/pdf-redact-tools",
        "commit": "e407942fa19027718b706033d460a1dec2097094",
        "date": "2020-05-05",
        "mechanisms": [
            {
                "feature": "PDF-to-PNG-to-PDF pipeline",
                "file": "pdf-redact-tools",
                "lines": "54-76",
                "default_params": "ImageMagick convert -density 128 -flatten -> manual paint -> image-only PDF",
                "verdict": "SAFE against PDF stream/rev leaks (width oracle depends on user bar width)",
            }
        ],
    },
    {
        "tool": "Dangerzone",
        "repo": "freedomofpress/dangerzone",
        "commit": "8ad2d42ff496079136747c4b5119ab7f8b191fdf",
        "date": "2026-12-09",
        "mechanisms": [
            {
                "feature": "doc_to_pixels -> pixels_to_pdf",
                "file": "dangerzone/isolation_provider/container.py",
                "lines": "container sandbox",
                "default_params": "Renders untrusted doc to raw RGB pixels inside isolated container, rebuilds clean PDF",
                "verdict": "SAFE sanitization boundary",
            }
        ],
    },
]


def apply_sharex_pixelate(img_arr: np.ndarray, pixel_amount: int = 10) -> np.ndarray:
    """Faithful port of ShareX PixelateAnnotation.CreatePixelatedSourceCache (Bilinear down, Nearest up)."""
    h, w = img_arr.shape[:2]
    p = max(1, int(pixel_amount))
    sw = max(1, w // p)
    sh = max(1, h // p)
    pil = Image.fromarray(img_arr)
    small = pil.resize((sw, sh), resample=Image.Resampling.BILINEAR)
    up = small.resize((w, h), resample=Image.Resampling.NEAREST)
    return np.asarray(up, dtype=np.uint8)


def apply_kimageannotator_iir_blur(img_arr: np.ndarray, radius: int = 10) -> np.ndarray:
    """Faithful vectorized port of kImageAnnotator ImageBlurrer::blurred (4-pass fixed-point EMA)."""
    alpha = abs(int(radius) - 21)
    gray = common.to_gray_float(img_arr)
    res = np.clip(np.round(gray), 0, 255).astype(np.int32)
    h, w = res.shape

    # Fixed-point truncated toward zero matches C++ integer division `/ 64`
    def _step(acc: np.ndarray, pix: np.ndarray) -> np.ndarray:
        diff = ((pix << 4) - acc) * alpha
        # C++ truncates signed division toward zero; match exactly for negative/positive
        q = np.where(diff >= 0, diff // 64, -((-diff) // 64))
        return acc + q

    # Pass 1: top -> bottom
    acc = res[0, :].copy() << 4
    for r in range(1, h):
        acc = _step(acc, res[r, :])
        res[r, :] = acc >> 4

    # Pass 2: left -> right
    acc = res[:, 0].copy() << 4
    for c in range(1, w):
        acc = _step(acc, res[:, c])
        res[:, c] = acc >> 4

    # Pass 3: bottom -> top
    acc = res[h - 1, :].copy() << 4
    for r in range(h - 2, -1, -1):
        acc = _step(acc, res[r, :])
        res[r, :] = acc >> 4

    # Pass 4: right -> left
    acc = res[:, w - 1].copy() << 4
    for c in range(w - 2, -1, -1):
        acc = _step(acc, res[:, c])
        res[:, c] = acc >> 4

    out = np.clip(res, 0, 255).astype(np.uint8)
    if img_arr.ndim == 3:
        return np.repeat(out[:, :, None], 3, axis=2)
    return out


def apply_flameshot_safe_fringe_pixelate(img_arr: np.ndarray, size: int = 3) -> np.ndarray:
    """Faithful port of Flameshot PixelateTool default safe mode (outer 1-px border fringe + std::mt19937)."""
    rng = np.random.default_rng(42)
    h, w = img_arr.shape[:2]
    ew = max(1, int(w * (0.5 / max(1, size + 1))))
    eh = max(1, int(h * (0.5 / max(1, size + 1))))

    top_f = img_arr[0, :, :3]
    bot_f = img_arr[h - 1, :, :3]
    left_f = img_arr[:, 0, :3]
    right_f = img_arr[:, w - 1, :3]

    small = np.zeros((eh, ew, 3), dtype=np.uint8)
    noise_sigma = 5 * size + 1
    for x in range(ew):
        horiz = x / float(ew)
        for y in range(eh):
            vert = y / float(eh)
            sx = lambda n: int(np.clip(round(horiz * n + rng.normal(0.0, noise_sigma)), 0, n - 1))
            sy = lambda n: int(np.clip(round(vert * n + rng.normal(0.0, noise_sigma)), 0, n - 1))
            s0 = top_f[sx(w)].astype(np.float64) / 255.0
            s1 = bot_f[sx(w)].astype(np.float64) / 255.0
            s2 = left_f[sy(h)].astype(np.float64) / 255.0
            s3 = right_f[sy(h)].astype(np.float64) / 255.0
            wh = (min(x, ew - x) / float(ew)) - (min(y, eh - y) / float(eh)) + 0.5
            wv = 1.0 - wh
            val = wh * ((1.0 - horiz) * s2 + horiz * s3) + wv * ((1.0 - vert) * s0 + vert * s1)
            small[y, x] = np.clip(np.round(val * 255.0), 0, 255).astype(np.uint8)

    return np.asarray(Image.fromarray(small).resize((w, h), resample=Image.Resampling.NEAREST), dtype=np.uint8)


def _precompute_linear_patches(
    h: int,
    w: int,
    op_fn,
    charset: str = ALPHABET,
    font_size: int = 36,
    pad: int = 24,
    n_chars: int = 8,
) -> tuple[float, list[list[np.ndarray]], list[np.ndarray]]:
    """Precompute single-glyph linear operator responses once per parameter setting."""
    font, adv, _, y_off = common.get_mono_metrics(font_size=font_size, charset=charset)
    pos_patches: list[list[np.ndarray]] = []
    pos_means: list[np.ndarray] = []
    for pos in range(n_chars):
        x_char = pad + pos * adv
        plist = []
        acc = np.zeros((h, w), dtype=np.float64)
        for ch in charset:
            im = Image.new("L", (w, h), 255)
            d = ImageDraw.Draw(im)
            d.text((x_char, pad + y_off), ch, font=font, fill=0)
            arr = np.asarray(im, dtype=np.uint8)
            filt = op_fn(arr)
            resp = np.clip((255.0 - common.to_gray_float(filt)) / 255.0, 0.0, 1.0)
            plist.append(resp)
            acc += resp
        pos_patches.append(plist)
        pos_means.append(acc / len(charset))
    return adv, pos_patches, pos_means


def _decode_with_precomputed_patches(
    obs_strip: np.ndarray,
    precomp: tuple[float, list[list[np.ndarray]], list[np.ndarray]],
    charset: str = ALPHABET,
    pad: int = 24,
    beam_width: int = 12,
    n_chars: int = 8,
) -> tuple[str, float]:
    """Run beam search using precomputed single-glyph responses."""
    obs_ink = np.clip((255.0 - common.to_gray_float(obs_strip)) / 255.0, 0.0, 1.0)
    h, w = obs_ink.shape
    adv, pos_patches, pos_means = precomp

    beam: list[tuple[float, str, np.ndarray]] = [(0.0, "", np.zeros((h, w), dtype=np.float64))]
    for pos in range(n_chars):
        eval_end = w if pos == n_chars - 1 else min(w, int(math.ceil(pad + (pos + 1) * adv + 0.5 * adv)))
        tail = np.zeros((h, eval_end), dtype=np.float64)
        for fpos in range(pos + 1, min(n_chars, pos + 3)):
            tail += pos_means[fpos][:, :eval_end]
        obs_sub = obs_ink[:, :eval_end]

        cands: list[tuple[float, str, np.ndarray]] = []
        for _, prefix_s, prefix_canvas in beam:
            for ci, ch in enumerate(charset):
                full_c = prefix_canvas + pos_patches[pos][ci]
                mse = float(np.mean((obs_sub - (full_c[:, :eval_end] + tail)) ** 2))
                cands.append((mse, prefix_s + ch, full_c))
        cands.sort(key=lambda t: t[0])
        beam = cands[:beam_width]

    return beam[0][1], beam[0][0]


def _decode_linear_operator_beam(
    obs_strip: np.ndarray,
    op_fn,
    charset: str = ALPHABET,
    font_size: int = 36,
    pad: int = 24,
    beam_width: int = 12,
    n_chars: int = 8,
) -> tuple[str, float]:
    """Generic known-font linear beam attack where precomputed single-glyph responses use op_fn."""
    h, w = obs_strip.shape[:2]
    precomp = _precompute_linear_patches(h, w, op_fn, charset=charset, font_size=font_size, pad=pad, n_chars=n_chars)
    return _decode_with_precomputed_patches(obs_strip, precomp, charset=charset, pad=pad, beam_width=beam_width, n_chars=n_chars)


def run_all() -> dict[str, Any]:
    rng = random.Random(303)
    tokens = ["".join(rng.choice(ALPHABET) for _ in range(8)) for _ in range(10)]
    strips = [common.render_token_strip(tok, font_size=36, pad=24) for tok in tokens]
    h, w = strips[0].shape[:2]

    # 1. Attack ShareX PixelateAnnotation across pixelSize = 6, 8, 10 (default=10), 12
    sharex_rows = []
    for psize in (6, 8, 10, 12):
        op = lambda arr, ps=psize: apply_sharex_pixelate(arr, pixel_amount=ps)
        precomp = _precompute_linear_patches(h, w, op, n_chars=len(tokens[0]))
        accs, exact = [], 0
        for tok, st in zip(tokens, strips):
            obs = op(st)
            pred, _ = _decode_with_precomputed_patches(obs, precomp, n_chars=len(tok))
            accs.append(common.char_accuracy(tok, pred))
            if pred == tok:
                exact += 1
        sharex_rows.append({
            "pixel_size": psize,
            "is_default": psize == 10,
            "char_acc_pct": round(float(np.mean(accs)) * 100.0, 2),
            "exact_token_pct": round(exact / len(tokens) * 100.0, 1),
        })

    # 2. Attack kImageAnnotator 4-pass IIR ImageBlurrer across radius = 4, 6, 8, 10 (default=10), 12
    ksnip_rows = []
    for rad in (4, 6, 8, 10, 12):
        op = lambda arr, r=rad: apply_kimageannotator_iir_blur(arr, radius=r)
        precomp = _precompute_linear_patches(h, w, op, n_chars=len(tokens[0]))
        accs, exact = [], 0
        for tok, st in zip(tokens, strips):
            obs = op(st)
            pred, _ = _decode_with_precomputed_patches(obs, precomp, n_chars=len(tok))
            accs.append(common.char_accuracy(tok, pred))
            if pred == tok:
                exact += 1
        ksnip_rows.append({
            "obfuscate_factor": rad,
            "iir_alpha": abs(rad - 21),
            "is_default": rad == 10,
            "char_acc_pct": round(float(np.mean(accs)) * 100.0, 2),
            "exact_token_pct": round(exact / len(tokens) * 100.0, 1),
        })

    # 3. Positive control: Flameshot safe outer-fringe pseudo-pixelation (size=3)
    flameshot_accs, flameshot_exact = [], 0
    for tok, st in zip(tokens, strips):
        obs = apply_flameshot_safe_fringe_pixelate(st, size=3)
        # Try attacking via Depix block-matching beam; since interior pixels are never sampled, expect ~chance
        pred, _, _ = depix_lab.decode_pixelated_text_beam(obs, block_size=8, offset_x=0, offset_y=0, n_chars=len(tok))
        flameshot_accs.append(common.char_accuracy(tok, pred))
        if pred == tok:
            flameshot_exact += 1

    return {
        "audited_repositories": OSS_SOURCE_AUDIT,
        "sharex_pixelate_attack": sharex_rows,
        "ksnip_iir_blur_attack": ksnip_rows,
        "flameshot_safe_control": {
            "tokens_tested": len(tokens),
            "char_acc_pct": round(float(np.mean(flameshot_accs)) * 100.0, 2),
            "exact_token_pct": round(flameshot_exact / len(tokens) * 100.0, 1),
        },
    }


if __name__ == "__main__":
    print(json.dumps(run_all(), indent=2))
