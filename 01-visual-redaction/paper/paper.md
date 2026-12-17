# The Illusion of Visual Erasure: An Empirical Security Analysis of Image, Document, and Container Redaction Failures, and a Formal Framework for Safe Redaction

**Author:** Aman Kumar (`@nighthawkk`), Independent Security Research  
**Repository:** `nighthawkk/nothing-is-safe` · Track 01 (`01-visual-redaction/`)  
**PDF Editions:** [paper.pdf](./paper.pdf) · [paper_anonymous.pdf](./paper_anonymous.pdf) · **LaTeX Source:** [paper.tex](./paper.tex) · **BibTeX:** [references.bib](./references.bib)

---

## Abstract

Visual redaction is routinely treated as an irreversible erasure boundary: practitioners blur credentials, mosaic faces, paint translucent dark marker strokes, draw opaque rectangles in PDFs, or crop sensitive screen regions and publish the result. In practice, widely deployed redaction workflows violate information-theoretic guarantees at one of three architectural layers:

1. **Signal-preserving linear or bijective transforms** (polar swirl, Gaussian blur, mosaic pixelation),
2. **Leaky overlay and metric channels** (unexcised PDF text or image streams, 8-bit alpha-blended highlighters, and proportional-font width oracles on 100%-opaque flattened boxes), and
3. **Container persistence bugs** (un-truncated trailing DEFLATE streams past PNG `IEND` or virtual-canvas crop chunks).

We formalize $\epsilon$-irreversible visual redaction and pair six deterministic synthetic attacks with an empirical study across 8 live desktop/PDF tools, 6 pinned open-source repositories, 15 end-to-end captures from proprietary OS editors and live chat services (Windows Snipping Tool/Photos/Edge, Android Markup/Photos, iOS Markup/Files PDF, Discord, and WhatsApp), a 7-codec JPEG/WebP re-encoding matrix, and a 6-font by 3-entity ($N=1,000$) vector-versus-raster corpus. Our measurements recover 100.0% of characters from ImageMagick blur/pixelation and GIMP 2.10 Gaussian blur, expose linear-RGB compositing in GIMP `gegl:pixelize` (18.8% naive sRGB vs. **100.0%** after IEC 61966-2-1 linearization), break default ShareX pixelation (98.75%) and ksnip 4-pass IIR blur (82.50%) while Flameshot's outer-fringe control stays at chance (3.75%), show that live WhatsApp JPEG transcoding preserves 97.6%/89.3% highlighter Ink F1 and 100.0% exact Depix recovery, recover 100% of text beneath Microsoft Edge `/Ink` and iOS Quartz `/Stamp` PencilKit PDF overlays, and leak 5.16 bits on real Snipping Tool/Android pen captures (up to 8.59 bits on vector PDFs). Finally, we expand [`redaction_audit.py`](../auditor/redaction_audit.py) to inspect annotation `/AP` appearance streams, PNG `oFFs`/`caNv` chunks, WebP trailers, incremental PDF revisions, and embedded image XObjects.

---

## 1. Introduction

Across engineering bug reports, journalism, legal discovery, and chat platforms, visual redaction is the primary barrier separating public artifacts from sensitive secrets. Security failures in redacted media stem from a flawed mental model that equates *human illegibility* with *mathematical unrecoverability*.

Each common heuristic fails under elementary signal processing, font-metric geometry, or container forensics: a Gaussian blur is linear convolution; a mosaic grid is a low-rank box-filter projection; a 95%- or 98%-opacity black marker preserves surviving 8-bit quantization steps; a tight solid `#000000` box over proportional text broadcasts exact glyph-width constraints; and an exported PDF or un-truncated PNG crop can preserve hidden layers or bytes past `IEND`. Sections 2–5 formalize and quantify six synthetic vectors, Sections 6–8 test deployed software, open-source annotators, lossy codecs, and multi-font corpora, and Sections 9–11 define our five-rule standard and open auditor.

---

## 2. Threat Model & Formalism

Consider a source artifact $X$ containing a sensitive target region $S$ drawn from candidate universe $\mathcal{U}$ with prior $P(S)$ and Shannon entropy $H(S)$. A redaction operator $\mathcal{R}(X)$ outputs a published artifact $Y$.

> **Definition ($\epsilon$-Irreversible Visual Redaction):** A redaction mechanism $\mathcal{R}$ is $\epsilon$-irreversible with respect to $S$ and adversary class $\mathcal{A}$ iff
> $$I(S;\,\mathcal{R}(X) \mid X \setminus S) \le \epsilon \iff H(S \mid Y, \mathrm{ctx}) \ge H(S) - \epsilon.$$

Whenever $\mathcal{R}$ is a deterministic linear operator (Gaussian blur, box averaging) or bijective coordinate map (polar swirl), conditional mutual information remains high unless quantization destroys distinguishability. Even if $\mathcal{R}$ zeroes every pixel inside bounding box $B$, $\epsilon$-irreversibility still fails when $B$'s dimensions or surrounding glyph offsets depend on $S$, or when original compressed chunks survive outside the parser's display viewport.

![Track 01 Visual Redaction Comparison](./figures/fig1_visual_showcase.png)
*Figure 1: Visual comparison across all six synthetic redaction failure modes studied in Track 01: original synthetic input (left), naive "redacted" output (center), and mathematical or forensic recovery (right).*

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
Linearity of convolution implies $G_\sigma * \sum_p I_p(c_p) = \sum_p (G_\sigma * I_p(c_p))$. Across 10 randomized 8-character synthetic tokens over $|\Sigma|=37$, precomputed blurred-glyph beam decoding ($W=12$) with future-tail expectation recovers 100.0% of characters and 100% of full tokens up to $\sigma = 5.0\text{ px}$, and 95.0% character accuracy at $\sigma = 7.0\text{ px}$:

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
Because block averaging zeroes pixel differences strictly inside grid cells, selecting the largest block size $b$ whose interior jump energy ratio falls below $10^{-3}$ detects exact grid size and sub-block phase $(o_x, o_y)$ with 100% accuracy across all 70 test runs, while linear block-matching beam search achieves 100.0% recovery up to $10 \times 10$ blocks:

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
Even with 100%-opaque `#000000` boxes ($\Delta = 0$), measuring the visible pixel gap between surrounding proportional-font anchor glyphs across 25 random targets from a 500-identity synthetic directory ($H_0 = 8.966$ bits) collapses the candidate pool, whereas constant fixed-width bars leak 0.00 bits:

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

## 6. Real-World Toolchains & Open-Source Code Audit

To test whether synthetic vulnerabilities persist in production software, we pair headless execution of 8 deployed imaging and PDF tools with a pinned source-code audit across 6 widely used open-source repositories.

### 6.1 Live Desktop Image Editors: Gamma & Container Pitfalls

Executing ImageMagick 6.9.12 recovers 100.0% of characters on blurred ($\sigma = 3..4$) and scaled ($b = 6, 8$) tokens, achieves blind swirl inversion at 25.36 dB PSNR (2.424 vs. 2.443 rad), and recovers 99.81% binary contrast on a 95%-opaque draw rectangle ($\Delta = 12$). Cropping without `+repage` retains full canvas geometry inside a PNG `caNv` virtual-canvas chunk flagged by our updated auditor.

GIMP 2.10.36 via Script-Fu reveals a gamma-compositing pipeline difference: GIMP evaluates `gegl:pixelize` and translucent layers in linear RGB light rather than uint8 sRGB. Naive sRGB Depix falls to **18.75%** character accuracy (**0.0%** exact tokens) on an 8×8 GIMP-pixelized strip because linear light shifts intermediate edge pixels roughly 45 uint8 levels brighter. Converting candidate glyph templates through IEC 61966-2-1 linearization before block summation restores **100.0% character and 100.0% exact token accuracy**. Similarly, a 95%-opaque GIMP black layer retains $\Delta = 61$ levels ($5\times$ brighter than sRGB blending) and leaks **99.55%** binary match accuracy, while 100%-opaque compositing leaves $\Delta = 0$.

### 6.2 Document Exporters & PDF Processing Pipelines

LibreOffice Writer 24.2.7, Inkscape 1.2.2, and Headless Chromium all emit 100% (2/2) extractable secret tokens beneath black visual overlays. Ghostscript 10.02.1 `-sDEVICE=pdfwrite`, `qpdf --linearize`, and `pikepdf` preserve masked text verbatim, whereas Ghostscript `png16m` at 150 DPI reduces extractable text to 0.0%. Testing PyMuPDF 2.2 across four modes isolates exact structural failure classes: `draw_rect` (Mode A) leaks vector text and metadata; `apply_redactions(images=PDF_REDACT_IMAGE_NONE)` (Mode B) deletes vector text while leaving an unexcised embedded image XObject underneath the box; `saveIncr()` (Mode C) wipes the latest page revision while exposing prior secrets in incremental history; and only Mode D (`images=PDF_REDACT_IMAGE_PIXELS`, `set_metadata({})`, `del_xml_metadata()`, `garbage=4`) passes all checks with zero findings:

| Tool & Version | Operation / Flag | Config / Target | Measured Result | Audit Verdict |
| :--- | :--- | :--- | :--- | :--- |
| ImageMagick 6.9.12 | `-gaussian-blur` / `-scale` | $\sigma=4.0$; $b=8$ | **100.0%** / **100.0%** char | Binary leak |
| ImageMagick 6.9.12 | `-swirl 140` / `-crop` / draw | +64+112; $\alpha=95\%$ | **25.36 dB**; `caNv`; **99.81%** | FAIL (`caNv`, $\alpha=95\%$) |
| GIMP 2.10.36 | `gegl:pixelize` / `plug-in-gauss` | Lin-light $b=8$; 9 px | sRGB 18.8% vs. Lin **100.0%**; **100.0%** | Linear-light shift |
| GIMP 2.10.36 | Overlay layers (95% / 100%) | Linear-light fill | 95%: $\Delta=61$ (**99.55%**); 100%: $\Delta=0$ | FAIL 95% / SAFE 100%* |
| LibreOffice 24.2.7 | HTML to PDF black box | Default `--convert-to pdf` | **100%** text (2/2) | FAIL (PDF overlay) |
| Inkscape 1.2.2 | SVG `<rect>` over `<text>` | Default `--export-type=pdf` | **100%** text (2/2) | FAIL (PDF overlay) |
| Chromium Headless | Print-to-PDF overlay | `page.pdf()` | **100%** text (2/2) | FAIL (PDF overlay) |
| Ghostscript 10.02.1 | `pdfwrite` vs. `png16m` 150 DPI | Re-distill vs. rasterize | `pdfwrite` **100%** vs. `png16m` **0%** | FAIL / PASS (raster) |
| `qpdf` 11.9 / `pikepdf` 10.18 | `--linearize` / save | Structural PDF rewrite | **100%** text preserved | FAIL (overlay intact) |
| PyMuPDF 2.2 Modes A–D | `draw_rect` / `apply_redactions` | None / Incr / Full Scrub | A: text; B: XObj; C: rev; **D: PASS `[]`** | A–C FAIL; **D PASS** |

*\*GIMP 100% overlay clears interior contrast ($\Delta = 0$) while still retaining PNG text chunks until stripped.*

### 6.3 Pinned Open-Source Audit & Upstream Algorithm Attacks

| Tool | Repository | Pinned Commit | Source Location | Default Mechanism | Security Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Flameshot | `flameshot-org/flameshot` | `b7919345` (2026-12-16) | `src/tools/pixelate/pixelatetool.cpp:101-222` | `std::mt19937(42)` noise + outer 1-px fringe | **SAFE** (interior un-sampled) |
| ShareX | `ShareX/ShareX` | `9a806cad` (2026-11-30) | `ShareX.ImageEditor/.../PixelateAnnotation.cs:40,47-59` | `Amount=10`, Skia Linear down / Nearest up | **VULNERABLE** |
| ksnip / kImageAnnotator | `ksnip/kImageAnnotator` | `4bd6c3af` (2026-12-15) | `src/annotations/misc/ImageBlurrer.cpp:29-111` | `factor=10`, $\alpha=11$, 4-pass separable IIR | **VULNERABLE** |
| Mozilla PDF.js | `mozilla/pdf.js` | `79cabe36` (2026-12-15) | `src/display/editor/ink.js`, `highlight.js:28-49` | Overlay annotation over intact PDF text | **VULNERABLE** |
| `pdf-redact-tools` | `firstlookmedia/pdf-redact-tools` | `e407942f` (2020-05-05) | `pdf-redact-tools:54-76` | `convert -density 128 -flatten` raster PDF | **SAFE** (stream/rev; bar width manual) |
| Dangerzone | `freedomofpress/dangerzone` | `8ad2d42f` (2026-12-09) | `dangerzone/isolation_provider/container.py` | Sandboxed `doc_to_pixels` + clean PDF rebuild | **SAFE** boundary |

Attacking faithful Python ports of ShareX `PixelateAnnotation` and kImageAnnotator 4-pass IIR `ImageBlurrer` breaks upstream defaults, while Flameshot's default outer-fringe noise stays at chance:

| Upstream Algorithm | Parameter | Beam Char Acc | Exact 8-Char Tokens |
| :--- | :--- | ---: | ---: |
| ShareX `PixelateAnnotation` | `pixelSize=6` | **100.00%** | 100% |
| ShareX `PixelateAnnotation` | `pixelSize=8` | **100.00%** | 100% |
| ShareX `PixelateAnnotation` | `pixelSize=10` (default) | **98.75%** | 90% |
| ShareX `PixelateAnnotation` | `pixelSize=12` | **91.25%** | 60% |
| kImageAnnotator 4-pass IIR Blur | `factor=4` ($\alpha=17$) | **100.00%** | 100% |
| kImageAnnotator 4-pass IIR Blur | `factor=6` ($\alpha=15$) | **97.50%** | 80% |
| kImageAnnotator 4-pass IIR Blur | `factor=8` ($\alpha=13$) | **90.00%** | 40% |
| kImageAnnotator 4-pass IIR Blur | `factor=10` (default, $\alpha=11$) | **82.50%** | 30% |
| kImageAnnotator 4-pass IIR Blur | `factor=12` ($\alpha=9$) | **48.75%** | 0% |
| Flameshot `PixelateTool` (safe control) | `useInsecurePixelate=false`, `size=3` | **3.75%** | 0% |

![Real-World OSS Algorithm Attacks](./figures/fig6_realworld_tool_matrix.png)
*Figure 6: (a) Recovered character accuracy across live tools and pinned OSS algorithms vs. Flameshot's default outer-fringe control; (b) Beam recovery sweeps across ShareX `pixelSize` and ksnip `obfuscateFactor`.*

### 6.4 Live Proprietary OS & Messaging Platform Captures

To measure closed-source consumer tools directly alongside headless Linux utilities, we collected and audited 15 synthetic captures across five live platforms: Windows (Snipping Tool, Photos, Microsoft Edge PDF), Android (Markup Pen, Photos Crop), iOS (Photos Markup Highlighter, Files PDF Markup), Discord (Desktop/Web), and WhatsApp (Standard Desktop/Web).

**OS Editors & PDF Annotation Evasion:** Both Microsoft Edge PDF Draw and iOS Files PDF Markup leave 100% of masked text intact underneath drawn strokes. Edge appends an incremental revision containing a PDF `/Ink` annotation plus the editor's local timezone offset, exact timestamp, and UUID. iOS Quartz PDFContext rewrites the file using a removable `/Subtype /Stamp` annotation carrying an empty color array (`/C=[]`), painting dark strokes solely inside an `/AP` appearance Form XObject alongside an `/AAPL:AKExtras` (`/PPK`) PencilKit blob. That empty color array initially bypassed our color-based PDF check until we extended `redaction_audit.py` to render annotation `/AP` pixmaps, which then recovered both covered secrets verbatim. On raster images, Windows Photos and Android Photos crops confirmed post-CVE-2023-21036/28303 hardening (0 trailing bytes and 0 EXIF thumbnails), and 3 overlapping iOS black highlighter passes saturated the stroke core (`median=0`) while leaking feathered endcaps (`max=36` on `S`, `24` on `7`). Both Windows Snipping Tool filled shapes and freehand Android black pen strokes produced opaque cores yet preserved exact surrounding glyphs (`129 px` anchor gap), eliminating **97.20%** of our $N=1,000$ synthetic names (28 matches, **5.16 bits leaked**, containing the true target).

**Live Chat Pipelines (Discord & WhatsApp):** Uploading our four pre-baked probes to Discord and WhatsApp exposed a clean split between container hygiene and pixel security. Both services re-encoded uploads, stripping all 143,118 trailing *aCropalypse* bytes and the 160×120 uncropped EXIF thumbnail/`UserComment`. Yet Discord losslessly preserved **100.0% / 94.3%** Interior Ink F1 on 95%/98% highlighter bands and **100.0%** exact Depix decoding (`K7M4-P9R2`). Even WhatsApp Standard JPEG transcoding (Skia $Q \approx 90$, `q0[0]=3`) left **97.6% / 89.3%** Interior Ink F1 (both hidden tokens cleanly legible) and **0 pixel error** on $8 \times 8$ pixelation (`100.0%` exact Depix recovery), because $8 \times 8$ mosaic cells coincide with JPEG's $8 \times 8$ DCT grid (zero AC energy).

| Platform / App | Tested Workflow / Probe | Export Output | Measured Forensic Result | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| Microsoft Edge (Win) | PDF Draw (`/Ink` + incr save) | 13,102 B PDF | **100%** text under `/Ink`; local TZ/UUID | FAIL (overlay) |
| Windows Snipping Tool | Filled black shape (tight box) | 42,408 B PNG | $\Delta=0$; **129 px** gap: **97.20%** elim (5.16 b) | Width leak |
| Windows Photos | In-place crop above Y=300 | 34,275 B PNG | 0 trailing B; 0 metadata chunks | PASS (patched) |
| Android Markup | Freehand black pen (tight) | 56,031 B JPG | Opaque core; **129 px** gap: **97.20%** elim (5.16 b) | Width leak |
| Android Photos | Crop above Y=300 | 39,362 B JPG | 0 trailing EOI B; 0 EXIF/thumb | PASS (patched) |
| iOS Files PDF Markup | PencilKit `/Stamp` (`/AP` + `/PPK`) | 57,344 B PDF | **100%** text (3/3); empty `/C` bypassed v1 check | FAIL (`/AP` check) |
| iOS Photos Markup | Black highlighter (3 passes) | 54,723 B JPG | Core `med=0`; feathered edge `max=36`/`24` | Edge leak |
| Discord (Desktop/Web) | 95%/98% marker & $8\times8$ pixel | PNG re-encode | 95%: **100.0%**, 98%: **94.3%** F1; Depix **100%** | FAIL (pixel) |
| Discord (Desktop/Web) | *aCropalypse* & EXIF thumb | PNG / JPG | 143 KiB trailer -> 0 B; 160×120 thumb stripped | PASS (container) |
| WhatsApp (Standard) | 95%/98% marker & $8\times8$ pixel | JPEG ($Q\approx 90$) | 95%: **97.6%**, 98%: **89.3%** F1; Depix **100%** (`diff=0`) | FAIL (pixel) |
| WhatsApp (Standard) | *aCropalypse* & EXIF thumb | JPEG transcode | 143 KiB trailer -> 0 B; 160×120 thumb stripped | PASS (container) |

---

## 7. Lossy Compression & Chat Platform Resilience

Evaluating full marker rectangles under JPEG or WebP compression produces misleading ~80.3% majority-background matches from $8 \times 8$ DCT ringing along the outer box boundary even after interior text is erased. Eroding the ROI by 6 px to isolate interior stroke recovery (**Interior Ink F1**) exposes the true compression cliff: PNG keeps **94.0%** Ink F1 at $\alpha = 99.8\%$, while every JPEG and WebP codec drops cleanly to **0.0%** Ink F1 once $\alpha \ge 99.5\%$ erases the 1-level interior contrast. At realistic UI opacities ($\alpha \le 99.0\%$), JPEG Q=75 still leaks **68.2%–94.0%** Ink F1:

| Opacity $\alpha$ | PNG Lossless | JPEG Q=95 (4:4:4) | JPEG Q=85 (4:2:0) | JPEG Q=75 (4:2:0) | WebP Q=85 | WebP Q=75 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 80.0% | **96.8%** | 96.5% | 96.5% | 96.2% | 96.7% | 96.4% |
| 95.0% | **97.1%** | 95.6% | 94.2% | 94.0% | 93.4% | 90.0% |
| 98.0% | **95.4%** | 85.5% | 82.3% | 79.4% | 85.8% | 72.0% |
| 99.0% | **97.1%** | 78.5% | 72.5% | 68.2% | 73.6% | 59.2% |
| 99.5% | **92.6%** | 0.0%  | 0.0%  | 0.0%  | 0.0%  | 0.0%  |
| 99.8% | **94.0%** | 0.0%  | 0.0%  | 0.0%  | 0.0%  | 0.0%  |

Gaussian blur beam decoding scores **100.0% character and 100% exact token recovery** up to $\sigma = 4.0\text{ px}$ and **98.75%** (90% tokens) at $\sigma = 5.0\text{ px}$ identically across all 7 codecs. On mosaiced tokens, strict zero-gradient grid detection drops to **0.0%** across every lossy codec for $b \ge 6$, whereas compression-tolerant peak boundary-to-interior jump detection restores **100.0% grid detection and 100.0% exact token recovery** across all 7 codecs up to $b = 10\text{ px}$. While raw PNG passthrough preserves 142,409 trailing *aCropalypse* bytes, server transcoding to fresh PNG (67,291 B), JPEG Q=85 (27,410 B), or WebP Q=85 (15,318 B) eliminates all post-EOF data.

![Compression Resilience Matrix](./figures/fig7_compression_heatmaps.png)
*Figure 7: (a) 6-px eroded Highlighter Interior Ink F1 across opacity and 7 codecs; (b) Gaussian blur beam accuracy invariance; (c) Compression-tolerant Depix recovery across block sizes.*

---

## 8. Multi-Font & Multi-Entity Width Oracle ($N=1,000$)

Testing 6 system fonts across 3 synthetic corpora of $N=1,000$ records ($H_0 = \log_2 1000 = 9.966$ bits) generalizes the width side-channel from Section 4.3. Vector PDFs compiled and redacted at 11 pt via PyMuPDF `apply_redactions()` leak up to **8.59 bits** at $\pm 0.05\text{ pt}$ precision (leaving only 2.97–3.97 mean candidates), exceeding 22 pt raster PNGs by roughly 2 bits. On `Liberation Sans` and `Liberation Serif`, 2048-UPM integer design advances quantize 11 pt glyph gaps onto coarser grid buckets, causing $\pm 0.05\text{ pt}$ and $\pm 0.25\text{ pt}$ tolerances to plateau near 6.16–6.46 bits. Sans tabular numerals equalize digit widths on `dates_ids` (`4.01–5.01` bits vector), whereas proportional digit spacing in `Caladea` retains **8.03 bits** (4.40 mean matches). Constant fixed-width bars eliminate leakage across all 18 font-entity pairs (1,000 matches, **0.00 bits**):

| Font Family | Entity | PDF 11pt ($\pm 0.05$pt) | PDF 11pt ($\pm 0.25$pt) | PNG 22pt ($\pm 0$px) | PNG 22pt ($\pm 1$px) | Fixed-Safe |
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

Raster leakage also rises monotonically with point size on $N=1,000$ synthetic names:

| Size | Carlito Elim ($\pm 0$) | Carlito $\pm 0$ px | Carlito $\pm 1$ px | Roboto Elim ($\pm 0$) | Roboto $\pm 0$ px | Roboto $\pm 1$ px |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 11 pt | 97.31% | **5.51 b** | 3.99 b | 97.18% | **5.40 b** | 3.97 b |
| 14 pt | 97.89% | **5.84 b** | 4.33 b | 97.86% | **5.80 b** | 4.30 b |
| 18 pt | 98.26% | **6.12 b** | 4.65 b | 98.22% | **6.03 b** | 4.63 b |
| 22 pt | 98.62% | **6.41 b** | 4.95 b | 98.53% | **6.34 b** | 4.87 b |

![Multi-Font Corpus Leakage](./figures/fig8_multifont_corpus_leakage.png)
*Figure 8: (a) Mean leaked entropy across 3 entity lists for 6 system fonts comparing vector PDF 11 pt vs. raster PNG 22 pt against fixed-width safe bars; (b) Raster font-size sensitivity across 11–22 pt.*

---

## 9. Evolution: Five-Rule Safe-Redaction Standard

1. **R1: Excise, Never Filter.** Overwrite sensitive pixels with flat opaque fill or fresh CSPRNG noise over padded bounds; prohibit blur, pixelation, linear-light mosaics, IIR filters, and swirl.
2. **R2: Enforce 100% Opacity & Fixed-Width Bars.** Eliminate translucent strokes across sRGB and linear-RGB stacks and mask proportional text with constant full-line bars independent of secret width.
3. **R3: Strip Underlying PDF Text, Image XObjects & History.** Remove vector spans, covered embedded images (`PDF_REDACT_IMAGE_PIXELS`), XMP/Info metadata, and incremental history rather than drawing boxes, PencilKit stamps, or incremental ink annotations.
4. **R4: Fresh-Buffer Container Serialization.** Export into newly allocated PNG, JPEG, or WebP buffers, strip `oFFs`/`caNv`/EXIF/XMP metadata chunks, and verify zero trailing bytes past EOF.
5. **R5: Automated Pre-Publication Auditing.** Gate exports through [`redaction_audit.py`](../auditor/redaction_audit.py) checking PNG/JPEG/WebP trailing bytes, `oFFs`/`caNv` chunks, dark-box contrast deltas ($\Delta \le 80$), mosaic grid periodicity, PDF vector and `/AP` appearance-stream annotation overlays, incremental PDF revisions, embedded image XObjects, and unstripped metadata.

---

## 10. Related Work, Scope & Reproducibility

Prior work established statistical HMM attacks on blurred and mosaiced text [6], linear block matching for pixelation [7], PDF glyph-positioning leakage [8], and PNG truncation recovery [9]. This study bridges synthetic proofs-of-concept with deployed imaging tools, pinned open-source annotators, 15 end-to-end captures from proprietary OS editors and live chat services, lossy codecs, and multi-font corpora.

Two validity boundaries apply. Known-font deconvolution and Depix assume candidate charset and font priors, and lossy compression thresholds depend on stroke width. Our proprietary capture matrix reflects current versions of Windows, Android, iOS, Discord, and WhatsApp (Standard); because closed apps update codecs and markup stacks silently, [`device_captures/`](../04-realworld-ecosystem-audit/device_captures/README.md) keeps our synthetic calibration templates, pre-baked probes, and companion CLI (`audit_device_captures.py`) open so reviewers or teams can re-audit new releases or additional apps (such as macOS Preview, Slack, or Telegram) under identical rules. Every measurement in `nothing-is-safe` runs strictly on locally generated synthetic fixtures.

To reproduce all experiments, tests, live-capture audits, and PDF builds (including anonymized `--anonymous` CFP drafts):
```bash
python3 -m pytest -v 01-visual-redaction/tests/test_track1.py
python3 01-visual-redaction/benchmarks/run_all_benchmarks.py
python3 01-visual-redaction/04-realworld-ecosystem-audit/run_realworld_benchmarks.py
python3 01-visual-redaction/04-realworld-ecosystem-audit/device_captures/audit_device_captures.py --samples-dir 01-visual-redaction/04-realworld-ecosystem-audit/device_captures/samples
python3 01-visual-redaction/paper/build_pdf.py
python3 01-visual-redaction/paper/build_pdf.py --anonymous
```

---

## 11. References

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
12. ImageMagick Studio LLC (2026). *ImageMagick Image Processing Utilities (v6.9.12)*.
13. The GIMP Development Team (2026). *GNU Image Manipulation Program (v2.10) Script-Fu and GEGL Reference*.
14. Flameshot Contributors (2026). *Flameshot PixelateTool and MarkerTool Implementation (commit `b7919345`)*. GitHub.
15. ShareX Team (2026). *ShareX ImageEditor Effect Annotations (commit `9a806cad`)*. GitHub.
16. D. Porobic & ksnip Contributors (2026). *kImageAnnotator AnnotationPixelate and ImageBlurrer (commit `4bd6c3af`)*. GitHub.
17. Mozilla Foundation (2026). *PDF.js Display Annotation Editor Layer (commit `79cabe36`)*. GitHub.
18. M. Lee & First Look Media (2020). *pdf-redact-tools: Rasterized PDF Redaction Pipeline (commit `e407942f`)*. GitHub.
19. Freedom of the Press Foundation (2026). *Dangerzone: Sandboxed Document-to-Pixels Sanitization (commit `8ad2d42f`)*. GitHub.
20. Artifex Software Inc. (2026). *PyMuPDF and MuPDF Redaction API Documentation*.
21. Artifex Software Inc. (2026). *Ghostscript PDF Output Device Reference (v10.02)*.
