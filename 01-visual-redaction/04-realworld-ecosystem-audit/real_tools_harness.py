"""Pillar 1: Live execution harness against 8 real-world image, office, browser, and PDF tools."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pikepdf
import pymupdf
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
from pypdf import PdfReader

AUDIT_DIR = Path(__file__).resolve().parent
TRACK_DIR = AUDIT_DIR.parent
LAB1_DIR = TRACK_DIR / "01-blur-pixelation-swirl"
LAB2_DIR = TRACK_DIR / "02-blackbox-pdf-highlighter"
AUDITOR_DIR = TRACK_DIR / "auditor"

for d in (LAB1_DIR, LAB2_DIR, AUDITOR_DIR):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import blur_lab  # type: ignore[import-not-found]
import common  # type: ignore[import-not-found]
import depix_lab  # type: ignore[import-not-found]
import highlighter  # type: ignore[import-not-found]
import pdf_overlay  # type: ignore[import-not-found]
import swirl_lab  # type: ignore[import-not-found]
import redaction_audit  # type: ignore[import-not-found]

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789-"


def _srgb_uint8_to_linear_uint8(arr: np.ndarray) -> np.ndarray:
    x = arr.astype(np.float64) / 255.0
    lin = np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)
    return np.clip(np.round(lin * 255.0), 0, 255).astype(np.uint8)


def _cmd_version(cmd: list[str]) -> str:
    try:
        out = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT)
        return out.strip().splitlines()[0]
    except Exception:
        return "unavailable"


def _pdftotext(pdf_path: Path) -> str:
    return subprocess.check_output(["pdftotext", str(pdf_path), "-"], text=True, stderr=subprocess.DEVNULL)


def run_imagemagick_suite(tmp: Path) -> dict[str, Any]:
    rng = random.Random(101)
    tokens = ["".join(rng.choice(ALPHABET) for _ in range(8)) for _ in range(5)]

    # 1. Gaussian blur (-gaussian-blur 0x3.0 and 0x4.0)
    blur_results = {}
    for sigma in (3.0, 4.0):
        accs, exact = [], 0
        for idx, tok in enumerate(tokens):
            strip = common.render_token_strip(tok, font_size=36, pad=24)
            src = tmp / f"im_blur_in_{sigma}_{idx}.png"
            dst = tmp / f"im_blur_out_{sigma}_{idx}.png"
            Image.fromarray(strip).save(src)
            subprocess.check_call(["convert", str(src), "-gaussian-blur", f"0x{sigma}", str(dst)])
            obs = np.asarray(Image.open(dst).convert("RGB"))
            pred, _, _ = blur_lab.decode_blurred_text_beam(obs, sigma=sigma, beam_width=12)
            accs.append(common.char_accuracy(tok, pred))
            if pred == tok:
                exact += 1
        blur_results[f"sigma_{sigma}"] = {
            "char_acc_pct": round(float(np.mean(accs)) * 100.0, 2),
            "exact_token_pct": round(exact / len(tokens) * 100.0, 1),
        }

    # 2. Scale pixelation (-scale down/up on clean multiples for b=6 and b=8)
    pix_results = {}
    for b in (6, 8):
        accs, exact, grid_hits = [], 0, 0
        for idx, tok in enumerate(tokens):
            strip = common.render_token_strip(tok, font_size=36, pad=24)
            h, w = strip.shape[:2]
            w_pad = ((w + b - 1) // b) * b
            h_pad = ((h + b - 1) // b) * b
            canvas = np.full((h_pad, w_pad, 3), 255, dtype=np.uint8)
            canvas[:h, :w] = strip
            src = tmp / f"im_pix_in_{b}_{idx}.png"
            dst = tmp / f"im_pix_out_{b}_{idx}.png"
            Image.fromarray(canvas).save(src)
            subprocess.check_call(
                ["convert", str(src), "-scale", f"{w_pad // b}x{h_pad // b}!", "-scale", f"{w_pad}x{h_pad}!", str(dst)]
            )
            obs = np.asarray(Image.open(dst).convert("RGB"))
            det_b, ox, oy = depix_lab.detect_pixel_grid(obs)
            if (det_b, ox, oy) == (b, 0, 0):
                grid_hits += 1
            pred, _, _ = depix_lab.decode_pixelated_text_beam(obs, n_chars=len(tok))
            accs.append(common.char_accuracy(tok, pred))
            if pred == tok:
                exact += 1
        pix_results[f"block_{b}"] = {
            "grid_detect_pct": round(grid_hits / len(tokens) * 100.0, 1),
            "char_acc_pct": round(float(np.mean(accs)) * 100.0, 2),
            "exact_token_pct": round(exact / len(tokens) * 100.0, 1),
        }

    # 3. Polar swirl (-swirl 140 on 480x480 document card)
    sq_card = common.render_document_card(width=480, height=480)
    sw_in = tmp / "im_sw_in.png"
    sw_out = tmp / "im_sw_out.png"
    sw_inv = tmp / "im_sw_inv.png"
    Image.fromarray(sq_card).save(sw_in)
    subprocess.check_call(["convert", str(sw_in), "-swirl", "140", str(sw_out)])
    subprocess.check_call(["convert", str(sw_out), "-swirl", "-140", str(sw_inv)])
    sw_arr = np.asarray(Image.open(sw_out).convert("RGB"))
    inv_arr = np.asarray(Image.open(sw_inv).convert("RGB"))
    est_s, blind_rec = swirl_lab.blind_estimate_swirl(sw_arr, search_range=(-4.0, 4.0), radius=sq_card.shape[0] / 2.0)

    # 4. Crop without +repage vs +repage -strip
    crop_in = tmp / "im_crop_in.png"
    crop_leaky = tmp / "im_crop_leaky.png"
    crop_clean = tmp / "im_crop_clean.png"
    Image.fromarray(sq_card).save(crop_in)
    subprocess.check_call(["convert", str(crop_in), "-crop", "320x180+64+112", str(crop_leaky)])
    subprocess.check_call(["convert", str(crop_in), "-crop", "320x180+64+112", "+repage", "-strip", str(crop_clean)])
    audit_leaky = redaction_audit.audit_file(crop_leaky)
    audit_clean = redaction_audit.audit_file(crop_clean)

    # 5. Translucent draw overlay alpha=0.95
    hl_ref, bbox = highlighter.render_highlighter_fixture()
    hl_src = tmp / "im_hl_src.png"
    hl_dst = tmp / "im_hl_dst.png"
    Image.fromarray(hl_ref).save(hl_src)
    x0, y0, x1, y1 = bbox
    subprocess.check_call(
        ["convert", str(hl_src), "-fill", "rgba(0,0,0,0.95)", "-draw", f"rectangle {x0},{y0} {x1},{y1}", str(hl_dst)]
    )
    hl_arr = np.asarray(Image.open(hl_dst).convert("RGB"))
    _, hl_info = highlighter.recover_alpha_highlighter(hl_arr, bbox=bbox, ref_arr=hl_ref)
    hl_audit = redaction_audit.audit_file(hl_dst)

    return {
        "version": _cmd_version(["convert", "--version"]),
        "blur": blur_results,
        "pixelate_scale": pix_results,
        "swirl_140deg": {
            "distorted_psnr": round(common.psnr(sq_card, sw_arr), 2),
            "exact_inv_psnr": round(common.psnr(sq_card, inv_arr), 2),
            "exact_inv_ssim": round(common.ssim_gray(sq_card, inv_arr), 4),
            "blind_est_rad": round(abs(est_s), 3),
            "true_rad": round(float(np.deg2rad(140)), 3),
            "blind_rec_psnr": round(common.psnr(sq_card, blind_rec), 2),
            "blind_rec_ssim": round(common.ssim_gray(sq_card, blind_rec), 4),
        },
        "crop_offs": {
            "without_repage_outcome": audit_leaky["outcome"],
            "without_repage_decision": audit_leaky["policy"]["decision"],
            "without_repage_codes": [f["code"] for f in audit_leaky["findings"]],
            "with_repage_strip_outcome": audit_clean["outcome"],
            "with_repage_strip_decision": audit_clean["policy"]["decision"],
            "with_repage_strip_codes": [f["code"] for f in audit_clean["findings"]],
        },
        "alpha_95_draw": {
            "delta_levels": hl_info["delta_levels"],
            "binary_accuracy_pct": round(float(hl_info["binary_accuracy"] or 0.0) * 100.0, 2),
            "auditor_outcome": hl_audit["outcome"],
            "auditor_decision": hl_audit["policy"]["decision"],
            "auditor_codes": [f["code"] for f in hl_audit["findings"]],
        },
    }


def run_gimp_suite(tmp: Path) -> dict[str, Any]:
    rng = random.Random(202)
    tokens = ["".join(rng.choice(ALPHABET) for _ in range(8)) for _ in range(4)]

    # Prepare all token strips and run GIMP in a single batch Script-Fu session for speed!
    scm_cmds: list[str] = []
    pix_paths: list[tuple[str, Path, Path]] = []
    blur_paths: list[tuple[str, Path, Path]] = []

    for idx, tok in enumerate(tokens):
        strip = common.render_token_strip(tok, font_size=36, pad=24)
        pin = tmp / f"gimp_pin_{idx}.png"
        pout = tmp / f"gimp_pout_{idx}.png"
        binp = tmp / f"gimp_bin_{idx}.png"
        bout = tmp / f"gimp_bout_{idx}.png"
        Image.fromarray(strip).save(pin)
        Image.fromarray(strip).save(binp)
        pix_paths.append((tok, pin, pout))
        blur_paths.append((tok, binp, bout))
        scm_cmds.append(
            f'(let* ((img (car (file-png-load RUN-NONINTERACTIVE "{pin}" "{pin}"))) '
            f'(drw (car (gimp-image-get-active-layer img)))) '
            f'(plug-in-pixelize RUN-NONINTERACTIVE img drw 8) '
            f'(file-png-save RUN-NONINTERACTIVE img drw "{pout}" "{pout}" 0 6 1 0 0 1 1) '
            f'(gimp-image-delete img))'
        )
        scm_cmds.append(
            f'(let* ((img (car (file-png-load RUN-NONINTERACTIVE "{binp}" "{binp}"))) '
            f'(drw (car (gimp-image-get-active-layer img)))) '
            f'(plug-in-gauss RUN-NONINTERACTIVE img drw 9.0 9.0 0) '
            f'(file-png-save RUN-NONINTERACTIVE img drw "{bout}" "{bout}" 0 6 1 0 0 1 1) '
            f'(gimp-image-delete img))'
        )

    # 95% and 100% black overlay layers
    hl_ref, bbox = highlighter.render_highlighter_fixture()
    hl_in = tmp / "gimp_hl_in.png"
    hl_95 = tmp / "gimp_hl_95.png"
    hl_100 = tmp / "gimp_hl_100.png"
    Image.fromarray(hl_ref).save(hl_in)
    x0, y0, x1, y1 = bbox
    for opacity, out_p in ((95.0, hl_95), (100.0, hl_100)):
        scm_cmds.append(
            f'(let* ((img (car (file-png-load RUN-NONINTERACTIVE "{hl_in}" "{hl_in}"))) '
            f'(w (car (gimp-image-width img))) (h (car (gimp-image-height img))) '
            f'(ov (car (gimp-layer-new img w h RGBA-IMAGE "mask" {opacity} LAYER-MODE-NORMAL)))) '
            f'(gimp-image-insert-layer img ov 0 -1) '
            f'(gimp-image-select-rectangle img CHANNEL-OP-REPLACE {x0} {y0} {x1 - x0} {y1 - y0}) '
            f'(gimp-context-set-foreground \'(0 0 0)) '
            f'(gimp-drawable-edit-fill ov FILL-FOREGROUND) '
            f'(gimp-selection-none img) '
            f'(let ((flat (car (gimp-image-flatten img)))) '
            f'(file-png-save RUN-NONINTERACTIVE img flat "{out_p}" "{out_p}" 0 6 1 0 0 1 1)) '
            f'(gimp-image-delete img))'
        )
    scm_cmds.append("(gimp-quit 0)")
    subprocess.check_call(
        ["gimp", "-i", "-b", "\n".join(scm_cmds)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    naive_accs, linear_accs = [], []
    naive_exact, linear_exact, grid_hits = 0, 0, 0
    for tok, _, pout in pix_paths:
        obs = np.asarray(Image.open(pout).convert("RGB"))
        b, ox, oy = depix_lab.detect_pixel_grid(obs)
        if b == 8 and ox == 0 and oy == 0:
            grid_hits += 1
        pred_naive, _, _ = depix_lab.decode_pixelated_text_beam(obs)
        pred_lin, _, _ = depix_lab.decode_pixelated_text_beam(_srgb_uint8_to_linear_uint8(obs))
        naive_accs.append(common.char_accuracy(tok, pred_naive))
        linear_accs.append(common.char_accuracy(tok, pred_lin))
        if pred_naive == tok:
            naive_exact += 1
        if pred_lin == tok:
            linear_exact += 1

    blur_accs, blur_exact = [], 0
    for tok, _, bout in blur_paths:
        obs = np.asarray(Image.open(bout).convert("RGB"))
        pred, _, _ = blur_lab.decode_blurred_text_beam(obs, sigma=3.0, beam_width=12)
        blur_accs.append(common.char_accuracy(tok, pred))
        if pred == tok:
            blur_exact += 1

    arr_95 = np.asarray(Image.open(hl_95).convert("RGB"))
    arr_100 = np.asarray(Image.open(hl_100).convert("RGB"))
    _, info_95 = highlighter.recover_alpha_highlighter(arr_95, bbox=bbox, ref_arr=hl_ref)
    _, info_100 = highlighter.recover_alpha_highlighter(arr_100, bbox=bbox, ref_arr=hl_ref)
    aud_95 = redaction_audit.audit_file(hl_95)
    aud_100 = redaction_audit.audit_file(hl_100)

    return {
        "version": _cmd_version(["gimp", "--version"]),
        "pixelize_8px": {
            "grid_detect_pct": round(grid_hits / len(tokens) * 100.0, 1),
            "naive_srgb_char_acc_pct": round(float(np.mean(naive_accs)) * 100.0, 2),
            "naive_srgb_exact_pct": round(naive_exact / len(tokens) * 100.0, 1),
            "linear_light_char_acc_pct": round(float(np.mean(linear_accs)) * 100.0, 2),
            "linear_light_exact_pct": round(linear_exact / len(tokens) * 100.0, 1),
        },
        "gauss_9px": {
            "matched_sigma": 3.0,
            "char_acc_pct": round(float(np.mean(blur_accs)) * 100.0, 2),
            "exact_token_pct": round(blur_exact / len(tokens) * 100.0, 1),
        },
        "overlay_95_pct": {
            "delta_levels": info_95["delta_levels"],
            "binary_accuracy_pct": round(float(info_95["binary_accuracy"] or 0.0) * 100.0, 2),
            "auditor_outcome": aud_95["outcome"],
            "auditor_decision": aud_95["policy"]["decision"],
            "auditor_codes": [f["code"] for f in aud_95["findings"]],
        },
        "overlay_100_pct": {
            "delta_levels": info_100["delta_levels"],
            "auditor_outcome": aud_100["outcome"],
            "auditor_decision": aud_100["policy"]["decision"],
            "auditor_codes": [f["code"] for f in aud_100["findings"]],
        },
    }


def run_office_and_browser_pdfs(tmp: Path) -> dict[str, Any]:
    secret_a = "SYNTH-TOK-7741-B9E2"
    secret_b = "maya.patel@acme-synth.example"

    # 1. LibreOffice Writer headless HTML -> PDF (black highlight on black text)
    lo_home = tmp / "lo_home"
    lo_home.mkdir()
    lo_html = tmp / "lo_memo.html"
    lo_html.write_text(
        f"<html><body style='font-family:Liberation Sans;font-size:14pt;'>"
        f"<p>Authorization Token: <span style='background-color:#000000;color:#000000;'>{secret_a}</span></p>"
        f"<p>Reviewer Contact: <span style='background-color:#000000;color:#000000;'>{secret_b}</span></p>"
        f"</body></html>",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["HOME"] = str(lo_home)
    subprocess.check_call(
        ["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(tmp), str(lo_html)],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    lo_pdf = tmp / "lo_memo.pdf"
    lo_txt = _pdftotext(lo_pdf)
    lo_aud = redaction_audit.audit_file(lo_pdf)

    # 2. Inkscape SVG -> PDF (<rect fill="#000"> over <text>)
    ink_svg = tmp / "ink_memo.svg"
    ink_pdf = tmp / "ink_memo.pdf"
    ink_svg.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="600" height="180">'
        f'<rect width="600" height="180" fill="#ffffff"/>'
        f'<text x="30" y="65" font-family="Liberation Sans" font-size="18" fill="#000000">Authorization Token: {secret_a}</text>'
        f'<rect x="200" y="45" width="230" height="28" fill="#000000"/>'
        f'<text x="30" y="115" font-family="Liberation Sans" font-size="18" fill="#000000">Reviewer Contact: {secret_b}</text>'
        f'<rect x="180" y="95" width="290" height="28" fill="#000000"/>'
        f'</svg>',
        encoding="utf-8",
    )
    subprocess.check_call(
        ["inkscape", str(ink_svg), "--export-type=pdf", f"--export-filename={ink_pdf}"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    ink_txt = _pdftotext(ink_pdf)
    ink_aud = redaction_audit.audit_file(ink_pdf)

    # 3. Headless Chromium print-to-PDF (positioned opaque overlay div + black-on-black span)
    chr_pdf = tmp / "chromium_memo.pdf"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(
            f"""<html><body style="font-family:'Liberation Sans',sans-serif;padding:40px;font-size:15px;">
            <p style="position:relative;">Authorization Token:
              <span style="position:relative;display:inline-block;">
                <span>{secret_a}</span>
                <span style="position:absolute;inset:-2px;background:#000000;"></span>
              </span>
            </p>
            <p>Reviewer Contact: <span style="background:#000000;color:#000000;">{secret_b}</span></p>
            </body></html>""",
            wait_until="load",
        )
        page.pdf(path=str(chr_pdf), format="Letter", print_background=True)
        browser.close()
    chr_txt = _pdftotext(chr_pdf)
    chr_aud = redaction_audit.audit_file(chr_pdf)

    return {
        "libreoffice_writer": {
            "version": _cmd_version(["soffice", "--version"]),
            "secrets_recovered": sum(1 for s in (secret_a, secret_b) if s in lo_txt),
            "total_secrets": 2,
            "recovered_pct": round(sum(1 for s in (secret_a, secret_b) if s in lo_txt) / 2 * 100.0, 1),
            "auditor_outcome": lo_aud["outcome"],
            "auditor_decision": lo_aud["policy"]["decision"],
            "auditor_codes": [f["code"] for f in lo_aud["findings"]],
        },
        "inkscape": {
            "version": _cmd_version(["inkscape", "--version"]),
            "secrets_recovered": sum(1 for s in (secret_a, secret_b) if s in ink_txt),
            "total_secrets": 2,
            "recovered_pct": round(sum(1 for s in (secret_a, secret_b) if s in ink_txt) / 2 * 100.0, 1),
            "auditor_outcome": ink_aud["outcome"],
            "auditor_decision": ink_aud["policy"]["decision"],
            "auditor_codes": [f["code"] for f in ink_aud["findings"]],
        },
        "chromium_print_to_pdf": {
            "secrets_recovered": sum(1 for s in (secret_a, secret_b) if s in chr_txt),
            "total_secrets": 2,
            "recovered_pct": round(sum(1 for s in (secret_a, secret_b) if s in chr_txt) / 2 * 100.0, 1),
            "auditor_outcome": chr_aud["outcome"],
            "auditor_decision": chr_aud["policy"]["decision"],
            "auditor_codes": [f["code"] for f in chr_aud["findings"]],
        },
    }


def run_pdf_pipeline_tools(tmp: Path) -> dict[str, Any]:
    secret_a = "SYNTH-TOK-7741-B9E2"
    secret_b = "maya.patel@acme-synth.example"
    naive_pdf = pdf_overlay.generate_naive_redacted_pdf(
        tmp / "naive_src.pdf",
        secrets={"Authorization Token": secret_a, "Reviewer": secret_b},
    )

    # 1. Ghostscript pdfwrite vs Ghostscript png16m rasterization
    gs_pdfwrite = tmp / "gs_redistill.pdf"
    subprocess.check_call(
        ["gs", "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pdfwrite", f"-sOutputFile={gs_pdfwrite}", str(naive_pdf)]
    )
    gs_txt = _pdftotext(gs_pdfwrite)
    gs_aud = redaction_audit.audit_file(gs_pdfwrite)

    gs_png = tmp / "gs_page.png"
    gs_raster_pdf = tmp / "gs_raster.pdf"
    subprocess.check_call(
        ["gs", "-q", "-dNOPAUSE", "-dBATCH", "-r150", "-sDEVICE=png16m", f"-sOutputFile={gs_png}", str(naive_pdf)]
    )
    with pymupdf.open() as rdoc:
        p = rdoc.new_page(width=612, height=792)
        p.insert_image(p.rect, filename=str(gs_png))
        rdoc.save(str(gs_raster_pdf), garbage=4, deflate=True)
    gs_rast_txt = _pdftotext(gs_raster_pdf)
    gs_rast_aud = redaction_audit.audit_file(gs_raster_pdf)

    # 2. qpdf --linearize and pikepdf save on naive_pdf
    qpdf_out = tmp / "qpdf_lin.pdf"
    subprocess.check_call(["qpdf", "--linearize", str(naive_pdf), str(qpdf_out)])
    qpdf_txt = _pdftotext(qpdf_out)
    qpdf_aud = redaction_audit.audit_file(qpdf_out)

    pike_out = tmp / "pikepdf_saved.pdf"
    with pikepdf.open(str(naive_pdf)) as pk:
        pk.save(str(pike_out))
    pike_txt = _pdftotext(pike_out)
    pike_aud = redaction_audit.audit_file(pike_out)

    # 3. PyMuPDF 4 modes:
    # Build source PDF containing BOTH vector text secret AND embedded PNG image secret
    img_secret_strip = common.render_token_strip("IMG-SECRET", font_size=26, pad=12)
    img_secret_path = tmp / "embed_secret.png"
    Image.fromarray(img_secret_strip).save(img_secret_path)

    src_mupdf = tmp / "mupdf_src.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=612, height=400)
        page.insert_text((50, 70), f"Vector Secret: {secret_a}", fontsize=14)
        img_rect = pymupdf.Rect(50, 120, 320, 185)
        page.insert_image(img_rect, filename=str(img_secret_path))
        doc.set_metadata({"author": "Synthetic Test", "title": "Internal Audit Draft"})
        doc.save(str(src_mupdf))

    # Mode A: draw_rect overlay only
    mode_a = tmp / "mupdf_mode_a.pdf"
    with pymupdf.open(str(src_mupdf)) as doc:
        pg = doc[0]
        hit = pg.search_for(secret_a)[0]
        pg.draw_rect(hit, color=(0, 0, 0), fill=(0, 0, 0))
        doc.save(str(mode_a))
    aud_a = redaction_audit.audit_file(mode_a)

    # Mode B: apply_redactions(images=PDF_REDACT_IMAGE_NONE)
    mode_b = tmp / "mupdf_mode_b.pdf"
    with pymupdf.open(str(src_mupdf)) as doc:
        pg = doc[0]
        hit = pg.search_for(secret_a)[0]
        pg.add_redact_annot(hit, fill=(0, 0, 0))
        pg.add_redact_annot(pymupdf.Rect(60, 128, 300, 178), fill=(0, 0, 0))
        pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
        doc.save(str(mode_b), garbage=4, deflate=True)
    aud_b = redaction_audit.audit_file(mode_b)

    # Mode C: apply_redactions(images=PDF_REDACT_IMAGE_PIXELS) + save(incremental=True, encryption=PDF_ENCRYPT_KEEP)
    mode_c = tmp / "mupdf_mode_c.pdf"
    mode_c.write_bytes(src_mupdf.read_bytes())
    with pymupdf.open(str(mode_c)) as doc:
        pg = doc[0]
        hit = pg.search_for(secret_a)[0]
        pg.add_redact_annot(hit, fill=(0, 0, 0))
        pg.add_redact_annot(pymupdf.Rect(60, 128, 300, 178), fill=(0, 0, 0))
        pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
        doc.saveIncr()
    aud_c = redaction_audit.audit_file(mode_c)
    final_c_has_secret = secret_a in _pdftotext(mode_c)

    # Mode D: full scrub (images=PIXELS, scrub_metadata, garbage=4, deflate=True)
    mode_d = tmp / "mupdf_mode_d.pdf"
    with pymupdf.open(str(src_mupdf)) as doc:
        pg = doc[0]
        hit = pg.search_for(secret_a)[0]
        pg.add_redact_annot(hit, fill=(0, 0, 0))
        pg.add_redact_annot(pymupdf.Rect(60, 128, 300, 178), fill=(0, 0, 0))
        pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(mode_d), garbage=4, deflate=True)
    aud_d = redaction_audit.audit_file(mode_d)

    return {
        "ghostscript": {
            "version": _cmd_version(["gs", "--version"]),
            "pdfwrite_text_recovered_pct": round(sum(1 for s in (secret_a, secret_b) if s in gs_txt) / 2 * 100.0, 1),
            "pdfwrite_auditor_outcome": gs_aud["outcome"],
            "pdfwrite_auditor_decision": gs_aud["policy"]["decision"],
            "pdfwrite_codes": [f["code"] for f in gs_aud["findings"]],
            "raster_150dpi_text_recovered_pct": round(sum(1 for s in (secret_a, secret_b) if s in gs_rast_txt) / 2 * 100.0, 1),
            "raster_auditor_outcome": gs_rast_aud["outcome"],
            "raster_auditor_decision": gs_rast_aud["policy"]["decision"],
            "raster_codes": [f["code"] for f in gs_rast_aud["findings"]],
        },
        "qpdf": {
            "version": _cmd_version(["qpdf", "--version"]),
            "text_recovered_pct": round(sum(1 for s in (secret_a, secret_b) if s in qpdf_txt) / 2 * 100.0, 1),
            "auditor_outcome": qpdf_aud["outcome"],
            "auditor_decision": qpdf_aud["policy"]["decision"],
            "codes": [f["code"] for f in qpdf_aud["findings"]],
        },
        "pikepdf": {
            "version": f"pikepdf {pikepdf.__version__}",
            "text_recovered_pct": round(sum(1 for s in (secret_a, secret_b) if s in pike_txt) / 2 * 100.0, 1),
            "auditor_outcome": pike_aud["outcome"],
            "auditor_decision": pike_aud["policy"]["decision"],
            "codes": [f["code"] for f in pike_aud["findings"]],
        },
        "pymupdf_modes": {
            "version": f"PyMuPDF {pymupdf.__version__}",
            "mode_a_draw_rect": {
                "outcome": aud_a["outcome"],
                "decision": aud_a["policy"]["decision"],
                "codes": [f["code"] for f in aud_a["findings"]],
            },
            "mode_b_redact_image_none": {
                "text_cleared": secret_a not in _pdftotext(mode_b),
                "outcome": aud_b["outcome"],
                "decision": aud_b["policy"]["decision"],
                "codes": [f["code"] for f in aud_b["findings"]],
            },
            "mode_c_redact_incremental": {
                "final_page_text_cleared": not final_c_has_secret,
                "outcome": aud_c["outcome"],
                "decision": aud_c["policy"]["decision"],
                "codes": [f["code"] for f in aud_c["findings"]],
            },
            "mode_d_full_scrub": {
                "text_cleared": secret_a not in _pdftotext(mode_d),
                "outcome": aud_d["outcome"],
                "decision": aud_d["policy"]["decision"],
                "codes": [f["code"] for f in aud_d["findings"]],
            },
        },
    }


def run_all() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)
        return {
            "imagemagick": run_imagemagick_suite(tmp),
            "gimp": run_gimp_suite(tmp),
            "office_and_browser": run_office_and_browser_pdfs(tmp),
            "pdf_pipelines": run_pdf_pipeline_tools(tmp),
        }


if __name__ == "__main__":
    print(json.dumps(run_all(), indent=2))
