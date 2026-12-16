"""Orchestrator for Track 01 Real-World Ecosystem Benchmarks (Pillars 1-4) and Figures 6-8."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

AUDIT_DIR = Path(__file__).resolve().parent
TRACK_DIR = AUDIT_DIR.parent
BENCH_DIR = TRACK_DIR / "benchmarks"
FIG_DIR = TRACK_DIR / "paper" / "figures"

if str(AUDIT_DIR) not in sys.path:
    sys.path.insert(0, str(AUDIT_DIR))

import compression_study  # type: ignore[import-not-found]
import multifont_corpus  # type: ignore[import-not-found]
import oss_source_audit  # type: ignore[import-not-found]
import real_tools_harness  # type: ignore[import-not-found]

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
})


def generate_realworld_figures(res: dict[str, Any]) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    oss = res["pillar2_oss_source"]
    tools = res["pillar1_live_tools"]
    comp = res["pillar3_compression"]
    mf = res["pillar4_multifont"]

    # ---- Figure 6: Real-World OSS Algorithm Attacks & GIMP Gamma Cure vs Live PDF Pipeline Leaks ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.5))

    # Panel (a): Pixelation & Blur attacks on real upstream operators vs Flameshot safe positive control
    sh_10 = next(r for r in oss["sharex_pixelate_attack"] if r["pixel_size"] == 10)
    sh_8 = next(r for r in oss["sharex_pixelate_attack"] if r["pixel_size"] == 8)
    ks_10 = next(r for r in oss["ksnip_iir_blur_attack"] if r["obfuscate_factor"] == 10)
    ks_6 = next(r for r in oss["ksnip_iir_blur_attack"] if r["obfuscate_factor"] == 6)
    im_pix = tools["imagemagick"]["pixelate_scale"]["block_8"]
    im_blr = tools["imagemagick"]["blur"]["sigma_3.0"]
    gp_pix = tools["gimp"]["pixelize_8px"]
    fl_safe = oss["flameshot_safe_control"]

    labels_a = [
        "ImageMagick\nScale (b=8)",
        "ImageMagick\nBlur (σ=3)",
        "GIMP Pixelize\n(Naive sRGB)",
        "GIMP Pixelize\n(Linear-Light)",
        "GIMP Gauss\n(9px)",
        "ShareX Pix\n(Default b=10)",
        "ksnip IIR Blur\n(Default f=10)",
        "Flameshot\n(Default Safe)",
    ]
    # Use clean single paired/representative series for exact default vs tuned where appropriate
    vals_char = [
        im_pix["char_acc_pct"],
        im_blr["char_acc_pct"],
        gp_pix["naive_srgb_char_acc_pct"],
        gp_pix["linear_light_char_acc_pct"],
        tools["gimp"]["gauss_9px"]["char_acc_pct"],
        sh_10["char_acc_pct"],
        ks_10["char_acc_pct"],
        fl_safe["char_acc_pct"],
    ]
    colors_a = [
        "#dc2626", "#dc2626", "#ea580c", "#b91c1c", "#dc2626",
        "#dc2626" if sh_10["char_acc_pct"] >= 50 else "#ea580c",
        "#dc2626" if ks_10["char_acc_pct"] >= 50 else "#ea580c",
        "#0f766e",
    ]
    y_pos = np.arange(len(labels_a))
    bars = ax1.barh(y_pos, vals_char, color=colors_a, height=0.62)
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(labels_a, fontsize=8.5)
    ax1.invert_yaxis()
    ax1.set_xlim(0, 114)
    ax1.set_xlabel("Recovered Character Accuracy (%)")
    ax1.set_title("(a) Real Tool & Upstream OSS Filter Attack vs. Safe Control")
    for bar, v in zip(bars, vals_char):
        ax1.text(min(v + 1.8, 102), bar.get_y() + bar.get_height() / 2, f"{v:.1f}%", va="center", fontsize=8.2, fontweight="bold")

    # Panel (b): Upstream sweep curves for ShareX Pixelate (b=6..12) and ksnip IIR Blur (f=4..12)
    sh_x = [r["pixel_size"] for r in oss["sharex_pixelate_attack"]]
    sh_y = [r["char_acc_pct"] for r in oss["sharex_pixelate_attack"]]
    ks_x = [r["obfuscate_factor"] for r in oss["ksnip_iir_blur_attack"]]
    ks_y = [r["char_acc_pct"] for r in oss["ksnip_iir_blur_attack"]]
    ax2.plot(sh_x, sh_y, "o-", color="#dc2626", linewidth=2.2, label="ShareX PixelateAnnotation (Linear/Nearest, b=pixelSize)")
    ax2.plot(ks_x, ks_y, "s--", color="#0284c7", linewidth=2.2, label="ksnip ImageBlurrer (4-pass IIR EMA, f=factor)")
    ax2.axhline(fl_safe["char_acc_pct"], color="#0f766e", linestyle=":", linewidth=2.0, label=f"Flameshot Default Outer-Fringe Safe ({fl_safe['char_acc_pct']:.1f}% chance)")
    ax2.axvline(10, color="#64748b", linestyle="-.", linewidth=1.2)
    ax2.annotate("Upstream Default\n(Amount / factor = 10)", xy=(10, 15), xytext=(10.25, 32), fontsize=8.2, color="#334155")
    ax2.set_xlabel("Tool Obfuscation Parameter (pixelSize / obfuscateFactor)")
    ax2.set_ylabel("Known-Font Beam Char Accuracy (%)")
    ax2.set_ylim(-5, 108)
    ax2.set_xlim(3.5, 12.6)
    ax2.set_title("(b) Upstream Default & Parameter Sweep Recovery")
    ax2.legend(loc="lower left", fontsize=8)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig6_realworld_tool_matrix.png", dpi=300)
    plt.close(fig)

    # ---- Figure 7: Lossy JPEG & WebP Compression Resilience Heatmaps & Curves ----
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(13.8, 4.4))

    hl_rows = comp["highlighter_matrix"]
    alphas = sorted(set(r["alpha_pct"] for r in hl_rows))
    codec_keys = [c["key"] for c in comp["codecs"]]
    codec_labels = [c["label"] for c in comp["codecs"]]
    mat = np.zeros((len(alphas), len(codec_keys)), dtype=np.float64)
    for r in hl_rows:
        i = alphas.index(r["alpha_pct"])
        j = codec_keys.index(r["codec"])
        mat[i, j] = r["ink_f1_pct"]

    im = ax1.imshow(mat, aspect="auto", cmap="RdYlGn", vmin=0, vmax=100)
    ax1.set_xticks(np.arange(len(codec_labels)))
    ax1.set_xticklabels([lbl.replace(" ", "\n") for lbl in codec_labels], fontsize=7.0)
    ax1.set_yticks(np.arange(len(alphas)))
    ax1.set_yticklabels([f"{a:g}%" for a in alphas], fontsize=8)
    ax1.set_ylabel("Highlighter Opacity α (%)")
    ax1.set_title("(a) Highlighter Ink F1 (%) Across Codecs")
    ax1.grid(False)
    for i in range(len(alphas)):
        for j in range(len(codec_keys)):
            val = mat[i, j]
            ax1.text(j, i, f"{val:.0f}", ha="center", va="center", fontsize=7.0, color="#0f172a" if val > 45 else "#ffffff", fontweight="bold")

    selected_codecs = [
        ("png_lossless", "PNG Lossless", "o-", "#0f172a"),
        ("jpeg_q95_444", "JPEG Q95 4:4:4", "s-", "#0284c7"),
        ("jpeg_q85_420", "JPEG Q85 4:2:0", "^--", "#ea580c"),
        ("jpeg_q75_420", "JPEG Q75 4:2:0", "v:", "#dc2626"),
        ("webp_q75", "WebP Q75", "D--", "#7c3aed"),
    ]

    blur_rows = comp["gaussian_blur_compression"]
    sigmas = sorted(set(r["sigma"] for r in blur_rows))
    for ck, clbl, style, col in selected_codecs:
        ys = [next(r["char_acc_pct"] for r in blur_rows if r["codec"] == ck and r["sigma"] == s) for s in sigmas]
        ax2.plot(sigmas, ys, style, color=col, linewidth=2.0, label=clbl)
    ax2.set_xlabel("Gaussian Blur Radius σ (px)")
    ax2.set_ylabel("Beam Char Accuracy (%)")
    ax2.set_ylim(-5, 108)
    ax2.set_title("(b) Blur Decoding Under Compression")
    ax2.legend(loc="lower left", fontsize=7.5)

    pix_rows = comp["depix_compression"]
    blocks = sorted(set(r["block_size"] for r in pix_rows))
    for ck, clbl, style, col in selected_codecs:
        ys = [next(r["char_acc_pct"] for r in pix_rows if r["codec"] == ck and r["block_size"] == b) for b in blocks]
        ax3.plot(blocks, ys, style, color=col, linewidth=2.0, label=clbl)
    ax3.set_xlabel("Mosaic Block Size b (px)")
    ax3.set_ylabel("Depix Beam Char Accuracy (%)")
    ax3.set_ylim(-5, 108)
    ax3.set_title("(c) Depix Under Lossy Compression")
    ax3.legend(loc="lower left", fontsize=7.5)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig7_compression_heatmaps.png", dpi=300)
    plt.close(fig)

    # ---- Figure 8: 6-Font x 3-Entity Corpus Vector vs Raster Width Oracle Leakage ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 4.5))

    mrows = mf["matrix"]
    font_keys = [f["key"] for f in mf["fonts"]]
    short_names = ["Carlito\n(Calibri)", "Caladea\n(Cambria)", "Roboto", "Lib. Sans\n(Arial)", "Lib. Serif\n(Times)", "DejaVu\nSans"]

    x = np.arange(len(font_keys))
    w = 0.25
    vec_005 = [float(np.mean([r["vector_pdf_11pt"]["by_tolerance"][0]["leaked_bits"] for r in mrows if r["font_key"] == fk])) for fk in font_keys]
    ras_0 = [float(np.mean([r["raster_22pt"]["by_tolerance"][0]["leaked_bits"] for r in mrows if r["font_key"] == fk])) for fk in font_keys]
    ras_1 = [float(np.mean([r["raster_22pt"]["by_tolerance"][1]["leaked_bits"] for r in mrows if r["font_key"] == fk])) for fk in font_keys]

    ax1.bar(x - w, vec_005, w, color="#991b1b", label="Vector PDF 11pt (±0.05 pt)")
    ax1.bar(x, ras_0, w, color="#ea580c", label="Raster PNG 22pt (±0 px)")
    ax1.bar(x + w, ras_1, w, color="#0284c7", label="Raster PNG 22pt (±1 px)")
    ax1.axhline(mf["initial_entropy_bits"], color="#475569", linestyle=":", linewidth=1.6, label=f"Initial Entropy (log2 1000 = {mf['initial_entropy_bits']:.2f} b)")
    ax1.axhline(0.0, color="#0f766e", linestyle="--", linewidth=1.4, label="Fixed-Width Safe Bar (0.00 b)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(short_names, fontsize=8.2)
    ax1.set_ylabel("Mean Entropy Leaked Across 3 Entities (bits)")
    ax1.set_ylim(0, 12.8)
    ax1.set_title("(a) Entropy Leakage Across 6 Real Fonts (N=1,000)")
    ax1.legend(loc="upper center", ncol=2, fontsize=7.2, framealpha=0.95)

    sweep = mf["size_sweep"]
    pts = sorted(set(r["font_size_pt"] for r in sweep))
    c0 = [next(r["tol_0_leaked_bits"] for r in sweep if r["font_key"] == "carlito" and r["font_size_pt"] == pt) for pt in pts]
    c1 = [next(r["tol_1_leaked_bits"] for r in sweep if r["font_key"] == "carlito" and r["font_size_pt"] == pt) for pt in pts]
    r0 = [next(r["tol_0_leaked_bits"] for r in sweep if r["font_key"] == "roboto" and r["font_size_pt"] == pt) for pt in pts]
    r1 = [next(r["tol_1_leaked_bits"] for r in sweep if r["font_key"] == "roboto" and r["font_size_pt"] == pt) for pt in pts]

    ax2.plot(pts, c0, "o-", color="#dc2626", linewidth=2.1, label="Carlito (Calibri) ±0 px")
    ax2.plot(pts, r0, "s--", color="#ea580c", linewidth=2.0, label="Roboto ±0 px")
    ax2.plot(pts, c1, "^-", color="#0284c7", linewidth=2.0, label="Carlito (Calibri) ±1 px")
    ax2.plot(pts, r1, "D--", color="#0f766e", linewidth=1.9, label="Roboto ±1 px")
    ax2.set_xticks(pts)
    ax2.set_xlabel("Rendered Raster Font Size (pt)")
    ax2.set_ylabel("Entropy Leaked Over N=1,000 Names (bits)")
    ax2.set_ylim(0, 9.5)
    ax2.set_title("(b) Raster Font-Size Sensitivity (11pt to 22pt)")
    ax2.legend(loc="lower right", fontsize=8)

    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig8_multifont_corpus_leakage.png", dpi=300)
    plt.close(fig)


def main() -> None:
    t0 = time.time()
    print("[1/4] Running Pillar 1: Live Execution of 8 Real-World Tools...")
    p1 = real_tools_harness.run_all()
    print(f"      Pillar 1 finished in {time.time() - t0:.1f}s")

    t1 = time.time()
    print("[2/4] Running Pillar 2: Pinned OSS Source Audit & Upstream Attacks...")
    p2 = oss_source_audit.run_all()
    print(f"      Pillar 2 finished in {time.time() - t1:.1f}s")

    t2 = time.time()
    print("[3/4] Running Pillar 3: JPEG/WebP Lossy Compression Matrix...")
    p3 = compression_study.run_all()
    print(f"      Pillar 3 finished in {time.time() - t2:.1f}s")

    t3 = time.time()
    print("[4/4] Running Pillar 4: 6-Font x 3-Entity (N=1,000) Corpus Oracle...")
    p4 = multifont_corpus.run_all()
    print(f"      Pillar 4 finished in {time.time() - t3:.1f}s")

    out = {
        "pillar1_live_tools": p1,
        "pillar2_oss_source": p2,
        "pillar3_compression": p3,
        "pillar4_multifont": p4,
    }
    BENCH_DIR.mkdir(parents=True, exist_ok=True)
    out_path = BENCH_DIR / "realworld_results.json"
    out_path.write_text(json.dumps(out, indent=2))
    generate_realworld_figures(out)
    print(f"Done in {time.time() - t0:.1f}s! Wrote {out_path} and Figures 6-8 to {FIG_DIR}.")


if __name__ == "__main__":
    main()
