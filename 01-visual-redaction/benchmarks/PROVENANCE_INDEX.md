# Track 01 Table & Figure Provenance Index

Machine-readable manifest: [`PROVENANCE_INDEX.json`](./PROVENANCE_INDEX.json)

> **Verification Boundary:** Running `verify_claim_ledger.py` or `verify_track01.py` verifies stored historical JSON records, SHA-256 immutability, portable lab algorithms, auditor contract regressions, and the synthetic defensive validation pilot. Verifying stored data does **not** re-execute proprietary OS editors (Windows Snipping Tool/Photos/Edge, Android Markup/Photos, iOS Markup/Files PDF) or live messaging servers (Discord, WhatsApp), and does **not** reproduce manually collected captures.

## 1. Release Baseline & Environment

- **Published Historical Baseline:** `v1.0.1-track01` (`8b69992d5933d2648e97a376fc0fefd9d7d21e4b`); branch base `74fa423d53eadc9130a9eaf1571b3d8a3dfaea58`.
- **Tested Environment:** Ubuntu 24.04 Linux (`x86_64`), Python `3.12.16`.
- **Python Dependencies (Tested):** `numpy 2.5.5`, `scipy 1.18.1`, `pillow 13.0.0`, `matplotlib 3.11.2`, `pypdf 7.4.0`, `pymupdf 2.2`, `pikepdf 10.18.4`, `reportlab 5.1.3`, `fastapi 0.163.2`, `uvicorn 0.54.0`, `pytest 9.2.0`, optional `playwright 1.65.2`.
- **System Binaries (Optional / Full Reruns):** `ImageMagick 6.9.12-98`, `Ghostscript 10.02.1`, `pdftotext 24.02.0`, `exiftool 12.76`, `qpdf 11.9.0`, `GIMP 2.10.36`, `LibreOffice 24.2.7`, `Inkscape 1.2.2`, `pdflatex` (TeX Live 2023/Debian).
- **System Fonts Required:** `Liberation Sans`, `Liberation Serif`, `DejaVu Sans`, `DejaVu Sans Mono`, `Carlito`, `Caladea`, `Roboto`.
- **Deterministic Seeds:** `42` (blur tokens, N=500 & N=1,000 corpora), `77` (N=500 targets), `99` (pixelation tokens), `101` (ImageMagick 5 tokens), `202` (GIMP 4 tokens), `303` (OSS reimplementation 10 tokens), `404` (local codec blur 10 tokens), `505` (local codec Depix 10 tokens), `777` (multi-font m=30 targets), `1001..2032` (defensive validation pilot).

## 2. Table & Figure Map

| Artifact | Source Release / Branch | Category | Manual? | Input Record(s) | Sample Count | Rendering / Generation Command |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- |
| **Table I** | `v1.0.1-track01` | `synthetic_benchmark` | No | `benchmarks/results.json#swirl` | 1 card × 8 θ settings | `python3 01-visual-redaction/benchmarks/run_all_benchmarks.py` |
| **Table II** | `v1.0.1-track01` | `synthetic_benchmark` | No | `benchmarks/results.json#gaussian_blur` | 10 reused tokens × 9 σ (`seed=42`) | `python3 01-visual-redaction/benchmarks/run_all_benchmarks.py` |
| **Table III** | `v1.0.1-track01` | `synthetic_benchmark` | No | `benchmarks/results.json#pixelation` | 10 reused tokens × 7 blocks (`seed=99`) | `python3 01-visual-redaction/benchmarks/run_all_benchmarks.py` |
| **Table IV** | `v1.0.1-track01` | `synthetic_benchmark` | No | `benchmarks/results.json#highlighter` | 1 fixture × 11 opacities | `python3 01-visual-redaction/benchmarks/run_all_benchmarks.py` |
| **Table V** | `v1.0.1-track01` | `synthetic_benchmark` | No | `benchmarks/results.json#font_width` | `m=25` from `N=500` × 4 tolerances | `python3 01-visual-redaction/benchmarks/run_all_benchmarks.py` |
| **Table VI** | `v1.0.1-track01` | `synthetic_benchmark` | No | `benchmarks/results.json#acropalypse` | 1 PNG × 6 simulated crop ratios | `python3 01-visual-redaction/benchmarks/run_all_benchmarks.py` |
| **Table VII** | `v1.0.1-track01` | `shipped_app` | No | `benchmarks/realworld_results.json#pillar1_live_tools` | 9 shipped tools (5 IM, 4 GIMP, 1 memo/PDF tool) | `python3 01-visual-redaction/04-realworld-ecosystem-audit/run_realworld_benchmarks.py` |
| **Table VIII** | `v1.0.1-track01` | `source_inspection` | No | `benchmarks/realworld_results.json#pillar2_oss_source` | 6 pinned OSS commits | `python3 01-visual-redaction/04-realworld-ecosystem-audit/run_realworld_benchmarks.py` |
| **Table IX** | `v1.0.1-track01` | `reimplementation` | No | `benchmarks/realworld_results.json#pillar2_oss_source` | 10 reused tokens × 10 filter configs (`seed=303`) | `python3 01-visual-redaction/04-realworld-ecosystem-audit/run_realworld_benchmarks.py` |
| **Table X** | `v1.0.1-track01` | `device_capture` | **Yes** | `device_captures/capture_results.json`, `samples/*` | 15 manual captures (5 platforms, 9 workflows) | Manual OS/chat capture + `audit_device_captures.py` |
| **Table XI** | `v1.0.1-track01` | `local_codec_experiment` | No | `benchmarks/realworld_results.json#pillar3_compression` | 1 fixture × 8 α × 7 local Pillow codecs | `python3 01-visual-redaction/04-realworld-ecosystem-audit/run_realworld_benchmarks.py` |
| **Table XII** | `v1.0.1-track01` | `shipped_app` | No | `benchmarks/realworld_results.json#pillar4_multifont` | 6 fonts × 3 `N=1,000` corpora (`m=30`/cell) | `python3 01-visual-redaction/04-realworld-ecosystem-audit/run_realworld_benchmarks.py` |
| **Table XIII** | `v1.0.1-track01` | `synthetic_benchmark` | No | `benchmarks/realworld_results.json#pillar4_multifont` | 2 fonts × 4 sizes × `m=30` targets | `python3 01-visual-redaction/04-realworld-ecosystem-audit/run_realworld_benchmarks.py` |
| **Table XIV (Pilot)** | `track01/hardening-audit-repro` | `synthetic_benchmark` | No | `defensive_validation/validation_results_v1.json` | Holdout: 4+2 paired, 1 neg, 6 clean, 5 benign, 5+2 unsafe, 3 incomp, 5 pending | `python3 01-visual-redaction/defensive_validation/run_defensive_validation.py` |
| **Figures 1–5** | `v1.0.1-track01` | `synthetic_benchmark` | No | `benchmarks/results.json` | See Tables I–VI | `python3 01-visual-redaction/benchmarks/run_all_benchmarks.py` |
| **Figures 6–8** | `v1.0.1-track01` | Mixed (see Tables VII–XIII) | No | `benchmarks/realworld_results.json` | See Tables VII–IX, XI–XIII | `python3 01-visual-redaction/04-realworld-ecosystem-audit/run_realworld_benchmarks.py` |

## 3. Single Local Verification Command

```bash
python3 01-visual-redaction/scripts/verify_track01.py
```

Add `--portable-only` to run purely portable Python checks (skipping the optional Playwright Chromium workbench check with a visible skip notice).
