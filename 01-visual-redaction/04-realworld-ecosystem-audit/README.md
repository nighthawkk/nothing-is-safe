# Real-World Visual Redaction Ecosystem Audit (Track 01 Extension)

This suite evaluates real-world software tools, pinned upstream open-source implementations, lossy platform re-encoding codecs, and multi-font vector-vs-raster document corpora using reproducible local synthetic fixtures.

## Components

1. **`real_tools_harness.py` (Pillar 1 — Live Tool Execution):**
   Executes ImageMagick `convert` (`-gaussian-blur`, `-scale`, `-swirl`, `-crop` with/without `+repage`, translucent draws), GIMP 2.10 Script-Fu (`plug-in-pixelize`, `plug-in-gauss`, 95%/100% overlay layers), LibreOffice Writer `--convert-to pdf`, Inkscape `--export-type=pdf`, Chromium `page.pdf()`, Ghostscript `pdfwrite` vs `png16m`, `qpdf`, `pikepdf`, and four PyMuPDF (`pymupdf`) redaction modes.
2. **`oss_source_audit.py` (Pillar 2 — Pinned OSS Audits & Upstream Algorithm Attacks):**
   Documents exact commit SHAs and default redaction settings across Flameshot, ShareX ImageEditor, ksnip/kImageAnnotator, Mozilla PDF.js, `pdf-redact-tools`, and Dangerzone, and runs linear beam attacks on faithful ports of ShareX `PixelateAnnotation`, kImageAnnotator 4-pass IIR `ImageBlurrer`, and Flameshot's default outer-fringe positive control.
3. **`compression_study.py` (Pillar 3 — Lossy JPEG & WebP Re-Encoding Matrix):**
   Sweeps PNG (lossless), JPEG `Q=95` (`4:4:4` and `4:2:0`), JPEG `Q=85` / `Q=75` (`4:2:0`), and WebP `Q=85` / `Q=75` across the alpha-highlighter 8-bit cliff, Gaussian blur decoding, Depix mosaic recovery (comparing strict interior jump-ratio vs compression-tolerant peak-jump detection), and *aCropalypse* trailer survival.
4. **`multifont_corpus.py` (Pillar 4 — 6-Font × 3-Entity, `N=1,000` Width Oracle):**
   Evaluates Calibri-metric (`Carlito`), Cambria-metric (`Caladea`), `Roboto`, Arial-metric (`Liberation Sans`), Times-metric (`Liberation Serif`), and `DejaVu Sans` across `1,000` synthetic full names, `.example` email addresses, and date/case strings, comparing tight raster PNG pixel gaps against real PyMuPDF vector `TJ` point coordinates and `safe_fixed` uniform bars.
5. **`device_captures/` (Proprietary Device & Messaging Capture Protocol):**
   Provides synthetic calibration templates (`generate_templates.py`) and an audit CLI (`audit_device_captures.py`) for optional manual evaluation of macOS Preview, iOS Markup, Android Markup, Slack, or Discord exports.

## Usage

```bash
python3 01-visual-redaction/04-realworld-ecosystem-audit/run_realworld_benchmarks.py
```

Outputs `01-visual-redaction/benchmarks/realworld_results.json` and Figures 6–8 in `01-visual-redaction/paper/figures/`.
