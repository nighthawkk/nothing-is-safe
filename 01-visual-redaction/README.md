# Track 01 · Visual & Document Redaction

[![arXiv](https://img.shields.io/badge/arXiv-2612.30426-b31b1b.svg)](https://arxiv.org/abs/2612.30426)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25390185.svg)](https://doi.org/10.5281/zenodo.25390185)

Image filters, translucent overlays, tight proportional-font black boxes, and naive file cropping look destructive to human eyes while preserving mathematical, geometric, or container-level information sufficient for full or partial recovery.

Track 01 provides three core reproducible PoC labs, a real-world tool, open-source & live device/chat audit suite (`04-realworld-ecosystem-audit/`), a quantitative benchmark & figure generator, a citable research paper ([arXiv `2612.30426`](https://arxiv.org/abs/2612.30426) · [Zenodo DOI `10.5281/zenodo.25390185`](https://doi.org/10.5281/zenodo.25390185) · [SSRN Preprint](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7837598) · [PDF](./paper/paper.pdf) · [Anonymous Draft](./paper/paper_anonymous.pdf) · [Markdown](./paper/paper.md) · [LaTeX](./paper/paper.tex)), a defensive pre-publication auditor ([`redaction_audit.py`](./auditor/redaction_audit.py)), and a live interactive browser workbench ([Hosted Live](https://nighthawkk.github.io/nothing-is-safe/) · [`demo/index.html`](./demo/index.html)).

> **Synthetic-data-only:** Every script, benchmark, real-tool pipeline test, and live demo generates and attacks local synthetic fixtures exclusively.

---

## Key Empirical Findings (`benchmarks/results.json` & `benchmarks/realworld_results.json`)

| Attack Vector | Myth Broken | Measured Reversal Result | Real Engineering Fix |
| :--- | :--- | :--- | :--- |
| **Polar Swirl** (`01-blur-pixelation-swirl/`) | Swirl warps destroy document text | Blind `cos²(2φ)` solver recovers θ within `≤ 0.018` (`28.66–30.70 dB` PSNR across `θ = 0.5..4.0`) | Overwrite region with uniform flat fill or noise |
| **Gaussian Blur** (`01-blur-pixelation-swirl/`) | Blur `σ ≥ 3` destroys monospace secrets | Wiener/RL restores edges; linear known-font beam achieves **100.0% exact token recovery up to `σ = 5.0 px`** (`95.0%` char acc at `σ = 7.0`) | Never use blur as redaction; excise pixels cleanly |
| **Mosaic Pixelation** (`01-blur-pixelation-swirl/`) | Mosaic averaging erases characters | Blind grid detector achieves **100% phase recovery**; linear block beam achieves **100.0% recovery up to `10×10` blocks** | Overwrite bounding boxes completely |
| **PDF Overlays** (`02-blackbox-pdf-highlighter/`) | Black rectangles over PDF text hide secrets | Stream & glyph-bbox intersection recovers **100%** of hidden fields verbatim | Strip text, embedded XObjects, and incremental revisions |
| **Alpha Highlighters** (`02-blackbox-pdf-highlighter/`) | 98% dark marker strokes hide text | **99.73%** Otsu recovery at `98%` (`Δ = 5`) and **95.66%** even at `99.8%` (`Δ = 1`), hitting zero strictly at `α = 100%` | Enforce strict `100%` opacity (`Δ = 0`) |
| **Flattened Black-Box Width** (`02-blackbox-pdf-highlighter/`) | 100% opaque `#000000` boxes leak nothing | Proportional-font anchor gap eliminates **98.26%** (`±0 px`) to **95.94%** (`±1 px`) of 500 synthetic identities (`4.80–6.09 bits` leaked) | Anchor trailing text independently via **fixed full-line bars** (`0.00 bits` leaked) |
| ***aCropalypse* PNG Crop** (`03-acropalypse-png-crop/`) | Cropping deletes cropped-out bottom half | Trailing DEFLATE bitstream resync recovers **73.75%** (`15%–25%` crop), **61.46%** (`35%` crop, `MAE 1.95`), and **38.54%** (`50%` crop) | Re-encode into fresh buffer and strip post-`IEND`/`EOI` trailing bytes |
| **Live Real Tools** (`04-realworld-ecosystem-audit/`) | Production editors/exporters sanitize redactions | ImageMagick blur/scale (`100.0%`), GIMP linear-light `gegl:pixelize` (`100.0%` after IEC 61966-2-1 linearization), LibreOffice/Inkscape/Chromium (`100%`), PyMuPDF Modes A–C all leak | Rasterize safely or run PyMuPDF Mode D (`images=PIXELS`, metadata scrub, `garbage=4`) |
| **OSS Code Audit** (`04-realworld-ecosystem-audit/`) | Open-source screenshot annotators use safe pixelation | Default ShareX (`b=10`) leaks **98.75%** char and ksnip IIR blur (`f=10`) leaks **82.50%**, while Flameshot outer-fringe noise stays at chance (**3.75%**) | Adopt non-sampling PRNG fills or container-isolated pixelizers (Dangerzone) |
| **JPEG/WebP Codecs** (`04-realworld-ecosystem-audit/`) | Chat compression destroys blur/pixel/marker leaks | Blur stays **100%** (`σ ≤ 4.0`) and peak-jump Depix stays **100%** (`b ≤ 10`) across 7 codecs; 6-px Interior Ink F1 holds `68.2%–94.0%` at `99%` alpha before zeroing at `99.5%` | Do not rely on JPEG/WebP re-encoding to erase low-frequency leaks |
| **6-Font Corpus (`N=1,000`)** (`04-realworld-ecosystem-audit/`) | Width oracle only affects single-font toy tests | Across 6 real fonts and 3 entity lists (`H₀ = 9.97 b`), 11 pt vector PDFs leak up to **8.59 bits** and 22 pt PNGs leak up to **6.74 bits** (`0.00 b` with fixed bars) | Replace tight boxes with uniform constant-width bars across every font |
| **Live OS & Chat Captures (15 samples)** (`device_captures/samples/`) | Consumer OS editors and chat apps erase naive redactions | Edge `/Ink` & iOS Quartz `/Stamp` (`/AP` + `/PPK`) leak **100%** PDF text; Snipping Tool & Android pen leak **5.16 bits** (`97.2%` elim); Discord (`100%/94.3%`) & WhatsApp Std JPEG (`97.6%/89.3%` F1, `100%` Depix `diff=0`) preserve pixel leaks while stripping trailers/EXIF | Audit PDF `/AP` streams, flatten with full-line bars, never trust chat transcoding to hide markers or mosaics |

---

## Quick Start

### 1. Install Dependencies
```bash
python3 -m pip install -r 01-visual-redaction/requirements.txt
```

### 2. Run Individual Lab PoCs & Ecosystem Audit
```bash
# Lab 01-01: Swirl, Gaussian Blur & Mosaic Pixelation Reversal
python3 01-visual-redaction/01-blur-pixelation-swirl/cli.py

# Lab 01-02: PDF Overlay Audit, Alpha Highlighter Stretch & Font-Width Oracle
python3 01-visual-redaction/02-blackbox-pdf-highlighter/cli.py

# Lab 01-03: aCropalypse (CVE-2023-21036) PNG Recovery & Sanitizer
python3 01-visual-redaction/03-acropalypse-png-crop/cli.py

# Real-World Suite: Live Tools, OSS Audits, Compression Curves & 6-Font Corpus
python3 01-visual-redaction/04-realworld-ecosystem-audit/run_realworld_benchmarks.py

# Audit Live OS & Messaging Captures (Windows, Android, iOS, Discord, WhatsApp)
python3 01-visual-redaction/04-realworld-ecosystem-audit/device_captures/audit_device_captures.py
```

### 3. Run the Defensive Pre-Publication Auditor
`redaction_audit.py` inspects PNG, JPEG, WebP, and PDF exports (`PNG_OFFS_CROP_OFFSET` for `oFFs`/`caNv`, `WEBP_TRAILING_BYTES`/`WEBP_METADATA_PRESENT`, `ALPHA_HIGHLIGHTER_LEAK` up to `Δ = 80`, `PDF_TEXT_UNDER_OVERLAY` including `/AP` appearance streams on iOS `/Stamp` annotations, `PDF_INCREMENTAL_REVISION_LEAK`, `PDF_EMBEDDED_IMAGE_UNDER_OVERLAY`, and `PDF_METADATA_PRESENT`):
```bash
# Audit any PNG, JPEG, WebP, or PDF before publishing (exit code 1 on leaks)
python3 01-visual-redaction/auditor/redaction_audit.py path/to/file.png

# Apply provably safe full-line opaque redaction + clean PNG re-export
python3 01-visual-redaction/auditor/redaction_audit.py input.png --safe-redact-box 160,35,450,82 --out clean.png
```

### 4. Run Tests, Benchmarks & Paper Build (Standard + Double-Blind CFP)
```bash
python3 -m pytest -v 01-visual-redaction/tests/test_track1.py
python3 01-visual-redaction/benchmarks/run_all_benchmarks.py
python3 01-visual-redaction/paper/build_pdf.py
python3 01-visual-redaction/paper/build_pdf.py --anonymous
```

### 5. Launch the Live Interactive Workbench
Open [`01-visual-redaction/demo/index.html`](./demo/index.html) directly in any modern browser for client-side reversal across all 5 tabs, or launch with the FastAPI backend for live PDF auditing:
```bash
python3 -m uvicorn server:app --app-dir 01-visual-redaction/demo --port 8000
```

---

## Directory Structure

```text
01-visual-redaction/
├── 01-blur-pixelation-swirl/       # Lab 01-01: common, swirl_lab, blur_lab, depix_lab, cli
├── 02-blackbox-pdf-highlighter/    # Lab 01-02: pdf_overlay, highlighter, font_width_oracle, cli
├── 03-acropalypse-png-crop/        # Lab 01-03: buggy_cropper, acropalypse_recover, cli
├── 04-realworld-ecosystem-audit/   # Pillars 1-4 (live tools, OSS source, compression, 6-font corpus) + device_captures/
├── auditor/                        # Unified defensive redaction_audit.py CLI
├── benchmarks/                     # Reproducible parameter sweeps, results.json & realworld_results.json
├── demo/                           # Interactive 5-tab browser workbench + FastAPI server.py
├── paper/                          # Research paper (paper.pdf, paper_anonymous.pdf, paper.md, paper.tex, figures/)
├── tests/                          # Automated pytest verification suite (14 tests)
└── requirements.txt
```
