"""Reproducible quantitative benchmark runner & publication figure generator for Track 01."""

from __future__ import annotations

import importlib.util
import json
import math
import random
import sys
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

BENCH_DIR = Path(__file__).resolve().parent
TRACK_DIR = BENCH_DIR.parent
FIG_DIR = TRACK_DIR / "paper" / "figures"
LAB1_DIR = TRACK_DIR / "01-blur-pixelation-swirl"
LAB2_DIR = TRACK_DIR / "02-blackbox-pdf-highlighter"
LAB3_DIR = TRACK_DIR / "03-acropalypse-png-crop"

for d in (LAB1_DIR, LAB2_DIR, LAB3_DIR):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


common = _load("common", LAB1_DIR / "common.py")
swirl_lab = _load("swirl_lab", LAB1_DIR / "swirl_lab.py")
blur_lab = _load("blur_lab", LAB1_DIR / "blur_lab.py")
depix_lab = _load("depix_lab", LAB1_DIR / "depix_lab.py")
pdf_overlay = _load("pdf_overlay", LAB2_DIR / "pdf_overlay.py")
highlighter = _load("highlighter", LAB2_DIR / "highlighter.py")
font_width_oracle = _load("font_width_oracle", LAB2_DIR / "font_width_oracle.py")
buggy_cropper = _load("buggy_cropper", LAB3_DIR / "buggy_cropper.py")
acropalypse_recover = _load("acropalypse_recover", LAB3_DIR / "acropalypse_recover.py")


plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
})


def bench_swirl() -> list[dict]:
    print("[1/6] Benchmarking Swirl inversion...")
    card = common.render_document_card()
    rows = []
    for s in [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0]:
        swirled = swirl_lab.apply_swirl(card, strength=s)
        exact = swirl_lab.invert_swirl(swirled, strength=s)
        est_s, blind = swirl_lab.blind_estimate_swirl(swirled)
        rows.append({
            "strength": s,
            "est_strength": round(est_s, 3),
            "param_error": round(abs(est_s - s), 3),
            "distorted_psnr": round(common.psnr(card, swirled), 2),
            "distorted_ssim": round(common.ssim_gray(card, swirled), 4),
            "exact_psnr": round(common.psnr(card, exact), 2),
            "exact_ssim": round(common.ssim_gray(card, exact), 4),
            "blind_psnr": round(common.psnr(card, blind), 2),
            "blind_ssim": round(common.ssim_gray(card, blind), 4),
        })
    return rows


def bench_gaussian_blur() -> list[dict]:
    print("[2/6] Benchmarking Gaussian blur deconvolution & known-font beam...")
    rng = random.Random(42)
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789-"
    tokens = ["".join(rng.choice(alphabet) for _ in range(8)) for _ in range(10)]
    sigmas = [1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 7.0]
    rows = []
    for sigma in sigmas:
        kernel = blur_lab.gaussian_kernel_2d(sigma=sigma)
        blur_psnrs, wiener_psnrs, rl_psnrs, accs = [], [], [], []
        exact_hits = 0
        for tok in tokens:
            strip = common.render_token_strip(tok, font_size=36, pad=24)
            blurred = blur_lab.apply_gaussian_blur(strip, sigma=sigma)
            wiener = blur_lab.wiener_deconvolve(blurred, kernel, k=0.008)
            rl = blur_lab.richardson_lucy(blurred, kernel, iterations=25)
            pred, _, _ = blur_lab.decode_blurred_text_beam(blurred, sigma=sigma, beam_width=12)

            blur_psnrs.append(common.psnr(strip, blurred))
            wiener_psnrs.append(common.psnr(strip, wiener))
            rl_psnrs.append(common.psnr(strip, rl))
            accs.append(common.char_accuracy(tok, pred))
            if pred == tok:
                exact_hits += 1

        rows.append({
            "sigma": sigma,
            "mean_blurred_psnr": round(float(np.mean(blur_psnrs)), 2),
            "mean_wiener_psnr": round(float(np.mean(wiener_psnrs)), 2),
            "mean_rl_psnr": round(float(np.mean(rl_psnrs)), 2),
            "beam_char_acc": round(float(np.mean(accs)) * 100.0, 2),
            "beam_exact_token_pct": round(exact_hits / len(tokens) * 100.0, 1),
        })
    return rows


def bench_pixelation() -> list[dict]:
    print("[3/6] Benchmarking Depix mosaic pixelation solver...")
    rng = random.Random(99)
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789-"
    tokens = ["".join(rng.choice(alphabet) for _ in range(8)) for _ in range(10)]
    block_sizes = [4, 6, 8, 10, 12, 14, 16]
    rows = []
    for b in block_sizes:
        accs = []
        exact_hits = 0
        pix_psnrs = []
        grid_hits = 0
        for idx, tok in enumerate(tokens):
            ox = (idx * 3) % b
            oy = (idx * 5) % b
            strip = common.render_token_strip(tok, font_size=36, pad=24)
            pix = depix_lab.apply_pixelation(strip, block_size=b, offset_x=ox, offset_y=oy)
            det_b, det_ox, det_oy = depix_lab.detect_pixel_grid(pix)
            if det_b == b:
                grid_hits += 1
            pred, _, _ = depix_lab.decode_pixelated_text_beam(pix, beam_width=24)
            pix_psnrs.append(common.psnr(strip, pix))
            accs.append(common.char_accuracy(tok, pred))
            if pred == tok:
                exact_hits += 1

        rows.append({
            "block_size": b,
            "mean_pixelated_psnr": round(float(np.mean(pix_psnrs)), 2),
            "grid_detect_pct": round(grid_hits / len(tokens) * 100.0, 1),
            "beam_char_acc": round(float(np.mean(accs)) * 100.0, 2),
            "beam_exact_token_pct": round(exact_hits / len(tokens) * 100.0, 1),
        })
    return rows


def bench_highlighter() -> list[dict]:
    print("[4/6] Benchmarking Alpha Highlighter 8-bit quantization cliff...")
    ref, bbox = highlighter.render_highlighter_fixture()
    alphas = [0.70, 0.80, 0.90, 0.95, 0.97, 0.98, 0.99, 0.995, 0.997, 0.998, 1.00]
    rows = []
    for a in alphas:
        masked = highlighter.apply_alpha_highlighter(ref, bbox, alpha=a)
        _, info = highlighter.recover_alpha_highlighter(masked, bbox=bbox, ref_arr=ref)
        rows.append({
            "alpha": a,
            "delta_levels": info["delta_levels"],
            "recoverable": info["recoverable"],
            "binary_accuracy_pct": round((info["binary_accuracy"] or 0.0) * 100.0, 2),
        })
    return rows


def bench_font_width() -> dict:
    print("[5/6] Benchmarking Flattened Black-Box Width Oracle...")
    directory = font_width_oracle.build_synthetic_directory(n=500, seed=42)
    rng = random.Random(77)
    sample_targets = rng.sample(directory, 25)

    tolerance_rows = []
    for tol in [0.0, 1.0, 2.0, 3.0]:
        tight_counts, tight_ent, red_pcts = [], [], []
        safe_counts, safe_ent = [], []
        for t in sample_targets:
            img_t, _ = font_width_oracle.render_redacted_memo(t, mode="tight_box", font_size=22)
            res_t = font_width_oracle.crack_blackbox_width(img_t, directory, font_size=22, tolerance_px=tol)
            tight_counts.append(res_t["matching_count"])
            tight_ent.append(res_t["remaining_entropy_bits"])
            red_pcts.append(res_t["reduction_pct"])

            img_s, _ = font_width_oracle.render_redacted_memo(t, mode="safe_fixed", font_size=22)
            res_s = font_width_oracle.crack_blackbox_width(img_s, directory, font_size=22, tolerance_px=tol)
            safe_counts.append(res_s["matching_count"])
            safe_ent.append(res_s["remaining_entropy_bits"])

        tolerance_rows.append({
            "tolerance_px": tol,
            "tight_median_matches": float(np.median(tight_counts)),
            "tight_mean_matches": round(float(np.mean(tight_counts)), 2),
            "tight_mean_reduction_pct": round(float(np.mean(red_pcts)), 2),
            "tight_mean_remaining_bits": round(float(np.mean(tight_ent)), 3),
            "tight_mean_leaked_bits": round(math.log2(500) - float(np.mean(tight_ent)), 3),
            "safe_mean_matches": float(np.mean(safe_counts)),
            "safe_mean_remaining_bits": round(float(np.mean(safe_ent)), 3),
            "safe_mean_leaked_bits": 0.0,
        })

    fontsize_rows = []
    for fs in [14, 18, 22, 28]:
        counts, ents = [], []
        for t in sample_targets[:15]:
            img_t, _ = font_width_oracle.render_redacted_memo(t, mode="tight_box", font_size=fs)
            res_t = font_width_oracle.crack_blackbox_width(img_t, directory, font_size=fs, tolerance_px=1.0)
            counts.append(res_t["matching_count"])
            ents.append(res_t["remaining_entropy_bits"])
        fontsize_rows.append({
            "font_size": fs,
            "mean_matches": round(float(np.mean(counts)), 2),
            "mean_reduction_pct": round((1.0 - float(np.mean(counts)) / 500.0) * 100.0, 2),
            "mean_leaked_bits": round(math.log2(500) - float(np.mean(ents)), 3),
        })

    return {
        "directory_size": len(directory),
        "initial_entropy_bits": round(math.log2(len(directory)), 3),
        "by_tolerance": tolerance_rows,
        "by_font_size": fontsize_rows,
    }


def bench_acropalypse() -> list[dict]:
    print("[6/6] Benchmarking aCropalypse PNG recovery across crop ratios...")
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        orig_im = buggy_cropper.generate_synthetic_screenshot(secret_code="TOKEN-9F4A-77C2", width=640, height=480)
        orig_bytes = buggy_cropper.save_png_bytes(orig_im, idat_chunk_size=32768)
        orig_path = tmp_path / "orig.png"
        orig_path.write_bytes(orig_bytes)
        orig_arr = np.asarray(orig_im, dtype=np.uint8)

        for ratio in [0.15, 0.25, 0.35, 0.50, 0.65, 0.80]:
            crop_h = max(32, int(round(480 * ratio)))
            vuln_path = tmp_path / f"crop_{crop_h}.png"
            c_stats = buggy_cropper.vulnerable_inplace_crop(orig_path, vuln_path, crop_box=(0, 0, 640, crop_h))
            vuln_bytes = vuln_path.read_bytes()
            try:
                rec_arr, r_stats = acropalypse_recover.recover_acropalypse(vuln_bytes, orig_width=640, orig_height=480)
                srow = min(479, r_stats["start_recovered_row"] + 2)
                mae = float(np.mean(np.abs(orig_arr[srow:].astype(np.float64) - rec_arr[srow:].astype(np.float64))))
                rec_rows = r_stats["recovered_rows"]
                rec_pct = r_stats["recovery_pct"]
            except RuntimeError:
                rec_rows = 0
                rec_pct = 0.0
                mae = None
            rows.append({
                "crop_ratio_pct": round(ratio * 100.0, 1),
                "crop_height_px": crop_h,
                "orig_bytes": c_stats["orig_bytes"],
                "cropped_bytes": c_stats["cropped_bytes"],
                "trailing_bytes": c_stats["trailing_bytes"],
                "recovered_rows": rec_rows,
                "recovery_pct": rec_pct,
                "bottom_mae": round(mae, 3) if mae is not None else None,
            })
    return rows


def generate_figures(results: dict) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    print("Generating 5 publication-grade figures in paper/figures/...")

    # ---- Figure 1: Visual Before / "Redacted" / Reversed Showcase ----
    fig, axes = plt.subplots(6, 3, figsize=(11.5, 14.5))
    col_titles = ["Original Synthetic Input", "Naive 'Redacted' Output", "Reversed / Recovered"]
    for c, title in enumerate(col_titles):
        axes[0, c].set_title(title, fontsize=11, fontweight="bold", pad=8)

    # Row 0: Swirl
    card = common.render_document_card()
    swirled = swirl_lab.apply_swirl(card, strength=2.8)
    est_s, unswirled = swirl_lab.blind_estimate_swirl(swirled)
    row_imgs = [(card, swirled, unswirled, f"Swirl (θ=2.8→{est_s:.2f})")]

    # Row 1: Gaussian Blur
    tok = "KEY-8492-A7"
    strip = common.render_token_strip(tok, font_size=36, pad=24)
    blurred = blur_lab.apply_gaussian_blur(strip, sigma=4.0)
    pred_b, _, _ = blur_lab.decode_blurred_text_beam(blurred, sigma=4.0)
    rec_b_vis = common.render_token_strip(pred_b, font_size=36, pad=24)
    row_imgs.append((strip, blurred, rec_b_vis, f"Blur σ=4.0 → '{pred_b}'"))

    # Row 2: Mosaic Pixelation
    pix = depix_lab.apply_pixelation(strip, block_size=8, offset_x=3, offset_y=2)
    pred_p, _, _ = depix_lab.decode_pixelated_text_beam(pix)
    rec_p_vis = common.render_token_strip(pred_p, font_size=36, pad=24)
    row_imgs.append((strip, pix, rec_p_vis, f"Depix b=8 → '{pred_p}'"))

    # Row 3: 98% Alpha Highlighter
    href, hbox = highlighter.render_highlighter_fixture()
    hmask = highlighter.apply_alpha_highlighter(href, hbox, alpha=0.98)
    hrec, hinfo = highlighter.recover_alpha_highlighter(hmask, bbox=hbox, ref_arr=href)
    row_imgs.append((href, hmask, hrec, f"Highlighter 98% (Δ={hinfo['delta_levels']})"))

    # Row 4: Flattened Black-Box Width Oracle
    directory = font_width_oracle.build_synthetic_directory(n=500, seed=42)
    target = "Victor Delgado"
    tight_box_img, _ = font_width_oracle.render_redacted_memo(target, mode="tight_box", font_size=22)
    w_res = font_width_oracle.crack_blackbox_width(tight_box_img, directory, font_size=22, tolerance_px=0.0)
    # Visualize oracle match overlay on 3rd column
    oracle_vis = Image.new("RGB", (tight_box_img.shape[1], tight_box_img.shape[0]), (248, 250, 252))
    from PIL import ImageDraw, ImageFont
    odraw = ImageDraw.Draw(oracle_vis)
    ofont = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 17)
    odraw.text((16, 14), f"Gap={w_res['observed_anchor_gap_px']:.0f}px -> {w_res['matching_count']}/500 ({w_res['reduction_pct']}% cut)", font=ofont, fill=(180, 30, 30))
    odraw.text((16, 46), "Top matches: " + ", ".join(w_res["matches"][:3]), font=ofont, fill=(15, 23, 42))
    row_imgs.append((tight_box_img, tight_box_img, np.asarray(oracle_vis, dtype=np.uint8), "Black-Box Width Oracle"))

    # Row 5: aCropalypse
    with tempfile.TemporaryDirectory() as tmp:
        tp = Path(tmp)
        ac_orig = buggy_cropper.generate_synthetic_screenshot(secret_code="TOKEN-9F4A-77C2", width=640, height=480)
        op = tp / "o.png"
        vp = tp / "v.png"
        op.write_bytes(buggy_cropper.save_png_bytes(ac_orig, idat_chunk_size=32768))
        buggy_cropper.vulnerable_inplace_crop(op, vp, crop_box=(0, 0, 640, 200))
        ac_crop = np.asarray(Image.open(vp).convert("RGB"), dtype=np.uint8)
        ac_rec, ac_stats = acropalypse_recover.recover_acropalypse(vp.read_bytes(), orig_width=640, orig_height=480)
        row_imgs.append((np.asarray(ac_orig, dtype=np.uint8), ac_crop, ac_rec, f"aCropalypse ({ac_stats['recovery_pct']}%)"))

    for r, (im0, im1, im2, label) in enumerate(row_imgs):
        axes[r, 0].set_ylabel(label, fontsize=9.5, fontweight="bold", rotation=90, labelpad=8)
        for c, im in enumerate((im0, im1, im2)):
            axes[r, c].imshow(im)
            axes[r, c].set_xticks([])
            axes[r, c].set_yticks([])
            for sp in axes[r, c].spines.values():
                sp.set_visible(True)
                sp.set_color("#cbd5e1")
                sp.set_linewidth(0.8)

    fig.suptitle("Track 01 Visual Redaction Attacks: Original vs. Naive Redaction vs. Reversed", fontsize=13, fontweight="bold", y=0.995)
    fig.tight_layout(rect=[0, 0, 1, 0.985])
    fig.savefig(FIG_DIR / "fig1_visual_showcase.png", dpi=260)
    plt.close(fig)

    # ---- Figure 2: Blur & Pixelation Curves ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.3))
    b_rows = results["gaussian_blur"]
    sigmas = [r["sigma"] for r in b_rows]
    ax1.plot(sigmas, [r["mean_blurred_psnr"] for r in b_rows], "o--", color="#64748b", label="Blurred Input PSNR (dB)")
    ax1.plot(sigmas, [r["mean_wiener_psnr"] for r in b_rows], "s-", color="#0284c7", label="Wiener Deconv PSNR (dB)")
    ax1.plot(sigmas, [r["mean_rl_psnr"] for r in b_rows], "^-", color="#0f766e", label="Richardson–Lucy PSNR (dB)")
    ax1.set_xlabel("Gaussian Blur Radius σ (px)")
    ax1.set_ylabel("PSNR (dB)")
    ax1.set_title("(a) Gaussian Blur Deconvolution & Beam Decoding")
    ax1b = ax1.twinx()
    ax1b.spines["top"].set_visible(False)
    ax1b.plot(sigmas, [r["beam_char_acc"] for r in b_rows], "D-", color="#dc2626", linewidth=2.2, label="Beam Char Acc (%)")
    ax1b.set_ylabel("Known-Font Beam Accuracy (%)", color="#dc2626")
    ax1b.set_ylim(-5, 108)
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax1b.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="lower left", fontsize=8)

    p_rows = results["pixelation"]
    bs = [r["block_size"] for r in p_rows]
    ax2.plot(bs, [r["beam_char_acc"] for r in p_rows], "o-", color="#dc2626", linewidth=2.2, label="Char Accuracy (%)")
    ax2.plot(bs, [r["beam_exact_token_pct"] for r in p_rows], "s--", color="#ea580c", linewidth=2.0, label="Exact 8-Char Token (%)")
    ax2.plot(bs, [r["grid_detect_pct"] for r in p_rows], "^:", color="#0284c7", linewidth=1.8, label="Blind Grid Detection (%)")
    ax2.set_xlabel("Mosaic Block Size b (px)")
    ax2.set_ylabel("Recovery / Detection Rate (%)")
    ax2.set_ylim(-5, 108)
    ax2.set_title("(b) Depix Mosaic Pixelation Block-Matching Solver")
    ax2.legend(loc="lower left", fontsize=8.5)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig2_blur_pixel_curves.png", dpi=300)
    plt.close(fig)

    # ---- Figure 3: Alpha Highlighter Quantization Cliff ----
    h_rows = results["highlighter"]
    alphas = [r["alpha"] * 100.0 for r in h_rows]
    deltas = [r["delta_levels"] for r in h_rows]
    accs = [r["binary_accuracy_pct"] for r in h_rows]

    fig, ax1 = plt.subplots(figsize=(7.6, 4.2))
    ax1.plot(alphas, deltas, "o-", color="#0284c7", linewidth=2.2, label="Residual 8-bit Δ (levels)")
    ax1.set_xlabel("Highlighter Opacity α (%)")
    ax1.set_ylabel("Surviving 8-bit Luminance Levels (Δ)", color="#0284c7")
    ax1.axvline(99.8, color="#dc2626", linestyle="--", linewidth=1.4)
    ax1.annotate(
        "8-bit Quantization Cliff\n(α ≥ 99.8% → Δ = 0)",
        xy=(99.8, 1),
        xytext=(87.0, 26),
        arrowprops=dict(arrowstyle="->", color="#dc2626"),
        fontsize=9,
        color="#991b1b",
        fontweight="bold",
    )

    ax2 = ax1.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.plot(alphas, accs, "s--", color="#0f766e", linewidth=2.0, label="Recovered Text Match (%)")
    ax2.set_ylabel("Otsu Binary Text Recovery (%)", color="#0f766e")
    ax2.set_ylim(-5, 108)
    ax1.set_title("8-Bit Highlighter Contrast Leakage Across Opacity α")
    l1, lb1 = ax1.get_legend_handles_labels()
    l2, lb2 = ax2.get_legend_handles_labels()
    ax1.legend(l1 + l2, lb1 + lb2, loc="center left", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig3_highlighter_cliff.png", dpi=300)
    plt.close(fig)

    # ---- Figure 4: Font Width Oracle Entropy Leakage ----
    w_rows = results["font_width"]["by_tolerance"]
    tols = [f"±{int(r['tolerance_px'])} px" for r in w_rows]
    x = np.arange(len(tols))
    width = 0.35

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.2))
    ax1.bar(x - width / 2, [r["tight_mean_remaining_bits"] for r in w_rows], width, color="#dc2626", label="Tight Black Box (Vulnerable)")
    ax1.bar(x + width / 2, [r["safe_mean_remaining_bits"] for r in w_rows], width, color="#0f766e", label="Fixed-Width Bar (Safe)")
    ax1.axhline(results["font_width"]["initial_entropy_bits"], color="#475569", linestyle=":", label="Initial Entropy (log2 500 = 8.97)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(tols)
    ax1.set_ylabel("Remaining Candidate Entropy (bits)")
    ax1.set_ylim(0, 10.2)
    ax1.set_title("(a) Entropy Remaining vs. Measurement Tolerance")
    ax1.legend(loc="lower right", fontsize=8)

    ax2.bar(x - width / 2, [r["tight_mean_matches"] for r in w_rows], width, color="#ea580c", label="Tight Box Mean Matches")
    ax2.bar(x + width / 2, [r["safe_mean_matches"] for r in w_rows], width, color="#0f766e", label="Fixed-Width Matches (500)")
    ax2.set_yscale("log")
    ax2.set_ylim(5, 1600)
    ax2.set_xticks(x)
    ax2.set_xticklabels(tols)
    ax2.set_ylabel("Feasible Candidates Out of 500 (log)")
    ax2.set_title("(b) Candidate Set Collapse (N=500 Directory)")
    ax2.legend(loc="upper left", fontsize=8)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig4_font_width_entropy.png", dpi=300)
    plt.close(fig)

    # ---- Figure 5: aCropalypse Recovery Curve ----
    a_rows = results["acropalypse"]
    crop_pcts = [r["crop_ratio_pct"] for r in a_rows]
    rec_pcts = [r["recovery_pct"] for r in a_rows]
    trailing_kb = [r["trailing_bytes"] / 1024.0 for r in a_rows]

    fig, ax1 = plt.subplots(figsize=(7.6, 4.2))
    ax1.plot(crop_pcts, rec_pcts, "o-", color="#dc2626", linewidth=2.3, label="Scanlines Recovered (%)")
    ax1.set_xlabel("Kept Crop Height (% of Original 480px Image)")
    ax1.set_ylabel("Recovered Image Rows (%)", color="#dc2626")
    ax1.set_ylim(0, 100)

    ax2 = ax1.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.bar(crop_pcts, trailing_kb, width=6.5, alpha=0.25, color="#0284c7", label="Leaked Trailing Bytes (KiB)")
    ax2.set_ylabel("Trailing Bytes After IEND (KiB)", color="#0284c7")
    ax1.set_title("aCropalypse (CVE-2023-21036): Recovery vs. Crop Ratio")
    l1, lb1 = ax1.get_legend_handles_labels()
    l2, lb2 = ax2.get_legend_handles_labels()
    ax1.legend(l1 + l2, lb1 + lb2, loc="upper right", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig5_acropalypse_recovery.png", dpi=300)
    plt.close(fig)


def main() -> None:
    results = {
        "swirl": bench_swirl(),
        "gaussian_blur": bench_gaussian_blur(),
        "pixelation": bench_pixelation(),
        "highlighter": bench_highlighter(),
        "font_width": bench_font_width(),
        "acropalypse": bench_acropalypse(),
    }
    out_json = BENCH_DIR / "results.json"
    out_json.write_text(json.dumps(results, indent=2))
    generate_figures(results)
    print(f"Done! Wrote {out_json} and 5 figures to {FIG_DIR}.")


if __name__ == "__main__":
    main()
