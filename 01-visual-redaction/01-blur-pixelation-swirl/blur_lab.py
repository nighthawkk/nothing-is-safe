"""Lab 01-01 (Part B): Gaussian/motion blur deconvolution & linear known-font beam decoding."""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter
from scipy.signal import fftconvolve

from common import DEFAULT_CHARSET, MONO_FONT, get_mono_metrics, to_gray_float


def gaussian_kernel_2d(sigma: float, truncate: float = 4.0) -> np.ndarray:
    """Create a normalized 2D Gaussian PSF kernel."""
    radius = max(1, int(math.ceil(truncate * sigma)))
    ax = np.arange(-radius, radius + 1, dtype=np.float64)
    g1d = np.exp(-0.5 * (ax / max(sigma, 1e-6)) ** 2)
    g1d /= np.sum(g1d)
    kernel = np.outer(g1d, g1d)
    kernel /= np.sum(kernel)
    return kernel


def motion_kernel_2d(length: int = 11, angle_deg: float = 0.0) -> np.ndarray:
    """Create a normalized 2D linear motion-blur PSF kernel."""
    length = max(3, int(length))
    size = length if length % 2 == 1 else length + 1
    kernel = np.zeros((size, size), dtype=np.float64)
    center = (size - 1) / 2.0
    rad = math.radians(angle_deg)
    dx = math.cos(rad)
    dy = math.sin(rad)
    for t in np.linspace(-length / 2.0, length / 2.0, size * 4):
        x = int(round(center + t * dx))
        y = int(round(center + t * dy))
        if 0 <= x < size and 0 <= y < size:
            kernel[y, x] += 1.0
    s = np.sum(kernel)
    if s <= 0:
        kernel[size // 2, size // 2] = 1.0
    else:
        kernel /= s
    return kernel


def apply_gaussian_blur(
    img_arr: np.ndarray,
    sigma: float,
    noise_std: float = 0.0,
    seed: int = 42,
    quantize_uint8: bool = True,
) -> np.ndarray:
    """Apply isotropic Gaussian blur (plus optional additive Gaussian sensor noise)."""
    f = img_arr.astype(np.float64)
    if f.ndim == 2:
        out = gaussian_filter(f, sigma=sigma, mode="nearest", truncate=4.0)
    else:
        out = np.stack(
            [gaussian_filter(f[:, :, c], sigma=sigma, mode="nearest", truncate=4.0) for c in range(f.shape[2])],
            axis=2,
        )
    if noise_std > 0.0:
        rng = np.random.default_rng(seed)
        out = out + rng.normal(0.0, noise_std, size=out.shape)
    if quantize_uint8:
        return np.clip(np.round(out), 0, 255).astype(np.uint8)
    return out


def apply_motion_blur(
    img_arr: np.ndarray,
    length: int = 11,
    angle_deg: float = 0.0,
    quantize_uint8: bool = True,
) -> np.ndarray:
    """Apply directional linear motion blur."""
    psf = motion_kernel_2d(length=length, angle_deg=angle_deg)
    pad = psf.shape[0]
    f = img_arr.astype(np.float64)
    if f.ndim == 2:
        padded = np.pad(f, pad, mode="edge")
        conv = fftconvolve(padded, psf, mode="same")
        out = conv[pad:-pad, pad:-pad]
    else:
        chans = []
        for c in range(f.shape[2]):
            padded = np.pad(f[:, :, c], pad, mode="edge")
            conv = fftconvolve(padded, psf, mode="same")
            chans.append(conv[pad:-pad, pad:-pad])
        out = np.stack(chans, axis=2)
    if quantize_uint8:
        return np.clip(np.round(out), 0, 255).astype(np.uint8)
    return out


def _wiener_2d(channel: np.ndarray, kernel: np.ndarray, k: float) -> np.ndarray:
    pad_y, pad_x = kernel.shape[0] * 2, kernel.shape[1] * 2
    padded = np.pad(channel, ((pad_y, pad_y), (pad_x, pad_x)), mode="edge")
    ph, pw = padded.shape

    psf_pad = np.zeros((ph, pw), dtype=np.float64)
    kh, kw = kernel.shape
    psf_pad[:kh, :kw] = kernel
    psf_pad = np.roll(psf_pad, shift=(-(kh // 2), -(kw // 2)), axis=(0, 1))

    H = np.fft.rfft2(psf_pad)
    Y = np.fft.rfft2(padded)
    H_conj = np.conj(H)
    denom = (H.real ** 2 + H.imag ** 2) + float(k)
    X_hat = (H_conj / denom) * Y
    rec = np.fft.irfft2(X_hat, s=(ph, pw))
    return rec[pad_y : pad_y + channel.shape[0], pad_x : pad_x + channel.shape[1]]


def wiener_deconvolve(
    blurred: np.ndarray,
    kernel: np.ndarray,
    k: float = 0.005,
    quantize_uint8: bool = True,
) -> np.ndarray:
    """Invert linear convolution via regularized 2D Fourier Wiener filtering."""
    f = blurred.astype(np.float64)
    if f.ndim == 2:
        out = _wiener_2d(f, kernel, k)
    else:
        out = np.stack([_wiener_2d(f[:, :, c], kernel, k) for c in range(f.shape[2])], axis=2)
    if quantize_uint8:
        return np.clip(np.round(out), 0, 255).astype(np.uint8)
    return out


def _rl_2d(channel: np.ndarray, kernel: np.ndarray, iterations: int) -> np.ndarray:
    pad_y, pad_x = kernel.shape[0] * 2, kernel.shape[1] * 2
    obs = np.pad(np.clip(channel / 255.0, 1e-4, 1.0), ((pad_y, pad_y), (pad_x, pad_x)), mode="edge")
    psf_flip = kernel[::-1, ::-1]
    est = obs.copy()
    for _ in range(iterations):
        conv_est = np.maximum(fftconvolve(est, kernel, mode="same"), 1e-6)
        rel_blur = obs / conv_est
        est = est * fftconvolve(rel_blur, psf_flip, mode="same")
        est = np.clip(est, 1e-5, 1.2)
    unpadded = est[pad_y : pad_y + channel.shape[0], pad_x : pad_x + channel.shape[1]] * 255.0
    return np.clip(unpadded, 0.0, 255.0)


def richardson_lucy(
    blurred: np.ndarray,
    kernel: np.ndarray,
    iterations: int = 25,
    quantize_uint8: bool = True,
) -> np.ndarray:
    """Invert linear blur using iterative Richardson-Lucy deconvolution."""
    f = blurred.astype(np.float64)
    if f.ndim == 2:
        out = _rl_2d(f, kernel, iterations)
    else:
        out = np.stack([_rl_2d(f[:, :, c], kernel, iterations) for c in range(f.shape[2])], axis=2)
    if quantize_uint8:
        return np.clip(np.round(out), 0, 255).astype(np.uint8)
    return out


_BLUR_PATCH_CACHE: dict[tuple, tuple] = {}


def _get_blurred_glyph_patches(
    h: int,
    w: int,
    sigma: float,
    charset: str,
    font_size: int,
    pad: int,
    font_path: str,
    n_chars: int,
):
    key = (h, w, round(float(sigma), 4), charset, font_size, pad, font_path, n_chars)
    if key in _BLUR_PATCH_CACHE:
        return _BLUR_PATCH_CACHE[key]

    font, adv, _, y_off = get_mono_metrics(font_size=font_size, font_path=font_path, charset=charset)
    margin = max(8, int(math.ceil(4.0 * sigma)) + 4)

    pos_slices: list[tuple[int, int]] = []
    pos_patches: list[list[np.ndarray]] = []
    pos_mean_patches: list[np.ndarray] = []

    for pos in range(n_chars):
        x_char = pad + pos * adv
        x0 = max(0, int(math.floor(x_char - margin)))
        x1 = min(w, int(math.ceil(x_char + adv + margin)))
        pos_slices.append((x0, x1))

        patches_for_pos: list[np.ndarray] = []
        acc = np.zeros((h, x1 - x0), dtype=np.float64)
        for ch in charset:
            im = Image.new("L", (x1 - x0, h), 255)
            draw = ImageDraw.Draw(im)
            draw.text((x_char - x0, pad + y_off), ch, font=font, fill=0)
            ink_ch = (255.0 - np.asarray(im, dtype=np.float64)) / 255.0
            blurred_ch = gaussian_filter(ink_ch, sigma=sigma, mode="constant", cval=0.0, truncate=4.0)
            patches_for_pos.append(blurred_ch)
            acc += blurred_ch
        pos_patches.append(patches_for_pos)
        pos_mean_patches.append(acc / len(charset))

    bundle = (adv, pos_slices, pos_patches, pos_mean_patches)
    _BLUR_PATCH_CACHE[key] = bundle
    return bundle


def decode_blurred_text_beam(
    blurred_strip: np.ndarray,
    sigma: float,
    charset: str = DEFAULT_CHARSET,
    font_size: int = 36,
    pad: int = 24,
    font_path: str = MONO_FONT,
    beam_width: int = 16,
    n_chars: int | None = None,
) -> tuple[str, list[tuple[str, float]], float]:
    """Exploit exact linearity of Gaussian blur via precomputed blurred-glyph beam search.

    Returns (best_string, top_k_candidates_with_mse, best_mse).
    """
    ink_obs = np.clip((255.0 - to_gray_float(blurred_strip)) / 255.0, 0.0, 1.0)
    h, w = ink_obs.shape

    _, adv, _, _ = get_mono_metrics(font_size=font_size, font_path=font_path, charset=charset)
    if n_chars is None:
        n_chars = max(1, int(round((w - 2 * pad - 0.4) / adv)))

    adv, pos_slices, pos_patches, pos_mean_patches = _get_blurred_glyph_patches(
        h, w, sigma, charset, font_size, pad, font_path, n_chars
    )

    # Beam search state: (mse_score, string, current_full_canvas)
    beam: list[tuple[float, str, np.ndarray]] = [(0.0, "", np.zeros((h, w), dtype=np.float64))]

    for pos in range(n_chars):
        x0, x1 = pos_slices[pos]
        # Evaluate up to the start of the next character's core body (with future mean lookahead!)
        if pos == n_chars - 1:
            eval_end = w
        else:
            eval_end = min(w, int(math.ceil(pad + (pos + 1) * adv + 0.5 * adv)))

        # Build lookahead tail from expected future glyphs so overlap at high sigma has zero bias
        future_tail = np.zeros((h, eval_end), dtype=np.float64)
        for f_pos in range(pos + 1, min(n_chars, pos + 3)):
            fx0, fx1 = pos_slices[f_pos]
            if fx0 < eval_end:
                clip_x1 = min(fx1, eval_end)
                future_tail[:, fx0:clip_x1] += pos_mean_patches[f_pos][:, : clip_x1 - fx0]

        next_beam: list[tuple[float, str, np.ndarray]] = []
        patches = pos_patches[pos]

        for _, prefix, canvas in beam:
            # Base slice up to eval_end + future lookahead
            base_eval = canvas[:, :eval_end] + future_tail
            obs_eval = ink_obs[:, :eval_end]
            for c_idx, ch in enumerate(charset):
                patch = patches[c_idx]
                p_clip_end = min(x1, eval_end)
                if p_clip_end > x0:
                    diff = base_eval.copy()
                    diff[:, x0:p_clip_end] += patch[:, : p_clip_end - x0]
                    diff -= obs_eval
                else:
                    diff = base_eval - obs_eval
                mse = float(np.mean(diff * diff))
                next_beam.append((mse, prefix + ch, (prefix, canvas, c_idx)))  # defer canvas copy

        next_beam.sort(key=lambda item: item[0])
        top = next_beam[:beam_width]
        rebuilt: list[tuple[float, str, np.ndarray]] = []
        for mse, cand_str, meta in top:
            _, prev_canvas, c_idx = meta  # type: ignore[misc]
            new_canvas = prev_canvas.copy()
            new_canvas[:, x0:x1] += patches[c_idx]
            rebuilt.append((mse, cand_str, new_canvas))
        beam = rebuilt

    candidates = [(s, float(m)) for m, s, _ in beam]
    best_str, best_mse = candidates[0]
    return best_str, candidates, best_mse
