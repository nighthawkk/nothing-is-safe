"""Automated pytest suite verifying all Track 01 visual redaction PoCs and the defensive auditor."""

from __future__ import annotations

import importlib.util
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image

TRACK_DIR = Path(__file__).resolve().parents[1]
LAB1_DIR = TRACK_DIR / "01-blur-pixelation-swirl"
LAB2_DIR = TRACK_DIR / "02-blackbox-pdf-highlighter"
LAB3_DIR = TRACK_DIR / "03-acropalypse-png-crop"
AUDITOR_DIR = TRACK_DIR / "auditor"

for d in (LAB1_DIR, LAB2_DIR, LAB3_DIR, AUDITOR_DIR):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


common = _load("common", LAB1_DIR / "common.py")
swirl_lab = _load("swirl_lab", LAB1_DIR / "swirl_lab.py")
blur_lab = _load("blur_lab", LAB1_DIR / "blur_lab.py")
depix_lab = _load("depix_lab", LAB1_DIR / "depix_lab.py")
pdf_overlay = _load("pdf_overlay", LAB2_DIR / "pdf_overlay.py")
highlighter = _load("highlighter", LAB2_DIR / "highlighter.py")
font_width_oracle = _load("font_width_oracle", LAB2_DIR / "font_width_oracle.py")
buggy_cropper = _load("buggy_cropper", LAB3_DIR / "buggy_cropper.py")
acropalypse_recover = _load("acropalypse_recover", LAB3_DIR / "acropalypse_recover.py")
redaction_audit = _load("redaction_audit", AUDITOR_DIR / "redaction_audit.py")


def test_swirl_exact_and_blind_recovery():
    card = common.render_document_card()
    swirled = swirl_lab.apply_swirl(card, strength=2.6)
    exact = swirl_lab.invert_swirl(swirled, strength=2.6)
    est_s, blind = swirl_lab.blind_estimate_swirl(swirled)

    assert abs(est_s - 2.6) < 0.15
    assert common.psnr(card, exact) > 25.0
    assert common.psnr(card, blind) > 24.0
    assert common.ssim_gray(card, blind) > 0.90


def test_blur_deconv_and_beam_recovery():
    rng = random.Random(101)
    token = "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10))
    strip = common.render_token_strip(token, font_size=36, pad=24)

    blurred = blur_lab.apply_gaussian_blur(strip, sigma=3.0)
    kernel = blur_lab.gaussian_kernel_2d(sigma=3.0)
    wiener = blur_lab.wiener_deconvolve(blurred, kernel, k=0.006)
    rl = blur_lab.richardson_lucy(blurred, kernel, iterations=25)

    assert common.psnr(strip, wiener) > common.psnr(strip, blurred)
    assert common.psnr(strip, rl) > common.psnr(strip, blurred)

    decoded, _, _ = blur_lab.decode_blurred_text_beam(blurred, sigma=3.0)
    assert decoded == token
    assert common.char_accuracy(token, decoded) == 1.0


def test_depix_pixelation_beam_recovery():
    rng = random.Random(202)
    token = "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10))
    strip = common.render_token_strip(token, font_size=36, pad=24)

    pixelated = depix_lab.apply_pixelation(strip, block_size=6, offset_x=3, offset_y=2)
    b, ox, oy = depix_lab.detect_pixel_grid(pixelated)
    assert (b, ox, oy) == (6, 3, 2)

    decoded, _, _ = depix_lab.decode_pixelated_text_beam(pixelated)
    assert decoded == token
    assert common.char_accuracy(token, decoded) == 1.0


def test_pdf_overlay_and_safe_pdf(tmp_path: Path):
    naive_pdf = pdf_overlay.generate_naive_redacted_pdf(
        tmp_path / "naive.pdf",
        secrets={"Secret Token": "SYNTH-9921-TEST", "Reviewer": "maya.patel@acme-synth.example"},
    )
    safe_pdf = pdf_overlay.generate_safe_redacted_pdf(tmp_path / "safe.pdf")

    naive_report = pdf_overlay.audit_pdf_redaction(naive_pdf)
    safe_report = pdf_overlay.audit_pdf_redaction(safe_pdf)

    assert naive_report["vulnerable"] is True
    assert "SYNTH-9921-TEST" in naive_report["recovered_text"]
    assert "maya.patel@acme-synth.example" in naive_report["recovered_text"]

    assert safe_report["vulnerable"] is False
    assert safe_report["recovered_text"] == []


def test_alpha_highlighter_threshold():
    ref, bbox = highlighter.render_highlighter_fixture()
    masked_98 = highlighter.apply_alpha_highlighter(ref, bbox, alpha=0.98)
    _, info_98 = highlighter.recover_alpha_highlighter(masked_98, bbox=bbox, ref_arr=ref)

    assert info_98["recoverable"] is True
    assert info_98["delta_levels"] >= 4
    assert info_98["binary_accuracy"] > 0.95

    masked_100 = highlighter.apply_alpha_highlighter(ref, bbox, alpha=1.00)
    _, info_100 = highlighter.recover_alpha_highlighter(masked_100, bbox=bbox, ref_arr=ref)
    assert info_100["recoverable"] is False
    assert info_100["delta_levels"] == 0


def test_flattened_blackbox_width_oracle():
    directory = font_width_oracle.build_synthetic_directory(n=500, seed=42)
    target = directory[23]

    tight_img, _ = font_width_oracle.render_redacted_memo(target, mode="tight_box", font_size=22)
    tight_res = font_width_oracle.crack_blackbox_width(tight_img, directory, font_size=22, tolerance_px=1.0)
    assert target in tight_res["matches"]
    assert tight_res["reduction_pct"] > 95.0
    assert tight_res["leaked_entropy_bits"] > 4.0

    safe_img, _ = font_width_oracle.render_redacted_memo(target, mode="safe_fixed", font_size=22)
    safe_res = font_width_oracle.crack_blackbox_width(safe_img, directory, font_size=22, tolerance_px=1.0)
    assert safe_res["matching_count"] == 500
    assert safe_res["leaked_entropy_bits"] == 0.0
    assert safe_res["fixed_width_safe"] is True


def test_acropalypse_recovery_and_sanitization(tmp_path: Path):
    orig_path = tmp_path / "orig.png"
    vuln_path = tmp_path / "vuln.png"
    clean_path = tmp_path / "clean.png"

    orig_im = buggy_cropper.generate_synthetic_screenshot(secret_code="TOKEN-4481-ZX", width=640, height=480)
    orig_path.write_bytes(buggy_cropper.save_png_bytes(orig_im, idat_chunk_size=32768))

    buggy_cropper.vulnerable_inplace_crop(orig_path, vuln_path, crop_box=(0, 0, 640, 200))
    vuln_bytes = vuln_path.read_bytes()

    audit = acropalypse_recover.audit_png_trailing(vuln_bytes)
    assert audit["is_vulnerable"] is True
    assert audit["trailing_bytes"] > 50000

    rec_arr, stats = acropalypse_recover.recover_acropalypse(vuln_bytes, orig_width=640, orig_height=480)
    assert stats["recovery_pct"] >= 30.0
    orig_arr = np.asarray(orig_im, dtype=np.uint8)
    srow = stats["start_recovered_row"] + 4
    bottom_mae = float(np.mean(np.abs(orig_arr[srow:].astype(np.float64) - rec_arr[srow:].astype(np.float64))))
    assert bottom_mae < 2.0

    buggy_cropper.sanitize_png(vuln_path, clean_path)
    clean_audit = acropalypse_recover.audit_png_trailing(clean_path.read_bytes())
    assert clean_audit["is_vulnerable"] is False
    assert clean_audit["trailing_bytes"] == 0


def test_redaction_auditor_and_safe_redact(tmp_path: Path):
    ref, bbox = highlighter.render_highlighter_fixture()
    masked_98 = highlighter.apply_alpha_highlighter(ref, bbox, alpha=0.98)
    bad_png = tmp_path / "bad_highlighter.png"
    Image.fromarray(masked_98).save(bad_png)

    rep_bad = redaction_audit.audit_file(bad_png)
    assert rep_bad["status"] == "FAIL"
    assert any(f["code"] == "ALPHA_HIGHLIGHTER_LEAK" for f in rep_bad["findings"])

    safe_out = tmp_path / "safe_out.png"
    redact_res = redaction_audit.safe_redact_image(bad_png, safe_out, bbox, full_line=True)
    assert redact_res["post_audit"]["status"] == "PASS"
    assert redact_res["post_audit"]["safe_to_publish"] is True
