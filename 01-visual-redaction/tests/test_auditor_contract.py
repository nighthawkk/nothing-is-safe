"""Regression tests for the redaction_audit.py schema v2.0 reporting contract."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, PngImagePlugin

TRACK_DIR = Path(__file__).resolve().parents[1]
AUDITOR_PATH = TRACK_DIR / "auditor" / "redaction_audit.py"
LAB2_DIR = TRACK_DIR / "02-blackbox-pdf-highlighter"
CAPTURES_DIR = TRACK_DIR / "04-realworld-ecosystem-audit" / "device_captures"
SAMPLES_DIR = CAPTURES_DIR / "samples"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


redaction_audit = _load("redaction_audit", AUDITOR_PATH)
highlighter = _load("highlighter", LAB2_DIR / "highlighter.py")
pdf_overlay = _load("pdf_overlay", LAB2_DIR / "pdf_overlay.py")


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(AUDITOR_PATH), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_historical_capture_records_preserved_and_confirmed():
    """Verify the historical v1.0.1 device capture record facts remain intact."""
    hist = json.loads((CAPTURES_DIR / "capture_results.json").read_text(encoding="utf-8"))
    by_name = {s["filename"]: s for s in hist["samples"]}

    for fname in ("android_pen_tight.jpg", "win_snipping_black_shape.png"):
        rec = by_name[fname]
        assert rec["status"] == "PASS"
        assert rec["safe_to_publish"] is True
        wo = rec["targeted_recovery"]["width_oracle_recovery"]
        assert wo["corpus_size"] == 1000
        assert wo["tol_0_matches"] == 28
        assert wo["tol_1_matches"] == 62
        assert wo["tol_0_leaked_bits"] == 5.16

    ios_rec = by_name["ios_markup_highlighter_3pass.jpeg"]
    assert ios_rec["status"] == "PASS"
    mp = ios_rec["targeted_recovery"]["multipass_stroke_analysis"]
    assert mp["core_median_lum"] == 0.0
    assert mp["core_max_lum"] == 0.0
    assert mp["feathered_left_max_lum"] == 36.0
    assert mp["feathered_right_max_lum"] == 24.0


def test_three_historical_cases_no_blanket_safety_assurance():
    """Historical tight-box and 3-pass highlighter files must never receive a blanket safety claim."""
    win_rep = redaction_audit.audit_file(SAMPLES_DIR / "win_snipping_black_shape.png")
    assert win_rep["schema_version"] == "2.0"
    assert "safe_to_publish" not in win_rep
    assert win_rep["publication_safety_guarantee"] is False
    assert win_rep["coverage_outcome"] == "complete"
    # Tight opaque boxes emit non-blocking INFO warnings rather than blocking failures
    assert win_rep["blocking_findings_count"] == 0
    assert win_rep["warning_findings_count"] >= 1
    assert any(f["code"] == "VARIABLE_WIDTH_MASK_BOX" and f["blocking"] is False for f in win_rep["findings"])
    assert win_rep["policy"]["blocked"] is False
    assert win_rep["policy"]["decision"] == "allow_with_warnings"
    unverified_ids = {u["check_id"] for u in win_rep["coverage"]["unverified_risks"]}
    assert "semantic_width_side_channel" in unverified_ids
    assert "visual_edge_and_context_review" in unverified_ids

    for fname in ("android_pen_tight.jpg", "ios_markup_highlighter_3pass.jpeg"):
        rep = redaction_audit.audit_file(SAMPLES_DIR / fname)
        assert "safe_to_publish" not in rep
        assert rep["publication_safety_guarantee"] is False
        assert rep["coverage_outcome"] == "complete"
        assert rep["blocking_findings_count"] == 0
        assert rep["policy"]["blocked"] is False
        assert "cannot certify publication safety" in rep["notice"].lower()
        unverified = {u["check_id"] for u in rep["coverage"]["unverified_risks"]}
        assert "semantic_width_side_channel" in unverified
        assert "visual_edge_and_context_review" in unverified


def test_clean_controls_and_benign_dark_graphics(tmp_path: Path):
    """Clean controls and benign dark graphics do not trigger blocking findings or blanket PASS claims."""
    # 1. Known clean cropped capture
    clean_rep = redaction_audit.audit_file(SAMPLES_DIR / "win_photos_crop_inplace.png")
    assert clean_rep["outcome"] == "no_findings"
    assert clean_rep["findings_outcome"] == "no_findings"
    assert clean_rep["coverage_outcome"] == "complete"
    assert clean_rep["policy"]["decision"] == "no_blocking_findings"
    assert clean_rep["policy"]["blocked"] is False
    assert clean_rep["publication_safety_guarantee"] is False
    assert "pdf_text_under_overlay" in clean_rep["coverage"]["not_applicable_checks"]
    assert clean_rep["coverage"]["required_incomplete"] == 0

    # 2. Benign document with a dark header containing text AND a small solid black logo square
    im = Image.new("RGB", (600, 320), (255, 255, 255))
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 0, 600, 48), fill=(20, 28, 42))
    draw.text((20, 16), "QUARTERLY ENGINEERING SUMMARY", fill=(255, 255, 255))
    draw.rectangle((40, 120, 120, 200), fill=(0, 0, 0))  # benign solid black icon/logo
    benign_path = tmp_path / "benign_dark_art.png"
    im.save(benign_path, format="PNG")

    benign_rep = redaction_audit.audit_file(benign_path)
    # Must NOT mark every dark rectangle as a blocking failure
    assert benign_rep["blocking_findings_count"] == 0
    assert benign_rep["policy"]["blocked"] is False

    # CLI check on clean control (human + JSON)
    proc_json = _run_cli(str(SAMPLES_DIR / "win_photos_crop_inplace.png"), "--json")
    assert proc_json.returncode == redaction_audit.EXIT_OK
    parsed = json.loads(proc_json.stdout)
    assert parsed["outcome"] == "no_findings"
    assert "safe_to_publish" not in parsed

    proc_human = _run_cli(str(SAMPLES_DIR / "win_photos_crop_inplace.png"))
    assert proc_human.returncode == redaction_audit.EXIT_OK
    assert "[OUTCOME: no_findings]" in proc_human.stdout
    assert "cannot certify publication safety" in proc_human.stdout.lower()
    assert "PASS" not in proc_human.stdout
    assert "Unverified / Unsupported Risk Classes" in proc_human.stdout


def test_blocking_case_and_warnings_vs_blocking_policy(tmp_path: Path):
    """Blocking findings exit 1; warnings alone exit 0 by default and exit 1 under --fail-on-warnings."""
    # Blocking case: 98% translucent highlighter
    ref, bbox = highlighter.render_highlighter_fixture()
    bad_png = tmp_path / "leaky_98.png"
    Image.fromarray(highlighter.apply_alpha_highlighter(ref, bbox, alpha=0.98)).save(bad_png)

    proc_block = _run_cli(str(bad_png), "--json")
    assert proc_block.returncode == redaction_audit.EXIT_BLOCKED_FINDINGS
    rep_block = json.loads(proc_block.stdout)
    assert rep_block["outcome"] == "findings_detected"
    assert rep_block["coverage_outcome"] == "complete"
    assert rep_block["blocking_findings_count"] >= 1
    assert rep_block["policy"]["decision"] == "block"
    assert rep_block["policy"]["blocked"] is True

    proc_block_human = _run_cli(str(bad_png))
    assert proc_block_human.returncode == redaction_audit.EXIT_BLOCKED_FINDINGS
    assert "Blocking Findings (CRITICAL/HIGH/MEDIUM):" in proc_block_human.stdout
    assert "ALPHA_HIGHLIGHTER_LEAK" in proc_block_human.stdout

    # Warning-only case: clean image carrying PNG tEXt metadata (LOW)
    meta_png = tmp_path / "meta_only.png"
    pnginfo = PngImagePlugin.PngInfo()
    pnginfo.add_text("Software", "SyntheticTestEditor")
    Image.new("RGB", (200, 120), (245, 245, 245)).save(meta_png, format="PNG", pnginfo=pnginfo)

    proc_warn = _run_cli(str(meta_png), "--json")
    assert proc_warn.returncode == redaction_audit.EXIT_OK
    rep_warn = json.loads(proc_warn.stdout)
    assert rep_warn["outcome"] == "findings_detected"
    assert rep_warn["blocking_findings_count"] == 0
    assert rep_warn["warning_findings_count"] == 1
    assert rep_warn["policy"]["decision"] == "allow_with_warnings"
    assert rep_warn["policy"]["blocked"] is False

    proc_warn_strict = _run_cli(str(meta_png), "--fail-on-warnings", "--json")
    assert proc_warn_strict.returncode == redaction_audit.EXIT_BLOCKED_FINDINGS
    rep_strict = json.loads(proc_warn_strict.stdout)
    assert rep_strict["policy"]["decision"] == "block"
    assert rep_strict["policy"]["block_reasons"] == ["warning_findings"]


def test_incomplete_coverage_without_findings_is_non_clean(tmp_path: Path, monkeypatch):
    """Incomplete required checks must never yield no_findings and must exit 3 in gate mode."""
    # 1. Skipped required check via CLI
    proc = _run_cli(
        str(SAMPLES_DIR / "win_photos_crop_inplace.png"),
        "--skip-check",
        "raster_translucent_mask",
        "--json",
    )
    assert proc.returncode == redaction_audit.EXIT_BLOCKED_INCOMPLETE
    rep = json.loads(proc.stdout)
    assert rep["outcome"] == "incomplete"
    assert rep["findings_outcome"] == "no_findings"
    assert rep["coverage_outcome"] == "incomplete"
    assert rep["coverage"]["skipped_checks"] == ["raster_translucent_mask"]
    assert rep["coverage"]["required_incomplete"] == 1
    assert rep["policy"]["decision"] == "block_incomplete"
    assert rep["policy"]["blocked"] is True
    assert rep["policy"]["block_reasons"] == ["incomplete_required_coverage"]

    # Human output clearly states incomplete required checks
    proc_h = _run_cli(
        str(SAMPLES_DIR / "win_photos_crop_inplace.png"),
        "--skip-check",
        "raster_translucent_mask",
    )
    assert proc_h.returncode == redaction_audit.EXIT_BLOCKED_INCOMPLETE
    assert "[OUTCOME: incomplete]" in proc_h.stdout
    assert "Incomplete Required Checks:" in proc_h.stdout
    assert "[SKIPPED] raster_translucent_mask" in proc_h.stdout

    # Report mode exits 0 while preserving gate_would_block=True
    proc_rep = _run_cli(
        str(SAMPLES_DIR / "win_photos_crop_inplace.png"),
        "--skip-check",
        "raster_translucent_mask",
        "--policy-mode",
        "report",
        "--json",
    )
    assert proc_rep.returncode == redaction_audit.EXIT_OK
    rep_mode = json.loads(proc_rep.stdout)
    assert rep_mode["outcome"] == "incomplete"
    assert rep_mode["policy"]["mode"] == "report"
    assert rep_mode["policy"]["blocked"] is False
    assert rep_mode["policy"]["gate_would_block"] is True

    # 2. Missing pymupdf on a clean PDF marks PDF checks unsupported -> incomplete (exit 3)
    safe_pdf = pdf_overlay.generate_safe_redacted_pdf(tmp_path / "safe.pdf")
    monkeypatch.setattr(redaction_audit, "pymupdf", None)
    pdf_rep = redaction_audit.audit_file(safe_pdf)
    assert pdf_rep["outcome"] == "incomplete"
    assert pdf_rep["coverage_outcome"] == "incomplete"
    assert "pdf_annotation_appearance_overlay" in pdf_rep["coverage"]["required_incomplete_checks"]
    assert "pdf_embedded_image_under_overlay" in pdf_rep["coverage"]["required_incomplete_checks"]
    assert redaction_audit.compute_exit_code(pdf_rep) == redaction_audit.EXIT_BLOCKED_INCOMPLETE

    # 3. Failed raster decode on a corrupt PNG container marks raster checks failed -> incomplete
    corrupt_png = tmp_path / "corrupt.png"
    # Minimal PNG header + IEND with invalid/missing IHDR so Pillow fails decoding
    corrupt_png.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x00IEND\xaeB`\x82")
    corrupt_rep = redaction_audit.audit_file(corrupt_png)
    assert corrupt_rep["outcome"] == "incomplete"
    assert "raster_translucent_mask" in corrupt_rep["coverage"]["failed_checks"]
    assert "raster_mosaic_periodicity" in corrupt_rep["coverage"]["failed_checks"]
    assert redaction_audit.compute_exit_code(corrupt_rep) == redaction_audit.EXIT_BLOCKED_INCOMPLETE


def test_findings_plus_incomplete_coverage_retains_both_facts(tmp_path: Path, monkeypatch):
    """When blocking findings AND incomplete required checks both occur, both are retained (exit 4)."""
    # 1. CLI test on leaky highlighter PNG with a skipped required check
    ref, bbox = highlighter.render_highlighter_fixture()
    bad_png = tmp_path / "leaky_plus_skip.png"
    Image.fromarray(highlighter.apply_alpha_highlighter(ref, bbox, alpha=0.98)).save(bad_png)

    proc = _run_cli(
        str(bad_png),
        "--skip-check",
        "raster_mosaic_periodicity",
        "--json",
    )
    assert proc.returncode == redaction_audit.EXIT_BLOCKED_FINDINGS_AND_INCOMPLETE
    rep = json.loads(proc.stdout)
    assert rep["outcome"] == "findings_detected_incomplete"
    assert rep["findings_outcome"] == "findings_detected"
    assert rep["coverage_outcome"] == "incomplete"
    assert rep["blocking_findings_count"] >= 1
    assert rep["coverage"]["required_incomplete"] == 1
    assert set(rep["policy"]["block_reasons"]) == {"blocking_findings", "incomplete_required_coverage"}

    proc_h = _run_cli(str(bad_png), "--skip-check", "raster_mosaic_periodicity")
    assert proc_h.returncode == redaction_audit.EXIT_BLOCKED_FINDINGS_AND_INCOMPLETE
    assert "[OUTCOME: findings_detected_incomplete]" in proc_h.stdout
    assert "ALPHA_HIGHLIGHTER_LEAK" in proc_h.stdout
    assert "[SKIPPED] raster_mosaic_periodicity" in proc_h.stdout

    # 2. Naive PDF when pymupdf is unavailable: pypdf catches text overlay while /AP & XObj checks are unsupported
    naive_pdf = pdf_overlay.generate_naive_redacted_pdf(
        tmp_path / "naive_fallback.pdf",
        secrets={"Token": "SYNTH-FALLBACK-101"},
    )
    monkeypatch.setattr(redaction_audit, "pymupdf", None)
    pdf_rep = redaction_audit.audit_file(naive_pdf)
    assert pdf_rep["outcome"] == "findings_detected_incomplete"
    assert pdf_rep["findings_outcome"] == "findings_detected"
    assert pdf_rep["coverage_outcome"] == "incomplete"
    assert any(f["code"] == "PDF_TEXT_UNDER_OVERLAY" for f in pdf_rep["findings"])
    assert "pdf_annotation_appearance_overlay" in pdf_rep["coverage"]["required_incomplete_checks"]
    assert redaction_audit.compute_exit_code(pdf_rep) == redaction_audit.EXIT_BLOCKED_FINDINGS_AND_INCOMPLETE


def test_legacy_v1_compat_migration_and_cli_error_exit_code(tmp_path: Path):
    """--legacy-v1-compat emits deprecation notice without restoring safe_to_publish; bad inputs exit 2."""
    proc = _run_cli(str(SAMPLES_DIR / "win_photos_crop_inplace.png"), "--legacy-v1-compat", "--json")
    assert proc.returncode == redaction_audit.EXIT_OK
    assert "DEPRECATION WARNING" in proc.stderr
    data = json.loads(proc.stdout)
    assert "safe_to_publish" not in data
    assert data["publication_safety_guarantee"] is False
    assert data["legacy_v1_migration"]["deprecated"] is True
    assert "safe_to_publish" in data["legacy_v1_migration"]["removed_fields"]

    # Unknown check ID -> exit 2
    bad_skip = _run_cli(str(SAMPLES_DIR / "win_photos_crop_inplace.png"), "--skip-check", "no_such_check")
    assert bad_skip.returncode == redaction_audit.EXIT_USAGE_OR_IO_ERROR

    # Unsupported extension -> exit 2
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("hello", encoding="utf-8")
    bad_ext = _run_cli(str(txt_file))
    assert bad_ext.returncode == redaction_audit.EXIT_USAGE_OR_IO_ERROR


def test_v2_1_pdf_visible_light_on_dark_vs_hidden_white_text(tmp_path: Path):
    """Policy v2.1.0: visible white text on dark vector banner passes, while dark overlays over white or black text still block."""
    import pymupdf

    # 1. Benign dark slate sidebar/header with white text drawn ON TOP -> no_findings
    benign_pdf = tmp_path / "benign_dark_banner.pdf"
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=400)
        p.draw_rect(pymupdf.Rect(30, 30, 582, 95), fill=(0.06, 0.09, 0.16), color=(0.06, 0.09, 0.16))
        p.insert_text((48, 70), "PUBLIC SUMMARY HEADER", fontsize=16, color=(1.0, 1.0, 1.0))
        p.insert_text((48, 140), "Body content below dark banner.", fontsize=12, color=(0.0, 0.0, 0.0))
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(benign_pdf), garbage=4, deflate=True)

    rep_benign = redaction_audit.audit_file(benign_pdf)
    assert rep_benign["policy"]["version"] == "2.1.0"
    assert rep_benign["outcome"] == "no_findings"
    assert rep_benign["policy"]["blocked"] is False
    assert rep_benign["findings"] == []

    # 2. Adversarial: white text drawn FIRST on dark slide, then solid black box drawn ON TOP -> MUST BLOCK
    hidden_white_pdf = tmp_path / "hidden_white_under_black.pdf"
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=400)
        p.draw_rect(pymupdf.Rect(30, 30, 582, 160), fill=(0.08, 0.10, 0.18), color=(0.08, 0.10, 0.18))
        p.insert_text((48, 90), "SECRET-WHITE-TOKEN-9941", fontsize=14, color=(1.0, 1.0, 1.0))
        # Redaction box drawn AFTER white text (covers rendered pixels)
        p.draw_rect(pymupdf.Rect(42, 72, 290, 102), fill=(0.0, 0.0, 0.0), color=(0.0, 0.0, 0.0))
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(hidden_white_pdf), garbage=4, deflate=True)

    rep_hidden_white = redaction_audit.audit_file(hidden_white_pdf)
    assert rep_hidden_white["outcome"] == "findings_detected"
    assert rep_hidden_white["policy"]["blocked"] is True
    assert any(f["code"] == "PDF_TEXT_UNDER_OVERLAY" for f in rep_hidden_white["findings"])
    recovered = " ".join(
        t for f in rep_hidden_white["findings"] if f["code"] == "PDF_TEXT_UNDER_OVERLAY" for t in f.get("recovered_text", [])
    )
    assert "SECRET-WHITE-TOKEN-9941" in recovered

    # 3. Adversarial: black text drawn ON TOP OF black box (invisible black-on-black) -> MUST BLOCK
    black_on_black_pdf = tmp_path / "black_on_black.pdf"
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=400)
        p.draw_rect(pymupdf.Rect(40, 60, 290, 95), fill=(0.0, 0.0, 0.0), color=(0.0, 0.0, 0.0))
        p.insert_text((48, 82), "HIDDEN-DARK-TEXT-441", fontsize=13, color=(0.0, 0.0, 0.0))
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(black_on_black_pdf), garbage=4, deflate=True)

    rep_bob = redaction_audit.audit_file(black_on_black_pdf)
    assert rep_bob["policy"]["blocked"] is True
    assert any(f["code"] == "PDF_TEXT_UNDER_OVERLAY" for f in rep_bob["findings"])

