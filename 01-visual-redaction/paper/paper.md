# The Illusion of Visual Erasure: What Survives Redaction Across Editors, PDFs, and Messaging Apps

**Author:** Aman Kumar (`@nighthawkk`), Independent Security Research  
**Repository:** `nighthawkk/nothing-is-safe` · Track 01 (`01-visual-redaction/`)  
**PDF Editions:** [paper.pdf](./paper.pdf) · [paper_anonymous.pdf](./paper_anonymous.pdf) · **LaTeX Source:** [paper.tex](./paper.tex) · **BibTeX:** [references.bib](./references.bib)

---

## Abstract

Visual redaction is routinely treated as an irreversible erasure boundary: practitioners blur credentials, mosaic text, paint translucent dark marker strokes, draw opaque rectangles in PDFs, or crop sensitive screen regions and publish the result. To measure what actually survives across modern software stacks, we organize redaction failures into three architectural layers:

1. **Signal-retaining linear or geometric transforms** (polar swirl, Gaussian blur, mosaic pixelation),
2. **Leaky overlay and metric channels** (unexcised PDF text or image streams, 8-bit alpha-blended highlighters, and proportional-font width oracles on 100%-opaque flattened boxes), and
3. **Container persistence bugs** (un-truncated trailing DEFLATE streams past PNG `IEND` or virtual-canvas crop chunks).

Using conditional mutual information $I(S; Y \mid C) \le \epsilon$ (in bits) relative to explicitly permitted pre-export context $C$ as an accounting model, we pair six deterministic synthetic text/document attacks under stated priors with a comparative empirical study across 9 live desktop/PDF tools and libraries, 6 pinned open-source repositories (source inspection plus Python reimplementations), 15 manual end-to-end captures from proprietary OS editors and live chat services across 5 platforms and 9 distinct app/workflow pairings (Windows Snipping Tool/Photos/Edge, Android Markup/Photos, iOS Markup/Files PDF, Discord, and WhatsApp), a local 7-codec Pillow JPEG/WebP matrix, and a 6-font by 3-entity ($N=1,000$, $m=30$ targets) vector-versus-raster corpus. Our measurements recover 40/40 characters (5/5 tokens) from ImageMagick blur/pixelation and 32/32 (4/4 tokens) from GIMP 2.10 Gaussian blur, expose linear-RGB compositing in GIMP `gegl:pixelize` (6/32 chars, 18.75% naive sRGB vs. **32/32, 100.0%** after IEC 61966-2-1 linearization), recover 79/80 chars (98.75%, 9/10 tokens) on a Python reimplementation of ShareX default pixelation and 66/80 (82.50%, 3/10 tokens) on ksnip 4-pass IIR blur while Flameshot's outer-fringe control stays near chance (3/80, 3.75%, 0/10 tokens), show on single-upload probes that live WhatsApp Standard JPEG transcoding retains 97.6%/89.3% pixel-level highlighter Interior Ink F1 (1 two-band probe) and decodes the single reused $8\times 8$ pixelated probe token (1/1 token, 9/9 chars, `K7M4-P9R2`), recover every covered target beneath Microsoft Edge `/Ink` (1/1 covered; 3/3 in PDF) and iOS Quartz `/Stamp` PencilKit (2/2 covered; 3/3 in PDF) annotations, and narrow a closed 1,000-name directory to 28 candidates ($\log_2(1000/28) \approx 5.16$ bits exact-match reduction; 62 at $\pm 1$ px sensitivity) on single Windows Snipping Tool and Android pen captures (up to 8.59 mean log-ratio bits on 11 pt vector PDFs). Finally, we release [`redaction_audit.py`](../auditor/redaction_audit.py) (Schema v2.0) as an automated pre-publication screening step (separating findings, check coverage, and unverified risks rather than certifying an $\epsilon$ bound) and evaluate it separately in a small synthetic defensive validation pilot.

---

## 1. Introduction

Across engineering bug reports, journalism, legal discovery, and chat platforms, visual redaction is the primary barrier separating public artifacts from sensitive secrets. Security failures in redacted media stem from a flawed mental model that equates *human illegibility* with *mathematical unrecoverability*.

Each common heuristic fails in deployed editors, document exporters, or messaging pipelines under elementary signal processing, font-metric geometry, or container forensics: a Gaussian blur is linear convolution; a mosaic grid is a low-rank box-filter projection; a 95%- or 98%-opacity black marker preserves surviving 8-bit quantization steps; a tight solid `#000000` box over proportional text broadcasts exact glyph-width constraints; and an exported PDF or un-truncated PNG crop can preserve hidden layers or bytes past `IEND`. This paper centers on comparative empirical evidence across editors, PDFs, and messaging workflows: Sections 2–5 define the conditional mutual-information accounting model and six controlled synthetic baselines on text/document fixtures, Sections 6–8 test deployed software, open-source annotators, manual OS/chat captures, lossy codecs, and multi-font corpora, and Sections 9–11 present our five-rule defensive workflow, Schema v2.0 pre-publication screening auditor, and a separate synthetic defensive validation pilot.

---

## 2. Threat Model & Formalism

Let $S$ denote the discrete secret value(s) to be redacted, drawn from finite candidate universe $\mathcal{U}$, and let $C$ denote the **explicitly permitted public context defined before export** (for example, the document template, intended public fields, and permitted metadata). Crucially, $C$ is fixed before secret-dependent layout or typesetting so that we do not condition away secret-dependent glyph shifts, line breaks, or redaction-box widths. Let $(S, C) \sim P(S, C)$ follow a specified joint prior distribution, and let export pipeline $\mathcal{R}$ map $(S, C)$ (plus any internal randomness $\omega$) to the **full released artifact** $Y = \mathcal{R}(S, C; \omega)$ (pixels, vector streams, glyph coordinates, container chunks, metadata, and trailing bytes). All entropies $H(\cdot)$ and mutual information $I(\cdot)$ are measured in **bits** ($\log_2$).

**Threat Model:** Definition 1 models a computationally unbounded observer who knows $P(S, C)$, $C$, and $\mathcal{R}$, and inspects the entire released artifact $Y$. Empirical sections (Sections 3–8) evaluate concrete operational attackers under stated priors (known monospace font/charset for blur and Depix; closed synthetic directories for width matching; format parsers for PDF and container forensics).

> **Definition 1 ($\epsilon$-Bounded Average Redaction Leakage):** Under joint prior $P(S, C)$ and export pipeline $Y = \mathcal{R}(S, C; \omega)$, $\mathcal{R}$ has $\epsilon$-bounded average leakage (in bits) about $S$ given permitted context $C$ iff
> $$I(S;\,Y \mid C) = H(S \mid C) - H(S \mid Y, C) \le \epsilon \iff H(S \mid Y, C) \ge H(S \mid C) - \epsilon.$$

Three mathematical properties must be explicit:
- **Why $H(S)$ cannot generally replace $H(S \mid C)$:** Substituting $H(S)$ for $H(S \mid C)$ holds only when $S$ and $C$ are independent ($I(S; C) = 0$). Sanity check: if $C$ already determines $S$ ($H(S \mid C) = 0$ while $H(S) > 0$) and $Y = y_0$ is constant, then $I(S; Y \mid C) = 0 \le \epsilon$ holds for every $\epsilon \ge 0$, whereas the incorrect inequality $H(S \mid Y, C) \ge H(S) - \epsilon$ yields $0 \ge H(S) - \epsilon$ and fails for every $\epsilon < H(S)$.
- **Distribution-dependent average, not per-document guarantee:** $I(S; Y \mid C)$ averages over $(S, C, Y) \sim P(S, C, Y)$; individual exports can leak more or less than $\epsilon$, and changing $P(S, C)$ changes $I(S; Y \mid C)$. Operational attack metrics in Sections 3–8 (PSNR, SSIM, ink-mask F1, character accuracy, exact-token accuracy, and tolerance-window candidate reduction) are not direct universal estimators of $I(S; Y \mid C)$.
- **Data-processing inequality (DPI) caveat:** In a Markov chain $S \to X \to Y$ given $C$, DPI ($I(S; Y \mid C) \le I(S; X \mid C)$) provides only an *upper bound* on retained information and never guarantees high retained information. High leakage occurs when $S \mapsto Y$ (given $C$) remains injective or nearly injective on the secret support despite 8-bit quantization, resampling, or compression. Even when $\mathcal{R}$ zeroes all pixels inside box $B$, $I(S; Y \mid C)$ remains nonzero when box dimensions or surrounding glyph coordinates depend on $S$, or when unexcised bytes survive outside the rendered viewport.

![Track 01 Visual Redaction Comparison](./figures/fig1_visual_showcase.png)
*Figure 1: Visual comparison across all six synthetic redaction failure modes studied in Track 01: original synthetic input (left), naive "redacted" output (center), and mathematical or forensic recovery (right).*

---

## 3. Signal-Preserving Image Filters

### 3.1 Polar Swirl Inversion
Continuous polar swirl maps $(r, \theta) \mapsto (r, \theta + s(1 - r/R)^2)$ for $r < R$, which is analytically bijective with inverse $s_{\text{inv}} = -s$. On discrete raster grids, bilinear resampling and 8-bit rounding are *not* lossless (exact-inverse PSNRs are 28.92–31.77 dB rather than $\infty$), yet document structure and text legibility survive strongly. For unknown $s$, maximizing dimensionless gradient axis-alignment $\mathbb{E}_{\text{edge}}\big[(G_x^2 - G_y^2)^2 / ((G_x^2 + G_y^2)^2 + \delta)\big]$ combined with row/column projection variance avoids zero-interpolation bias and recovers $s$ within $\le 0.018$ error across $s \in [0.5, 4.0]$:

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
Gaussian blur attenuates high spatial frequencies below 8-bit quantization, so general pixel-level inversion is ill-posed and not every blur is invertible. Under known font, layout, charset, and kernel priors, linearity of convolution implies $G_\sigma * \sum_p I_p(c_p) = \sum_p (G_\sigma * I_p(c_p))$. Across 10 randomized 8-character synthetic tokens over $|\Sigma|=37$, precomputed blurred-glyph beam decoding ($W=12$) with future-tail expectation recovers 100.0% of characters and 100% of full tokens up to $\sigma = 5.0\text{ px}$, and 95.0% character accuracy at $\sigma = 7.0\text{ px}$:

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
Across 10 synthetic 8-character tokens (`seed=99`) rendered at 7 block sizes ($b \in \{4,6,8,10,12,14,16\}$; 70 rendered strips total, not 70 independent documents), selecting the largest block size $b$ whose interior jump energy ratio falls below $10^{-3}$ detects exact grid size and sub-block phase $(o_x, o_y)$ on 70/70 strips, while linear block-matching beam search achieves 80/80 characters (10/10 tokens) up to $10 \times 10$ blocks, 75/80 (93.75%, 8/10) at $14 \times 14$, and 60/80 (75.0%, 3/10) at $16 \times 16$:

| Block $b$ | Pixelated PSNR (dB) | Blind Grid Det | Beam Char Acc | Exact 8-Char Tokens |
| ---: | ---: | ---: | ---: | ---: |
| 4×4   | 16.24 | 100% (10/10) | **100.00%** (80/80) | 10/10 |
| 6×6   | 14.15 | 100% (10/10) | **100.00%** (80/80) | 10/10 |
| 8×8   | 13.25 | 100% (10/10) | **100.00%** (80/80) | 10/10 |
| 10×10 | 12.80 | 100% (10/10) | **100.00%** (80/80) | 10/10 |
| 12×12 | 12.35 | 100% (10/10) | **97.50%** (78/80)  | 8/10 |
| 14×14 | 12.15 | 100% (10/10) | **93.75%** (75/80)  | 8/10 |
| 16×16 | 12.01 | 100% (10/10) | **75.00%** (60/80)  | 3/10 |

![Blur and Pixelation Curves](./figures/fig2_blur_pixel_curves.png)
*Figure 2: (a) Gaussian blur PSNR restoration and known-font beam accuracy across $\sigma \in [1.0, 7.0]$ px (10 reused 8-char tokens, seed 42); (b) Blind grid phase detection and linear block-matching recovery across $b \in [4, 16]$ px (10 reused 8-char tokens, seed 99).*

---

## 4. Overlay & Typesetting Side-Channels

### 4.1 PDF Content-Stream Overlays
In PDF 1.7, painting black filled rectangles (`re f`) after text operators leaves character streams intact. Our `pypdf` auditor extracts 100% of covered synthetic secrets from naive overlays while finding zero text overlays on true object-stripped PDFs.

### 4.2 Alpha Highlighters & the 8-Bit Quantization Cliff
On 1 lossless synthetic 8-bit sRGB fixture swept across 11 opacity levels, whenever $\Delta = \text{round}(255(1 - \alpha)) \ge 1$ ($\alpha \le 99.8\%$), linear contrast stretching + Otsu thresholding recovers masked glyphs cleanly:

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
| 99.7% | 1 | Yes | **99.14%** |
| 99.8% | 1  | Yes | **95.66%** |
| 100.0% | 0 | No  | **0.00%**  |

![Alpha Highlighter Quantization Cliff](./figures/fig3_highlighter_cliff.png)
*Figure 3: Residual 8-bit dynamic range $\Delta$ and Otsu binary text recovery vs. opacity $\alpha$ on 1 lossless synthetic fixture (11 opacities).*

### 4.3 Flattened Black-Box Proportional-Font Width Oracle
Even with 100%-opaque `#000000` boxes ($\Delta = 0$), measuring the visible pixel gap between surrounding proportional-font anchor glyphs across $m=25$ sampled targets from a closed synthetic directory of $N=500$ identities ($H_0 = \log_2(500) = 8.966$ bits under a uniform prior) narrows candidates sharply. Each bit entry below is the **mean per-target log ratio** $\widehat{\Delta H}_{\mathrm{mean}}(\tau) = \frac{1}{m}\sum_{i=1}^m \log_2(N / k_i(\tau))$, which by Jensen's inequality is $\ge \log_2(N / \bar{k}(\tau))$ (e.g., at $\tau=0$ px, $\bar{k}=8.68$ gives $\log_2(500/8.68)=5.848$ bits vs. $6.089$ bits mean log-ratio). Only exact matching ($\tau = 0$) partitions $\mathcal{U}$ under the uniform closed-set prior to estimate $I(S; g(S) \mid C)$; $\tau > 0$ rows report candidate-set reduction sensitivity rather than exact Bayesian posterior entropy. Constant fixed-width bars wide enough for all 500 names yield `0.00` bits on the measured horizontal width channel under this closed-set model:

| Tolerance $\tau$ | Med $k$ | Mean $\bar{k}$ | Eliminated | Mean $\log_2(N/k_i)$ | Fixed-Bar (Width Ch.) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| $\pm 0$ px | 9  | 8.68  | **98.26%** | 6.089 bits | 500 (0.00 bits) |
| $\pm 1$ px | 21 | 20.32 | **95.94%** | 4.802 bits | 500 (0.00 bits) |
| $\pm 2$ px | 32 | 34.32 | **93.14%** | 3.997 bits | 500 (0.00 bits) |
| $\pm 3$ px | 47 | 46.88 | **90.62%** | 3.563 bits | 500 (0.00 bits) |

![Font Width Oracle Entropy](./figures/fig4_font_width_entropy.png)
*Figure 4: Mean per-target remaining candidate bits and log-scale candidate collapse across tolerance $\tau \in [0, 3]$ px over $N=500$ synthetic identities ($m=25$ targets) vs. constant fixed-width bars on the width channel.*

---

## 5. Container Persistence: *aCropalypse* (CVE-2023-21036)

When an image editor crops a screenshot and writes the shorter PNG over the original file without truncation, original `IDAT` chunks persist after `IEND`. In a synthetic non-truncating crop simulation across 6 crop height ratios on 1 textured 640×480 PNG (209,712 bytes), bit-aligned RFC 1951 DEFLATE resynchronization against a neutral `0x80` 32 KiB LZ77 dictionary recovers cropped bottom scanlines wherever trailing bytes span an intact DEFLATE block header before the final stream terminator:

| Kept Crop Height | Cropped PNG (B) | Trailing Leak (B) | Recovered Rows | Recovery % | Bottom MAE |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 15% (72 px)  | 27,399  | 182,313 | 354 / 480 | **73.75%** | 10.88 |
| 25% (120 px) | 46,896  | 162,816 | 354 / 480 | **73.75%** | 10.88 |
| 35% (168 px) | 67,303  | 142,409 | 295 / 480 | **61.46%** | 1.95  |
| 50% (240 px) | 139,139 | 70,573  | 185 / 480 | **38.54%** | 91.72 |
| 65% (312 px) | 162,089 | 47,623  | 19 / 480  | 3.96%      | 58.93 |
| 80% (384 px) | 173,856 | 35,856  | 19 / 480  | 3.96%      | 58.93 |

![aCropalypse Recovery Curve](./figures/fig5_acropalypse_recovery.png)
*Figure 5: Simulated aCropalypse recovery: scanlines recovered (%) and leaked trailing bytes past `IEND` across 6 crop ratios on 1 synthetic PNG.*

---

## 6. Real-World Toolchains & Open-Source Code Audit

To distinguish synthetic behavior from deployed software, we separate evidence explicitly into four categories: (1) headless execution of **9 shipped** imaging, office, browser, and PDF tools/libraries, (2) static **source inspection** of 6 pinned open-source repositories, (3) beam attacks on faithful **Python reimplementations** of three inspected OSS filters, and (4) 15 manually collected **device and chat captures**.

### 6.1 Shipped Desktop Image Editors: Gamma & Container Pitfalls

Executing ImageMagick 6.9.12 directly recovers 40/40 characters (100.0%, 5/5 tokens, `seed=101`) on blurred ($\sigma = 3, 4$) and scaled ($b = 6, 8$) tokens, achieves blind swirl inversion at 25.36 dB PSNR (2.424 vs. 2.443 rad) on 1 480×480 card, and recovers 99.81% Otsu binary contrast on 1 95%-opaque draw rectangle ($\Delta = 12$). Cropping 1 fixture without `+repage` writes full canvas geometry into a PNG `caNv` virtual-canvas chunk flagged under `PNG_OFFS_CROP_OFFSET`.

GIMP 2.10.36 via Script-Fu on 4 synthetic 8-character tokens (32 chars, `seed=202`) reveals a gamma-compositing pipeline difference: GIMP evaluates `gegl:pixelize` and translucent layers in linear RGB light rather than uint8 sRGB. Naive sRGB Depix falls to **6/32 characters (18.75%, 0/4 exact tokens)** on 8×8 GIMP-pixelized strips because linear light shifts intermediate edge pixels roughly 45 uint8 levels brighter. Converting candidate glyph templates through IEC 61966-2-1 linearization before block summation restores **32/32 characters (100.0%, 4/4 exact tokens)**, matching **32/32 (4/4 tokens)** on `plug-in-gauss` 9 px. On 1 highlighter fixture, a 95%-opaque GIMP black layer retains $\Delta = 61$ levels ($5\times$ brighter than sRGB blending) and leaks **99.55%** binary match accuracy, while 100%-opaque compositing leaves $\Delta = 0$ (retaining PNG metadata until stripped).

### 6.2 Shipped Document Exporters & PDF Processing Pipelines

On 1 synthetic memo containing 2 overlaid secrets per exporter, shipped LibreOffice Writer 24.2.7, Inkscape 1.2.2, Headless Chromium, Ghostscript 10.02.1 `-sDEVICE=pdfwrite`, `qpdf 11.9 --linearize`, and `pikepdf 10.18` all leave 2/2 (100%) secret tokens extractable via `pdftotext`, whereas Ghostscript `png16m` at 150 DPI yields 0/2 (0.0%). Testing PyMuPDF 2.2 across four modes on 1 dual-layer PDF (1 vector secret + 1 embedded image) isolates exact structural failure classes: `draw_rect` (Mode A) leaks vector text and metadata; `apply_redactions(images=PDF_REDACT_IMAGE_NONE)` (Mode B) deletes vector text while leaving an unexcised embedded image XObject underneath the box; `saveIncr()` (Mode C) wipes the latest page revision while exposing prior secrets in incremental history; and only Mode D (`images=PDF_REDACT_IMAGE_PIXELS`, `set_metadata({})`, `del_xml_metadata()`, `garbage=4`) produces zero auditor findings:

| Tool & Version | Operation / Flag | Sample / Target | Measured Result | Screening Outcome |
| :--- | :--- | :--- | :--- | :--- |
| ImageMagick 6.9.12 | `-gaussian-blur` / `-scale` | 5 tok ($\sigma=4$; $b=8$) | **40/40 (100.0%)** / **40/40 (100.0%)** | Filter leak |
| ImageMagick 6.9.12 | `-swirl 140` / `-crop` / draw | 1 each (+64+112; $\alpha=95\%$) | **25.36 dB**; `caNv`; **99.81%** | Findings (`caNv`, $\alpha=95\%$) |
| GIMP 2.10.36 | `gegl:pixelize` / `plug-in-gauss` | 4 tok ($b=8$; 9 px) | sRGB 6/32 (18.75%) vs. Lin **32/32**; **32/32** | Linear-light shift |
| GIMP 2.10.36 | Overlay layers (95% / 100%) | 1 fixture each | 95%: $\Delta=61$ (**99.55%**); 100%: $\Delta=0$ | 95% FAIL / 100% meta* |
| LibreOffice 24.2.7 | HTML to PDF black box | 1 memo (2 secrets) | **2/2 (100%)** text | Findings (PDF overlay) |
| Inkscape 1.2.2 | SVG `<rect>` over `<text>` | 1 memo (2 secrets) | **2/2 (100%)** text | Findings (PDF overlay) |
| Chromium Headless | Print-to-PDF overlay | 1 memo (2 secrets) | **2/2 (100%)** text | Findings (PDF overlay) |
| Ghostscript 10.02.1 | `pdfwrite` vs. `png16m` 150 DPI | 1 memo (2 secrets) | `pdfwrite` **2/2** vs. `png16m` **0/2** | Findings / No findings |
| `qpdf` 11.9 & `pikepdf` 10.18 | `--linearize` / save | 1 memo each (2 secrets) | **2/2 (100%)** text preserved in each | Findings (overlay intact) |
| PyMuPDF 2.2 Modes A–D | `draw_rect` / `apply_redactions` | 1 dual-layer PDF | A: text; B: XObj; C: rev; **D: `[]`** | A–C findings; D clean |

*\*GIMP 100% overlay clears interior contrast ($\Delta = 0$) while still retaining PNG text chunks until stripped.*

### 6.3 Pinned Open-Source Source Inspection & Reimplementation Attacks

The table below reflects **static source-code inspection** pinned to six upstream commits:

| Tool | Repository | Pinned Commit | Source Location | Default Mechanism | Source-Audit Assessment |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Flameshot | `flameshot-org/flameshot` | `b7919345` (2026-12-16) | `src/tools/pixelate/pixelatetool.cpp:101-222` | `std::mt19937(42)` noise + outer 1-px fringe | Interior un-sampled |
| ShareX | `ShareX/ShareX` | `9a806cad` (2026-11-30) | `ShareX.ImageEditor/.../PixelateAnnotation.cs:40,47-59` | `Amount=10`, Skia Linear down / Nearest up | Linear filter (vulnerable) |
| ksnip / kImageAnnotator | `ksnip/kImageAnnotator` | `4bd6c3af` (2026-12-15) | `src/annotations/misc/ImageBlurrer.cpp:29-111` | `factor=10`, $\alpha=11$, 4-pass separable IIR | Linear IIR (vulnerable) |
| Mozilla PDF.js | `mozilla/pdf.js` | `79cabe36` (2026-12-15) | `src/display/editor/ink.js`, `highlight.js:28-49` | Overlay annotation over intact PDF text | Overlay (vulnerable) |
| `pdf-redact-tools` | `firstlookmedia/pdf-redact-tools` | `e407942f` (2020-05-05) | `pdf-redact-tools:54-76` | `convert -density 128 -flatten` raster PDF | Strips PDF stream/rev |
| Dangerzone | `freedomofpress/dangerzone` | `8ad2d42f` (2026-12-09) | `dangerzone/isolation_provider/container.py` | Sandboxed `doc_to_pixels` + clean PDF rebuild | Isolated pixelizer |

Attacking faithful **Python reimplementations** (not compiled Windows/Qt GUI binaries) of ShareX `PixelateAnnotation`, kImageAnnotator 4-pass IIR `ImageBlurrer`, and Flameshot's default outer-fringe noise across 10 reused synthetic 8-character tokens (`seed=303`, 80 chars/row):

| Reimplemented Algorithm | Parameter | Beam Char Acc | Exact 8-Char Tokens |
| :--- | :--- | ---: | ---: |
| ShareX `PixelateAnnotation` | `pixelSize=6` | **100.00%** (80/80) | 10/10 |
| ShareX `PixelateAnnotation` | `pixelSize=8` | **100.00%** (80/80) | 10/10 |
| ShareX `PixelateAnnotation` | `pixelSize=10` (default) | **98.75%** (79/80) | 9/10 |
| ShareX `PixelateAnnotation` | `pixelSize=12` | **91.25%** (73/80) | 6/10 |
| kImageAnnotator 4-pass IIR Blur | `factor=4` ($\alpha=17$) | **100.00%** (80/80) | 10/10 |
| kImageAnnotator 4-pass IIR Blur | `factor=6` ($\alpha=15$) | **97.50%** (78/80) | 8/10 |
| kImageAnnotator 4-pass IIR Blur | `factor=8` ($\alpha=13$) | **90.00%** (72/80) | 4/10 |
| kImageAnnotator 4-pass IIR Blur | `factor=10` (default, $\alpha=11$) | **82.50%** (66/80) | 3/10 |
| kImageAnnotator 4-pass IIR Blur | `factor=12` ($\alpha=9$) | **48.75%** (39/80) | 0/10 |
| Flameshot `PixelateTool` (safe control) | `useInsecurePixelate=false`, `size=3` | **3.75%** (3/80) | 0/10 |

![Real-World OSS Algorithm Attacks](./figures/fig6_realworld_tool_matrix.png)
*Figure 6: (a) Recovered character accuracy across shipped local tools (5 tokens on ImageMagick, 4 on GIMP) and Python reimplementations of pinned OSS algorithms (10 tokens, seed 303) vs. Flameshot's default outer-fringe control; (b) Beam recovery sweeps across ShareX `pixelSize` and ksnip `obfuscateFactor`.*

### 6.4 Manual Proprietary OS & Messaging Platform Captures

To observe closed-source consumer tools directly alongside headless Linux utilities, we manually collected and audited 15 synthetic capture files across **5 platforms** and **9 distinct app/workflow pairings**: Windows (Snipping Tool, Photos, Microsoft Edge PDF), Android (Markup Pen, Photos Crop), iOS (Photos Markup Highlighter, Files PDF Markup), Discord (Desktop/Web, 4 probes), and WhatsApp (Standard Desktop/Web, 4 probes). Under the v1 automated auditor, 6/15 captures failed and 9/15 passed; separate targeted measurements revealed width-oracle narrowing on 2 of those 9 captures and feathered edge luminance variation on 1, leaving 6/15 with no observed defect under the tested probes. Because these 15 files are a targeted convenience sample (1 capture per tested editor/probe workflow), they report descriptive counts only and do not establish a population false-negative rate or platform-wide recovery rate.

**OS Editors & PDF Annotation Evasion:** From a 3-target synthetic memo template, both 1 Microsoft Edge PDF Draw capture (13,102 B) and 1 iOS Files PDF Markup capture (57,344 B) left every covered target intact verbatim underneath drawn strokes (`1/1 covered` target under Edge `/Ink`, `2/2 covered` targets under iOS Quartz `/Stamp` `/AP`; `3/3` template strings survived in full PDF text in both exports). Edge appended an incremental revision containing a PDF `/Ink` annotation plus the editor's local timezone offset, exact timestamp, and UUID. iOS Quartz PDFContext rewrote the file using a removable `/Subtype /Stamp` annotation carrying an empty color array (`/C=[]`), painting dark strokes solely inside an `/AP` appearance Form XObject alongside an `/AAPL:AKExtras` (`/PPK`) PencilKit blob. That empty color array initially bypassed our color-based PDF check until we extended `redaction_audit.py` to render annotation `/AP` pixmaps. On raster images, the single tested Windows Photos PNG crop (34,275 B) and Android Photos JPEG crop (39,362 B) showed 0 trailing bytes and 0 EXIF thumbnails (no platform-wide patch claim inferred), and 1 capture of 3 overlapping iOS black highlighter passes saturated the stroke core (`median=0`) while leaving feathered endcap luminance variation (`max=36` left, `24` right; edge variation rather than proven text recovery). On 1 Windows Snipping Tool filled-shape capture (42,408 B PNG) and 1 freehand Android black pen capture (56,031 B JPEG) of `Ananya Verma`, both had opaque cores yet preserved exact surrounding glyphs (`129 px` anchor gap), leaving `28/1,000` exact-match candidates under a uniform prior over our $N=1,000$ synthetic names ($\log_2(1000/28) \approx 5.16$ bits of exact-match candidate-set reduction, containing the true target); relaxing the window to $\pm 1$ px retains `62/1,000` candidates as a sensitivity check rather than an exact posterior entropy bound.

**Live Chat Pipelines (Discord & WhatsApp):** Uploading our four pre-baked synthetic probes once each to Discord and WhatsApp Standard exposed a clear split between container hygiene and pixel retention on those tested uploads. Across all 4/4 container uploads (1 *aCropalypse* PNG with 143,118 trailing bytes and 1 EXIF-thumbnail JPEG per service), re-encoding stripped the trailer to 0 B and removed the 160×120 uncropped EXIF thumbnail/`UserComment`. Yet on 1 two-band highlighter probe uploaded once per service, Discord PNG delivery retained **100.0% / 94.3%** pixel-level Interior Ink F1 (95%/98% bands), and WhatsApp Standard JPEG transcoding (Skia $Q \approx 90$, `q0[0]=3`) retained **97.6%** (97.59%) / **89.3%** (89.33%) pixel-level Interior Ink F1. On 1 single $8 \times 8$ pixelated probe token (`K7M4-P9R2`, 9 characters, reused across both services), both Discord PNG and WhatsApp Standard JPEG preserved exact block intensities (`MSE=0.0`) and decoded `1/1` token (`9/9` chars), because $8 \times 8$ mosaic cells coincided with JPEG's $8 \times 8$ DCT grid (zero AC energy).

| Platform / App | Tested Workflow / Probe (n) | Export Output | Measured Forensic Result | Observed Outcome |
| :--- | :--- | :--- | :--- | :--- |
| Microsoft Edge (Win) | PDF Draw (`/Ink` + incr; n=1) | 13,102 B PDF | **1/1 covered** under `/Ink` (3/3 in PDF); TZ/UUID | FAIL (overlay) |
| Windows Snipping Tool | Filled black shape (tight; n=1) | 42,408 B PNG | $\Delta=0$; **129 px** gap: 28/1,000 ($\approx 5.16$ b); 62 at $\pm 1$ px | Width leak |
| Windows Photos | In-place crop above Y=300 (n=1) | 34,275 B PNG | 0 trailing B; 0 metadata chunks | No trailer/meta obs. |
| Android Markup | Freehand black pen (tight; n=1) | 56,031 B JPG | Opaque core; **129 px** gap: 28/1,000 ($\approx 5.16$ b); 62 at $\pm 1$ px | Width leak |
| Android Photos | Crop above Y=300 (n=1) | 39,362 B JPG | 0 trailing EOI B; 0 EXIF/thumb | No trailer/EXIF obs. |
| iOS Files PDF Markup | PencilKit `/Stamp` (`/AP` + `/PPK`; n=1) | 57,344 B PDF | **2/2 covered** under `/AP` (3/3 in PDF); empty `/C` | FAIL (`/AP` check) |
| iOS Photos Markup | Black highlighter (3 passes; n=1) | 54,723 B JPG | Core `med=0`; feathered edge lum `max=36`/`24` | Edge variation |
| Discord (Desktop/Web) | 95%/98% marker (n=1) & $8\times8$ pix (n=1) | PNG re-encode | 95%: **100.0%**, 98%: **94.3%** F1; Depix **1/1 (9/9 ch)** | FAIL (pixel) |
| Discord (Desktop/Web) | *aCropalypse* (n=1) & EXIF thumb (n=1) | PNG / JPG | 143,118 B trailer -> 0 B; 160×120 thumb stripped | Container stripped |
| WhatsApp (Standard) | 95%/98% marker (n=1) & $8\times8$ pix (n=1) | JPEG ($Q\approx 90$) | 95%: **97.6%**, 98%: **89.3%** F1; Depix **1/1 (diff=0)** | FAIL (pixel) |
| WhatsApp (Standard) | *aCropalypse* (n=1) & EXIF thumb (n=1) | JPEG transcode | 143,118 B trailer -> 0 B; 160×120 thumb stripped | Container stripped |

---

## 7. Lossy Compression & Local Codec Resilience

In **local Pillow codec experiments** across 7 pipelines on 1 synthetic highlighter fixture swept across 8 opacities (56 outputs), evaluating full marker rectangles under JPEG or WebP produces misleading ~80.3% majority-background matches from $8 \times 8$ DCT ringing along the outer box boundary even after interior text is erased. Eroding the ROI by 6 px to isolate interior stroke recovery (**Interior Ink F1**) exposes the true compression cliff: PNG keeps **94.0%** Ink F1 at $\alpha = 99.8\%$, while all 6 JPEG and WebP codecs drop cleanly to **0.0%** Ink F1 once $\alpha \ge 99.5\%$ erases the 1-level interior contrast. At $\alpha = 99.0\%$, the 6 lossy codecs retain **59.2%** (WebP Q=75) to **78.5%** (JPEG Q=95) Ink F1 (JPEG Q=75 spans **68.2%** at $\alpha=99.0\%$ up to **94.0%** at $\alpha=95.0\%$ and **96.2%** at $\alpha=80.0\%$):

| Opacity $\alpha$ | PNG Lossless | JPEG Q=95 (4:4:4) | JPEG Q=85 (4:2:0) | JPEG Q=75 (4:2:0) | WebP Q=85 | WebP Q=75 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 80.0% | **96.8%** | 96.5% | 96.5% | 96.2% | 96.7% | 96.4% |
| 95.0% | **97.1%** | 95.6% | 94.2% | 94.0% | 93.4% | 90.0% |
| 98.0% | **95.4%** | 85.5% | 82.3% | 79.4% | 85.8% | 72.0% |
| 99.0% | **97.1%** | 78.5% | 72.5% | 68.2% | 73.6% | 59.2% |
| 99.5% | **92.6%** | 0.0%  | 0.0%  | 0.0%  | 0.0%  | 0.0%  |
| 99.8% | **94.0%** | 0.0%  | 0.0%  | 0.0%  | 0.0%  | 0.0%  |

Across 10 reused 8-character tokens (`seed=404`), Gaussian blur beam decoding scores **80/80 characters (100.0%, 10/10 tokens)** up to $\sigma = 4.0\text{ px}$ and **79/80 (98.75%, 9/10 tokens)** at $\sigma = 5.0\text{ px}$ identically across all 7 codecs. On 10 reused mosaiced tokens (`seed=505`), strict zero-gradient grid detection drops to **0/10 (0.0%)** across all 6 lossy codecs for $b \ge 6$, whereas compression-tolerant peak boundary-to-interior jump detection restores **10/10 grid detection and 80/80 character (10/10 exact token) recovery** across all 7 codecs up to $b = 10\text{ px}$. On 1 simulated crop PNG, raw PNG passthrough preserves 142,409 trailing *aCropalypse* bytes, whereas local re-encoding to fresh PNG (67,291 B), JPEG Q=85 (27,410 B), or WebP Q=85 (15,318 B) eliminates all post-EOF data.

![Compression Resilience Matrix](./figures/fig7_compression_heatmaps.png)
*Figure 7: Local Pillow codec experiments: (a) 6-px eroded Highlighter Interior Ink F1 across opacity and 7 codecs (1 fixture); (b) Gaussian blur beam accuracy invariance (10 tokens, seed 404); (c) Compression-tolerant Depix recovery across block sizes (10 tokens, seed 505).*

---

## 8. Multi-Font & Multi-Entity Width Oracle ($N=1,000$)

Testing 6 system fonts across 3 closed synthetic corpora of $N=1,000$ records ($H_0 = \log_2(1000) = 9.966$ bits under a uniform prior over each list) generalizes the width side-channel from Section 4.3. Across $m=30$ randomly sampled targets per cell (`seed=777`), each bit value below is the **mean per-target log ratio** $\widehat{\Delta H}_{\mathrm{mean}}(\tau) = \frac{1}{30}\sum_{i=1}^{30} \log_2(1000/k_i(\tau))$ alongside the arithmetic mean candidate count $\bar{k}(\tau)$ in parentheses. By Jensen's inequality, $\widehat{\Delta H}_{\mathrm{mean}}(\tau) \ge \log_2(1000/\bar{k}(\tau))$ (for example, on `DejaVu Sans` Names PDF at $\pm 0.05$ pt, $\bar{k} = 2.97$ gives $\log_2(1000/2.97) = 8.40$ bits vs. $\widehat{\Delta H}_{\mathrm{mean}} = 8.59$ bits), and nonzero tolerances ($\pm 0.05$ pt, $\pm 0.25$ pt, $\pm 1$ px) report candidate-set reduction sensitivity rather than exact Bayesian mutual information. Vector PDFs compiled and redacted at 11 pt via PyMuPDF `apply_redactions()` yield up to **8.59 mean log-ratio bits** at $\pm 0.05\text{ pt}$ precision (leaving only 2.97–3.97 mean candidates), exceeding 22 pt raster PNGs ($\pm 0$ px) by roughly 2 bits. On `Liberation Sans` and `Liberation Serif`, 2048-UPM integer design advances quantize 11 pt glyph gaps onto coarser grid buckets, causing $\pm 0.05\text{ pt}$ and $\pm 0.25\text{ pt}$ tolerances to plateau near 6.16–6.46 bits. Sans tabular numerals equalize digit widths on `dates_ids` (`4.01–5.01` bits vector), whereas proportional digit spacing in `Caladea` retains **8.03 mean log-ratio bits** (4.40 mean matches). Constant fixed-width bars wide enough for all $N=1,000$ entries eliminate leakage on the measured horizontal width channel across all 18 font-entity pairs (1,000 matches, **0.00 bits** on that channel under the uniform closed-set model; other channels such as line breaks or context are outside this width test):

| Font Family | Entity | PDF 11pt ($\pm 0.05$pt) | PDF 11pt ($\pm 0.25$pt) | PNG 22pt ($\pm 0$px) | PNG 22pt ($\pm 1$px) | Fixed-Bar (Width Ch.) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| Carlito (Calibri-metric) | Names | **8.44 b** (3.3) | 6.47 b (13.7) | **6.41 b** (13.8) | 4.95 b (39.1) | 0.00 b (1000) |
| | Emails | **8.52 b** (3.2) | 6.61 b (13.1) | **6.65 b** (13.0) | 5.10 b (39.6) | 0.00 b (1000) |
| | Dates/IDs | **5.01 b** (33.4) | 4.97 b (34.5) | **4.95 b** (34.5) | 3.71 b (88.1) | 0.00 b (1000) |
| Caladea (Cambria-metric) | Names | **8.59 b** (3.2) | 6.51 b (13.3) | **6.50 b** (13.3) | 5.00 b (38.6) | 0.00 b (1000) |
| | Emails | **8.18 b** (4.0) | 6.50 b (13.6) | **6.55 b** (13.0) | 5.02 b (39.9) | 0.00 b (1000) |
| | Dates/IDs | **8.03 b** (4.4) | 5.63 b (23.2) | **5.74 b** (22.8) | 4.03 b (72.4) | 0.00 b (1000) |
| Roboto | Names | **8.25 b** (4.0) | 6.32 b (14.5) | **6.34 b** (14.7) | 4.87 b (40.7) | 0.00 b (1000) |
| | Emails | **8.45 b** (3.3) | 6.80 b (12.6) | **6.66 b** (13.0) | 5.22 b (37.2) | 0.00 b (1000) |
| | Dates/IDs | **4.91 b** (36.5) | 4.22 b (61.1) | **4.16 b** (64.3) | 3.51 b (109.7) | 0.00 b (1000) |
| Lib. Sans (Arial-metric) | Names | **6.16 b** (17.3) | 6.16 b (17.3) | **6.23 b** (16.5) | 4.84 b (40.7) | 0.00 b (1000) |
| | Emails | **6.46 b** (15.9) | 6.46 b (15.9) | **6.46 b** (15.5) | 5.09 b (40.2) | 0.00 b (1000) |
| | Dates/IDs | **4.01 b** (76.1) | 4.01 b (76.1) | **4.79 b** (51.8) | 3.75 b (105.9) | 0.00 b (1000) |
| Lib. Serif (Times-metric) | Names | **6.20 b** (16.3) | 6.13 b (17.3) | **6.46 b** (14.0) | 5.02 b (37.1) | 0.00 b (1000) |
| | Emails | **6.31 b** (15.3) | 6.19 b (16.5) | **6.19 b** (16.7) | 4.93 b (41.5) | 0.00 b (1000) |
| | Dates/IDs | **4.84 b** (39.0) | 4.84 b (39.0) | **5.07 b** (38.0) | 3.76 b (87.3) | 0.00 b (1000) |
| DejaVu Sans | Names | **8.59 b** (3.0) | 6.56 b (12.6) | **6.73 b** (11.1) | 5.24 b (31.3) | 0.00 b (1000) |
| | Emails | **8.49 b** (3.3) | 6.78 b (11.9) | **6.74 b** (12.6) | 5.29 b (34.2) | 0.00 b (1000) |
| | Dates/IDs | **4.64 b** (44.6) | 4.19 b (61.8) | **4.51 b** (48.3) | 3.78 b (86.1) | 0.00 b (1000) |

Raster leakage also rises monotonically with point size on $N=1,000$ synthetic names ($m=30$ targets, mean $\log_2(1000/k_i)$ bits):

| Size | Carlito Elim ($\pm 0$) | Carlito $\pm 0$ px | Carlito $\pm 1$ px | Roboto Elim ($\pm 0$) | Roboto $\pm 0$ px | Roboto $\pm 1$ px |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 11 pt | 97.31% | **5.51 b** | 3.99 b | 97.18% | **5.40 b** | 3.97 b |
| 14 pt | 97.89% | **5.84 b** | 4.33 b | 97.86% | **5.80 b** | 4.30 b |
| 18 pt | 98.26% | **6.12 b** | 4.65 b | 98.22% | **6.03 b** | 4.63 b |
| 22 pt | 98.62% | **6.41 b** | 4.95 b | 98.53% | **6.34 b** | 4.87 b |

![Multi-Font Corpus Leakage](./figures/fig8_multifont_corpus_leakage.png)
*Figure 8: (a) Mean per-target log-ratio bits across 3 closed corpora ($N=1,000$, $m=30$) for 6 system fonts comparing vector PDF 11 pt vs. raster PNG 22 pt against constant fixed-width bars on the width channel; (b) Raster font-size sensitivity across 11–22 pt.*

---

## 9. Evolution: Five-Rule Defensive Workflow & Pre-Publication Screening

To mitigate the failure modes measured in Sections 3–8, workflows should enforce five engineering controls alongside manual visual review of the final shared file:

1. **R1: Excise, Never Filter.** Overwrite sensitive pixels with flat opaque fill or fresh CSPRNG noise over padded bounds; prohibit blur, pixelation, linear-light mosaics, IIR filters, and swirl.
2. **R2: Enforce 100% Opacity & Constant-Width Bars.** Eliminate translucent strokes across sRGB and linear-RGB stacks and mask proportional text with full-line or constant-width bars so trailing glyph coordinates do not vary with secret width.
3. **R3: Strip Underlying PDF Text, Image XObjects & History.** Remove vector spans, covered embedded images (`PDF_REDACT_IMAGE_PIXELS`), XMP/Info metadata, and incremental history rather than drawing boxes, PencilKit stamps, or incremental ink annotations.
4. **R4: Fresh-Buffer Container Serialization.** Export into newly allocated PNG, JPEG, or WebP buffers, strip `oFFs`/`caNv`/EXIF/XMP metadata chunks, and verify zero trailing bytes past EOF.
5. **R5: Automated Pre-Publication Screening.** Run [`redaction_audit.py`](../auditor/redaction_audit.py) (Schema v2.0) as a pre-publication screening step checking PNG/JPEG/WebP trailing bytes, `oFFs`/`caNv` chunks, dark-box contrast deltas ($\Delta \le 80$), deterministic mosaic grid periodicity, PDF vector and `/AP` appearance-stream annotation overlays, incremental PDF revisions, embedded image XObjects, and unstripped metadata.

### 9.1 Auditor Reporting Contract & Scope of Guarantees

In `redaction_audit.py` Schema v2.0 (`POLICY_VERSION = 2.1.0`; see [`REPORTING_CONTRACT.md`](../auditor/REPORTING_CONTRACT.md)), the auditor omits any blanket `safe_to_publish` boolean. Each report separates `findings_outcome` (`no_findings` vs. `findings_detected`), `coverage_outcome` (`complete` vs. `incomplete`), per-check statuses (`completed`, `not_applicable`, `skipped`, `unsupported`, `failed`), blocking findings vs. advisory warnings, explicit `coverage.unverified_risks`, and CI exit codes (`0` non-blocked with complete required coverage, `1` blocked by findings, `2` input/CLI error, `3` blocked by incomplete required coverage, `4` both findings and incomplete coverage).

Neither these five rules nor `redaction_audit.py` proves or certifies an information-theoretic $\epsilon$ bound from Definition 1 on an arbitrary document. Exit code `0` rules out only the checked structural, pixel, and container defects; proportional-font width side channels, feathered stroke edges, arbitrary blur/warp filters, and surrounding contextual clues remain unverified without human visual inspection of the final shared artifact.

### 9.2 Post-v1.0.1 Synthetic Defensive Validation Pilots

Separate from the historical `v1.0.1-track01` benchmarks in Sections 3–8, we ran two sequential versioned synthetic-only pilots ([`PROTOCOL.md`](../defensive_validation/PROTOCOL.md)) enforcing strict template/workflow disjointness and policy freezing: Pilot 1 (`v1.0.0-pilot`, frozen policy `v2.0.0`, [`validation_results_v1.json`](../defensive_validation/validation_results_v1.json)) and Pilot 2 (`v1.1.0-pilot`, frozen policy `v2.1.0`, [`validation_results_v2.json`](../defensive_validation/validation_results_v2.json), 100% disjoint templates):

| Holdout Category (Suite / Policy) | Metric | Observed | 95% Exact CI |
| :--- | :--- | ---: | ---: |
| RQ1: Paired defensive workflows (v2.0.0 indep.) | Clean across all 5 axes | 4/4 | [0.398, 1.000] |
| RQ1: Incl. repeated invoice variants (v2.0.0) | Clean (descriptive) | 6/6 | N/A (clustered) |
| RQ1: Tight-box negative control (v2.0.0) | Flagged visual/layout divergence | 1/1 | N/A ($n=1$) |
| RQ2: Unsafe labeled in-scope (v2.0.0) | Blocked correctly | 5/5 | [0.478, 1.000] |
| RQ2: Unsafe labeled out-of-scope (v2.0.0) | Blocked / unverified listed | 0/2 / 2/2 | N/A ($n=2$) |
| RQ2: Clean redacted controls (v2.0.0) | Blocking false alarms | 0/6 | [0.000, 0.459] |
| RQ2: Benign dark graphics (v2.0.0) | Clean / warn / blocking FA | 3 / 1 / 1 of 5 | FA [0.005, 0.716] |
| RQ2: Incomplete / unsupported (v2.0.0) | Blocked non-cleanly | 3/3 | N/A ($n=3$) |
| RQ1: Fresh paired workflows (v2.1.0 indep.) | Clean across all 5 axes | 4/4 | [0.398, 1.000] |
| RQ1: Fresh tight-box neg. control (v2.1.0) | Flagged visual/layout divergence | 1/1 | N/A ($n=1$) |
| RQ2: Fresh unsafe in-scope (v2.1.0) | Blocked (incl. 3 adv. PDF) | 6/6 | [0.541, 1.000] |
| RQ2: Fresh unsafe out-of-scope (v2.1.0) | Blocked / unverified listed | 0/2 / 2/2 | N/A ($n=2$) |
| RQ2: Fresh clean controls (v2.1.0) | Blocking false alarms | 0/5 | [0.000, 0.522] |
| RQ2: Fresh benign dark graphics (v2.1.0) | Clean / warn / blocking FA | 5 / 1 / 0 of 6 | FA [0.000, 0.459] |
| RQ2: Fresh incomplete / unsupported (v2.1.0) | Blocked non-cleanly | 3/3 | N/A ($n=3$) |
| External OS & chat platforms | macOS, Slack, Telegram, mobile | 5 pending | Not run |

In Pilot 1 (`v2.0.0`), RQ1 was 4/4 clean (6/6 incl. variants; 1/1 negative divergence), and RQ2 blocked 5/5 in-scope unsafe and 3/3 incomplete/unsupported inputs with 0/6 clean-control false alarms, while exposing a 1/5 blocking false alarm on a dark slate PDF callout sidebar with white text (`PDF_TEXT_UNDER_OVERLAY`). Preserving `validation_results_v1.json` untouched, `POLICY_VERSION` was bumped to `2.1.0` so static vector dark drawings exempt overlapping text only when spans declare light luminance ($\ge 0.55$) and rendered 144 DPI pixels confirm visible bright glyphs over dark fill (never exempting annotations or dark boxes drawn over white text). On the fresh 100%-disjoint Pilot 2 holdout (`v2.1.0`), RQ1 remained 4/4 clean (1/1 negative divergence), RQ2 blocked 6/6 in-scope unsafe exports (including adversarial white-text-under-black-box, black-on-black, and dark-annotation-over-white-text PDFs) and 3/3 incomplete/unsupported inputs, emitted 0/5 clean-control false alarms, and reached 0/6 blocking false alarms on benign dark graphics (5/6 clean across three unseen light-on-dark PDF designs plus dark UI/footer rasters; 1/6 advisory warning on dark chart bars). Both pilots are small and synthetic; they do not prove universal safety or a population false-alarm rate on wild documents, and 5 external platform experiments remain pending.

---

## 10. Related Work, Scope & Reproducibility

**Relation to Prior Work:** Each underlying attack class builds on established literature. Lopresti and Spitz [22] analyzed character- and word-width narrowing under redaction boxes and discussed constant-width and reflow countermeasures. Hill et al. [6] introduced HMM recovery for mosaiced and blurred text; Mellema [7] released *Depix* for linear box-filter matching on pixelated screenshots; Bland et al. [8] quantified glyph-position and shift leakage across PDF redaction tools; and Buchanan [9] documented *aCropalypse* (CVE-2023-21036, discovered jointly with Simon Aarons after an earlier August 2022 report by Lucy Phipps, and mirrored in Windows Snipping Tool CVE-2023-28303). Rather than claiming priority over these attack classes or proving new cryptographic bounds, this work contributes a unified comparative measurement across 9 shipped desktop/PDF tools, 6 pinned open-source annotators, 15 manual OS/messaging captures, local JPEG/WebP codecs, and 6-font vector-versus-raster corpora, paired with an open Schema v2.0 pre-publication screening auditor and a separate synthetic defensive validation pilot.

**Threats to Validity & Scope:** Three validity boundaries apply. First, every filter and side-channel experiment targets synthetic text, credentials, and document cards; these results do not establish photographic face-identification recovery. Second, known-font deconvolution and Depix assume candidate charset and font priors, and lossy compression thresholds depend on stroke width. Third, our proprietary capture matrix reflects tested versions of Windows, Android, iOS, Discord, and WhatsApp (Standard); because closed apps update codecs and markup stacks silently, [`device_captures/`](../04-realworld-ecosystem-audit/device_captures/README.md) keeps our synthetic calibration templates, pre-baked probes, and companion CLI (`audit_device_captures.py`) open so reviewers or teams can re-audit new releases or additional apps (such as macOS Preview, Slack, or Telegram) under identical rules. Every measurement in `nothing-is-safe` runs strictly on locally generated synthetic fixtures.

To verify portable tests, auditor contract regressions, the defensive validation pilot, claim-ledger checks, historical SHA-256 immutability, and (when Playwright Chromium is installed) the static browser workbench:
```bash
python3 01-visual-redaction/scripts/verify_track01.py
python3 01-visual-redaction/paper/build_pdf.py
python3 01-visual-redaction/paper/build_pdf.py --anonymous
```

See [`benchmarks/PROVENANCE_INDEX.md`](../benchmarks/PROVENANCE_INDEX.md) for the complete table/figure provenance manifest and explicit separation between portable verification and manually collected captures.

---

## 11. References

1. N. Wiener (1949). *Extrapolation, Interpolation, and Smoothing of Stationary Time Series*. Technology Press of MIT and John Wiley & Sons.
2. W. H. Richardson (1972). *Bayesian-Based Iterative Method of Image Restoration*. JOSA 62(1):55–59. DOI: `10.1364/JOSA.62.000055`.
3. L. B. Lucy (1974). *An Iterative Technique for the Rectification of Observed Distributions*. Astron. J. 79(6):745–754.
4. C. E. Shannon (1948). *A Mathematical Theory of Communication*. Bell Syst. Tech. J. 27(3):379–423.
5. Z. Wang, A. C. Bovik, H. R. Sheikh, E. P. Simoncelli (2004). *Image Quality Assessment: From Error Visibility to Structural Similarity*. IEEE TIP 13(4):600–612.
6. S. Hill, Z. Zhou, L. Saul, H. Shacham (2016). *On the (In)effectiveness of Mosaicing and Blurring as Tools for Document Redaction*. PoPETs 2016(4):403–417. DOI: `10.1515/popets-2016-0047`.
7. S. Mellema (2020). *Depix: A PoC for a Technique to Recover Plaintext from Pixelized Screenshots*. GitHub (`https://github.com/spipm/Depixelization_poc`).
8. M. Bland, A. Iyer, K. Levchenko (2023). *Story Beyond the Eye: Glyph Positions Break PDF Text Redaction*. PoPETs 2023(3):43–61. DOI: `10.56553/popets-2023-0069`.
9. D. Buchanan (Mar. 2023). *Exploiting aCropalypse: Recovering Truncated PNGs*. Technical blog post (CVE-2023-21036, discovered jointly with S. Aarons; `https://www.da.vidbuchanan.co.uk/blog/exploiting-acropalypse.html`).
10. L. P. Deutsch (May 1996). *RFC 1951: DEFLATE Compressed Data Format Specification version 1.3*. IETF.
11. ISO/IEC 15948:2004 (PNG) & ISO 32000-1:2008 (PDF 1.7) International Standards.
12. ImageMagick Studio LLC (accessed Dec. 2026). *ImageMagick Image Processing Utilities (v6.9.12-98)*.
13. The GIMP Development Team (accessed Dec. 2026). *GNU Image Manipulation Program (v2.10.36) Script-Fu and GEGL Reference*.
14. Flameshot Contributors (2026-12-16). *Flameshot PixelateTool and MarkerTool Implementation (commit `b7919345`)*. GitHub.
15. ShareX Team (2026-11-30). *ShareX ImageEditor Effect Annotations (commit `9a806cad`)*. GitHub.
16. D. Porobic & ksnip Contributors (2026-12-15). *kImageAnnotator AnnotationPixelate and ImageBlurrer (commit `4bd6c3af`)*. GitHub.
17. Mozilla Foundation (2026-12-15). *PDF.js Display Annotation Editor Layer (commit `79cabe36`)*. GitHub.
18. M. Lee & First Look Media (2020-05-05). *pdf-redact-tools: Rasterized PDF Redaction Pipeline (commit `e407942f`)*. GitHub.
19. Freedom of the Press Foundation (2026-12-09). *Dangerzone: Sandboxed Document-to-Pixels Sanitization (commit `8ad2d42f`)*. GitHub.
20. Artifex Software Inc. (accessed Dec. 2026). *PyMuPDF and MuPDF Redaction API Documentation (v2.2)*.
21. Artifex Software Inc. (accessed Dec. 2026). *Ghostscript PDF Output Device Reference (v10.02.1)*.
22. D. Lopresti & A. L. Spitz (Jan. 2005). *Information Leakage Through Document Redaction: Attacks and Countermeasures*. Document Recognition and Retrieval XII (Proc. SPIE 5676):183–190.
