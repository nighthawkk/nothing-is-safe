# Track 01 · Visual & Document Redaction

[![arXiv](https://img.shields.io/badge/arXiv-2612.30426-b31b1b.svg)](https://arxiv.org/abs/2612.30426)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25390185.svg)](https://doi.org/10.5281/zenodo.25390185)

Image filters, translucent overlays, tight proportional-font black boxes, and naive file cropping look destructive to human eyes while preserving mathematical, geometric, or container-level information sufficient for full or partial recovery.

Track 01 provides three core reproducible PoC labs, a real-world tool, open-source & live device/chat audit suite (`04-realworld-ecosystem-audit/`), a quantitative benchmark & figure generator, a citable research paper ([arXiv `2612.30426`](https://arxiv.org/abs/2612.30426) · [Zenodo DOI `10.5281/zenodo.25390185`](https://doi.org/10.5281/zenodo.25390185) · [SSRN Preprint](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7837598) · [PDF](./paper/paper.pdf) · [Anonymous Draft](./paper/paper_anonymous.pdf) · [Markdown](./paper/paper.md) · [LaTeX](./paper/paper.tex)), a defensive pre-publication auditor ([`redaction_audit.py`](./auditor/redaction_audit.py)), and a live interactive browser workbench ([Hosted Live](https://nighthawkk.github.io/nothing-is-safe/) · [`demo/index.html`](./demo/index.html)).

> **Synthetic-data-only:** Every script, benchmark, real-tool pipeline test, and live demo generates and attacks local synthetic fixtures exclusively.

---

## Key Empirical Findings (`benchmarks/results.json`, `benchmarks/realworld_results.json`, and `benchmarks/claim_ledger.json`)

All claims below are cross-checked programmatically against immutable stored JSON evidence via [`verify_claim_ledger.py`](./benchmarks/verify_claim_ledger.py). Evidence categories distinguish **synthetic benchmarks**, **shipped local tools**, **source inspection**, **Python reimplementations**, **local Pillow codec experiments**, and **manual device/chat captures**.

| Study Area & Evidence Category | Myth Tested | Observed Result (Counts & Conditions) | Defensive Control |
| :--- | :--- | :--- | :--- |
| **Polar Swirl** (`synthetic_benchmark`) | Swirl warps destroy document text | On 1 synthetic 640×320 card across 8 strengths (`θ = 0.5..4.0`), blind estimation recovers θ within `≤ 0.018` (`28.66–30.70 dB` PSNR, `≥ 0.9731` SSIM); discrete resampling is lossy (exact-inverse `28.92–31.77 dB`) | Overwrite region with uniform flat fill or noise |
| **Gaussian Blur** (`synthetic_benchmark`) | Blur `σ ≥ 3` destroys monospace secrets | Across 10 synthetic 8-char tokens (`seed=42`, reused over 9 σ levels; known font/charset/σ), beam decoding recovers **80/80 chars (10/10 tokens)** up to `σ = 5.0 px`, `78/80` (`8/10`) at `σ = 6.0`, and `76/80` (`95.0%`, `7/10`) at `σ = 7.0` | Never use blur as redaction; excise pixels cleanly |
| **Mosaic Pixelation** (`synthetic_benchmark`) | Mosaic averaging erases characters | Across 10 tokens (`seed=99`) × 7 block sizes (`70` rendered strips, not 70 independent tokens), blind grid detection succeeds on `70/70` strips; beam decoding recovers `80/80` (`10/10`) up to `b = 10 px`, `75/80` (`93.75%`, `8/10`) at `b = 14`, and `60/80` (`75.0%`, `3/10`) at `b = 16` | Overwrite bounding boxes completely |
| **PDF Overlays** (`synthetic_benchmark`) | Black rectangles over PDF text hide secrets | Stream & glyph-bbox intersection extracts all covered synthetic tokens verbatim (`100%` of covered fields on local synthetic memos) | Strip text, embedded XObjects, and incremental revisions |
| **Alpha Highlighters** (`synthetic_benchmark`) | 98% dark marker strokes hide text | On 1 lossless sRGB fixture across 11 opacities, Otsu pixel match reaches `99.73%` at `98%` (`Δ = 5`), `99.14%` at `99.7%` (`Δ = 1`), and `95.66%` at `99.8%` (`Δ = 1`), dropping to `0.00%` (`Δ = 0`) at `α = 100%` | Enforce strict `100%` opacity (`Δ = 0`) |
| **Flattened Black-Box Width** (`synthetic_benchmark`) | 100% opaque `#000000` boxes leak nothing | Across `m = 25` targets from a closed `N = 500` directory (`Liberation Sans 22 pt`, uniform prior `H₀ = 8.97 b`), exact matching (`±0 px`) leaves mean `8.68/500` (`98.26%` elim; mean `log₂(500/kᵢ) = 6.09 b`); `±1 px` sensitivity leaves mean `20.32/500` (`4.80 b`); fixed bars retain `500/500` (`0.00 b` on width channel) | Anchor trailing text independently via **constant full-line bars** |
| ***aCropalypse* PNG Crop** (`synthetic_benchmark`) | In-place un-truncated crop deletes bottom half | Simulated `O_TRUNC` omission on 1 synthetic `640×480` PNG across 6 crop ratios recovers `354/480` rows (`73.75%`) at `15%–25%` kept height, `295/480` (`61.46%`, `MAE 1.95`) at `35%`, and `185/480` (`38.54%`) at `50%` | Re-encode into fresh buffer and strip post-`IEND`/`EOI` trailing bytes |
| **9 Shipped Live Tools** (`shipped_app`) | Production editors/exporters sanitize redactions | ImageMagick blur/scale (`40/40` chars, `5/5` tokens); GIMP `gegl:pixelize` (`6/32` = `18.75%` naive sRGB vs `32/32` = `100.0%` after IEC 61966-2-1 linearization, `4/4` tokens); LibreOffice/Inkscape/Chromium/Ghostscript `pdfwrite`/`qpdf`/`pikepdf` (`2/2` secrets per memo); PyMuPDF Modes A–C fail screening while Mode D has 0 findings | Rasterize or run PyMuPDF Mode D (`images=PIXELS`, metadata scrub, `garbage=4`) |
| **6 Pinned OSS Repos** (`source_inspection` + `reimplementation`) | OSS screenshot annotators use safe pixelation | Source inspection of 6 commits + Python reimplementations (`10` tokens, `80` chars, `seed=303`): ShareX default (`b=10`) recovers `79/80` (`98.75%`, `9/10` tokens); ksnip IIR blur (`f=10`) recovers `66/80` (`82.50%`, `3/10` tokens); Flameshot outer-fringe control stays near chance (`3/80`, `3.75%`, `0/10`) | Adopt non-sampling PRNG fills or container-isolated pixelizers (Dangerzone) |
| **Local JPEG/WebP Codecs** (`local_codec_experiment`) | Chat compression destroys blur/pixel/marker leaks | Local Pillow tests across 7 codecs: blur holds `80/80` (`10/10` tokens, `σ ≤ 4.0`) and `79/80` (`9/10`, `σ = 5.0`); peak-jump Depix holds `80/80` (`10/10`, `b ≤ 10`); on 1 fixture, 6-px Interior Ink F1 at `α = 99.0%` spans `59.2%` (WebP Q75) to `78.5%` (JPEG Q95) (JPEG Q75 spans `68.2%` at `99%` up to `94.0%` at `95%` and `96.2%` at `80%`) before dropping to `0.0%` at `α ≥ 99.5%` | Do not rely on JPEG/WebP re-encoding to erase low-frequency leaks |
| **6-Font Corpus (`N=1,000`)** (`shipped_app` + `synthetic_benchmark`) | Width oracle only affects single-font toy tests | Across 6 fonts × 3 closed `N = 1,000` lists (`m = 30` targets/cell, `H₀ = 9.97 b`), live PyMuPDF 11 pt vector PDFs reach up to `8.59` mean log-ratio bits (`±0.05 pt`, mean `2.97` matches on DejaVu Sans Names) and 22 pt PNGs reach `6.74 b` (`±0 px`); fixed bars yield `0.00 b` on the horizontal width channel | Replace tight boxes with constant-width or full-line bars |
| **15 Manual OS & Chat Captures** (`device_capture`) | Consumer OS editors and chat apps erase naive redactions | 15 captures across 5 platforms and 9 app/workflow pairings (6 v1 auditor fails, 9 v1 passes of which 2 leaked width candidates and 1 had feathered edge variation; convenience set, not a population FNR): Edge `/Ink` (`1/1` covered; `3/3` in PDF) and iOS `/Stamp` `/AP` (`2/2` covered; `3/3` in PDF) retain text; Snipping Tool & Android pen retain `28/1,000` exact-match candidates (`≈ 5.16 b`; `62` at `±1 px`); iOS 3-pass shows edge luminance variation (`max=36/24`, no proven text); Discord (`100.0%/94.3%`) & WhatsApp Std (`97.6%/89.3%`) retain pixel-level Ink F1 on 1 two-band probe and decode `1/1` reused pixelated token (`K7M4-P9R2`, `9/9` chars), while stripping trailers/EXIF on `4/4` container uploads; single Windows/Android Photos crops showed 0 trailing bytes/EXIF | Audit PDF `/AP` streams, flatten with full-line bars, review final shared exports visually |

---

## Post-v1.0.1 Synthetic Defensive Validation Pilots (Separate from Historical Benchmarks)

Separate from the immutable `v1.0.1-track01` benchmarks above, [`defensive_validation/PROTOCOL.md`](./defensive_validation/PROTOCOL.md) defines two sequential versioned synthetic-only pilots enforcing template/workflow disjointness and policy freezing:

- **Pilot 1 (`v1.0.0-pilot`, frozen policy `v2.0.0`, [`validation_results_v1.json`](./defensive_validation/validation_results_v1.json), preserved untouched):** Holdout RQ1 `4/4` independent pairs clean (`95%` CI `[0.398, 1.000]`; `6/6` incl. 2 repeated invoice variants; `1/1` tight-box negative divergence); RQ2 `5/5` in-scope unsafe blocked, `0/6` clean-control false alarms, `3/5` benign clean / `1/5` advisory warning / **`1/5` blocking false alarm** (`H_BENIGN_CALLOUT_PDF`, dark slate PDF callout with white text), `3/3` incomplete/unsupported blocked.
- **Pilot 2 (`v1.1.0-pilot`, frozen policy `v2.1.0`, [`validation_results_v2.json`](./defensive_validation/validation_results_v2.json), 100% disjoint templates):** Policy `v2.1.0` adds dual-condition rendered visibility checking on static PDF vector drawings (light span luminance `>= 0.55` AND rendered 144 DPI bright glyphs over dark fill; never exempts annotations or dark boxes over white text). Holdout RQ1 `4/4` fresh independent pairs clean (`[0.398, 1.000]`; `1/1` negative divergence); RQ2 **`6/6` in-scope unsafe blocked** (CI `[0.541, 1.000]`, including 3 adversarial PDF checks: white text under black box, black-on-black, and dark annotation over white text), `2/2` out-of-scope risks surfaced in `coverage.unverified_risks`, `0/5` clean-control false alarms, **`0/6` benign blocking false alarms** (`5/6` clean incl. 3 unseen light-on-dark PDF designs, `1/6` advisory warning on dark chart bars; FA CI `[0.000, 0.459]`), `3/3` incomplete/unsupported blocked.
- **Pending external platforms:** `5` external platform experiments (macOS Preview PDF/Crop, Slack, Telegram, future mobile OS re-tests) remain explicitly marked `pending`.

---

## Quick Start

### 1. Install Dependencies & Run Unified Verification
```bash
python3 -m pip install -r 01-visual-redaction/requirements.txt

# Runs portable pytest suite, auditor v2.1 contract regressions, defensive pilots,
# claim-ledger & mutation-rejection checks, SHA-256 immutability, offline links,
# and (when Playwright Chromium is installed) the local static workbench test.
# Add --portable-only to skip the browser check with a visible skip notice.
python3 01-visual-redaction/scripts/verify_track01.py
```

See [`benchmarks/PROVENANCE_INDEX.md`](./benchmarks/PROVENANCE_INDEX.md) for table/figure provenance and [`RELEASE_NOTES_CANDIDATE.md`](./RELEASE_NOTES_CANDIDATE.md) for `v2.0.0-track01` release and migration notes.

### 2. Run Individual Lab PoCs & Ecosystem Audit
```bash
# Lab 01-01: Swirl, Gaussian Blur & Mosaic Pixelation Reversal (synthetic text/UI cards, not faces)
python3 01-visual-redaction/01-blur-pixelation-swirl/cli.py

# Lab 01-02: PDF Overlay Audit, Alpha Highlighter Stretch & Font-Width Oracle
python3 01-visual-redaction/02-blackbox-pdf-highlighter/cli.py

# Lab 01-03: aCropalypse (CVE-2023-21036) PNG Recovery & Sanitizer
python3 01-visual-redaction/03-acropalypse-png-crop/cli.py

# Real-World Suite: Live Tools, OSS Audits, Compression Curves & 6-Font Corpus
python3 01-visual-redaction/04-realworld-ecosystem-audit/run_realworld_benchmarks.py

# Re-audit Live OS & Messaging Captures into a separate v2 output file (preserves historical capture_results.json)
python3 01-visual-redaction/04-realworld-ecosystem-audit/device_captures/audit_device_captures.py

# Run the fresh disjoint v2.1.0 synthetic defensive validation pilot
python3 01-visual-redaction/defensive_validation/run_defensive_validation_v2.py
```

### 3. Run the Pre-Publication Screening Auditor (Schema v2.0)
`redaction_audit.py` is an automated **pre-publication screening step** (not a blanket safety guarantee; see [`auditor/REPORTING_CONTRACT.md`](./auditor/REPORTING_CONTRACT.md)). It separates `findings_outcome`, `coverage_outcome`, `policy.decision`, and `coverage.unverified_risks` (such as proportional-font width side channels, feathered edges, and blur/warp filters):
```bash
# Screen any PNG, JPEG, WebP, or PDF before publishing
# Exit codes: 0 = no policy block & complete required coverage (NOT a safety guarantee),
#             1 = blocked by findings, 2 = CLI/input error,
#             3 = blocked by incomplete required coverage, 4 = both findings and incomplete coverage
python3 01-visual-redaction/auditor/redaction_audit.py path/to/file.png --json

# Apply full-line 100%-opaque horizontal bar + clean PNG re-export (still review visually before sharing)
python3 01-visual-redaction/auditor/redaction_audit.py input.png --safe-redact-box 160,35,450,82 --out clean.png
```

### 4. Rebuild Named & Double-Blind Anonymous Paper PDFs
```bash
python3 01-visual-redaction/paper/build_pdf.py
python3 01-visual-redaction/paper/build_pdf.py --anonymous
```

### 5. Launch the Live Interactive Workbench
Open [`01-visual-redaction/demo/index.html`](./demo/index.html) directly in any modern browser for local client-side labs and the browser screening subset across all 5 tabs, or launch with the local FastAPI backend for full Python CLI PDF/WebP screening:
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
├── 04-realworld-ecosystem-audit/   # Pillars 1-4 (live tools, OSS source/reimpl, local codecs, 6-font corpus) + device_captures/
├── auditor/                        # Pre-publication screening redaction_audit.py (Schema v2.0) + REPORTING_CONTRACT.md
├── benchmarks/                     # Immutable historical JSONs, claim_ledger.json, verifier & PROVENANCE_INDEX.md/.json
├── defensive_validation/           # Separate versioned synthetic pilot (PROTOCOL.md, runner, validation_results_v1.json)
├── demo/                           # Interactive 5-tab browser workbench + local FastAPI server.py
├── paper/                          # Research paper (paper.pdf, paper_anonymous.pdf, paper.md, paper.tex, MATH_CORRECTIONS.md, figures/)
├── scripts/                        # Unified local verification command (verify_track01.py)
├── tests/                          # Automated pytest suites (core labs, auditor contract, pilot, reproducibility & static workbench)
├── RELEASE_NOTES_CANDIDATE.md      # v2.0.0-track01 release notes & Schema v2.0 migration guide
└── requirements.txt
```
