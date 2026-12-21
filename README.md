# Nothing Is Safe: We Need to Evolve

[![arXiv](https://img.shields.io/badge/arXiv-2612.30426-b31b1b.svg)](https://arxiv.org/abs/2612.30426)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25390185.svg)](https://doi.org/10.5281/zenodo.25390185)

Security and privacy failures in everyday software often come from broken mental models rather than exotic zero-days. Teams routinely treat visual filters, semi-transparent markers, tight black boxes, or naive cropping as irreversible erasure.

This repository pairs reproducible, synthetic-data-only proofs of concept with comparative measurements of real tools and defensive engineering controls.

> **Synthetic-data-only:** Every lab generates and audits its own local synthetic fixtures. See [SECURITY.md](./SECURITY.md) for scope and responsible research guidelines.

---

## Live Study: Track 01 (Visual & Document Redaction)

**Paper & Artifacts:** Published `v1.0.1-track01` preprint on [arXiv (`2612.30426`)](https://arxiv.org/abs/2612.30426), [Zenodo (`10.5281/zenodo.25390185`)](https://doi.org/10.5281/zenodo.25390185), [SSRN (`7837598`)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7837598), and [0xNIGHTHAWK](https://nighthawkk.github.io/posts/the-illusion-of-visual-erasure/) · Local Track 01 candidate PDFs ([Named PDF](./01-visual-redaction/paper/paper.pdf) · [Anonymous PDF](./01-visual-redaction/paper/paper_anonymous.pdf) · [Markdown](./01-visual-redaction/paper/paper.md) · [LaTeX](./01-visual-redaction/paper/paper.tex)) · [Interactive Browser Workbench](https://nighthawkk.github.io/nothing-is-safe/) · [Pre-Publication Screening Auditor (`redaction_audit.py`)](./01-visual-redaction/auditor/redaction_audit.py) · [Claim Ledger](./01-visual-redaction/benchmarks/claim_ledger.json) · [Provenance Index](./01-visual-redaction/benchmarks/PROVENANCE_INDEX.md).

### Main Findings (Counts, Conditions, and Evidence Categories)

Track 01 compares what survives visual redaction across editors, PDF exporters, open-source annotators, lossy codecs, and messaging workflows, separating synthetic baselines, shipped tool runs, source inspection, reimplementations, local codec experiments, and manual device captures:

- **Shipped Desktop & PDF Tools (`shipped_app`, 9 live tools/libraries):** On synthetic text fixtures, ImageMagick 6.9.12 blur (`σ = 3, 4`) and scale (`b = 6, 8`) yield `40/40` characters (`5/5` tokens); GIMP 2.10.36 `gegl:pixelize` averages in linear RGB, dropping naive sRGB matching to `6/32` chars (`18.75%`, `0/4` tokens) while IEC 61966-2-1 linearization restores `32/32` (`100.0%`, `4/4` tokens), matching `32/32` on `plug-in-gauss`; LibreOffice Writer, Inkscape, Headless Chromium, Ghostscript `pdfwrite`, `qpdf`, and `pikepdf` each retain `2/2` covered text secrets on a synthetic memo; only Ghostscript 150 DPI rasterization (`0/2`) and PyMuPDF Mode D (pixel + vector redaction, metadata scrub, garbage collection) clear all audited streams.
- **Pinned Open-Source Annotators (`source_inspection` + `reimplementation`, 6 repos):** Source inspection pinned to 6 commits plus Python reimplementations (`10` reused 8-character tokens, `80` chars/setting, `seed=303`) recovers `79/80` chars (`98.75%`, `9/10` tokens) on ShareX default pixelation (`pixelSize=10`) and `66/80` (`82.50%`, `3/10` tokens) on ksnip 4-pass IIR blur (`factor=10`), while Flameshot's default outer-fringe noise stays near chance (`3/80`, `3.75%`, `0/10` tokens).
- **15 Manual OS & Messaging Captures (`device_capture`, 5 platforms, 9 app/workflow pairings):**
  - *PDF overlays:* Single captures from Microsoft Edge PDF Draw (`1/1` covered target under `/Ink`; `3/3` in PDF text, plus local timezone/UUID) and iOS Files PDF Markup (`2/2` covered targets under Quartz `/Stamp` `/AP` with empty `/C=[]`; `3/3` in PDF text) kept covered text extractable.
  - *Messaging pipelines (Discord & WhatsApp Standard):* On `4/4` container uploads (1 *aCropalypse* PNG with `143,118` trailing bytes and 1 EXIF-thumbnail JPEG per service), re-encoding stripped trailers to `0 B` and removed uncropped thumbnails. Yet on 1 two-band highlighter probe per service, Discord PNG kept `100.0% / 94.3%` pixel-level Interior Ink F1 and WhatsApp Standard JPEG (`Q ≈ 90`) kept `97.6% / 89.3%`; on 1 reused `8×8` pixelated token (`K7M4-P9R2`, `9/9` chars), both services preserved exact block values (`MSE = 0.0`) and decoded `1/1` token.
  - *Opaque tight boxes & crops:* Single Windows Snipping Tool (`PNG`) and Android pen (`JPEG`) captures over proportional text had opaque cores yet kept a `129 px` anchor gap, narrowing a closed `N = 1,000` synthetic name list to `28/1,000` exact-match candidates (`log₂(1000/28) ≈ 5.16` bits; `62` at `±1 px` sensitivity). Single Windows Photos and Android Photos crops had `0` trailing bytes and `0` EXIF thumbnails; 1 iOS three-pass highlighter capture saturated the stroke core (`median = 0`) while showing feathered edge luminance variation (`max = 36/24`, edge variation rather than proven text recovery).
- **Multi-Font Vector vs. Raster Width Leakage (`shipped_app` + `synthetic_benchmark`):** Across 6 real fonts × 3 closed `N = 1,000` synthetic corpora (`m = 30` targets/cell), live PyMuPDF 11 pt vector PDFs leak up to `8.59` mean per-target log-ratio bits (`±0.05 pt`, mean `2.97` matches on DejaVu Sans Names), while constant fixed-width bars yield `0.00` bits on the measured horizontal width channel under the uniform closed-set model.

### Five-Rule Defensive Workflow & Screening Auditor

To avoid the failure modes measured above, pair five engineering controls with manual visual inspection of the final exported file:

1. **R1 (Excise, Never Filter):** Overwrite sensitive pixels with uniform opaque fill or fresh CSPRNG noise over padded bounds; avoid blur, pixelation, IIR filters, and swirl warps.
2. **R2 (100% Opacity & Constant-Width Bars):** Enforce strictly opaque fills (`α = 100%`, `Δ = 0`) and constant-width or full-line bars so trailing glyph coordinates do not vary with secret width.
3. **R3 (Strip PDF Objects & History):** Physically remove vector text spans, covered embedded image XObjects (`PDF_REDACT_IMAGE_PIXELS`), XMP/Info metadata, and incremental PDF revisions rather than drawing boxes or annotations.
4. **R4 (Fresh-Buffer Container Export):** Write cropped or redacted images into clean PNG/JPEG/WebP buffers, stripping `oFFs`/`caNv` virtual-canvas chunks, EXIF/XMP metadata, and any bytes after EOF.
5. **R5 (Automated Pre-Publication Screening):** Screen final exports with [`redaction_audit.py`](./01-visual-redaction/auditor/redaction_audit.py) (Schema v2.0; see [`REPORTING_CONTRACT.md`](./01-visual-redaction/auditor/REPORTING_CONTRACT.md)), which separates `findings_outcome`, `coverage_outcome`, blocking policy, exit codes (`0–4`), and explicit `coverage.unverified_risks`.

### Limitations & Scope Boundaries

- **Screening, not a safety proof:** Neither Rules R1–R5 nor `redaction_audit.py` proves an information-theoretic `ε` bound or guarantees publication safety. Exit code `0` means only that the completed automated checks found no blocking issues; proportional-font width leakage, feathered edges, blur/warp filters, and surrounding contextual clues remain unverified without manual inspection.
- **Separate synthetic validation pilots (`v2.0.0` -> `v2.1.0`):** In Pilot 1 (`v1.0.0-pilot`, frozen policy `v2.0.0`, [`PROTOCOL.md`](./01-visual-redaction/defensive_validation/PROTOCOL.md)), `4/4` independent paired defensive workflows (`6/6` incl. repeated variants) were clean and `5/5` in-scope unsafe exports were blocked (`0/6` clean-control false alarms), while `1/5` benign dark graphics (a dark slate PDF callout sidebar with white text) triggered a blocking false alarm (`PDF_TEXT_UNDER_OVERLAY`). Preserving Pilot 1 untouched, policy `v2.1.0` added a dual-condition visibility check on static PDF vector drawings (requiring both light declared text luminance and rendered 144 DPI pixel visibility, never exempting annotations or dark boxes over white text). On a fresh 100%-disjoint Pilot 2 holdout (`v1.1.0-pilot`, `validation_results_v2.json`), `4/4` fresh paired workflows were clean, `6/6` in-scope unsafe exports were blocked (including 3 adversarial white-text-under-black-box / annotation PDFs), clean controls stayed `0/5` false alarms, and benign dark graphics reached `0/6` blocking false alarms (`5/6` clean across three unseen light-on-dark PDF designs, `1/6` advisory warning on dark chart bars). Both pilots are small and synthetic; they do not establish universal safety or wild-document false-alarm rates.
- **Synthetic text and document scope only:** All filter, highlighter, and width experiments evaluate locally generated synthetic text, tokens, and document cards. These experiments do **not** test photographic faces or establish face-identification recovery results.
- **Sample size and pending platforms:** The 15 manual OS/chat captures are a convenience set (`n = 1` per editor/probe workflow) reporting descriptive counts, not a population false-negative rate or platform-wide recovery rate. Five external platform experiments (macOS Preview PDF/Crop, Slack, Telegram, and future mobile OS re-tests) remain `pending`.

### Reproducible Quick Start (Track 01)

```bash
# 1. Install Track 01 Python dependencies
python3 -m pip install -r 01-visual-redaction/requirements.txt

# 2. Run the unified verification suite (portable tests, auditor v2.0 contract,
#    defensive pilot, claim-ledger & mutation checks, SHA-256 immutability,
#    and optional Playwright static workbench check; add --portable-only to skip browser)
python3 01-visual-redaction/scripts/verify_track01.py

# 3. Screen a PNG, JPEG, WebP, or PDF before sharing (exit 0/1/2/3/4; not a safety proof)
python3 01-visual-redaction/auditor/redaction_audit.py path/to/file.png --json

# 4. Apply a full-line opaque bar + clean PNG re-export (still review visually before sharing)
python3 01-visual-redaction/auditor/redaction_audit.py input.png --safe-redact-box 160,35,450,82 --out clean.png
```

See [`01-visual-redaction/README.md`](./01-visual-redaction/README.md) for individual lab commands, benchmark scripts, PDF rebuild commands (`build_pdf.py` / `--anonymous`), and [`01-visual-redaction/RELEASE_NOTES_CANDIDATE.md`](./01-visual-redaction/RELEASE_NOTES_CANDIDATE.md) for `v2.0.0-track01` release and migration notes.

### Track 01 Working Modules

| Module | Scope Tested | Observed Mechanism | Defensive Control | Status |
| :--- | :--- | :--- | :--- | :--- |
| [`01-blur-pixelation-swirl`](./01-visual-redaction/01-blur-pixelation-swirl) | Blur, mosaic pixelation, and polar swirl on synthetic text/UI cards (not faces) | Under known font/charset/kernel priors, linear beam search recovers blurred and mosaiced text; discrete swirl retains structure despite lossy bilinear resampling | Overwrite pixels with uniform opaque color or fresh CSPRNG noise over padded bounds | `Live` |
| [`02-blackbox-pdf-highlighter`](./01-visual-redaction/02-blackbox-pdf-highlighter) | PDF overlays, translucent highlighters, and tight opaque boxes over proportional text | PDF drawings/annotations can keep text/image streams; `<100%` alpha leaves recoverable 8-bit luminance steps; tight boxes leak proportional anchor-gap widths | Strip PDF text, embedded XObjects, and incremental revisions; use `100%` opacity and constant-width / full-line bars | `Live` |
| [`03-acropalypse-png-crop`](./01-visual-redaction/03-acropalypse-png-crop) | Un-truncated in-place PNG crops (*aCropalypse*, CVE-2023-21036) | Omitting file truncation leaves trailing `IDAT`/DEFLATE bytes past `IEND`, allowing bitstream resynchronization of cropped scanlines | Write cropped images to fresh buffers and strip post-EOF bytes and `oFFs`/`caNv` chunks | `Live` |
| [`04-realworld-ecosystem-audit`](./01-visual-redaction/04-realworld-ecosystem-audit) | 9 live tools, 6 pinned OSS repos, 15 manual OS/chat captures, 7 local codecs, 6-font corpus | Measures linear-RGB shift in GIMP, OSS annotator defaults, Edge `/Ink` & iOS `/Stamp` `/AP` leaks, Discord/WhatsApp transcoding, and multi-font vector PDFs | Follow Rules R1–R5 and inspect final shared artifacts visually | `Live` |
| [`auditor`](./01-visual-redaction/auditor) & [`defensive_validation`](./01-visual-redaction/defensive_validation) | Schema v2.0 CLI screening + separate synthetic pilot (`1.0.0-pilot`) | Separates findings, check coverage, policy exit codes, and explicit unverified risks; tracks holdout paired checks and benign false alarms separately | Integrate `redaction_audit.py` as a pre-publication screen alongside human review | `Live` |

---

## Planned Roadmap (Tracks 02–05)

The directories below are scaffolds for future tracks. They contain no empirical results or runnable benchmarks yet.

| Track | Planned Lab | Assumption to Examine | Planned Direction | Status |
| :--- | :--- | :--- | :--- | :--- |
| **02 · Crypto, Hashing & Traffic** | [`01-pii-hash-reversal`](./02-crypto-and-traffic/01-pii-hash-reversal) | Unsalted SHA-256 hashing of phones, emails, or IPv4s anonymizes datasets | Enumerating low-entropy PII domains vs. keyed MACs (`HMAC`) / vault tokenization | `Planned` |
| **02 · Crypto, Hashing & Traffic** | [`02-prng-state-recovery`](./02-crypto-and-traffic/02-prng-state-recovery) | Non-cryptographic PRNGs (`random` / `Math.random()`) suffice for tokens | State recovery on `MT19937` / `xorshift128+` vs. CSPRNGs (`secrets`, `getrandom()`) | `Planned` |
| **02 · Crypto, Hashing & Traffic** | [`03-tls-length-sidechannels`](./02-crypto-and-traffic/03-tls-length-sidechannels) | TLS/HTTPS hides payload length and timing | Compression/length side channels vs. disabling secret compression and padding/batching | `Planned` |
| **02 · Crypto, Hashing & Traffic** | [`04-timing-oracle`](./02-crypto-and-traffic/04-timing-oracle) | Standard string `==` suffices for comparing long secrets/HMACs | Early-exit timing leakage vs. constant-time comparison (`hmac.compare_digest`) | `Planned` |
| **03 · AI & Data "Anonymization"** | [`01-embedding-inversion`](./03-ai-and-anonymization/01-embedding-inversion) | Storing dense vector embeddings instead of raw text protects privacy | Iterative embedding inversion vs. strict ACLs, encryption, and retention limits | `Planned` |
| **03 · AI & Data "Anonymization"** | [`02-dataset-deanonymization`](./03-ai-and-anonymization/02-dataset-deanonymization) | Dropping direct identifiers anonymizes tabular or location records | Quasi-identifier uniqueness vs. aggregation thresholds and differential privacy | `Planned` |
| **04 · Audio, Video & Side-Channels** | [`01-voice-mask-inversion`](./04-audio-video-sidechannels/01-voice-mask-inversion) | Simple pitch shifting anonymizes a speaker | Pitch/formant reversal vs. text transcripts or full neural resynthesis | `Planned` |
| **04 · Audio, Video & Side-Channels** | [`02-acoustic-keystrokes`](./04-audio-video-sidechannels/02-acoustic-keystrokes) | Room microphone audio reveals nothing about typed input | Acoustic keystroke classification vs. hardware passkeys and hardware mute | `Planned` |
| **04 · Audio, Video & Side-Channels** | [`03-visual-microphone`](./04-audio-video-sidechannels/03-visual-microphone) | Silent video contains no acoustic signal | Optical vibration recovery vs. physical isolation and camera placement controls | `Planned` |
| **05 · Files, Storage & Binaries** | [`01-file-and-sqlite-ghosts`](./05-files-and-binaries/01-file-and-sqlite-ghosts) | Deleted SQLite rows and edited documents leave no residual data | SQLite freelist/WAL, EXIF thumbnails, and OOXML history vs. secure delete and clean export | `Planned` |
| **05 · Files, Storage & Binaries** | [`02-native-binary-secrets`](./05-files-and-binaries/02-native-binary-secrets) | Embedding secrets in a stripped native binary keeps them hidden | Static emulation and runtime hooking vs. short-lived server-minted tokens | `Planned` |

---

## Repository Layout

```text
nothing-is-safe/
├── .github/workflows/ci.yml        # Read-only verification CI (portable tests + local static workbench)
├── 01-visual-redaction/            # Live Track 01 study, paper, workbench, auditor v2.0 & validation pilot
│   ├── 01-blur-pixelation-swirl/
│   ├── 02-blackbox-pdf-highlighter/
│   ├── 03-acropalypse-png-crop/
│   ├── 04-realworld-ecosystem-audit/
│   ├── auditor/
│   ├── benchmarks/                 # Immutable historical JSONs, claim_ledger.json & PROVENANCE_INDEX.md
│   ├── defensive_validation/       # Separate versioned synthetic pilot (PROTOCOL.md, validation_results_v1.json)
│   ├── demo/                       # Static 5-tab browser workbench + local FastAPI server.py
│   ├── paper/                      # Paper sources (paper.tex, paper.md, build_pdf.py), PDFs & MATH_CORRECTIONS.md
│   ├── scripts/verify_track01.py   # Single local verification entrypoint
│   └── tests/                      # Portable, auditor contract, defensive pilot, ledger & Playwright tests
├── 02-crypto-and-traffic/          # Planned scaffold
├── 03-ai-and-anonymization/        # Planned scaffold
├── 04-audio-video-sidechannels/    # Planned scaffold
├── 05-files-and-binaries/          # Planned scaffold
├── CITATION.cff                    # Published v1.0.1-track01 citation metadata (arXiv & Zenodo DOI)
├── LICENSE                         # MIT License
├── README.md
└── SECURITY.md
```

## Responsible Research & Ethics

This project exists strictly for security education, defensive engineering, and empirical measurement.
- All proofs of concept operate exclusively on locally generated synthetic fixtures (dummy tokens, generated images/documents, and RFC 2606 `.example` identifiers).
- No live targets, third-party leaked datasets, or private user files are included or tested.
- Every measured failure mode is paired with concrete engineering controls and an open pre-publication screening auditor.

## Author

Independent personal research by Aman Kumar ([@nighthawkk](https://github.com/nighthawkk) · [0xNIGHTHAWK](https://nighthawkk.github.io)).
Licensed under the [MIT License](./LICENSE).
