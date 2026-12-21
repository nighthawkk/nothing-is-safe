# Track 01 Local Release Candidate Notes (Draft, Unpublished)

> **Status:** Local branch `track01/hardening-audit-repro` only (branched from base commit `74fa423d53eadc9130a9eaf1571b3d8a3dfaea58`). **Nothing has been pushed, tagged, published, or deployed.** Existing published `v1.0.1-track01` release assets, Zenodo DOI (`10.5281/zenodo.25390185`), arXiv preprint (`2612.30426`), SSRN abstract (`7837598`), `CITATION.cff`, `LICENSE`, and the live GitHub Pages deployment remain untouched.

---

## 1. Breaking Change: Auditor Reporting Contract Migration (`Schema v2.0`)

`01-visual-redaction/auditor/redaction_audit.py` moves from v1 (`status: PASS/FAIL`, `safe_to_publish: true/false`) to **Schema v2.0** (`POLICY_VERSION = "2.1.0"`, refined from initial `"2.0.0"` via a fresh disjoint holdout pilot; see Section 4), documented in [`auditor/REPORTING_CONTRACT.md`](./auditor/REPORTING_CONTRACT.md):

- **Removed blanket safety assurance:** `safe_to_publish` and bare `"PASS"`/`"FAIL"` fields are removed. Every JSON report sets `"publication_safety_guarantee": false`.
- **Separated findings, coverage, and policy:**
  - `outcome`: `no_findings` | `findings_detected` | `incomplete` | `findings_and_incomplete`
  - `findings_outcome`: `no_findings` | `findings_detected`
  - `coverage_outcome`: `complete` | `incomplete`
  - `policy`: `{version, mode, decision, blocked, blocking_count, warning_count, incomplete_required_count}`
  - `coverage`: records every check with status `completed`, `not_applicable`, `skipped`, `unsupported`, or `failed` plus `coverage.unverified_risks` (such as proportional-font width leakage, feathered edges, blur/warp filters, and surrounding context).
- **Automated CI exit codes:**
  - `0`: No blocking findings and complete required coverage (NOT a blanket safety guarantee; manual review still required).
  - `1`: Blocked by one or more blocking findings (complete coverage).
  - `2`: Input/CLI error (missing file, unsupported file type, invalid arguments).
  - `3`: Blocked by incomplete required coverage (no blocking findings observed).
  - `4`: Both blocking findings AND incomplete required coverage (both facts retained).
- **Migration path:** Pass `--legacy-v1-compat` (or call `attach_legacy_v1_migration_shim`) to include a deprecated `legacy_v1_migration` object (`legacy_gate_label`, `gate_passed`, `removed_fields`, `migration_note`) with a `stderr` deprecation warning without re-emitting `safe_to_publish`.
- **Browser workbench alignment (`demo/index.html`):** Lists only checks actually executed client-side, never implies parity with the Python CLI, removes `"PASS · SAFE"` and `"Zero redaction leaks"`, adds color-independent status badges and ARIA live regions, adds compact 3-item specification strips (`Known inputs`, `What is measured`, `Cannot establish`) and execution-mode pills across all 7 demos, and labels directory sizes accurately (`120` browser, `500` paper §4, `1,000` device/multi-font study).

---

## 2. Mathematical & Formalism Corrections (`paper/MATH_CORRECTIONS.md`)

Full before/after audit is recorded in [`paper/MATH_CORRECTIONS.md`](./paper/MATH_CORRECTIONS.md). Key corrections applied across `paper.tex`, `paper.md`, and `build_pdf.py` (both named and `--anonymous` editions):

- **Definition 1 corrected:** Replaced $H(S \mid Y, C) \ge H(S) - \epsilon$ with $I(S; Y \mid C) = H(S \mid C) - H(S \mid Y, C) \le \epsilon \iff H(S \mid Y, C) \ge H(S \mid C) - \epsilon$ (in bits), where $C$ is explicitly permitted public context fixed before secret-dependent layout/export and $Y$ is the full released artifact. Added the deterministic-$C$ sanity check showing why $H(S)$ cannot generally replace $H(S \mid C)$.
- **Scope and unused symbols:** Clarified that $I(S; Y \mid C)$ is a distribution-dependent expectation (not a per-document worst-case guarantee); removed the unused adversary class $\mathcal{A}$ from Definition 1.
- **DPI and filter caveats:** Corrected the data-processing inequality discussion (DPI upper-bounds retained information and never guarantees high retained information); clarified that discrete swirl resampling is lossy and not every blur is invertible.
- **Width-oracle aggregation:** Distinguished sample mean per-target log ratios $\widehat{\Delta H}_{\mathrm{mean}}(\tau)$ from $\log_2(N / \bar{k}(\tau))$ (Jensen's inequality), distinguished exact-match ($\tau = 0$) mutual-information estimation from nonzero-tolerance ($\tau > 0$) candidate-set reduction sensitivity, verified $\log_2(1000/28) \approx 5.16$ bits (with 62 candidates at $\pm 1$ px as sensitivity), and scoped `0.00 b` strictly to the measured horizontal width channel under the stated uniform closed-set model.
- **No unsupported guarantee claims:** Removed the claim that Rules R1–R5 or `redaction_audit.py` prove or certify an $\epsilon$ bound from Definition 1.

---

## 3. Empirical Claim Reconciliation & Bibliography Audit (`benchmarks/claim_ledger.json`)

All 23 empirical claims across the paper, READMEs, and browser workbench were cross-checked programmatically against the 18 immutable historical evidence files (`results.json`, `realworld_results.json`, `capture_results.json`, and 15 `device_captures/samples/*` files, verified unchanged via SHA-256):

- Restored the omitted `99.7%` row (`Delta = 1`, `99.14%` Otsu match) in Table IV (`paper.tex` and `paper.md`).
- Reconciled live local tool count from `8 live` to `9 live` tools/libraries (`qpdf` and `pikepdf` counted distinctly).
- Corrected `01-visual-redaction/README.md` error claiming `68.2%–94.0% at 99% alpha` (actual `99.0%` lossy range is `59.2%` WebP Q75 to `78.5%` JPEG Q95; JPEG Q75 spans `68.2%` at `99%` up to `94.0%` at `95%` and `96.2%` at `80%`).
- Aligned rounding (`93.75%` for `75/80`, `18.75%` for `6/32`, `97.59%`/`89.33%` raw vs `97.6%`/`89.3%` display).
- Clarified counts, denominators, and sampling units throughout: `1/1` covered Edge `/Ink` and `2/2` covered iOS `/Stamp` `/AP` vs `3/3` in PDF text; `1/1` reused pixelated probe token (`K7M4-P9R2`, `9/9` chars) across Discord and WhatsApp; `15` captures across `5` platforms and `9` workflows (`6` v1 fails, `9` v1 passes, descriptive convenience set, no population FNR inferred); replaced `"patched"`/`"modern patched OS editors"` with observed zero trailing bytes / zero EXIF; described iOS 3-pass highlighter as feathered edge luminance variation (`max=36/24`), not proven text disclosure; removed `"and faces"` from root `README.md`.
- **Bibliography verification (`references.bib`, `paper.md`, `build_pdf.py`):**
  - Verified against primary sources: `hill2016redaction` (PoPETs 2016(4):403–417, DOI `10.1515/popets-2016-0047`), `bland2022story` (PoPETs 2023(3):43–61, DOI `10.56553/popets-2023-0069`), `lopresti2005leakage` (added: Proc. SPIE 5676, pp. 183–190, Jan. 2005), `richardson1972bayesian` (JOSA 62(1):55–59, DOI `10.1364/JOSA.62.000055`), `lucy1974iterative` (Astron. J. 79(6):745–754), `shannon1948mathematical` (BSTJ 27(3):379–423), `wang2004ssim` (IEEE TIP 13(4):600–612).
  - Fixed errors: `mellema2020depix` URL corrected from `spipm/Depix` to `https://github.com/spipm/Depixelization_poc`; `aarons2023acropalypse` attributed accurately to David Buchanan's Mar. 2023 blog post *"Exploiting aCropalypse: Recovering Truncated PNGs"* documenting CVE-2023-21036 discovered jointly with Simon Aarons (noting Lucy Phipps's Aug. 2022 report and Microsoft's CVE-2023-28303 in §10); converted `@standard` to `@misc` and disabled `IEEEtran.bst` repeated-author dashes so BibTeX builds with zero warnings and zero em-dashes.

---

## 4. Separate Post-v1.0.1 Defensive Validation Pilots (`v1.0.0-pilot` & `v1.1.0-pilot`)

Kept strictly separate from the `v1.0.1-track01` benchmarks (`defensive_validation/PROTOCOL.md`):

- **Pilot 1 (`v1.0.0-pilot`, frozen policy `v2.0.0`, `validation_results_v1.json`, preserved untouched):**
  - Holdout RQ1: `4/4` independent pairs clean across all 5 axes (CI `[0.3976, 1.0000]`; `6/6` incl. 2 repeated invoice variants; `1/1` tight-box negative divergence).
  - Holdout RQ2: `5/5` in-scope unsafe blocked (`[0.4782, 1.0000]`), `0/2` out-of-scope blocked (`2/2` surfaced in `coverage.unverified_risks`), `0/6` clean-control blocking false alarms (`[0.0000, 0.4593]`), `3/5` benign clean / `1/5` advisory warning / **`1/5` blocking false alarm** (`H_BENIGN_CALLOUT_PDF`, dark slate PDF callout sidebar with white text matched `PDF_TEXT_UNDER_OVERLAY`, CI `[0.0051, 0.7164]`), `3/3` incomplete/unsupported blocked.
- **Policy Refinement (`POLICY_VERSION = "2.1.0"`, `SCHEMA_VERSION = "2.0"`):**
  - Static PDF vector drawings (`page.get_drawings()`) exempt an overlapping word **only** when every overlapping text span declares light foreground luminance (`>= 0.55`) **and** rendered 144 DPI pixels confirm dark background (`p10 <= 65`) with bright visible glyph strokes on top (`p98 >= 145`, `p98 - p10 >= 90`). Dark boxes drawn over white or black text, black-on-black text, and all PDF annotations (`page.annots()`, colored or `/AP`) remain strictly blocked.
- **Pilot 2 (`v1.1.0-pilot`, frozen policy `v2.1.0`, `validation_results_v2.json`, 100% disjoint templates & workflows):**
  - Holdout RQ1: `4/4` fresh independent pairs clean across all 5 axes (CI `[0.3976, 1.0000]`), `1/1` tight-box negative divergence.
  - Holdout RQ2: **`6/6` in-scope unsafe blocked** (CI `[0.5407, 1.0000]`, including 3 adversarial PDF checks: white text under black vector box, black-on-black text, and dark PDF annotation over white text); `0/2` out-of-scope blocked (`2/2` surfaced in `coverage.unverified_risks`); `0/5` clean-control blocking false alarms (`[0.0000, 0.5218]`); **`0/6` benign dark-graphic blocking false alarms** (`5/6` clean across 3 unseen light-on-dark PDF designs + dark UI/footer rasters, `1/6` advisory warning on dark chart bars; FA CI `[0.0000, 0.4593]`); `3/3` incomplete/unsupported blocked.
- **Pending external platform experiments (`5`):** macOS Preview PDF redaction, macOS Preview crop, Slack upload pipeline, Telegram upload pipeline, and future iOS/Android OS update re-audits.

---

## 5. Reproducibility & Verification Steps

```bash
# Unified local verification command (portable tests, auditor v2.1 contract, both pilots,
# claim-ledger + deliberate mutation rejection, 18-file SHA-256 immutability, offline links,
# and optional Playwright Chromium static workbench test)
python3 01-visual-redaction/scripts/verify_track01.py

# Purely portable subset (visibly reports skipped browser test)
python3 01-visual-redaction/scripts/verify_track01.py --portable-only

# Rebuild both named and metadata-scrubbed double-blind anonymous PDFs
python3 01-visual-redaction/paper/build_pdf.py
python3 01-visual-redaction/paper/build_pdf.py --anonymous
```

- Read-only CI workflow added at `.github/workflows/ci.yml` (`permissions: contents: read`; never triggers Pages deployment, release creation, or external publishing; requires no secrets).
- Release workflow (`.github/workflows/release-assets.yml`, manual `workflow_dispatch` only) synced to default tag `v2.0.0-track01` and wired directly to this file so release notes stay consistent.
- Full table/figure provenance manifest added at [`benchmarks/PROVENANCE_INDEX.md`](./benchmarks/PROVENANCE_INDEX.md) and [`benchmarks/PROVENANCE_INDEX.json`](./benchmarks/PROVENANCE_INDEX.json).
- **Verification boundary:** Running `verify_track01.py` verifies stored historical evidence by SHA-256 immutability and runs portable algorithms/fixtures; it does not re-execute proprietary OS editors or live messaging servers.

---

## 6. Author & Venue-Specific Decisions Required Before Tagging a Release

1. **Primary PDF Pipeline & Venue Class:** Both `build_pdf.py` (Chromium HTML-to-PDF, 12 pages, clean metadata) and `paper.tex` (`pdflatex` + `bibtex`, 15 pages, `IEEEtran.bst`) build cleanly with zero em-dashes and scrubbed anonymous editions. Confirm which PDF ships as primary release asset and adapt `paper.tex` to target venue styling (e.g., PoPETs, USENIX WOOT, IEEE) before submission.
2. **Candidate Title vs. Published `v1.0.1-track01` Citation Metadata:** The paper candidate adopts *"The Illusion of Visual Erasure: What Survives Redaction Across Editors, PDFs, and Messaging Apps"*. `CITATION.cff` intentionally still records published `v1.0.1-track01` (`arXiv:2612.30426`, `Zenodo 10.5281/zenodo.25390185`). Update `CITATION.cff`, upload arXiv v2, and mint a linked Zenodo new version when cutting `v2.0.0-track01`.
3. **Pending External Platform Captures (`5` items):** Decide whether to cut `v2.0.0-track01` with macOS Preview, Slack, Telegram, and future mobile re-audits explicitly marked `pending`, or collect those captures first.
4. **Final Bibliographic Sign-Off:** Offline-pinned OSS commit entries (`flameshot2026`..`dangerzone2026`) reflect exact commit hashes and dates stored in `benchmarks/realworld_results.json`; the 4 software manuals (`ImageMagick`, `GIMP`, `PyMuPDF`, `Ghostscript`) reflect versions tested locally in Dec. 2026; `wiener1949extrapolation` lists the original 1949 Technology Press/Wiley co-publication; and `bland2022story` retains its BibTeX citekey while listing publication year `2023`.
