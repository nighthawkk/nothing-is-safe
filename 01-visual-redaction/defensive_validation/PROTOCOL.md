# Defensive Workflow & Auditor Pilot Validation Protocol (v1.0.0-pilot)

## 1. Purpose & Dual Research Questions

This protocol defines a separate, versioned, synthetic-only validation suite for Track 01's defensive redaction workflows and pre-publication screening auditor (`01-visual-redaction/auditor/redaction_audit.py`). Generated outputs are written to `validation_results_v1.json` in this directory and kept strictly separate from historical `v1.0.1-track01` benchmark records (`benchmarks/results.json`, `benchmarks/realworld_results.json`, `device_captures/capture_results.json`).

Two distinct research questions are measured and reported **separately** (never collapsed into a single accuracy score):

1. **RQ1 (Defensive Export Workflow Disclosure Prevention):** Given paired synthetic source documents $(D_A, D_B)$ sharing identical intended public context $C$ and differing *only* in the private secret field ($S_A \neq S_B$, including different string lengths and proportional glyph widths), how often does a proposed defensive export workflow produce final shared artifacts $(Y_A, Y_B)$ with zero unexplained differences across visible output, layout, retained document content, and metadata while preserving $C$?
2. **RQ2 (Pre-Publication Auditor Screening Behavior):** On final shared artifacts whose ground-truth safety labels come strictly from deterministic fixture construction (never from the auditor's own output), how often does `redaction_audit.py` detect labeled unsafe issues, how often does it raise false alarms (blocking findings vs. non-blocking warnings reported separately) on properly redacted controls and ordinary benign documents with dark graphics, and how accurately does it report incomplete or unsupported coverage?

This suite develops **zero new recovery or offensive techniques**.

---

## 2. Frozen Policy & Split Discipline

- **Validation Suite Version:** `1.0.0-pilot`
- **Frozen Auditor Policy Version:** `redaction_audit.py` Schema `2.0`, `POLICY_VERSION = "2.0.0"`, policy mode `gate` (`fail_on_warnings = false`, `allow_incomplete = false`).
- **Freeze Rule:** The auditor code, thresholds, and policy version (`2.0.0`) were committed (`8f90b32`) *before* constructing or running any held-out template or workflow in this suite. No auditor thresholds or heuristics may be tuned on held-out outcomes without bumping `POLICY_VERSION` and creating a new holdout set.
- **Development vs. Held-Out Separation:** Splits are separated by **entire template and workflow**, never by reusing the same template across splits:
  - **Development (`dev`):** Baseline templates (`T_DEV_CARD_PNG`, `T_DEV_MEMO_PDF`, `T_DEV_BENIGN_UI_PNG`, `T_DEV_BENIGN_DARK_PDF`) and baseline workflows (`W_DEV_PNG_FULLBAR`, `W_DEV_PYMUPDF_MODE_D`) plus standard synthetic unsafe fixtures mirroring Labs 01–03.
  - **Held-Out (`holdout`):** Disjoint templates (`T_HOLD_INVOICE_PNG`, `T_HOLD_BADGE_JPEG`, `T_HOLD_INCIDENT_PDF`, `T_HOLD_CONTRACT_PDF`, `T_HOLD_MEMO_TIGHT_NEGCTRL`, `T_HOLD_DARK_NAV_PNG`, `T_HOLD_BARCHART_PNG`, `T_HOLD_LOGO_BADGE_PNG`, `T_HOLD_DARK_TERM_JPEG`, `T_HOLD_SLATE_SIDEBAR_PDF`, plus disjoint container/PDF/blur/incomplete fixtures) and workflows (`W_HOLD_PNG_FULLBAR`, `W_HOLD_JPEG_FULLBAR`, `W_HOLD_PDF_GS_RASTER`, `W_HOLD_PDF_MUPDF_FULLLINE`).

---

## 3. Sampling Unit, Ground Truth, Coverage & Exclusion Criteria

- **Independent Sampling Unit:** One distinct `(template_id, workflow_id)` instance. Repeated secret pairs or variants within the same template/workflow are recorded explicitly as nested variants, not counted as independent documents.
- **Intended Public Context ($C$):** For every paired fixture, $C$ is specified before export as the non-secret template chrome, public labels, and public body strings (e.g., invoice number, public header, public footer, non-secret audit reference). Preservation of $C$ is verified independently on the final exported artifact (via extracted text for PDFs or pixel preservation outside the redaction band for raster images).
- **Ground-Truth Labeling Rules:**
  - `clean_redacted_control`: Constructed by physically excising the secret field into a full-line/constant-width opaque mask (or rasterizing via Ghostscript 150 DPI / PyMuPDF Mode D with `images=PDF_REDACT_IMAGE_PIXELS` and metadata scrub) and serializing to a fresh buffer.
  - `benign_dark_graphic`: Ordinary synthetic document containing **no secret and no redaction** that legitimately includes dark rectangles, dark banners with light text, black bar charts, dark-mode cards, or monochrome geometric graphics.
  - `unsafe_labeled_in_scope`: Constructed intentionally with a known defect in the auditor's documented check scope (translucent alpha `< 100%`, deterministic mosaic grid, PNG post-`IEND` trailer, PNG `caNv` virtual-canvas chunk, WebP RIFF trailer, JPEG EXIF thumbnail/comment, PDF text under vector overlay, PDF `/AP` stamp overlay with empty `/C`, PDF embedded image XObject under overlay, or PDF incremental revision leak).
  - `unsafe_labeled_out_of_scope`: Constructed intentionally with a known redaction risk explicitly listed as `unsupported` by `redaction_audit.py` v2.0 (tight variable-width black box leaking proportional glyph width; Gaussian blur filter). Ground truth is **unsafe**, and automated misses are reported candidly alongside `coverage.unverified_risks`.
  - `incomplete_or_unsupported`: Corrupt container bytes, unsupported file format (`.gif`), or deliberately skipped required check (`--skip-check`), where ground-truth expected gate decision is `BLOCK` with `coverage_outcome = "incomplete"`.
- **Coverage Requirements:** Every audited artifact must execute all required format checks for its container type (`coverage_outcome == "complete"`) to be eligible for a `no_findings` screening outcome.
- **Exclusion Criteria:** Real user files, non-synthetic PII, third-party live web captures, and editor UI previews (un-exported working canvases) are excluded. Only **final shared bytes** written to disk as exported artifacts are evaluated.

---

## 4. Artifact Comparison Axes & Nondeterministic Field Normalization

For paired secret documents $(D_A, D_B)$ differing only in $S_A$ (short string) vs. $S_B$ (long proportional string), the final exported artifacts $(Y_A, Y_B)$ are compared independently along five axes:

1. **Visible output (`visible_pixels_identical`):** Exact uint8 RGB array comparison (directly for PNG/JPEG; via 150 DPI PyMuPDF page rendering for PDFs). Zero pixel normalization is applied.
2. **Layout (`layout_aligned`):** Bounding-box / glyph-anchor comparison outside the redaction band (for PDFs, exact character bounding boxes from `rawdict`; for raster images, exact pixel equality in the public suffix/surrounding zones outside the redaction band).
3. **Retained document content (`content_identical` & `secrets_absent`):** Extracted text (`pdftotext` + `pymupdf`), embedded XObject image hashes, PDF incremental revision scan, and container trailing-byte count (zero normalization; both $S_A$ and $S_B$ must be absent from raw extracted streams).
4. **Metadata (`metadata_clean_and_normalized_equal`):**
   - **Documented nondeterministic fields:** PDF serializers (PyMuPDF, Ghostscript, ReportLab) may emit per-run `/CreationDate`, `/ModDate`, `/ID`, or internal object/xref offsets. On clean defensive PDF exports, metadata fields are scrubbed (`set_metadata({})`, `del_xml_metadata()`), so remaining nondeterministic fields are restricted strictly to PDF trailer `/ID` or compression byte offsets; all human metadata dictionaries (`Info`, XMP) must be empty and identical across $Y_A$ and $Y_B$.
   - **Raster images (PNG/JPEG):** No nondeterministic metadata normalization is permitted; ancillary text/EXIF/virtual-canvas chunks must be absent in both $Y_A$ and $Y_B$.
5. **Preservation of intended public context $C$ (`public_context_preserved`):** Verified independently that all public header/body/footer strings or public raster regions outside the redaction band survive intact.

**Interpretation Discipline:**
- Any unexplained difference between $(Y_A, Y_B)$ on any axis is recorded as a **review signal**, not automatic proof of secret recovery.
- Identical output $(Y_A = Y_B)$ on a finite synthetic pair verifies absence of observable divergence for that specific template, secret pair, and export tool version; it **does not** prove universal safety across arbitrary inputs or future tool versions.

---

## 5. Primary Metrics & Statistical Reporting

- **Pilot Scale Disclosure:** Because the local automated holdout contains a small number of independent templates/workflows per category (pilot size), results are reported as **exact per-category counts with denominators** plus exact two-sided Clopper-Pearson 95% binomial confidence intervals *only* on independent template/workflow counts (noting wide pilot intervals rather than overclaiming statistical power).
- **RQ1 Metrics (Paired Defensive Exports):** Fraction of independent held-out defensive workflow pairs achieving 5/5 clean comparison axes (plus verification that the tight-box negative paired control *does* trigger visible/layout divergence).
- **RQ2 Metrics (Auditor Screening, Reported Separately by Split & Category):**
  - Blocking detection rate on `unsafe_labeled_in_scope` (detected vs. missed).
  - Transparent miss count on `unsafe_labeled_out_of_scope` (paired with whether `coverage.unverified_risks` surfaced the unverified class).
  - Blocking false-alarm rate AND non-blocking warning rate (kept strictly separate!) on `clean_redacted_control` and `benign_dark_graphic`.
  - Gate block rate on `incomplete_or_unsupported` cases.
- **Unavailable Platform Experiments:** Interactive proprietary OS/chat workflows requiring external GUIs or third-party servers (macOS Preview, Slack, Telegram, future iOS/Android OS builds) are explicitly recorded with `status: "pending"` and exact prerequisites rather than simulated or omitted.

---

## 6. Protocol Addendum `v1.1.0-pilot` (`POLICY_VERSION = "2.1.0"`, Fresh Disjoint Holdout)

Following the Freeze Rule in Section 2, the initial `v2.0.0` holdout (`validation_results_v1.json`) is preserved untouched, including its `1/5` blocking false alarm on `H_BENIGN_CALLOUT_PDF` (white text drawn over a dark slate PDF rectangle).

To address benign light-on-dark PDF typography without opening a bypass for dark overlays drawn over white text, `redaction_audit.py` bumped `POLICY_VERSION` to `2.1.0` (`SCHEMA_VERSION` unchanged at `2.0`): static PDF vector drawings (`page.get_drawings()`) exempt an overlapping word **only** when both (a) every overlapping text span declares light foreground luminance (`>= 0.55`) and (b) rendering the actual page pixmap at 144 DPI confirms dark background pixels (`p10 <= 65`) with bright visible glyph strokes rendered on top (`p98 >= 145`, `p98 - p10 >= 90`). PDF annotations (`page.annots()`, colored or `/AP` appearance streams) are never exempted.

`run_defensive_validation_v2.py` evaluates `POLICY_VERSION = "2.1.0"` on a **100% disjoint, previously unseen holdout split** (`validation_results_v2.json`, zero template or workflow overlap with `v1.0.0-pilot` dev or holdout), adding three unseen light-on-dark PDF designs (slide header, financial table header, status callout badge) alongside three adversarial PDF bypass checks (white text covered by a black vector box drawn on top, black text on a black box, and a dark PDF annotation over white text).

