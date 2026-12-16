# Track 01 · Visual & Document Redaction

Image filters, translucent overlays, tight proportional-font black boxes, and naive file cropping look destructive to human eyes while preserving mathematical, geometric, or container-level information sufficient for full or partial recovery.

Track 01 provides **three complete reproducible PoC labs**, a **quantitative benchmark & figure generator**, a **publishable research paper** ([PDF](./paper/paper.pdf) · [Markdown](./paper/paper.md) · [LaTeX](./paper/paper.tex)), a **defensive pre-publication auditor** ([`redaction_audit.py`](./auditor/redaction_audit.py)), and a **live interactive browser workbench** ([`demo/index.html`](./demo/index.html)).

> **Synthetic-data-only:** Every script, benchmark, and live demo generates and attacks local synthetic fixtures exclusively.

---

## Key Empirical Findings (`benchmarks/results.json`)

| Attack Vector | Myth Broken | Measured Reversal Result | Real Engineering Fix |
| :--- | :--- | :--- | :--- |
| **Polar Swirl** (`01-blur-pixelation-swirl/`) | Swirl warps destroy document text | Blind `cos²(2φ)` solver recovers θ within `≤ 0.018` (`28.66–30.70 dB` PSNR across `θ = 0.5..4.0`) | Overwrite region with uniform flat fill or noise |
| **Gaussian Blur** (`01-blur-pixelation-swirl/`) | Blur `σ ≥ 3` destroys monospace secrets | Wiener/RL restores edges; linear known-font beam achieves **100.0% exact token recovery up to `σ = 5.0 px`** (`95.0%` char acc at `σ = 7.0`) | Never use blur as redaction; excise pixels cleanly |
| **Mosaic Pixelation** (`01-blur-pixelation-swirl/`) | Mosaic averaging erases characters | Blind grid detector achieves **100% phase recovery**; linear block beam achieves **100.0% recovery up to `10×10` blocks** | Overwrite bounding boxes completely |
| **PDF Overlays** (`02-blackbox-pdf-highlighter/`) | Black rectangles over PDF text hide secrets | `pypdf` stream/box intersection recovers **100%** of hidden fields verbatim | Strip text/vector objects before rendering PDF |
| **Alpha Highlighters** (`02-blackbox-pdf-highlighter/`) | 98% dark marker strokes hide text | **99.73%** Otsu recovery at `98%` (`Δ = 5`) and **95.66%** even at `99.8%` (`Δ = 1`) — cliff at `α = 100%` | Enforce strict `100%` opacity (`Δ = 0`) |
| **Flattened Black-Box Width** (`02-blackbox-pdf-highlighter/`) | 100% opaque `#000000` boxes leak nothing | Proportional-font anchor gap eliminates **98.26%** (`±0 px`) to **95.94%** (`±1 px`) of 500 synthetic identities (`4.80–6.09 bits` leaked) | Anchor trailing text independently via **fixed full-line bars** (`0.00 bits` leaked) |
| ***aCropalypse* PNG Crop** (`03-acropalypse-png-crop/`) | Cropping deletes cropped-out bottom half | Trailing DEFLATE bitstream resync recovers **73.75%** (`15%–25%` crop), **61.46%** (`35%` crop, `MAE 1.95`), and **38.54%** (`50%` crop) | Re-encode into fresh buffer and strip post-`IEND`/`EOI` trailing bytes |

---

## Quick Start

### 1. Install Dependencies
```bash
python3 -m pip install -r 01-visual-redaction/requirements.txt
```

### 2. Run Individual Lab PoCs
```bash
# Lab 01-01: Swirl, Gaussian Blur & Mosaic Pixelation Reversal
python3 01-visual-redaction/01-blur-pixelation-swirl/cli.py

# Lab 01-02: PDF Overlay Audit, Alpha Highlighter Stretch & Font-Width Oracle
python3 01-visual-redaction/02-blackbox-pdf-highlighter/cli.py

# Lab 01-03: aCropalypse (CVE-2023-21036) PNG Recovery & Sanitizer
python3 01-visual-redaction/03-acropalypse-png-crop/cli.py
```

### 3. Run the Defensive Pre-Publication Auditor
```bash
# Audit any PNG, JPEG, or PDF before publishing (exit code 1 on leaks)
python3 01-visual-redaction/auditor/redaction_audit.py path/to/file.png

# Apply provably safe full-line opaque redaction + clean PNG re-export
python3 01-visual-redaction/auditor/redaction_audit.py input.png --safe-redact-box 160,35,450,82 --out clean.png
```

### 4. Run Tests, Benchmarks, & Paper Build
```bash
python3 -m pytest -v 01-visual-redaction/tests/test_track1.py
python3 01-visual-redaction/benchmarks/run_all_benchmarks.py
python3 01-visual-redaction/paper/build_pdf.py
```

### 5. Launch the Live Interactive Workbench
Open [`01-visual-redaction/demo/index.html`](./demo/index.html) directly in any modern browser for full client-side reversal across all 5 tabs, or launch with the FastAPI backend for live PDF auditing:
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
├── auditor/                        # Unified defensive redaction_audit.py CLI
├── benchmarks/                     # Reproducible parameter sweeps & results.json
├── demo/                           # Interactive 5-tab browser workbench + FastAPI server.py
├── paper/                          # Research paper (paper.pdf, paper.md, paper.tex, references.bib, figures/)
├── tests/                          # Automated pytest verification suite
└── requirements.txt
```
