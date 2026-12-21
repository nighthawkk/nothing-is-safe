"""Automated pytest suite verifying all Track 01 visual redaction PoCs and the defensive auditor."""

from __future__ import annotations

import importlib.util
import random
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest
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
    assert rep_bad["schema_version"] == "2.0"
    assert "safe_to_publish" not in rep_bad
    assert rep_bad["publication_safety_guarantee"] is False
    assert rep_bad["outcome"] == "findings_detected"
    assert rep_bad["policy"]["blocked"] is True
    assert rep_bad["policy"]["decision"] == "block"
    assert any(f["code"] == "ALPHA_HIGHLIGHTER_LEAK" for f in rep_bad["findings"])

    safe_out = tmp_path / "safe_out.png"
    redact_res = redaction_audit.safe_redact_image(bad_png, safe_out, bbox, full_line=True)
    post = redact_res["post_audit"]
    assert post["outcome"] == "no_findings"
    assert post["coverage_outcome"] == "complete"
    assert post["policy"]["blocked"] is False
    assert post["policy"]["decision"] == "no_blocking_findings"
    assert post["publication_safety_guarantee"] is False


def test_upgraded_auditor_imagemagick_canv(tmp_path: Path):
    import subprocess

    if shutil.which("convert") is None:
        pytest.skip("ImageMagick 'convert' binary not installed; skipping caNv crop-offset check")

    # 1. PNG caNv chunk from ImageMagick crop without +repage + clean +repage -strip
    card = common.render_document_card(width=320, height=240)
    raw_card = tmp_path / "card.png"
    crop_caNv = tmp_path / "crop_canv.png"
    crop_clean = tmp_path / "crop_clean.png"
    Image.fromarray(card).save(raw_card)
    subprocess.check_call(["convert", str(raw_card), "-crop", "200x120+40+60", str(crop_caNv)])
    subprocess.check_call(["convert", str(raw_card), "-crop", "200x120+40+60", "+repage", "-strip", str(crop_clean)])
    rep_canv = redaction_audit.audit_file(crop_caNv)
    assert rep_canv["policy"]["blocked"] is True
    assert any(f["code"] == "PNG_OFFS_CROP_OFFSET" for f in rep_canv["findings"])
    rep_clean = redaction_audit.audit_file(crop_clean)
    assert rep_clean["outcome"] == "no_findings"
    assert rep_clean["policy"]["blocked"] is False


def test_upgraded_auditor_realworld_checks(tmp_path: Path):
    import io
    import pymupdf

    card = common.render_document_card(width=320, height=240)

    # 2. WebP trailing payload beyond RIFF/WEBP size
    webp_path = tmp_path / "trailing.webp"
    buf = io.BytesIO()
    Image.fromarray(card).save(buf, format="WEBP", quality=85)
    webp_path.write_bytes(buf.getvalue() + b"SECRET_TAIL_DATA_1234")
    rep_webp = redaction_audit.audit_file(webp_path)
    assert rep_webp["policy"]["blocked"] is True
    assert any(f["code"] == "WEBP_TRAILING_BYTES" for f in rep_webp["findings"])

    # 3. Linear-light high-brightness 95% overlay (delta ~61, gray < 85) caught by auditor
    ref, bbox = highlighter.render_highlighter_fixture()
    x0, y0, x1, y1 = bbox
    lin = np.where(ref / 255.0 <= 0.04045, (ref / 255.0) / 12.92, ((ref / 255.0 + 0.055) / 1.055) ** 2.4)
    lin[y0:y1, x0:x1] *= 0.05
    srgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * (np.clip(lin, 0.0, 1.0) ** (1.0 / 2.4)) - 0.055)
    lin_png = tmp_path / "lin_95.png"
    Image.fromarray(np.clip(np.round(srgb * 255.0), 0, 255).astype(np.uint8)).save(lin_png)
    rep_lin = redaction_audit.audit_file(lin_png)
    assert rep_lin["policy"]["blocked"] is True
    assert any(f["code"] == "ALPHA_HIGHLIGHTER_LEAK" for f in rep_lin["findings"])

    # 4. PyMuPDF Mode B (embedded image under rect), Mode C (incremental history), and Mode D (clean full scrub)
    emb_strip = common.render_token_strip("EMB-991", font_size=26, pad=10)
    emb_path = tmp_path / "emb.png"
    Image.fromarray(emb_strip).save(emb_path)
    src_pdf = tmp_path / "src.pdf"
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=400)
        p.insert_text((50, 70), "Secret: TOK-1122-AB", fontsize=14)
        p.insert_image(pymupdf.Rect(50, 120, 300, 180), filename=str(emb_path))
        doc.set_metadata({"author": "Audit Test"})
        doc.save(str(src_pdf))

    mode_b = tmp_path / "mode_b.pdf"
    with pymupdf.open(str(src_pdf)) as doc:
        pg = doc[0]
        pg.add_redact_annot(pg.search_for("TOK-1122-AB")[0], fill=(0, 0, 0))
        pg.add_redact_annot(pymupdf.Rect(55, 125, 295, 175), fill=(0, 0, 0))
        pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
        doc.save(str(mode_b), garbage=4, deflate=True)
    rep_b = redaction_audit.audit_file(mode_b)
    assert rep_b["policy"]["blocked"] is True
    assert any(f["code"] == "PDF_EMBEDDED_IMAGE_UNDER_OVERLAY" for f in rep_b["findings"])

    mode_c = tmp_path / "mode_c.pdf"
    mode_c.write_bytes(src_pdf.read_bytes())
    with pymupdf.open(str(mode_c)) as doc:
        pg = doc[0]
        pg.add_redact_annot(pg.search_for("TOK-1122-AB")[0], fill=(0, 0, 0))
        pg.add_redact_annot(pymupdf.Rect(55, 125, 295, 175), fill=(0, 0, 0))
        pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
        doc.saveIncr()
    rep_c = redaction_audit.audit_file(mode_c)
    assert rep_c["policy"]["blocked"] is True
    assert any(f["code"] == "PDF_INCREMENTAL_REVISION_LEAK" for f in rep_c["findings"])

    mode_d = tmp_path / "mode_d.pdf"
    with pymupdf.open(str(src_pdf)) as doc:
        pg = doc[0]
        pg.add_redact_annot(pg.search_for("TOK-1122-AB")[0], fill=(0, 0, 0))
        pg.add_redact_annot(pymupdf.Rect(55, 125, 295, 175), fill=(0, 0, 0))
        pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(mode_d), garbage=4, deflate=True)
    rep_d = redaction_audit.audit_file(mode_d)
    assert rep_d["outcome"] == "no_findings"
    assert rep_d["coverage_outcome"] == "complete"
    assert rep_d["policy"]["blocked"] is False
    assert rep_d["findings"] == []


def test_pillar1_live_imagemagick_and_ghostscript(tmp_path: Path):
    import subprocess
    import pymupdf

    missing = [b for b in ("convert", "gs") if shutil.which(b) is None]
    if missing:
        pytest.skip(f"Optional CLI binaries not installed ({', '.join(missing)}); skipping live IM/GS test")

    tok = "K8M3-P7Q2"
    strip = common.render_token_strip(tok, font_size=36, pad=24)
    in_png = tmp_path / "tok.png"
    blr_png = tmp_path / "tok_blur.png"
    scl_png = tmp_path / "tok_scale.png"
    h, w = strip.shape[:2]
    b = 8
    w_pad, h_pad = ((w + b - 1) // b) * b, ((h + b - 1) // b) * b
    canvas = np.full((h_pad, w_pad, 3), 255, dtype=np.uint8)
    canvas[:h, :w] = strip
    Image.fromarray(canvas).save(in_png)

    subprocess.check_call(["convert", str(in_png), "-gaussian-blur", "0x3.0", str(blr_png)])
    subprocess.check_call(["convert", str(in_png), "-scale", f"{w_pad // b}x{h_pad // b}!", "-scale", f"{w_pad}x{h_pad}!", str(scl_png)])

    pred_blr, _, _ = blur_lab.decode_blurred_text_beam(np.asarray(Image.open(blr_png).convert("RGB")), sigma=3.0, n_chars=len(tok))
    pred_scl, _, _ = depix_lab.decode_pixelated_text_beam(np.asarray(Image.open(scl_png).convert("RGB")), block_size=b, n_chars=len(tok))
    assert pred_blr == tok
    assert pred_scl == tok

    naive_pdf = pdf_overlay.generate_naive_redacted_pdf(tmp_path / "naive.pdf", secrets={"K": "SYNTH-GS-771"})
    gs_pdf = tmp_path / "gs_pw.pdf"
    subprocess.check_call(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pdfwrite", f"-sOutputFile={gs_pdf}", str(naive_pdf)])
    assert redaction_audit.audit_file(gs_pdf)["policy"]["blocked"] is True

    gs_png = tmp_path / "gs_p1.png"
    subprocess.check_call(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-r120", "-sDEVICE=png16m", f"-sOutputFile={gs_png}", str(naive_pdf)])
    gs_rast_pdf = tmp_path / "gs_rast.pdf"
    with pymupdf.open() as rdoc:
        p = rdoc.new_page(width=612, height=792)
        p.insert_image(p.rect, filename=str(gs_png))
        rdoc.save(str(gs_rast_pdf), garbage=4, deflate=True)
    gs_rast_rep = redaction_audit.audit_file(gs_rast_pdf)
    assert gs_rast_rep["outcome"] == "no_findings"
    assert gs_rast_rep["policy"]["blocked"] is False


def test_pillar2_oss_upstream_ports_and_safe_control():
    AUDIT_DIR = TRACK_DIR / "04-realworld-ecosystem-audit"
    oss = _load("oss_source_audit", AUDIT_DIR / "oss_source_audit.py")
    tok = "X7R9-4K2N"
    strip = common.render_token_strip(tok, font_size=36, pad=24)

    sx_obs = oss.apply_sharex_pixelate(strip, pixel_amount=10)
    pred_sx, _ = oss._decode_linear_operator_beam(sx_obs, lambda a: oss.apply_sharex_pixelate(a, pixel_amount=10), n_chars=len(tok))
    assert common.char_accuracy(tok, pred_sx) >= 0.75

    ks_obs = oss.apply_kimageannotator_iir_blur(strip, radius=8)
    pred_ks, _ = oss._decode_linear_operator_beam(ks_obs, lambda a: oss.apply_kimageannotator_iir_blur(a, radius=8), n_chars=len(tok))
    assert common.char_accuracy(tok, pred_ks) >= 0.75

    fl_obs = oss.apply_flameshot_safe_fringe_pixelate(strip, size=3)
    pred_fl, _, _ = depix_lab.decode_pixelated_text_beam(fl_obs, block_size=8, offset_x=0, offset_y=0, n_chars=len(tok))
    assert common.char_accuracy(tok, pred_fl) < 0.25


def test_pillar3_compression_matrix_and_interior_f1():
    AUDIT_DIR = TRACK_DIR / "04-realworld-ecosystem-audit"
    comp = _load("compression_study", AUDIT_DIR / "compression_study.py")

    tok = "B4M9-7W2K"
    strip = common.render_token_strip(tok, font_size=36, pad=24)
    pix = depix_lab.apply_pixelation(strip, block_size=8, offset_x=0, offset_y=0)
    j75_spec = {"label": "JPEG Q=75", "fmt": "JPEG", "quality": 75, "subsampling": 2}
    comp_pix, _ = comp.roundtrip_codec(pix, j75_spec)
    det_b, ox, oy = comp.detect_grid_compression_tolerant(comp_pix)
    assert (det_b, ox, oy) == (8, 0, 0)
    pred_pix, _, _ = depix_lab.decode_pixelated_text_beam(comp_pix, block_size=det_b, offset_x=ox, offset_y=oy, n_chars=len(tok))
    assert pred_pix == tok

    hl_rows = comp.bench_highlighter_compression()
    r95_j85 = next(r for r in hl_rows if r["alpha_pct"] == 95.0 and r["codec"] == "jpeg_q85_420")
    r995_j85 = next(r for r in hl_rows if r["alpha_pct"] == 99.5 and r["codec"] == "jpeg_q85_420")
    assert r95_j85["ink_f1_pct"] > 80.0
    assert r995_j85["ink_f1_pct"] == 0.0


def test_pillar4_multifont_vector_and_raster_oracle():
    AUDIT_DIR = TRACK_DIR / "04-realworld-ecosystem-audit"
    mfc = _load("multifont_corpus", AUDIT_DIR / "multifont_corpus.py")
    cands = mfc.build_corpora(n=120, seed=42)["names"]
    sample_idxs = list(range(10))

    for family in ("Carlito", "Roboto"):
        fpath = mfc.resolve_font_path(family)
        ras = mfc.eval_raster_oracle(fpath, "names", cands, [cands[i] for i in sample_idxs], font_size=22, tolerances=(0.0,))
        vec = mfc.eval_vector_pdf_oracle(fpath, "names", cands, sample_idxs, font_size=11.0, tolerances_pt=(0.05,))
        assert ras["by_tolerance"][0]["leaked_bits"] > 4.0
        assert vec["by_tolerance"][0]["leaked_bits"] > 4.0
        assert ras["fixed_width_safe"]["leaked_bits"] == 0.0
        assert vec["fixed_width_safe"]["leaked_bits"] == 0.0


def test_live_device_captures_and_ios_stamp_ap_audit(tmp_path: Path):
    cap_dir = TRACK_DIR / "04-realworld-ecosystem-audit" / "device_captures"
    samples_dir = cap_dir / "samples"
    cap_mod = _load("audit_device_captures", cap_dir / "audit_device_captures.py")

    # 1. iOS Quartz /Subtype /Stamp annotation with empty /C array caught via /AP appearance rendering
    ios_rep = redaction_audit.audit_file(samples_dir / "ios_markup_memo.pdf")
    assert ios_rep["policy"]["blocked"] is True
    ios_overlay = [f for f in ios_rep["findings"] if f["code"] == "PDF_TEXT_UNDER_OVERLAY"]
    assert ios_overlay, "Expected PDF_TEXT_UNDER_OVERLAY on iOS /Stamp /AP overlay"
    assert any(f["check_id"] == "pdf_annotation_appearance_overlay" for f in ios_overlay)
    ios_recovered = " ".join(
        t for f in ios_overlay for t in f.get("recovered_text", [])
    )
    assert "SYNTH-TOK-7741-B9E2" in ios_recovered
    assert "maya.patel@acme-synth.example" in ios_recovered

    # 2. Microsoft Edge incremental /Ink annotation caught
    edge_rep = redaction_audit.audit_file(samples_dir / "win_edge_pdf_draw.pdf")
    assert edge_rep["policy"]["blocked"] is True
    assert any(f["code"] == "PDF_TEXT_UNDER_OVERLAY" for f in edge_rep["findings"])

    # 3. Full 15-capture live OS & messaging suite verification (writes into tmp_path only)
    out_json = tmp_path / "capture_results_v2.json"
    summary = cap_mod.audit_directory(samples_dir, out_json)
    assert summary["schema_version"] == "2.0"
    assert summary["sample_count"] == 15
    assert summary["blocking_count"] == 6
    assert summary["no_blocking_count"] == 9
    assert summary["incomplete_count"] == 0

    by_name = {s["filename"]: s for s in summary["samples"]}

    # WhatsApp Standard JPEG transcoding still leaks both highlighter bands and exact 8x8 Depix
    wa_hl = {b["band"]: b for b in by_name["whatsapp_std_highlighter.jpeg"]["targeted_recovery"]["highlighter_recovery"]}
    assert wa_hl["band_95"]["ink_f1_pct"] > 90.0
    assert wa_hl["band_98"]["ink_f1_pct"] > 85.0
    wa_px = by_name["whatsapp_std_pixelated.jpeg"]["targeted_recovery"]["depix_recovery"]
    assert wa_px["predicted_token"] == "K7M4-P9R2"
    assert wa_px["char_acc_pct"] == 100.0

    # Tight opaque redaction boxes on Windows Snipping Tool and Android Markup leak >5 bits
    for fname in ("win_snipping_black_shape.png", "android_pen_tight.jpg"):
        wo = by_name[fname]["targeted_recovery"]["width_oracle_recovery"]
        assert wo["target_in_exact_matches"] is True
        assert wo["tol_0_leaked_bits"] > 5.0
        assert wo["tol_0_elim_pct"] > 95.0



