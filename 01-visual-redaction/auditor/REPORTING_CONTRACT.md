# Redaction Auditor Reporting Contract (Schema v2.0)

`01-visual-redaction/auditor/redaction_audit.py` is an automated **pre-publication screening step**, not a proof of privacy or publication safety.

## 1. Why Schema v1.0 Changed

In `v1.0.1-track01`, `audit_file()` emitted a binary `"status": "PASS" | "FAIL"` and a Boolean `"safe_to_publish": true | false`. That contract created two concrete failure modes confirmed against the release capture record (`04-realworld-ecosystem-audit/device_captures/capture_results.json`):

1. **Blanket safety implication despite residual side channels:** `android_pen_tight.jpg` and `win_snipping_black_shape.png` passed v1 structural checks (`"status": "PASS"`, `"safe_to_publish": true`, `findings: []`), while separate targeted width-oracle measurements on the same files retained `28` of `1,000` synthetic candidate names (`129 px` anchor gap, `97.2%` elimination, `5.16 bits` at exact match; `62` candidates at `±1 px`). Similarly, `ios_markup_highlighter_3pass.jpeg` passed v1 structural checks while showing feathered edge luminance variation (`max=36/24`) outside its opaque core (`median=0`, `max=0`), which requires manual visual review rather than an automated "safe" badge.
2. **Silent clean results when checks could not run:** If `pymupdf` was unavailable or a PDF parser threw an exception, v1 helpers returned empty lists `[]`, which collapsed into `"status": "PASS"` and `"safe_to_publish": true`.

## 2. Schema v2.0 Structure

Every call to `audit_file()` returns `schema_version: "2.0"` with four separated layers:

1. **Findings (`findings_outcome`, `findings`, severity counts):**
   - `findings_outcome`: `"no_findings"` or `"findings_detected"`.
   - `blocking_findings_count` vs `warning_findings_count` vs `findings_count`.
   - `severity_counts`: breakdown across `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `INFO`.
   - Each finding carries `check_id`, `severity`, `code`, `detail`, and `blocking` (`true` for `CRITICAL`/`HIGH`/`MEDIUM`, `false` for `LOW`/`INFO`).
2. **Coverage (`coverage_outcome`, `coverage`, `checks`):**
   - `coverage_outcome`: `"complete"` (every required check for the file type completed) or `"incomplete"` (one or more required checks were `skipped`, `unsupported`, or `failed`).
   - `checks`: exhaustive list across the check catalog. Every check has:
     - `id`, `category`, `required` (`true` for required automated checks applicable to `file_type`; `false` for `not_applicable` checks and inherently unverified risk classes).
     - `status`: one of `"completed"`, `"not_applicable"`, `"skipped"`, `"unsupported"`, `"failed"`.
     - `reason`: explicit explanation whenever `status != "completed"`.
     - `findings_count`: findings produced by this check.
   - `coverage.unverified_risks`: always lists inherently unsupported risk classes (`semantic_width_side_channel`, `visual_edge_and_context_review`, `blur_and_geometric_warp_inversion`) plus any incomplete required checks, so callers always see what remains unknown.
3. **Combined Outcome (`outcome`):**
   - `"no_findings"`: all required checks completed and zero findings were detected.
   - `"findings_detected"`: all required checks completed and one or more findings (blocking or warning) were detected.
   - `"incomplete"`: one or more required checks did not complete and zero findings were detected from the checks that did run. Never collapsed into `"no_findings"`.
   - `"findings_detected_incomplete"`: one or more required checks did not complete AND one or more findings were detected. Both facts are retained.
4. **Policy Decision (`policy`) and Non-Guarantee Notice:**
   - `publication_safety_guarantee` is always `false`, accompanied by `notice`.
   - `policy.mode`: `"gate"` (default) or `"report"`.
   - `policy.decision`:
     - `"no_blocking_findings"`: required checks completed, zero blocking findings, zero warnings.
     - `"allow_with_warnings"`: required checks completed, zero blocking findings, one or more warnings (when `fail_on_warnings=false`).
     - `"block"`: blocked by blocking findings (or by warnings when `fail_on_warnings=true`).
     - `"block_incomplete"`: blocked because required coverage is incomplete (`block_reasons` retains `"blocking_findings"` as well if findings also occurred).

## 3. Blocking Findings vs. Warnings

| Severity Tier | Codes | Default Gate Behavior | Meaning |
| :--- | :--- | :--- | :--- |
| **Blocking (`CRITICAL`, `HIGH`, `MEDIUM`)** | `ACROPALYPSE_TRAILING_BYTES`, `JPEG_TRAILING_BYTES`, `WEBP_TRAILING_BYTES`, `PDF_TEXT_UNDER_OVERLAY`, `PDF_INCREMENTAL_REVISION_LEAK`, `PDF_EMBEDDED_IMAGE_UNDER_OVERLAY`, `ALPHA_HIGHLIGHTER_LEAK`, `MOSAIC_PIXELATION_DETECTED`, `PNG_TRUNCATED`, `JPEG_TRUNCATED`, `PNG_OFFS_CROP_OFFSET`, `JPEG_EXIF_PRESENT` | Blocks in `gate` mode (exit `1` or `4`) | Concrete structural, pixel, or container condition associated with recoverable data or retained crop/EXIF structures. |
| **Warnings / Advisories (`LOW`, `INFO`)** | `PNG_METADATA_PRESENT`, `WEBP_METADATA_PRESENT`, `PDF_METADATA_PRESENT`, `VARIABLE_WIDTH_MASK_BOX` | Non-blocking by default (`allow_with_warnings`, exit `0`); blocks if `--fail-on-warnings` is passed | Metadata or geometric advisory that may also appear in benign documents (for example, an opaque dark graphic or standard author/software metadata). Requires human review rather than automatic failure. |

## 4. CLI Exit-Code Semantics (Automation)

| Exit Code | Gate Mode (`--policy-mode gate`, default) | Report Mode (`--policy-mode report`) |
| :---: | :--- | :--- |
| `0` | All required checks completed and policy gate did not block (`no_blocking_findings` or `allow_with_warnings`). **Does not certify safe publication.** | File audited (check JSON `outcome` and `policy.gate_would_block`). |
| `1` | Policy gate blocked due to findings (complete required coverage). | Not returned. |
| `2` | CLI argument error, unknown `--skip-check` ID, missing file, or unsupported file format. | Same (`2`). |
| `3` | Policy gate blocked due to incomplete required coverage (no policy-blocking findings observed in completed checks). | Not returned. |
| `4` | Policy gate blocked due to **both** policy-blocking findings **and** incomplete required coverage. | Not returned. |

## 5. Consumer Inventory & v1.0 to v2.0 Migration Path

### First-Party Inventory (`74fa423`)

| Location | v1.0 Usage | v2.0 Action Taken |
| :--- | :--- | :--- |
| `01-visual-redaction/auditor/redaction_audit.py` | Produced `status` (`PASS`/`FAIL`) and `safe_to_publish`; exited `0`/`1`. | Replaced with v2.0 schema, explicit coverage, exit codes `0/1/2/3/4`, and opt-in `--legacy-v1-compat` migration shim. |
| `01-visual-redaction/tests/test_track1.py` | Checked `status` and `safe_to_publish`. | Migrated to v2.0 contract fields; expanded regression coverage in `tests/test_auditor_contract.py`. |
| `01-visual-redaction/04-realworld-ecosystem-audit/real_tools_harness.py` | Recorded `aud["status"]` and finding codes. | Migrated to record `outcome`, `policy.decision`, `blocking_findings_count`, `warning_findings_count`, and `coverage_outcome`. |
| `01-visual-redaction/04-realworld-ecosystem-audit/device_captures/audit_device_captures.py` | Counted `r["status"] == "FAIL"` / `"PASS"`. | Migrated to v2.0 counts (`blocking_count`, `no_blocking_count`, `warnings_only_count`, `incomplete_count`) and default output `capture_results_v2.json` so historical `capture_results.json` is preserved untouched. |
| `01-visual-redaction/04-realworld-ecosystem-audit/device_captures/capture_results.json` | Historical `v1.0.1-track01` artifact (15 captures). | Preserved verbatim as historical record; not overwritten. |
| `01-visual-redaction/demo/server.py` | Returned raw JSON from `audit_file()`. | Automatically serves v2.0 JSON; aligned browser consumer in `demo/index.html`. |
| `01-visual-redaction/demo/index.html` | Rendered `PASS · SAFE` and `Zero redaction leaks`. | Updated in Task 2 to match v2.0 semantics without implying parity with the Python CLI. |

### Migrating External Callers

- **Do not** replace `report["safe_to_publish"]` with `not report["policy"]["blocked"]` and label it "safe". A non-blocked exit (`0`) only means the completed automated checks found no blocking issues.
- Check `report["coverage_outcome"] == "complete"` before trusting `report["findings_outcome"] == "no_findings"`.
- Inspect `report["blocking_findings_count"]` and `report["warning_findings_count"]` separately, and surface `report["coverage"]["unverified_risks"]` to reviewers.
- Temporary migration aid: pass `--legacy-v1-compat` (or call `attach_legacy_v1_migration_shim(report)`) to include a `legacy_v1_migration` object (`legacy_gate_label`, `gate_passed`, `removed_fields`, `migration_note`) while printing a deprecation warning to `stderr`. Neither `--legacy-v1-compat` nor `schema_version "2.0"` re-emits `safe_to_publish`.

## 6. Policy Version History

- **`2.0.0` (`schema_version "2.0"`):** Initial separated reporting contract (findings, coverage, policy decisions, exit codes `0–4`, explicit `coverage.unverified_risks`). Held-out pilot (`validation_results_v1.json`) identified a `1/5` blocking false alarm on benign dark PDF callout boxes containing white text.
- **`2.1.0` (`schema_version "2.0"`, current):** Refines `pdf_text_under_overlay` on static vector drawings (`page.get_drawings()`) so overlapping text is exempted **only** when every overlapping span declares light foreground luminance (`>= 0.55`) **and** rendered 144 DPI pixels confirm dark background (`p10 <= 65`) with bright visible foreground glyphs on top (`p98 >= 145`, `p98 - p10 >= 90`). Dark boxes drawn over white or black text, invisible black-on-black text, and all PDF annotations (`page.annots()`, colored or `/AP` appearance streams) remain strictly blocked. Verified on a fresh disjoint holdout suite (`validation_results_v2.json`: `6/6` in-scope unsafe blocked incl. adversarial PDF bypass checks, `0/6` benign dark-graphic blocking false alarms).

