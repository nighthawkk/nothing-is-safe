"""Reproducible verifier for 01-visual-redaction/benchmarks/claim_ledger.json.

Cross-checks every claim in the machine-readable ledger against the immutable
historical evidence files (results.json, realworld_results.json,
capture_results.json, and probe_chat_acropalypse.png) and checks prose
invariants across the paper, READMEs, and browser workbench.

Exit codes:
    0  All ledger entries and prose invariants verified.
    1  One or more ledger values, counts, or prose invariants failed.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

BENCH_DIR = Path(__file__).resolve().parent
TRACK_DIR = BENCH_DIR.parent
REPO_ROOT = TRACK_DIR.parent
DEFAULT_LEDGER = BENCH_DIR / "claim_ledger.json"

REQUIRED_FIELDS = {
    "claim_id",
    "source_locations",
    "evidence_path",
    "evidence_field",
    "evidence_category",
    "check_type",
    "numerator",
    "denominator",
    "independent_sampling_unit",
    "assumptions",
    "aggregation",
    "rounding",
    "reported_value_v1_0_1",
    "verified_value",
    "corrected_claim",
    "verification_status",
    "contradiction_notes",
}

VALID_CATEGORIES = {
    "synthetic_benchmark",
    "shipped_app",
    "source_inspection",
    "reimplementation",
    "local_codec_experiment",
    "device_capture",
}

VALID_STATUSES = {
    "verified",
    "verified_with_narrowed_scope",
    "contradiction_corrected",
    "rounding_aligned",
    "missing_evidence",
}


def _check_equal(claim_id: str, label: str, actual: Any, expected: Any, errors: list[str], tol: float = 1e-6) -> None:
    if isinstance(expected, float) and isinstance(actual, (int, float)):
        if not math.isclose(float(actual), float(expected), rel_tol=0.0, abs_tol=tol):
            errors.append(f"[{claim_id}] {label}: expected {expected}, actual {actual}")
    elif actual != expected:
        errors.append(f"[{claim_id}] {label}: expected {expected!r}, actual {actual!r}")


def _verify_entry(claim: dict[str, Any], repo_root: Path, errors: list[str]) -> None:
    cid = claim.get("claim_id", "<missing>")
    missing = REQUIRED_FIELDS - set(claim.keys())
    if missing:
        errors.append(f"[{cid}] Missing required ledger fields: {sorted(missing)}")
        return

    if claim["evidence_category"] not in VALID_CATEGORIES:
        errors.append(f"[{cid}] Invalid evidence_category: {claim['evidence_category']!r}")
    if claim["verification_status"] not in VALID_STATUSES:
        errors.append(f"[{cid}] Invalid verification_status: {claim['verification_status']!r}")

    for field in ("numerator", "denominator", "independent_sampling_unit", "assumptions", "aggregation", "rounding"):
        val = claim[field]
        if val is None or val == "":
            errors.append(f"[{cid}] Field {field!r} must not be null/empty (use 'unknown' or 'not_applicable' explicitly)")

    ev_path = repo_root / claim["evidence_path"]
    if not ev_path.exists():
        errors.append(f"[{cid}] Missing evidence file: {ev_path}")
        return
    data = json.loads(ev_path.read_text(encoding="utf-8"))
    vv = claim["verified_value"]
    ct = claim["check_type"]

    if ct == "swirl_summary":
        rows = data["swirl"]
        _check_equal(cid, "settings_count", len(rows), vv["settings_count"], errors)
        _check_equal(cid, "numerator", len(rows), claim["numerator"], errors)
        _check_equal(cid, "denominator", len(rows), claim["denominator"], errors)
        _check_equal(cid, "max_param_error", max(r["param_error"] for r in rows), vv["max_param_error"], errors)
        _check_equal(cid, "min_blind_psnr", min(r["blind_psnr"] for r in rows), vv["min_blind_psnr"], errors)
        _check_equal(cid, "max_blind_psnr", max(r["blind_psnr"] for r in rows), vv["max_blind_psnr"], errors)
        _check_equal(cid, "min_blind_ssim", min(r["blind_ssim"] for r in rows), vv["min_blind_ssim"], errors)

    elif ct == "blur_summary":
        rows = {r["sigma"]: r for r in data["gaussian_blur"]}
        _check_equal(cid, "sigma_count", len(rows), vv["sigma_count"], errors)
        _check_equal(cid, "sigma_5_char_acc", rows[5.0]["beam_char_acc"], vv["sigma_5_char_acc"], errors)
        _check_equal(cid, "sigma_5_exact_pct", rows[5.0]["beam_exact_token_pct"], vv["sigma_5_exact_pct"], errors)
        _check_equal(cid, "sigma_6_char_acc", rows[6.0]["beam_char_acc"], vv["sigma_6_char_acc"], errors)
        _check_equal(cid, "sigma_6_exact_pct", rows[6.0]["beam_exact_token_pct"], vv["sigma_6_exact_pct"], errors)
        _check_equal(cid, "sigma_7_char_acc", rows[7.0]["beam_char_acc"], vv["sigma_7_char_acc"], errors)
        _check_equal(cid, "sigma_7_exact_pct", rows[7.0]["beam_exact_token_pct"], vv["sigma_7_exact_pct"], errors)
        # Verify numerator/denominator = 80/80 at sigma=5.0 (10 tokens x 8 chars)
        _check_equal(cid, "numerator_80", int(round(rows[5.0]["beam_char_acc"] / 100.0 * 80)), claim["numerator"], errors)
        _check_equal(cid, "denominator_80", 80, claim["denominator"], errors)

    elif ct == "pixelation_summary":
        rows = {r["block_size"]: r for r in data["pixelation"]}
        _check_equal(cid, "block_size_count", len(rows), vv["block_size_count"], errors)
        _check_equal(cid, "all_grid_detect_100", all(r["grid_detect_pct"] == 100.0 for r in rows.values()), vv["all_grid_detect_100"], errors)
        _check_equal(cid, "numerator_strips", len(rows) * 10, claim["numerator"], errors)
        _check_equal(cid, "denominator_strips", len(rows) * 10, claim["denominator"], errors)
        _check_equal(cid, "b10_char_acc", rows[10]["beam_char_acc"], vv["b10_char_acc"], errors)
        _check_equal(cid, "b10_exact_pct", rows[10]["beam_exact_token_pct"], vv["b10_exact_pct"], errors)
        _check_equal(cid, "b12_char_acc", rows[12]["beam_char_acc"], vv["b12_char_acc"], errors)
        _check_equal(cid, "b12_exact_pct", rows[12]["beam_exact_token_pct"], vv["b12_exact_pct"], errors)
        _check_equal(cid, "b14_char_acc", rows[14]["beam_char_acc"], vv["b14_char_acc"], errors)
        _check_equal(cid, "b14_exact_pct", rows[14]["beam_exact_token_pct"], vv["b14_exact_pct"], errors)
        _check_equal(cid, "b16_char_acc", rows[16]["beam_char_acc"], vv["b16_char_acc"], errors)
        _check_equal(cid, "b16_exact_pct", rows[16]["beam_exact_token_pct"], vv["b16_exact_pct"], errors)

    elif ct == "highlighter_summary":
        rows = {r["alpha"]: r for r in data["highlighter"]}
        _check_equal(cid, "row_count", len(rows), vv["row_count"], errors)
        _check_equal(cid, "numerator", len(rows), claim["numerator"], errors)
        _check_equal(cid, "denominator", len(rows), claim["denominator"], errors)
        _check_equal(cid, "alpha_98_delta", rows[0.98]["delta_levels"], vv["alpha_98_delta"], errors)
        _check_equal(cid, "alpha_98_acc", rows[0.98]["binary_accuracy_pct"], vv["alpha_98_acc"], errors)
        _check_equal(cid, "alpha_997_delta", rows[0.997]["delta_levels"], vv["alpha_997_delta"], errors)
        _check_equal(cid, "alpha_997_acc", rows[0.997]["binary_accuracy_pct"], vv["alpha_997_acc"], errors)
        _check_equal(cid, "alpha_998_delta", rows[0.998]["delta_levels"], vv["alpha_998_delta"], errors)
        _check_equal(cid, "alpha_998_acc", rows[0.998]["binary_accuracy_pct"], vv["alpha_998_acc"], errors)
        _check_equal(cid, "alpha_100_delta", rows[1.0]["delta_levels"], vv["alpha_100_delta"], errors)
        _check_equal(cid, "alpha_100_acc", rows[1.0]["binary_accuracy_pct"], vv["alpha_100_acc"], errors)

    elif ct == "font_width_500":
        fw = data["font_width"]
        by_tol = {r["tolerance_px"]: r for r in fw["by_tolerance"]}
        _check_equal(cid, "directory_size", fw["directory_size"], vv["directory_size"], errors)
        _check_equal(cid, "denominator", fw["directory_size"], claim["denominator"], errors)
        _check_equal(cid, "tol_0_mean_matches", by_tol[0.0]["tight_mean_matches"], vv["tol_0_mean_matches"], errors)
        _check_equal(cid, "tol_0_elim_pct", by_tol[0.0]["tight_mean_reduction_pct"], vv["tol_0_elim_pct"], errors)
        _check_equal(cid, "tol_0_mean_log_ratio_bits", by_tol[0.0]["tight_mean_leaked_bits"], vv["tol_0_mean_log_ratio_bits"], errors)
        _check_equal(cid, "tol_1_mean_matches", by_tol[1.0]["tight_mean_matches"], vv["tol_1_mean_matches"], errors)
        _check_equal(cid, "tol_1_elim_pct", by_tol[1.0]["tight_mean_reduction_pct"], vv["tol_1_elim_pct"], errors)
        _check_equal(cid, "tol_1_mean_log_ratio_bits", by_tol[1.0]["tight_mean_leaked_bits"], vv["tol_1_mean_log_ratio_bits"], errors)
        _check_equal(cid, "safe_matches", by_tol[0.0]["safe_mean_matches"], vv["safe_matches"], errors)

    elif ct == "acropalypse_summary":
        rows = {r["crop_ratio_pct"]: r for r in data["acropalypse"]}
        _check_equal(cid, "ratio_count", len(rows), vv["ratio_count"], errors)
        _check_equal(cid, "numerator", len(rows), claim["numerator"], errors)
        _check_equal(cid, "r15_rows", rows[15.0]["recovered_rows"], vv["r15_rows"], errors)
        _check_equal(cid, "r15_pct", rows[15.0]["recovery_pct"], vv["r15_pct"], errors)
        _check_equal(cid, "r35_rows", rows[35.0]["recovered_rows"], vv["r35_rows"], errors)
        _check_equal(cid, "r35_pct", rows[35.0]["recovery_pct"], vv["r35_pct"], errors)
        _check_equal(cid, "r35_trailing_bytes", rows[35.0]["trailing_bytes"], vv["r35_trailing_bytes"], errors)
        _check_equal(cid, "r35_mae", rows[35.0]["bottom_mae"], vv["r35_mae"], errors)
        _check_equal(cid, "r50_rows", rows[50.0]["recovered_rows"], vv["r50_rows"], errors)
        _check_equal(cid, "r50_pct", rows[50.0]["recovery_pct"], vv["r50_pct"], errors)
        _check_equal(cid, "r65_rows", rows[65.0]["recovered_rows"], vv["r65_rows"], errors)
        _check_equal(cid, "r80_rows", rows[80.0]["recovered_rows"], vv["r80_rows"], errors)

    elif ct == "pillar1_tool_count":
        p1 = data["pillar1_live_tools"]
        tool_names = [
            "imagemagick",
            "gimp",
            *list(p1["office_and_browser"].keys()),
            *list(p1["pdf_pipelines"].keys()),
        ]
        _check_equal(cid, "distinct_tools", len(tool_names), vv["distinct_tools"], errors)
        _check_equal(cid, "numerator", len(tool_names), claim["numerator"], errors)
        _check_equal(cid, "denominator", len(tool_names), claim["denominator"], errors)
        _check_equal(cid, "tool_names", tool_names, vv["tool_names"], errors)

    elif ct == "pillar1_imagemagick":
        im = data["pillar1_live_tools"]["imagemagick"]
        _check_equal(cid, "blur_s3_char", im["blur"]["sigma_3.0"]["char_acc_pct"], vv["blur_s3_char"], errors)
        _check_equal(cid, "blur_s4_char", im["blur"]["sigma_4.0"]["char_acc_pct"], vv["blur_s4_char"], errors)
        _check_equal(cid, "scale_b6_char", im["pixelate_scale"]["block_6"]["char_acc_pct"], vv["scale_b6_char"], errors)
        _check_equal(cid, "scale_b8_char", im["pixelate_scale"]["block_8"]["char_acc_pct"], vv["scale_b8_char"], errors)
        _check_equal(cid, "swirl_blind_psnr", im["swirl_140deg"]["blind_rec_psnr"], vv["swirl_blind_psnr"], errors)
        _check_equal(cid, "swirl_blind_rad", im["swirl_140deg"]["blind_est_rad"], vv["swirl_blind_rad"], errors)
        _check_equal(cid, "swirl_true_rad", im["swirl_140deg"]["true_rad"], vv["swirl_true_rad"], errors)
        _check_equal(cid, "alpha_95_delta", im["alpha_95_draw"]["delta_levels"], vv["alpha_95_delta"], errors)
        _check_equal(cid, "alpha_95_acc", im["alpha_95_draw"]["binary_accuracy_pct"], vv["alpha_95_acc"], errors)
        _check_equal(cid, "crop_code", im["crop_offs"]["without_repage_codes"][0], vv["crop_code"], errors)

    elif ct == "pillar1_gimp":
        gp = data["pillar1_live_tools"]["gimp"]
        _check_equal(cid, "naive_srgb_char", gp["pixelize_8px"]["naive_srgb_char_acc_pct"], vv["naive_srgb_char"], errors)
        _check_equal(cid, "naive_srgb_exact", gp["pixelize_8px"]["naive_srgb_exact_pct"], vv["naive_srgb_exact"], errors)
        _check_equal(cid, "linear_char", gp["pixelize_8px"]["linear_light_char_acc_pct"], vv["linear_char"], errors)
        _check_equal(cid, "linear_exact", gp["pixelize_8px"]["linear_light_exact_pct"], vv["linear_exact"], errors)
        _check_equal(cid, "gauss_char", gp["gauss_9px"]["char_acc_pct"], vv["gauss_char"], errors)
        _check_equal(cid, "gauss_exact", gp["gauss_9px"]["exact_token_pct"], vv["gauss_exact"], errors)
        _check_equal(cid, "overlay_95_delta", gp["overlay_95_pct"]["delta_levels"], vv["overlay_95_delta"], errors)
        _check_equal(cid, "overlay_95_acc", gp["overlay_95_pct"]["binary_accuracy_pct"], vv["overlay_95_acc"], errors)
        _check_equal(cid, "overlay_100_delta", gp["overlay_100_pct"]["delta_levels"], vv["overlay_100_delta"], errors)

    elif ct == "pillar1_pdfs":
        ob = data["pillar1_live_tools"]["office_and_browser"]
        pp = data["pillar1_live_tools"]["pdf_pipelines"]
        _check_equal(cid, "libreoffice_rec", ob["libreoffice_writer"]["secrets_recovered"], vv["libreoffice_rec"], errors)
        _check_equal(cid, "inkscape_rec", ob["inkscape"]["secrets_recovered"], vv["inkscape_rec"], errors)
        _check_equal(cid, "chromium_rec", ob["chromium_print_to_pdf"]["secrets_recovered"], vv["chromium_rec"], errors)
        _check_equal(cid, "gs_pdfwrite_pct", pp["ghostscript"]["pdfwrite_text_recovered_pct"], vv["gs_pdfwrite_pct"], errors)
        _check_equal(cid, "gs_raster_pct", pp["ghostscript"]["raster_150dpi_text_recovered_pct"], vv["gs_raster_pct"], errors)
        _check_equal(cid, "qpdf_pct", pp["qpdf"]["text_recovered_pct"], vv["qpdf_pct"], errors)
        _check_equal(cid, "pikepdf_pct", pp["pikepdf"]["text_recovered_pct"], vv["pikepdf_pct"], errors)
        _check_equal(cid, "pymupdf_mode_d_text_cleared", pp["pymupdf_modes"]["mode_d_full_scrub"]["text_cleared"], vv["pymupdf_mode_d_text_cleared"], errors)

    elif ct == "pillar2_repos":
        repos = data["pillar2_oss_source"]["audited_repositories"]
        _check_equal(cid, "repo_count", len(repos), vv["repo_count"], errors)
        _check_equal(cid, "numerator", len(repos), claim["numerator"], errors)
        _check_equal(cid, "tools", [r["tool"] for r in repos], vv["tools"], errors)

    elif ct == "pillar2_attacks":
        p2 = data["pillar2_oss_source"]
        sh = {r["pixel_size"]: r for r in p2["sharex_pixelate_attack"]}
        ks = {r["obfuscate_factor"]: r for r in p2["ksnip_iir_blur_attack"]}
        fl = p2["flameshot_safe_control"]
        _check_equal(cid, "sharex_p10_char", sh[10]["char_acc_pct"], vv["sharex_p10_char"], errors)
        _check_equal(cid, "sharex_p10_exact", sh[10]["exact_token_pct"], vv["sharex_p10_exact"], errors)
        _check_equal(cid, "numerator_sharex_chars", int(round(sh[10]["char_acc_pct"] / 100.0 * 80)), claim["numerator"], errors)
        _check_equal(cid, "ksnip_f6_char", ks[6]["char_acc_pct"], vv["ksnip_f6_char"], errors)
        _check_equal(cid, "ksnip_f10_char", ks[10]["char_acc_pct"], vv["ksnip_f10_char"], errors)
        _check_equal(cid, "ksnip_f10_exact", ks[10]["exact_token_pct"], vv["ksnip_f10_exact"], errors)
        _check_equal(cid, "flameshot_tokens", fl["tokens_tested"], vv["flameshot_tokens"], errors)
        _check_equal(cid, "flameshot_char", fl["char_acc_pct"], vv["flameshot_char"], errors)
        _check_equal(cid, "flameshot_exact", fl["exact_token_pct"], vv["flameshot_exact"], errors)

    elif ct == "pillar3_highlighter":
        hm = data["pillar3_compression"]["highlighter_matrix"]
        idx = {(r["alpha_pct"], r["codec"]): r for r in hm}
        _check_equal(cid, "cell_count", len(hm), vv["cell_count"], errors)
        _check_equal(cid, "numerator", len(hm), claim["numerator"], errors)
        _check_equal(cid, "png_998_f1", idx[(99.8, "png_lossless")]["ink_f1_pct"], vv["png_998_f1"], errors)
        lossy_ge_995 = [r["ink_f1_pct"] for r in hm if r["alpha_pct"] >= 99.5 and r["codec"] != "png_lossless"]
        _check_equal(cid, "lossy_ge_995_all_zero", all(v == 0.0 for v in lossy_ge_995), vv["lossy_ge_995_all_zero"], errors)
        _check_equal(cid, "jpeg75_990_f1", idx[(99.0, "jpeg_q75_420")]["ink_f1_pct"], vv["jpeg75_990_f1"], errors)
        _check_equal(cid, "jpeg75_950_f1", idx[(95.0, "jpeg_q75_420")]["ink_f1_pct"], vv["jpeg75_950_f1"], errors)
        _check_equal(cid, "jpeg75_800_f1", idx[(80.0, "jpeg_q75_420")]["ink_f1_pct"], vv["jpeg75_800_f1"], errors)
        _check_equal(cid, "webp75_990_f1", idx[(99.0, "webp_q75")]["ink_f1_pct"], vv["webp75_990_f1"], errors)
        _check_equal(cid, "jpeg95_990_f1", idx[(99.0, "jpeg_q95_444")]["ink_f1_pct"], vv["jpeg95_990_f1"], errors)

    elif ct == "pillar3_blur_depix":
        p3 = data["pillar3_compression"]
        b_le4 = [r for r in p3["gaussian_blur_compression"] if r["sigma"] <= 4.0]
        b_s5 = [r for r in p3["gaussian_blur_compression"] if r["sigma"] == 5.0]
        _check_equal(cid, "blur_le4_all_100", all(r["char_acc_pct"] == 100.0 and r["exact_token_pct"] == 100.0 for r in b_le4), vv["blur_le4_all_100"], errors)
        _check_equal(cid, "blur_s5_all_9875_90", all(r["char_acc_pct"] == 98.75 and r["exact_token_pct"] == 90.0 for r in b_s5), vv["blur_s5_all_9875_90"], errors)
        dp_lossy_ge6 = [r for r in p3["depix_compression"] if r["block_size"] >= 6 and r["codec"] != "png_lossless"]
        _check_equal(cid, "depix_strict_lossy_ge6_all_zero", all(r["strict_grid_pct"] == 0.0 for r in dp_lossy_ge6), vv["depix_strict_lossy_ge6_all_zero"], errors)
        _check_equal(cid, "depix_tolerant_all_100", all(r["tolerant_grid_pct"] == 100.0 and r["char_acc_pct"] == 100.0 and r["exact_token_pct"] == 100.0 for r in p3["depix_compression"]), vv["depix_tolerant_all_100"], errors)
        acro = p3["acropalypse_reencoding"]
        _check_equal(cid, "acro_raw_trailing_bytes", acro[0]["trailing_bytes"], vv["acro_raw_trailing_bytes"], errors)
        _check_equal(cid, "acro_reencoded_all_zero", all(r["trailing_bytes"] == 0 for r in acro[1:]), vv["acro_reencoded_all_zero"], errors)

    elif ct == "pillar4_multifont":
        p4 = data["pillar4_multifont"]
        mat = p4["matrix"]
        _check_equal(cid, "matrix_cells", len(mat), vv["matrix_cells"], errors)
        max_v = max((r["vector_pdf_11pt"]["by_tolerance"][0]["leaked_bits"], f"{r['font_key']}:{r['entity']}") for r in mat)
        max_r = max((r["raster_22pt"]["by_tolerance"][0]["leaked_bits"], f"{r['font_key']}:{r['entity']}") for r in mat)
        _check_equal(cid, "max_vector_bits", max_v[0], vv["max_vector_bits"], errors)
        _check_equal(cid, "max_vector_font_entity", max_v[1], vv["max_vector_font_entity"], errors)
        _check_equal(cid, "max_raster_bits", max_r[0], vv["max_raster_bits"], errors)
        _check_equal(cid, "max_raster_font_entity", max_r[1], vv["max_raster_font_entity"], errors)
        by_fe = {(r["font_key"], r["entity"]): r for r in mat}
        _check_equal(cid, "dejavu_names_vector_mean_matches", by_fe[("dejavu_sans", "names")]["vector_pdf_11pt"]["by_tolerance"][0]["mean_matches"], vv["dejavu_names_vector_mean_matches"], errors)
        _check_equal(cid, "caladea_dates_vector_bits", by_fe[("caladea", "dates_ids")]["vector_pdf_11pt"]["by_tolerance"][0]["leaked_bits"], vv["caladea_dates_vector_bits"], errors)
        _check_equal(cid, "caladea_dates_vector_mean_matches", by_fe[("caladea", "dates_ids")]["vector_pdf_11pt"]["by_tolerance"][0]["mean_matches"], vv["caladea_dates_vector_mean_matches"], errors)
        _check_equal(cid, "size_sweep_rows", len(p4["size_sweep"]), vv["size_sweep_rows"], errors)

    elif ct == "pillar5_summary":
        samples = data["samples"]
        _check_equal(cid, "total_captures", len(samples), vv["total_captures"], errors)
        _check_equal(cid, "denominator", len(samples), claim["denominator"], errors)
        v1_fail = sum(1 for s in samples if s["status"] == "FAIL")
        v1_pass = sum(1 for s in samples if s["status"] == "PASS")
        _check_equal(cid, "v1_failed_count", v1_fail, vv["v1_failed_count"], errors)
        _check_equal(cid, "numerator", v1_fail, claim["numerator"], errors)
        _check_equal(cid, "v1_passed_count", v1_pass, vv["v1_passed_count"], errors)
        w_leaks = sum(1 for s in samples if s["status"] == "PASS" and "width_oracle_recovery" in s.get("targeted_recovery", {}))
        edge_var = sum(1 for s in samples if s["status"] == "PASS" and "multipass_stroke_analysis" in s.get("targeted_recovery", {}))
        _check_equal(cid, "v1_passes_with_width_leak", w_leaks, vv["v1_passes_with_width_leak"], errors)
        _check_equal(cid, "v1_passes_with_edge_variation", edge_var, vv["v1_passes_with_edge_variation"], errors)
        _check_equal(cid, "v1_passes_clean_observed", v1_pass - w_leaks - edge_var, vv["v1_passes_clean_observed"], errors)

    elif ct == "pillar5_pdfs":
        by_name = {s["filename"]: s for s in data["samples"]}
        edge = by_name["win_edge_pdf_draw.pdf"]
        ios = by_name["ios_markup_memo.pdf"]
        _check_equal(cid, "edge_bytes", edge["file_bytes"], vv["edge_bytes"], errors)
        _check_equal(cid, "ios_bytes", ios["file_bytes"], vv["ios_bytes"], errors)
        edge_cov_txt = " ".join(f["recovered_text"][0] for f in edge["findings"] if f["code"] == "PDF_TEXT_UNDER_OVERLAY")
        ios_cov_txt = " ".join(f["recovered_text"][0] for f in ios["findings"] if f["code"] == "PDF_TEXT_UNDER_OVERLAY")
        targets = edge["targeted_recovery"]["pdf_text_survival"]["found_secrets"]
        edge_cov = sum(1 for t in targets if t in edge_cov_txt)
        ios_cov = sum(1 for t in targets if t in ios_cov_txt)
        _check_equal(cid, "edge_covered_recovered", edge_cov, vv["edge_covered_recovered"], errors)
        _check_equal(cid, "ios_covered_recovered", ios_cov, vv["ios_covered_recovered"], errors)
        _check_equal(cid, "edge_doc_survival", edge["targeted_recovery"]["pdf_text_survival"]["survival_count"], vv["edge_doc_survival"], errors)
        _check_equal(cid, "ios_doc_survival", ios["targeted_recovery"]["pdf_text_survival"]["survival_count"], vv["ios_doc_survival"], errors)
        _check_equal(cid, "numerator", edge["targeted_recovery"]["pdf_text_survival"]["survival_count"], claim["numerator"], errors)
        _check_equal(cid, "denominator", edge["targeted_recovery"]["pdf_text_survival"]["total_targets"], claim["denominator"], errors)

    elif ct == "pillar5_width":
        by_name = {s["filename"]: s for s in data["samples"]}
        w = by_name["win_snipping_black_shape.png"]
        a = by_name["android_pen_tight.jpg"]
        ww = w["targeted_recovery"]["width_oracle_recovery"]
        aw = a["targeted_recovery"]["width_oracle_recovery"]
        _check_equal(cid, "win_bytes", w["file_bytes"], vv["win_bytes"], errors)
        _check_equal(cid, "android_bytes", a["file_bytes"], vv["android_bytes"], errors)
        _check_equal(cid, "observed_gap_px_win", ww["observed_anchor_gap_px"], vv["observed_gap_px"], errors)
        _check_equal(cid, "observed_gap_px_and", aw["observed_anchor_gap_px"], vv["observed_gap_px"], errors)
        _check_equal(cid, "tol_0_matches", ww["tol_0_matches"], vv["tol_0_matches"], errors)
        _check_equal(cid, "tol_0_matches_and", aw["tol_0_matches"], vv["tol_0_matches"], errors)
        _check_equal(cid, "numerator", ww["tol_0_matches"], claim["numerator"], errors)
        _check_equal(cid, "denominator", ww["corpus_size"], claim["denominator"], errors)
        _check_equal(cid, "tol_0_leaked_bits", round(math.log2(ww["corpus_size"] / ww["tol_0_matches"]), 2), vv["tol_0_leaked_bits"], errors)
        _check_equal(cid, "tol_1_matches", ww["tol_1_matches"], vv["tol_1_matches"], errors)
        _check_equal(cid, "target_in_exact_matches", ww["target_in_exact_matches"], vv["target_in_exact_matches"], errors)

    elif ct == "pillar5_ios_3pass":
        by_name = {s["filename"]: s for s in data["samples"]}
        ios3 = by_name["ios_markup_highlighter_3pass.jpeg"]
        mp = ios3["targeted_recovery"]["multipass_stroke_analysis"]
        _check_equal(cid, "file_bytes", ios3["file_bytes"], vv["file_bytes"], errors)
        _check_equal(cid, "core_median_lum", mp["core_median_lum"], vv["core_median_lum"], errors)
        _check_equal(cid, "core_max_lum", mp["core_max_lum"], vv["core_max_lum"], errors)
        _check_equal(cid, "feathered_left_max_lum", mp["feathered_left_max_lum"], vv["feathered_left_max_lum"], errors)
        _check_equal(cid, "feathered_right_max_lum", mp["feathered_right_max_lum"], vv["feathered_right_max_lum"], errors)

    elif ct == "pillar5_crops":
        by_name = {s["filename"]: s for s in data["samples"]}
        wp = by_name["win_photos_crop_inplace.png"]
        ap = by_name["android_crop.jpg"]
        _check_equal(cid, "win_bytes", wp["file_bytes"], vv["win_bytes"], errors)
        _check_equal(cid, "win_findings_count", len(wp["findings"]), vv["win_findings_count"], errors)
        _check_equal(cid, "android_bytes", ap["file_bytes"], vv["android_bytes"], errors)
        _check_equal(cid, "android_findings_count", len(ap["findings"]), vv["android_findings_count"], errors)

    elif ct == "pillar5_chat_hl":
        by_name = {s["filename"]: s for s in data["samples"]}
        dh = {b["band"]: b for b in by_name["discord_highlighter.png"]["targeted_recovery"]["highlighter_recovery"]}
        wh = {b["band"]: b for b in by_name["whatsapp_std_highlighter.jpeg"]["targeted_recovery"]["highlighter_recovery"]}
        _check_equal(cid, "discord_band95_f1", dh["band_95"]["ink_f1_pct"], vv["discord_band95_f1"], errors)
        _check_equal(cid, "discord_band98_f1", dh["band_98"]["ink_f1_pct"], vv["discord_band98_f1"], errors)
        _check_equal(cid, "whatsapp_band95_f1", wh["band_95"]["ink_f1_pct"], vv["whatsapp_band95_f1"], errors)
        _check_equal(cid, "whatsapp_band98_f1", wh["band_98"]["ink_f1_pct"], vv["whatsapp_band98_f1"], errors)

    elif ct == "pillar5_chat_pix":
        by_name = {s["filename"]: s for s in data["samples"]}
        dp = by_name["discord_pixelated.png"]["targeted_recovery"]["depix_recovery"]
        wp = by_name["whatsapp_std_pixelated.jpeg"]["targeted_recovery"]["depix_recovery"]
        _check_equal(cid, "discord_token", dp["target_token"], vv["reused_token"], errors)
        _check_equal(cid, "whatsapp_token", wp["target_token"], vv["reused_token"], errors)
        _check_equal(cid, "token_length_chars", len(dp["target_token"]), vv["token_length_chars"], errors)
        _check_equal(cid, "discord_char_acc", dp["char_acc_pct"], vv["discord_char_acc"], errors)
        _check_equal(cid, "discord_mse", dp["mse"], vv["discord_mse"], errors)
        _check_equal(cid, "whatsapp_char_acc", wp["char_acc_pct"], vv["whatsapp_char_acc"], errors)
        _check_equal(cid, "whatsapp_mse", wp["mse"], vv["whatsapp_mse"], errors)

    elif ct == "pillar5_chat_container":
        by_name = {s["filename"]: s for s in data["samples"]}
        names = [
            "discord_acropalypse.png",
            "discord_exif_thumb.jpg",
            "whatsapp_std_acropalypse.jpeg",
            "whatsapp_std_exif_thumb.jpeg",
        ]
        _check_equal(cid, "captures_checked", len(names), vv["captures_checked"], errors)
        _check_equal(cid, "numerator", len(names), claim["numerator"], errors)
        _check_equal(cid, "all_zero_findings", all(len(by_name[n]["findings"]) == 0 for n in names), vv["all_zero_findings"], errors)
        # Also verify the source probe's exact post-IEND trailing byte count
        probe_path = repo_root / "01-visual-redaction/04-realworld-ecosystem-audit/device_captures/templates/probe_chat_acropalypse.png"
        if probe_path.exists():
            raw = probe_path.read_bytes()
            iend = raw.find(b"IEND")
            trailing = len(raw) - (iend + 8) if iend != -1 else -1
            _check_equal(cid, "probe_trailing_bytes", trailing, vv["probe_trailing_bytes"], errors)

    else:
        errors.append(f"[{cid}] Unknown check_type: {ct!r}")


def _verify_prose_invariants(repo_root: Path, errors: list[str]) -> None:
    """Confirm resolved contradictions and prohibited overclaims do not reappear."""
    forbidden_by_file: dict[str, list[str]] = {
        "01-visual-redaction/paper/paper.tex": [
            "PASS (patched)",
            "Edge leak",
            "mosaic faces",
            "guarantee $\\epsilon$-irreversibility",
            "100\\% text (3/3)",
            "8 live desktop",
        ],
        "01-visual-redaction/paper/paper.md": [
            "PASS (patched)",
            "Edge leak",
            "mosaic faces",
            "100% text (3/3)",
            "8 live desktop",
        ],
        "01-visual-redaction/paper/build_pdf.py": [
            "PASS (patched)",
            "Edge leak",
            "mosaic faces",
            "100%</b> text (3/3)",
            "8 live desktop",
        ],
        "01-visual-redaction/README.md": [
            "68.2%–94.0% at 99% alpha",
            "`68.2%–94.0%` at `99%` alpha",
            "provably safe",
            "patched/sanitized",
        ],
        "01-visual-redaction/04-realworld-ecosystem-audit/device_captures/README.md": [
            "patched/sanitized",
        ],
        "01-visual-redaction/demo/index.html": [
            "PASS · SAFE",
            "Zero redaction leaks",
            "modern patched OS editors",
        ],
    }
    required_by_file: dict[str, list[str]] = {
        "01-visual-redaction/paper/paper.tex": [
            "99.7\\% & 1  & Yes & 99.14\\%",
            "9 live",
            "1/1 covered",
            "2/2 covered",
        ],
        "01-visual-redaction/paper/paper.md": [
            "| 99.7% | 1 | Yes | **99.14%** |",
            "9 live",
            "1/1 covered",
            "2/2 covered",
        ],
        "01-visual-redaction/paper/build_pdf.py": [
            "9 live",
            "1/1 covered",
            "2/2 covered",
        ],
    }

    for rel, patterns in forbidden_by_file.items():
        path = repo_root / rel
        if not path.exists():
            errors.append(f"[prose] Missing file: {rel}")
            continue
        text = path.read_text(encoding="utf-8")
        for pat in patterns:
            if pat in text:
                errors.append(f"[prose] Forbidden/contradictory phrase {pat!r} still present in {rel}")

    for rel, patterns in required_by_file.items():
        path = repo_root / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for pat in patterns:
            if pat not in text:
                errors.append(f"[prose] Required reconciled text {pat!r} missing from {rel}")


def verify_ledger(ledger_path: Path = DEFAULT_LEDGER, repo_root: Path = REPO_ROOT, check_prose: bool = True) -> tuple[bool, list[str], int]:
    errors: list[str] = []
    if not ledger_path.exists():
        return False, [f"Ledger not found: {ledger_path}"], 0
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    claims = ledger.get("claims", [])
    if not claims:
        return False, ["Ledger contains zero claims."], 0

    seen_ids: set[str] = set()
    for claim in claims:
        cid = claim.get("claim_id", "<missing>")
        if cid in seen_ids:
            errors.append(f"[{cid}] Duplicate claim_id")
        seen_ids.add(cid)
        _verify_entry(claim, repo_root, errors)

    if check_prose:
        _verify_prose_invariants(repo_root, errors)

    return len(errors) == 0, errors, len(claims)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Track 01 empirical claim ledger against stored JSON evidence.")
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER, help="Path to claim_ledger.json")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT, help="Repository root path")
    parser.add_argument("--skip-prose", action="store_true", help="Verify JSON ledger only, skip prose checks")
    args = parser.parse_args(argv)

    ok, errors, count = verify_ledger(args.ledger, args.repo_root, check_prose=not args.skip_prose)
    if ok:
        print(f"OK: verified {count} claim ledger entries and prose invariants against stored evidence.")
        return 0
    print(f"FAILED: {len(errors)} ledger/prose check error(s) across {count} claims:", file=sys.stderr)
    for err in errors:
        print(f"  - {err}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
