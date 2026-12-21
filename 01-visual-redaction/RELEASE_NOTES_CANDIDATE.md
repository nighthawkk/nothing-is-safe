# Track 01 Local Release Candidate Notes (Draft, Unpublished)

> **Status:** Local branch `track01/hardening-audit-repro` only (branched from base commit `74fa423d53eadc9130a9eaf1571b3d8a3dfaea58`). **Nothing has been pushed, tagged, published, or deployed.** Existing published `v1.0.1-track01` release assets, Zenodo DOI (`10.5281/zenodo.25390185`), arXiv preprint (`2612.30426`), SSRN abstract (`7837598`), `CITATION.cff`, `LICENSE`, and the live GitHub Pages deployment remain untouched.

---

## 1. Breaking Change: Auditor Reporting Contract Migration (`Schema v2.0`)

`01-visual-redaction/auditor/redaction_audit.py` moves from v1 (`status: PASS/FAIL`, `safe_to_publish: true/false`) to **Schema v2.0** (`POLICY_VERSION = "2.0.0"`), documented in [`auditor/REPORTING_CONTRACT.md`](./auditor/REPORTING_CONTRACT.md):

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

## 4. Separate Post-v1.0.1 Defensive Validation Pilot (`suite_version = 1.0.0-pilot`)

Kept strictly separate from the `v1.0.1-track01` benchmarks (`defensive_validation/PROTOCOL.md`, `defensive_validation/validation_results_v1.json`, frozen auditor policy `v2.0.0`, dev/holdout split by entire template and workflow):

- **Holdout RQ1 (Paired Secret-Swapped Workflows):** `4/4` independent template/workflow pairs clean across all 5 axes (`95%` exact Clopper-Pearson CI `[0.3976, 1.0000]`; `6/6` including 2 repeated invoice variants excluded from the independent CI denominator); `1/1` tight-box negative paired control diverged visually and in layout.
- **Holdout RQ2 (Frozen Policy `v2.0.0` Auditor Screening):**
  - In-scope unsafe labeled: `5/5` blocked (`0` missed; CI `[0.4782, 1.0000]`).
  - Out-of-scope unsafe labeled: `0/2` blocked (`2/2` surfaced in `coverage.unverified_risks`; tight width box emitted advisory warning only; Gaussian blur emitted 0 findings).
  - Clean redacted controls: `0/6` blocking false alarms (CI `[0.0000, 0.4593]`).
  - Ordinary benign dark graphics: `3/5` clean, `1/5` advisory warning only (`H_BENIGN_BAR_CHART_PNG`), and **`1/5` blocking false alarm (`H_BENIGN_CALLOUT_PDF`, dark slate PDF callout sidebar with white text matched `PDF_TEXT_UNDER_OVERLAY`; CI `[0.0051, 0.7164]`)**.
  - Incomplete / unsupported inputs: `3/3` blocked non-cleanly.
- **Pending external platform experiments (`5`):** macOS Preview PDF redaction, macOS Preview crop, Slack upload pipeline, Telegram upload pipeline, and future iOS/Android OS update re-audits.

---

## 5. Reproducibility & Verification Steps

```bash
# Unified local verification command (portable tests, auditor contract, defensive pilot,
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
- Full table/figure provenance manifest added at [`benchmarks/PROVENANCE_INDEX.md`](./benchmarks/PROVENANCE_INDEX.md) and [`benchmarks/PROVENANCE_INDEX.json`](./benchmarks/PROVENANCE_INDEX.json).
- **Verification boundary:** Running `verify_track01.py` verifies stored historical evidence by SHA-256 immutability and runs portable algorithms/fixtures; it does not re-execute proprietary OS editors or live messaging servers.

---

## 6. Author & Venue-Specific Decisions Required Before Publishing

1. **Primary PDF Pipeline & Venue Class:** Both `build_pdf.py` (Chromium HTML-to-PDF, 12 pages, clean metadata) and `paper.tex` (`pdflatex` + `bibtex`, 15 pages, `IEEEtran.bst`) build cleanly with zero em-dashes and scrubbed anonymous editions. Confirm which PDF ships as primary release asset and adapt `paper.tex` to the target venue template (e.g., PoPETs `popets.cls`, USENIX WOOT `usenix2019`, or IEEE `IEEEtran.cls`) before submission.
2. **Candidate Title vs. Published `v1.0.1-track01` Citation Metadata:** The paper candidate adopts *"The Illusion of Visual Erasure: What Survives Redaction Across Editors, PDFs, and Messaging Apps"*. `CITATION.cff` intentionally still records the published `v1.0.1-track01` title/DOI/arXiv. Decide whether to update `CITATION.cff`, upload arXiv v2, and mint a new Zenodo version DOI together when publishing `v2.0.0-track01`.
3. **Benign Dark PDF Callout False Alarm (`H_BENIGN_CALLOUT_PDF`):** Decide whether to release `v2.0.0` documenting this known holdout false alarm as a limitation, or implement foreground-text luminance / drawing z-order checking in a subsequent `v2.1` release (re-freezing a fresh holdout set if modifying policy).
4. **Pending External Platform Captures (`5` items):** Decide whether to publish `v2.0.0-track01` with macOS Preview, Slack, Telegram, and future mobile re-audits explicitly marked `pending`, or collect those captures prior to tagging.
5. **Workflow Release Notes Update Before Tagging:** `.github/workflows/release-assets.yml` currently embeds `v1.0.0-track01` release text (including old `"8 Tools"` / `"14/14"` wording) and `.github/workflows/pages.yml` deploys automatically on push to `main`. Before merging to `main` or dispatching a release tag, update `release-assets.yml` to reflect `RELEASE_NOTES_CANDIDATE.md` so legacy claims are not re-published.
6. **Final Bibliographic Verification Check:** Offline-pinned OSS commit entries (`flameshot2026`..`dangerzone2026`) reflect exact commit hashes and dates stored in `benchmarks/realworld_results.json`; the 4 software manuals (`ImageMagick`, `GIMP`, `PyMuPDF`, `Ghostscript`) reflect versions tested locally in Dec. 2026; `wiener1949extrapolation` lists the original 1949 Technology Press/Wiley co-publication (confirm preferred edition); and `bland2022story` retains its BibTeX citekey while listing publication year `2023`. Confirm before final camera-ready submission.
