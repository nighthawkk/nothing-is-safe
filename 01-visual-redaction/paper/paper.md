# The Illusion of Visual Erasure: An Empirical Security Analysis of Image, Document, and Container Redaction Failures — and a Formal Framework for Safe Redaction

**Author:** Aman Kumar (`@nighthawkk`) — Independent Security Research  
**Repository:** `nighthawkk/nothing-is-safe` · Track 01 (`01-visual-redaction/`)  
**PDF Edition:** [paper.pdf](./paper.pdf) · **LaTeX Source:** [paper.tex](./paper.tex) · **BibTeX:** [references.bib](./references.bib)

---

## Abstract

Visual redaction is routinely treated as an irreversible cryptographic erasure boundary: practitioners blur credentials, mosaic faces, paint translucent dark marker strokes, draw opaque rectangles in PDFs, or crop sensitive screen regions and publish the result. In reality, most widely deployed redaction workflows violate fundamental information-theoretic guarantees at one of three distinct layers:

1. **Signal-preserving linear or bijective transforms** (polar swirl, Gaussian blur, mosaic pixelation),
2. **Leaky overlay and metric channels** (unexcised PDF text streams, 8-bit alpha-blended highlighters, and proportional-font width oracles on 100%-opaque flattened boxes), and
3. **Container persistence bugs** (un-truncated trailing DEFLATE streams past PNG `IEND`, exemplified by *aCropalypse* / CVE-2023-21036).

We present a unified threat model and formal definition of **$\epsilon$-irreversible visual redaction**, construct reproducible synthetic proofs-of-concept for six distinct attack vectors, and measure exact recovery cliffs across parameter sweeps. Our experiments demonstrate blind swirl inversion exceeding **28.6 dB PSNR** at $\theta = 4.0$, **100% character-level recovery** of blurred monospace tokens up to $\sigma = 5.0\text{ px}$ and pixelated tokens up to $10 \times 10$ blocks, **$\ge 95.6\%$ binary text recovery** from 99.8%-opaque highlighters, **95.9%–98.3% candidate elimination** via flattened black-box font-width leakage over a 500-identity directory, and multi-row scanline recovery from improperly truncated PNGs. Finally, we introduce a five-rule safe-redaction standard and release [`redaction_audit.py`](../auditor/redaction_audit.py) alongside a live interactive browser workbench.

---

## 1. Introduction

Across engineering bug reports, journalism, legal discovery, and social media, visual redaction serves as the primary barrier separating public artifacts from sensitive secrets. Yet security failures in redacted media rarely stem from exotic cryptanalysis; they stem from a broken mental model that equates **human illegibility** with **mathematical unrecoverability**.

Each common heuristic fails under elementary signal processing, typesetting geometry, or container forensics: a Gaussian blur is linear convolution; a mosaic grid is a low-rank box-filter projection; a 98%-opacity black marker preserves surviving 8-bit quantization steps; a tight solid `#000000` box over proportional text broadcasts exact glyph-width constraints; and an un-truncated PNG crop leaves its compressed tail intact past `IEND`.

---

## 2. Threat Model & Formalism

Consider a source artifact $X$ containing a sensitive target region $S$ drawn from candidate universe $\mathcal{U}$ with prior $P(S)$ and Shannon entropy $H(S)$. A redaction operator $\mathcal{R}(X)$ outputs a published artifact $Y$.

> **Definition ($\epsilon$-Irreversible Visual Redaction):** A redaction mechanism $\mathcal{R}$ is $\epsilon$-irreversible with respect to $S$ and adversary class $\mathcal{A}$ iff
> $$I(S;\,\mathcal{R}(X) \mid X \setminus S) \le \epsilon \iff H(S \mid Y, \mathrm{ctx}) \ge H(S) - \epsilon.$$

Whenever $\mathcal{R}$ is a deterministic linear operator (Gaussian blur, box averaging) or bijective coordinate map (polar swirl), conditional mutual information remains high unless quantization destroys distinguishability. Even if $\mathcal{R}$ zeroes every pixel inside bounding box $B$, $\epsilon$-irreversibility still fails when $B$'s dimensions or surrounding glyph offsets depend on $S$, or when original compressed chunks survive outside the parser's display viewport.

![Track 01 Visual Redaction Showcase](./figures/fig1_visual_showcase.png)
*Figure 1: Visual comparison across all six synthetic redaction failure modes studied in Track 01 — original synthetic input (left), naive "redacted" output (center), and mathematical/forensic recovery (right).*

---

## 3. Signal-Preserving Image Filters

### 3.1 Polar Swirl Inversion
Polar swirl maps $(r, \theta) \mapsto (r, \theta + s(1 - r/R)^2)$ for $r < R$. Because radius $r$ is invariant under pure angular displacement, the analytical inverse is $s_{\text{inv}} = -s$. For unknown $s$, maximizing dimensionless gradient axis-alignment $\mathbb{E}_{\text{edge}}\big[(G_x^2 - G_y^2)^2 / ((G_x^2 + G_y^2)^2 + \delta)\big]$ combined with row/column projection variance avoids zero-interpolation bias and recovers $s$ within $\le 0.018$ error across $s \in [0.5, 4.0]$:

| True $\theta$ | Blind Est $\hat{\theta}$ | Swirl PSNR (dB) | Exact Rec PSNR (dB) | Blind Rec PSNR (dB) | Blind SSIM |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.5 | 0.516 | 17.78 | 31.77 | **30.68** | 0.9838 |
| 1.0 | 1.018 | 16.50 | 31.29 | **30.05** | 0.9817 |
| 1.5 | 1.509 | 15.92 | 30.97 | **30.70** | 0.9835 |
| 2.0 | 2.015 | 15.49 | 30.57 | **29.89** | 0.9805 |
| 2.5 | 2.509 | 15.36 | 30.14 | **29.92** | 0.9800 |
| 3.0 | 2.990 | 15.39 | 29.73 | **29.48** | 0.9778 |
| 3.5 | 3.497 | 15.43 | 29.28 | **29.27** | 0.9760 |
| 4.0 | 3.988 | 15.40 | 28.92 | **28.66** | 0.9731 |

### 3.2 Gaussian Blur Deconvolution & Linear Known-Font Beam Search
Linearity of convolution implies $G_\sigma * \sum_p I_p(c_p) = \sum_p (G_\sigma * I_p(c_p))$. Across 10 randomized 8-character synthetic tokens over $|\Sigma|=37$, precomputed blurred-glyph beam decoding ($W=12$) with future-tail expectation recovers **100.0% of characters and 100% of full tokens up to $\sigma = 5.0\text{ px}$**, and **95.0% character accuracy at $\sigma = 7.0\text{ px}$**:

| $\sigma$ (px) | Blurred PSNR (dB) | Wiener PSNR (dB) | RL PSNR (dB) | Beam Char Acc | Exact 8-Char Tokens |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1.0 | 21.96 | 28.16 | 29.45 | **100.0%** | 100% |
| 1.5 | 19.13 | 23.20 | 23.31 | **100.0%** | 100% |
| 2.0 | 17.21 | 21.69 | 20.41 | **100.0%** | 100% |
| 2.5 | 15.81 | 20.30 | 18.53 | **100.0%** | 100% |
| 3.0 | 14.81 | 18.77 | 17.05 | **100.0%** | 100% |
| 4.0 | 13.59 | 15.88 | 14.80 | **100.0%** | 100% |
| 5.0 | 12.95 | 14.24 | 13.82 | **100.0%** | 100% |
| 6.0 | 12.58 | 13.57 | 13.27 | **97.5%** | 80% |
| 7.0 | 12.33 | 13.11 | 12.83 | **95.0%** | 70% |

### 3.3 Mosaic Pixelation & Blind Grid Detection
Because block averaging zeroes pixel differences strictly inside grid cells, selecting the largest block size $b$ whose interior jump energy ratio falls below $10^{-3}$ detects exact grid size and sub-block phase $(o_x, o_y)$ with **100% accuracy** across all 70 test runs, while linear block-matching beam search achieves **100.0% recovery up to $10 \times 10$ blocks**:

| Block $b$ | Pixelated PSNR (dB) | Blind Grid Det | Beam Char Acc | Exact 8-Char Tokens |
| ---: | ---: | ---: | ---: | ---: |
| 4×4   | 16.24 | 100% | **100.0%** | 100% |
| 6×6   | 14.15 | 100% | **100.0%** | 100% |
| 8×8   | 13.25 | 100% | **100.0%** | 100% |
| 10×10 | 12.80 | 100% | **100.0%** | 100% |
| 12×12 | 12.35 | 100% | **97.5%**  | 80% |
| 14×14 | 12.15 | 100% | **93.75%** | 80% |
| 16×16 | 12.01 | 100% | **75.0%**  | 30% |

![Blur and Pixelation Curves](./figures/fig2_blur_pixel_curves.png)
*Figure 2: (a) Gaussian blur PSNR restoration and known-font beam accuracy across $\sigma \in [1.0, 7.0]$ px; (b) Blind grid phase detection and linear block-matching recovery across $b \in [4, 16]$ px.*

---

## 4. Overlay & Typesetting Side-Channels

### 4.1 PDF Content-Stream Overlays
In PDF 1.7, painting black filled rectangles (`re f`) after text operators leaves character streams intact. Our `pypdf` auditor extracts 100% of covered synthetic secrets from naive overlays while passing true object-stripped PDFs with zero findings.

### 4.2 Alpha Highlighters & the 8-Bit Quantization Cliff
Whenever $\Delta = \text{round}(255(1 - \alpha)) \ge 1$ ($\alpha \le 99.8\%$), linear contrast stretching + Otsu thresholding recovers masked glyphs cleanly:

| Opacity $\alpha$ | Surviving 8-bit $\Delta$ | Recoverable | Otsu Binary Match |
| ---: | ---: | :---: | ---: |
| 70.0% | 71 | Yes | **99.60%** |
| 80.0% | 46 | Yes | **99.69%** |
| 90.0% | 23 | Yes | **99.65%** |
| 95.0% | 12 | Yes | **99.58%** |
| 97.0% | 7  | Yes | **99.58%** |
| 98.0% | 5  | Yes | **99.73%** |
| 99.0% | 3  | Yes | **99.58%** |
| 99.5% | 1  | Yes | **98.66%** |
| 99.8% | 1  | Yes | **95.66%** |
| 100.0% | 0 | No  | **0.00%**  |

![Alpha Highlighter Quantization Cliff](./figures/fig3_highlighter_cliff.png)
*Figure 3: Residual 8-bit dynamic range $\Delta$ and Otsu binary text recovery vs. opacity $\alpha$.*

### 4.3 Flattened Black-Box Proportional-Font Width Oracle
Even with 100%-opaque `#000000` boxes ($\Delta = 0$), measuring the visible pixel gap between surrounding proportional-font anchor glyphs across 25 random targets from a 500-identity synthetic directory ($H_0 = 8.966$ bits) collapses the universe dramatically, whereas constant fixed-width bars leak **0.00 bits**:

| Tolerance $\tau$ | Tight Median Matches | Tight Mean Matches | Eliminated | Leaked Bits | Fixed-Width Safe |
| ---: | ---: | ---: | ---: | ---: | ---: |
| $\pm 0$ px | 9  | 8.68  | **98.26%** | 6.089 bits | 500 (0.00 bits) |
| $\pm 1$ px | 21 | 20.32 | **95.94%** | 4.802 bits | 500 (0.00 bits) |
| $\pm 2$ px | 32 | 34.32 | **93.14%** | 3.997 bits | 500 (0.00 bits) |
| $\pm 3$ px | 47 | 46.88 | **90.62%** | 3.563 bits | 500 (0.00 bits) |

![Font Width Oracle Entropy](./figures/fig4_font_width_entropy.png)
*Figure 4: Remaining candidate entropy and log-scale candidate collapse across tolerance $\tau \in [0, 3]$ px over $N=500$ synthetic identities.*

---

## 5. Container Persistence: *aCropalypse* (CVE-2023-21036)

When an image editor crops a screenshot and writes the shorter PNG over the original file without truncation, original `IDAT` chunks persist after `IEND`. Bit-aligned RFC 1951 DEFLATE resynchronization against a neutral `0x80` 32 KiB LZ77 dictionary recovers cropped bottom scanlines wherever trailing bytes span an intact DEFLATE block header before the final stream terminator:

| Kept Crop Height | Cropped PNG (B) | Trailing Leak (B) | Recovered Rows | Recovery % | Bottom MAE |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 15% (72 px)  | 27,399  | 182,313 | 354 / 480 | **73.75%** | 10.88 |
| 25% (120 px) | 46,896  | 162,816 | 354 / 480 | **73.75%** | 10.88 |
| 35% (168 px) | 67,303  | 142,409 | 295 / 480 | **61.46%** | 1.95  |
| 50% (240 px) | 139,139 | 70,573  | 185 / 480 | **38.54%** | 91.72 |
| 65% (312 px) | 162,089 | 47,623  | 19 / 480  | 3.96%      | 58.93 |
| 80% (384 px) | 173,856 | 35,856  | 19 / 480  | 3.96%      | 58.93 |

![aCropalypse Recovery Curve](./figures/fig5_acropalypse_recovery.png)
*Figure 5: Scanlines recovered (%) and leaked trailing bytes past `IEND` across kept crop height ratios.*

---

## 6. Evolution: Five-Rule Safe-Redaction Standard

1. **R1 — Excise, Never Filter:** Overwrite sensitive pixels with flat opaque fill or fresh CSPRNG noise over padded bounds.
2. **R2 — Enforce 100% Opacity & Fixed-Width Bars:** Eliminate translucent strokes and conceal string widths by anchoring trailing text independently of masked content.
3. **R3 — Strip Underlying PDF Objects:** Physically remove text/vector objects underneath redaction areas prior to export.
4. **R4 — Fresh-Buffer Container Serialization:** Always export into newly allocated files/buffers, strip metadata chunks, and verify zero trailing bytes past `IEND` / `EOI`.
5. **R5 — Automated Pre-Publication Auditing:** Gate exports through [`redaction_audit.py`](../auditor/redaction_audit.py) before publication.

---

## 7. Ethical Scope & Reproducibility

All benchmarks, figures, PDFs, and interactive demos in `nothing-is-safe` operate strictly on locally generated synthetic fixtures for defensive security research and education.

To reproduce all experiments and figures from scratch:
```bash
python3 -m pytest -v 01-visual-redaction/tests/test_track1.py
python3 01-visual-redaction/benchmarks/run_all_benchmarks.py
python3 01-visual-redaction/paper/build_pdf.py
```

---

## References

1. N. Wiener (1949). *Extrapolation, Interpolation, and Smoothing of Stationary Time Series*. MIT Press.
2. W. H. Richardson (1972). *Bayesian-Based Iterative Method of Image Restoration*. JOSA 62(1):55–59.
3. L. B. Lucy (1974). *An Iterative Technique for the Rectification of Observed Distributions*. Astron. J. 79:745–754.
4. C. E. Shannon (1948). *A Mathematical Theory of Communication*. Bell Syst. Tech. J. 27(3):379–423.
5. Z. Wang et al. (2004). *Image Quality Assessment: From Error Visibility to Structural Similarity*. IEEE TIP 13(4):600–612.
6. S. Hill, Z. Zhou, L. Saul, H. Shacham (2016). *On the (In)effectiveness of Mosaicing and Blurring as Tools for Document Redaction*. PoPETs 2016(4):403–417.
7. S. Mellema (2020). *Depix: Recovering Passwords from Pixelized Screenshots Using Linear Box-Filter Inversion*.
8. M. Bland, A. Iyer, K. Levchenko (2023). *Story Beyond the Eye: Glyph Positions Break PDF Text Redaction*. PoPETs 2023(3):43–61.
9. S. Aarons & D. Buchanan (2023). *aCropalypse: Partial Recovery of Truncated-Failure Cropped PNG Screenshots (CVE-2023-21036)*.
10. L. P. Deutsch (1996). *RFC 1951: DEFLATE Compressed Data Format Specification v1.3*.
11. ISO/IEC 15948:2004 (PNG) & ISO 32000-1:2008 (PDF 1.7).
