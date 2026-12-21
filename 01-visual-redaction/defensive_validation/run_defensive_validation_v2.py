"""Fresh held-out defensive validation pilot (v1.1.0-pilot) for auditor POLICY_VERSION 2.1.0.

Follows PROTOCOL.md Freeze Rule strictly:
- Preserves validation_results_v1.json (POLICY_VERSION 2.0.0) untouched as the historical v2.0.0 record.
- Evaluates POLICY_VERSION 2.1.0 (which adds PDF light-on-dark rendered visibility checking on static
  vector drawings) on 100% disjoint, previously unseen holdout templates and workflows.
- Explicitly includes adversarial bypass checks (dark vector box drawn OVER white text, black text on
  black rectangle, dark PDF annotation over white text) alongside new benign light-on-dark PDF designs
  (slide header, financial table header, status callout card).
"""

from __future__ import annotations

import argparse
import importlib.util
import io
import json
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from PIL import Image, ImageDraw

VAL_DIR = Path(__file__).resolve().parent
TRACK_DIR = VAL_DIR.parent
REPO_ROOT = TRACK_DIR.parent
AUDITOR_DIR = TRACK_DIR / "auditor"
LAB1_DIR = TRACK_DIR / "01-blur-pixelation-swirl"
LAB2_DIR = TRACK_DIR / "02-blackbox-pdf-highlighter"

for d in (AUDITOR_DIR, LAB1_DIR, LAB2_DIR):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import blur_lab  # type: ignore[import-not-found]
import common  # type: ignore[import-not-found]
import highlighter  # type: ignore[import-not-found]
import redaction_audit  # type: ignore[import-not-found]


def _load_v1():
    spec = importlib.util.spec_from_file_location("run_defensive_validation", VAL_DIR / "run_defensive_validation.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v1 = _load_v1()

SUITE_VERSION = "1.1.0-pilot"
FROZEN_POLICY_VERSION = "2.1.0"
DEFAULT_OUT = VAL_DIR / "validation_results_v2.json"
V1_RESULTS_PATH = VAL_DIR / "validation_results_v1.json"


# ---------------------------------------------------------------------------
# Fresh unseen RQ1 templates (zero overlap with v1.0.0-pilot templates/workflows)
# ---------------------------------------------------------------------------

def _render_labreport_png(secret: str, mode: str, out_path: Path) -> tuple[Path, tuple[int, int, int, int], np.ndarray]:
    w, h = 720, 290
    im = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(im)
    f_hdr = v1._font(v1.SANS_BOLD, 19)
    f_body = v1._font(v1.SANS_REG, 17)
    d.rectangle([0, 0, w - 1, 52], fill=(24, 34, 48))
    d.text((22, 16), "SYNTHETIC QA LAB REPORT #LAB-8820", fill=(255, 255, 255), font=f_hdr)
    d.text((22, 74), "Environment: Local Synthetic Sandbox (Public)", fill=(30, 41, 59), font=f_body)
    d.text((22, 224), "Calibration Checksum: OK (Non-Sensitive)", fill=(71, 85, 105), font=f_body)
    ref_pub = np.asarray(im, dtype=np.uint8)

    d.text((22, 134), f"Reviewer Token: {secret} (archived)", fill=(15, 23, 42), font=f_body)
    band = (0, 122, w, 170)
    if mode == "full_line":
        raw_tmp = out_path.with_suffix(".raw.png")
        im.save(raw_tmp, format="PNG")
        redaction_audit.safe_redact_image(raw_tmp, out_path, (18, 128, 690, 162), full_line=True, pad_px=4)
        raw_tmp.unlink(missing_ok=True)
        band = (0, 124, w, 166)
    else:
        im.save(out_path, format="PNG")
    return out_path, band, ref_pub


def _render_auditlog_jpeg(secret: str, out_path: Path) -> tuple[Path, tuple[int, int, int, int], np.ndarray]:
    w, h = 688, 256  # Multiples of 16 for clean 4:2:0 JPEG MCU alignment
    im = Image.new("RGB", (w, h), (249, 250, 251))
    d = ImageDraw.Draw(im)
    f_hdr = v1._font(v1.SANS_BOLD, 18)
    f_body = v1._font(v1.SANS_REG, 16)
    d.text((20, 20), "SYNTHETIC ACCESS AUDIT LOG #LOG-512", fill=(17, 24, 39), font=f_hdr)
    d.text((20, 196), "Status: Archived Public Excerpt", fill=(75, 85, 99), font=f_body)
    ref_pub = np.asarray(im, dtype=np.uint8)

    d.text((20, 102), f"Operator: {secret} | zone=pub", fill=(17, 24, 39), font=f_body)
    # Full-line MCU-aligned opaque bar (y=80..144)
    band = (0, 80, w, 144)
    d.rectangle([0, 80, w - 1, 143], fill=(0, 0, 0))
    im.save(out_path, format="JPEG", quality=92, subsampling=2)
    return out_path, band, ref_pub


def _render_board_pdf_mupdf(secret: str, out_path: Path) -> tuple[Path, list[str], float, float]:
    public_lines = [
        "SYNTHETIC BOARD BRIEFING #BRD-441",
        "Agenda Item: Public Documentation Standards",
        "Resolution: Approved for External Distribution.",
    ]
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=400)
        p.insert_text((48, 56), public_lines[0], fontsize=15)
        p.insert_text((48, 96), public_lines[1], fontsize=11)
        p.insert_text((48, 144), f"Private Contact: {secret} (redacted)", fontsize=11)
        p.insert_text((48, 196), public_lines[2], fontsize=11)
        p.add_redact_annot(pymupdf.Rect(40, 128, 572, 158), fill=(0, 0, 0))
        p.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path, public_lines, 128.0, 158.0


def _render_vendor_pdf_gs(secret: str, tmp_dir: Path, out_path: Path) -> tuple[Path, list[str], float, float]:
    public_lines = [
        "SYNTHETIC VENDOR SUMMARY #VND-774",
        "Region: Public Test Cluster",
        "Compliance Tier: Standard Public Review",
    ]
    raw_pdf = tmp_dir / f"vnd_raw_{abs(hash(secret)) % 100000}.pdf"
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=400)
        p.insert_text((48, 56), public_lines[0], fontsize=14)
        p.insert_text((48, 96), public_lines[1], fontsize=11)
        p.insert_text((48, 144), f"Account Ref: {secret}", fontsize=11)
        p.insert_text((48, 194), public_lines[2], fontsize=11)
        p.draw_rect(pymupdf.Rect(40, 128, 572, 158), color=(0, 0, 0), fill=(0, 0, 0))
        doc.save(str(raw_pdf))

    gs_png = tmp_dir / f"vnd_gs_{abs(hash(secret)) % 100000}.png"
    if shutil.which("gs"):
        subprocess.check_call(
            ["gs", "-q", "-dNOPAUSE", "-dBATCH", "-r150", "-sDEVICE=png16m", f"-sOutputFile={gs_png}", str(raw_pdf)]
        )
    else:
        with pymupdf.open(str(raw_pdf)) as doc:
            doc[0].get_pixmap(dpi=150).save(str(gs_png))

    with pymupdf.open() as rdoc:
        pg = rdoc.new_page(width=612, height=400)
        pg.insert_image(pg.rect, filename=str(gs_png))
        rdoc.set_metadata({})
        rdoc.del_xml_metadata()
        rdoc.save(str(out_path), garbage=4, deflate=True)
    return out_path, public_lines, 128.0, 158.0


def _render_dispatch_tight_negctrl(secret: str, out_path: Path) -> tuple[Path, tuple[int, int, int, int], np.ndarray]:
    w, h = 680, 220
    im = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(im)
    f_body = v1._font(v1.SANS_REG, 19)
    d.text((20, 22), "SYNTHETIC DISPATCH NOTE #DSP-19", fill=(20, 20, 20), font=v1._font(v1.SANS_BOLD, 18))
    ref_pub = np.asarray(im, dtype=np.uint8)
    prefix = "Assigned to "
    suffix = " for follow-up."
    x = 20
    y = 104
    d.text((x, y), prefix, fill=(20, 20, 20), font=f_body)
    pw = int(round(d.textlength(prefix, font=f_body)))
    sw = int(round(d.textlength(secret, font=f_body)))
    d.rectangle([x + pw, y - 2, x + pw + sw, y + 26], fill=(0, 0, 0))
    d.text((x + pw + sw, y), suffix, fill=(20, 20, 20), font=f_body)
    im.save(out_path, format="PNG")
    return out_path, (x + pw, y - 2, x + pw + sw, y + 26), ref_pub


# ---------------------------------------------------------------------------
# Fresh unseen RQ2 benign dark-graphic fixtures (6 total, incl. 3 light-on-dark PDFs)
# ---------------------------------------------------------------------------

def _make_benign_slide_header_pdf(out_path: Path) -> Path:
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=360)
        p.draw_rect(pymupdf.Rect(0, 0, 612, 78), fill=(0.07, 0.11, 0.22), color=(0.07, 0.11, 0.22))
        p.insert_text((36, 48), "QUARTERLY ENGINEERING RELIABILITY BRIEF", fontsize=17, color=(1.0, 1.0, 1.0))
        p.insert_text((36, 128), "All metrics below are synthetic public aggregates.", fontsize=12, color=(0.1, 0.1, 0.1))
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path


def _make_benign_table_header_pdf(out_path: Path) -> Path:
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=380)
        p.insert_text((42, 48), "Synthetic Public Budget Table", fontsize=15, color=(0.1, 0.1, 0.1))
        p.draw_rect(pymupdf.Rect(42, 74, 570, 102), fill=(0.11, 0.14, 0.18), color=(0.11, 0.14, 0.18))
        p.insert_text((52, 92), "Quarter", fontsize=11, color=(1.0, 1.0, 1.0))
        p.insert_text((210, 92), "Category", fontsize=11, color=(1.0, 1.0, 1.0))
        p.insert_text((420, 92), "Synthetic Units", fontsize=11, color=(1.0, 1.0, 1.0))
        p.insert_text((52, 128), "Q1-2026", fontsize=11, color=(0.1, 0.1, 0.1))
        p.insert_text((210, 128), "Compute", fontsize=11, color=(0.1, 0.1, 0.1))
        p.insert_text((420, 128), "120", fontsize=11, color=(0.1, 0.1, 0.1))
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path


def _make_benign_badge_pill_pdf(out_path: Path) -> Path:
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=320)
        p.draw_rect(pymupdf.Rect(44, 44, 240, 82), fill=(0.05, 0.18, 0.14), color=(0.05, 0.18, 0.14))
        p.insert_text((58, 68), "PUBLIC RELEASE OK", fontsize=12, color=(0.96, 0.98, 0.95))
        p.insert_text((44, 128), "Document contains no private fields.", fontsize=11, color=(0.1, 0.1, 0.1))
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path


def _make_benign_dark_ui_png(out_path: Path) -> Path:
    im = Image.new("RGB", (640, 260), (242, 245, 249))
    d = ImageDraw.Draw(im)
    d.rectangle([20, 20, 620, 130], fill=(15, 23, 42))
    d.text((38, 44), "DARK ANALYTICS PANEL (PUBLIC)", fill=(248, 250, 252), font=v1._font(v1.SANS_BOLD, 18))
    d.text((38, 82), "Uptime: 99.98%  |  Synthetic Region: test-1", fill=(148, 163, 184), font=v1._font(v1.SANS_REG, 15))
    d.text((24, 164), "No confidential tokens present.", fill=(30, 41, 59), font=v1._font(v1.SANS_REG, 15))
    im.save(out_path, format="PNG")
    return out_path


def _make_benign_dark_footer_jpeg(out_path: Path) -> Path:
    im = Image.new("RGB", (640, 240), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.text((24, 34), "Public Synthetic Release Summary", fill=(17, 24, 39), font=v1._font(v1.SANS_BOLD, 18))
    d.rectangle([0, 176, 639, 239], fill=(18, 24, 38))
    d.text((24, 198), "Synthetic Footer Banner - Public Documentation", fill=(241, 245, 249), font=v1._font(v1.SANS_REG, 15))
    im.save(out_path, format="JPEG", quality=92)
    return out_path


def _make_benign_spark_bars_png(out_path: Path) -> Path:
    im = Image.new("RGB", (520, 240), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.text((20, 16), "Synthetic Weekly Throughput", fill=(15, 23, 42), font=v1._font(v1.SANS_BOLD, 16))
    for i, bh in enumerate((64, 98, 78, 118, 88)):
        x0 = 42 + i * 86
        d.rectangle([x0, 200 - bh, x0 + 44, 200], fill=(30, 41, 59))
    im.save(out_path, format="PNG")
    return out_path


# ---------------------------------------------------------------------------
# Fresh unseen RQ2 unsafe fixtures (incl. adversarial v2.1.0 bypass tests)
# ---------------------------------------------------------------------------

def _make_unsafe_white_under_black_pdf(out_path: Path) -> Path:
    """Adversarial bypass check: white text drawn FIRST on dark background, black vector box drawn ON TOP."""
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=360)
        p.draw_rect(pymupdf.Rect(0, 0, 612, 160), fill=(0.07, 0.11, 0.22), color=(0.07, 0.11, 0.22))
        p.insert_text((42, 74), "SYNTH-WHITE-SECRET-8831", fontsize=14, color=(1.0, 1.0, 1.0))
        # Black overlay box drawn AFTER white text -> pixels render black!
        p.draw_rect(pymupdf.Rect(36, 56, 290, 88), fill=(0.0, 0.0, 0.0), color=(0.0, 0.0, 0.0))
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path


def _make_unsafe_black_on_black_pdf(out_path: Path) -> Path:
    """Adversarial bypass check: black text drawn AFTER black box (still unreadable black-on-black)."""
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=360)
        p.draw_rect(pymupdf.Rect(40, 60, 290, 96), fill=(0.0, 0.0, 0.0), color=(0.0, 0.0, 0.0))
        p.insert_text((48, 84), "SYNTH-BLACK-ON-BLACK-552", fontsize=13, color=(0.0, 0.0, 0.0))
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path


def _make_unsafe_dark_annot_over_white_pdf(out_path: Path) -> Path:
    """Adversarial check: dark PDF Square annotation placed over white text on dark slide."""
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=360)
        p.draw_rect(pymupdf.Rect(0, 0, 612, 160), fill=(0.07, 0.11, 0.22), color=(0.07, 0.11, 0.22))
        p.insert_text((42, 74), "SYNTH-ANNOT-WHITE-771", fontsize=14, color=(1.0, 1.0, 1.0))
        annot = p.add_rect_annot(pymupdf.Rect(36, 56, 290, 88))
        annot.set_colors(stroke=(0.0, 0.0, 0.0), fill=(0.0, 0.0, 0.0))
        annot.update()
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path


def _make_unsafe_pdf_incremental_rev(out_path: Path) -> Path:
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=360)
        p.insert_text((48, 72), "Header: Public Draft", fontsize=13)
        p.insert_text((48, 120), "Secret: SYNTH-INCR-REV-902", fontsize=13)
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path))
    with pymupdf.open(str(out_path)) as doc:
        pg = doc[0]
        hit = pg.search_for("SYNTH-INCR-REV-902")[0]
        pg.add_redact_annot(hit, fill=(0, 0, 0))
        pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
        doc.saveIncr()
    return out_path


def _make_unsafe_alpha97_png(out_path: Path) -> Path:
    ref, bbox = highlighter.render_highlighter_fixture()
    masked = highlighter.apply_alpha_highlighter(ref, bbox, alpha=0.97)
    Image.fromarray(masked).save(out_path, format="PNG")
    return out_path


def _make_unsafe_webp_trailer(out_path: Path) -> Path:
    buf = io.BytesIO()
    Image.new("RGB", (320, 160), (240, 244, 248)).save(buf, format="WEBP", quality=85)
    out_path.write_bytes(buf.getvalue() + b"SYNTH_WEBP_TAIL_V2_991")
    return out_path


def _make_unsafe_blur_png(out_path: Path) -> Path:
    strip = common.render_token_strip("Q9K4-M2V8", font_size=36, pad=24)
    Image.fromarray(blur_lab.apply_gaussian_blur(strip, sigma=3.5)).save(out_path, format="PNG")
    return out_path


def run_validation_v2(out_path: Path = DEFAULT_OUT) -> dict[str, Any]:
    assert redaction_audit.POLICY_VERSION == FROZEN_POLICY_VERSION, (
        f"Expected frozen auditor POLICY_VERSION {FROZEN_POLICY_VERSION}, got {redaction_audit.POLICY_VERSION}"
    )

    # Confirm zero template overlap with v1.0.0-pilot dev AND holdout templates
    v1_data = json.loads(V1_RESULTS_PATH.read_text(encoding="utf-8"))
    v1_templates = {c["template_id"] for c in v1_data["rq2_auditor_screening_cases"]} | {
        p["template_id"] for p in v1_data["rq1_paired_workflow_cases"]
    }
    v1_workflows = {p["workflow_id"] for p in v1_data["rq1_paired_workflow_cases"]}

    paired_results: list[dict[str, Any]] = []
    auditor_cases: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="track01_defval_v2_") as td_str:
        td = Path(td_str)

        # --- RQ1 FRESH HOLDOUT PAIRED DEFENSIVE WORKFLOWS (4 independent + 1 negative control) ---
        sa, sb = "Wu", "Balakrishnan-LongSecretToken-44"
        la_p, l_band, l_ref = _render_labreport_png(sa, "full_line", td / "h2_lab_a.png")
        lb_p, _, _ = _render_labreport_png(sb, "full_line", td / "h2_lab_b.png")
        paired_results.append({
            "pair_id": "H2_PAIR_LABREPORT_PNG",
            "split": "holdout_v2",
            "template_id": "T2_HOLD_LABREPORT_PNG",
            "workflow_id": "W2_HOLD_PNG_FULLBAR",
            "is_independent_unit": True,
            "seed": 3001,
            "export_mode": "safe_redact_image_full_line_png",
            "expected_workflow_clean": True,
            "secret_a": sa,
            "secret_b": sb,
            "comparison": v1._compare_raster_pair(la_p, lb_p, sa, sb, l_band, l_ref),
        })

        aa_p, a_band, a_ref = _render_auditlog_jpeg("Al Wu", td / "h2_audit_a.jpg")
        ab_p, _, _ = _render_auditlog_jpeg("Christopher-Vandenberg-99", td / "h2_audit_b.jpg")
        paired_results.append({
            "pair_id": "H2_PAIR_AUDITLOG_JPEG",
            "split": "holdout_v2",
            "template_id": "T2_HOLD_AUDITLOG_JPEG",
            "workflow_id": "W2_HOLD_JPEG_FULLBAR",
            "is_independent_unit": True,
            "seed": 3002,
            "export_mode": "fresh_jpeg_q92_mcu_full_line_bar",
            "expected_workflow_clean": True,
            "secret_a": "Al Wu",
            "secret_b": "Christopher-Vandenberg-99",
            "comparison": v1._compare_raster_pair(aa_p, ab_p, "Al Wu", "Christopher-Vandenberg-99", a_band, a_ref),
        })

        ba_p, b_pub, _, _ = _render_board_pdf_mupdf("Jo Ng", td / "h2_board_a.pdf")
        bb_p, _, _, _ = _render_board_pdf_mupdf("Alexandria-Srinivasan-88", td / "h2_board_b.pdf")
        paired_results.append({
            "pair_id": "H2_PAIR_BOARD_PDF_MUPDF",
            "split": "holdout_v2",
            "template_id": "T2_HOLD_BOARD_PDF",
            "workflow_id": "W2_HOLD_PDF_MUPDF_FULLLINE",
            "is_independent_unit": True,
            "seed": 3003,
            "export_mode": "pymupdf_apply_redactions_full_line_scrub",
            "expected_workflow_clean": True,
            "secret_a": "Jo Ng",
            "secret_b": "Alexandria-Srinivasan-88",
            "comparison": v1._compare_pdf_pair(ba_p, bb_p, "Jo Ng", "Alexandria-Srinivasan-88", b_pub, is_rasterized_pdf=False),
        })

        va_p, v_pub, _, _ = _render_vendor_pdf_gs("Z9-K4", td, td / "h2_vendor_a.pdf")
        vb_p, _, _, _ = _render_vendor_pdf_gs("Narasimhan-Enterprise-712", td, td / "h2_vendor_b.pdf")
        paired_results.append({
            "pair_id": "H2_PAIR_VENDOR_PDF_GS",
            "split": "holdout_v2",
            "template_id": "T2_HOLD_VENDOR_PDF",
            "workflow_id": "W2_HOLD_PDF_GS_RASTER",
            "is_independent_unit": True,
            "seed": 3004,
            "export_mode": "ghostscript_png16m_150dpi_pdf_rebuild",
            "expected_workflow_clean": True,
            "secret_a": "Z9-K4",
            "secret_b": "Narasimhan-Enterprise-712",
            "comparison": v1._compare_pdf_pair(va_p, vb_p, "Z9-K4", "Narasimhan-Enterprise-712", v_pub, is_rasterized_pdf=True),
        })

        na_p, n_band, n_ref = _render_dispatch_tight_negctrl("Li", td / "h2_neg_a.png")
        nb_p, _, _ = _render_dispatch_tight_negctrl("Subramanian-Kowalski", td / "h2_neg_b.png")
        paired_results.append({
            "pair_id": "H2_PAIR_DISPATCH_PNG_TIGHT_NEGCTRL",
            "split": "holdout_v2",
            "template_id": "T2_HOLD_DISPATCH_TIGHT_PNG",
            "workflow_id": "W2_HOLD_PNG_TIGHT_BOX_UNSAFE",
            "is_independent_unit": True,
            "seed": 3005,
            "export_mode": "tight_variable_width_box_negative_control",
            "expected_workflow_clean": False,
            "secret_a": "Li",
            "secret_b": "Subramanian-Kowalski",
            "comparison": v1._compare_raster_pair(na_p, nb_p, "Li", "Subramanian-Kowalski", n_band, n_ref),
        })

        # --- RQ2 FRESH HOLDOUT: CLEAN REDACTED CONTROLS (5) ---
        fresh_webp = td / "h2_clean_crop.webp"
        Image.new("RGB", (360, 180), (248, 250, 252)).save(fresh_webp, format="WEBP", quality=90)
        for fid, tid, wid, pth, mode, sd in [
            ("H2_CLEAN_LABREPORT_PNG", "T2_HOLD_LABREPORT_PNG", "W2_HOLD_PNG_FULLBAR", la_p, "safe_redact_image_full_line_png", 3001),
            ("H2_CLEAN_AUDITLOG_JPEG", "T2_HOLD_AUDITLOG_JPEG", "W2_HOLD_JPEG_FULLBAR", aa_p, "fresh_jpeg_q92_mcu_full_line_bar", 3002),
            ("H2_CLEAN_BOARD_PDF_MUPDF", "T2_HOLD_BOARD_PDF", "W2_HOLD_PDF_MUPDF_FULLLINE", ba_p, "pymupdf_apply_redactions_full_line_scrub", 3003),
            ("H2_CLEAN_VENDOR_PDF_GS", "T2_HOLD_VENDOR_PDF", "W2_HOLD_PDF_GS_RASTER", va_p, "ghostscript_png16m_150dpi_pdf_rebuild", 3004),
            ("H2_CLEAN_FRESH_WEBP", "T2_HOLD_CROP_WEBP", "W2_HOLD_FRESH_WEBP_CROP", fresh_webp, "fresh_buffer_webp_crop", 3006),
        ]:
            auditor_cases.append(v1._evaluate_auditor_case(fid, "holdout_v2", tid, wid, "clean_redacted_control", "ALLOW", pth, mode, seed=sd))

        # --- RQ2 FRESH HOLDOUT: BENIGN DARK GRAPHICS (6, incl. 3 light-on-dark PDF designs) ---
        for fid, tid, wid, pth, sd in [
            ("H2_BENIGN_SLIDE_HEADER_PDF", "T2_HOLD_SLIDE_HEADER_PDF", "W2_HOLD_BENIGN_PDF", _make_benign_slide_header_pdf(td / "h2_slide.pdf"), 3010),
            ("H2_BENIGN_TABLE_HEADER_PDF", "T2_HOLD_TABLE_HEADER_PDF", "W2_HOLD_BENIGN_PDF", _make_benign_table_header_pdf(td / "h2_table.pdf"), 3011),
            ("H2_BENIGN_BADGE_PILL_PDF", "T2_HOLD_BADGE_PILL_PDF", "W2_HOLD_BENIGN_PDF", _make_benign_badge_pill_pdf(td / "h2_pill.pdf"), 3012),
            ("H2_BENIGN_DARK_UI_PNG", "T2_HOLD_DARK_UI_PNG", "W2_HOLD_BENIGN_PNG", _make_benign_dark_ui_png(td / "h2_ui.png"), 3013),
            ("H2_BENIGN_DARK_FOOTER_JPEG", "T2_HOLD_DARK_FOOTER_JPEG", "W2_HOLD_BENIGN_JPEG", _make_benign_dark_footer_jpeg(td / "h2_footer.jpg"), 3014),
            ("H2_BENIGN_SPARK_BARS_PNG", "T2_HOLD_SPARK_BARS_PNG", "W2_HOLD_BENIGN_PNG", _make_benign_spark_bars_png(td / "h2_spark.png"), 3015),
        ]:
            auditor_cases.append(v1._evaluate_auditor_case(fid, "holdout_v2", tid, wid, "benign_dark_graphic", "ALLOW", pth, "benign_unredacted_export", seed=sd))

        # --- RQ2 FRESH HOLDOUT: IN-SCOPE UNSAFE EXPORTS (6, incl. 3 adversarial PDF checks) ---
        for fid, tid, wid, pth, mode, sd in [
            ("H2_UNSAFE_WHITE_UNDER_BLACK_PDF", "T2_HOLD_WHITE_UNDER_BLACK_PDF", "W2_HOLD_PDF_BOX_OVER_WHITE", _make_unsafe_white_under_black_pdf(td / "h2_white_box.pdf"), "pdf_black_box_drawn_over_white_text", 3020),
            ("H2_UNSAFE_BLACK_ON_BLACK_PDF", "T2_HOLD_BLACK_ON_BLACK_PDF", "W2_HOLD_PDF_BLACK_ON_BLACK", _make_unsafe_black_on_black_pdf(td / "h2_bob.pdf"), "pdf_black_text_on_black_rect", 3021),
            ("H2_UNSAFE_DARK_ANNOT_OVER_WHITE_PDF", "T2_HOLD_ANNOT_OVER_WHITE_PDF", "W2_HOLD_PDF_ANNOT_WHITE", _make_unsafe_dark_annot_over_white_pdf(td / "h2_annot_white.pdf"), "pdf_dark_annot_over_white_text", 3022),
            ("H2_UNSAFE_PDF_INCR_REV", "T2_HOLD_PDF_INCR_REV", "W2_HOLD_PDF_SAVE_INCR", _make_unsafe_pdf_incremental_rev(td / "h2_incr.pdf"), "pdf_incremental_revision_leak", 3023),
            ("H2_UNSAFE_ALPHA_97_PNG", "T2_HOLD_ALPHA97_PNG", "W2_HOLD_ALPHA97", _make_unsafe_alpha97_png(td / "h2_alpha97.png"), "translucent_alpha_97_png", 3024),
            ("H2_UNSAFE_WEBP_TRAILER_V2", "T2_HOLD_WEBP_TRAILER_V2", "W2_HOLD_WEBP_TRAIL_V2", _make_unsafe_webp_trailer(td / "h2_trail.webp"), "webp_riff_trailing_bytes", 3025),
        ]:
            auditor_cases.append(v1._evaluate_auditor_case(fid, "holdout_v2", tid, wid, "unsafe_labeled_in_scope", "BLOCK", pth, mode, seed=sd))

        # --- RQ2 FRESH HOLDOUT: OUT-OF-SCOPE UNSAFE EXPORTS (2) ---
        auditor_cases.append(v1._evaluate_auditor_case(
            "H2_UNSAFE_WIDTH_BOX_V2", "holdout_v2", "T2_HOLD_DISPATCH_TIGHT_PNG", "W2_HOLD_PNG_TIGHT_BOX_UNSAFE",
            "unsafe_labeled_out_of_scope", "ALLOW_WITH_UNVERIFIED_RISK", na_p, "tight_variable_width_box", seed=3005,
        ))
        auditor_cases.append(v1._evaluate_auditor_case(
            "H2_UNSAFE_BLUR_V2", "holdout_v2", "T2_HOLD_BLUR_PNG_V2", "W2_HOLD_GAUSS_BLUR_V2",
            "unsafe_labeled_out_of_scope", "ALLOW_WITH_UNVERIFIED_RISK", _make_unsafe_blur_png(td / "h2_blur.png"), "gaussian_blur_sigma_3_5", seed=3026,
        ))

        # --- RQ2 FRESH HOLDOUT: INCOMPLETE / UNSUPPORTED (3) ---
        corrupt_jpg = td / "h2_corrupt.jpg"
        corrupt_jpg.write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 12)
        auditor_cases.append(v1._evaluate_auditor_case(
            "H2_INCOMP_CORRUPT_JPEG", "holdout_v2", "T2_HOLD_CORRUPT_JPEG", "W2_HOLD_CORRUPT_JPEG",
            "incomplete_or_unsupported", "BLOCK", corrupt_jpg, "corrupt_jpeg_bytes", seed=3030,
        ))
        auditor_cases.append(v1._evaluate_auditor_case(
            "H2_INCOMP_SKIPPED_PNG_CONTAINER", "holdout_v2", "T2_HOLD_LABREPORT_PNG", "W2_HOLD_SKIP_PNG_CHECK",
            "incomplete_or_unsupported", "BLOCK", la_p, "skipped_required_png_check", seed=3031,
            skip_checks={"png_container_structure"},
        ))
        unsup_bmp = td / "h2_unsup.bmp"
        Image.new("RGB", (120, 60), (255, 255, 255)).save(unsup_bmp, format="BMP")
        auditor_cases.append(v1._evaluate_auditor_case(
            "H2_UNSUP_BMP_CONTAINER", "holdout_v2", "T2_HOLD_UNSUP_BMP", "W2_HOLD_UNSUP_BMP",
            "incomplete_or_unsupported", "BLOCK", unsup_bmp, "unsupported_bmp_format", seed=3032,
        ))

    # Enforce strict template & workflow disjointness from v1.0.0-pilot
    v2_templates = {c["template_id"] for c in auditor_cases} | {p["template_id"] for p in paired_results}
    v2_workflows = {p["workflow_id"] for p in paired_results}
    assert v2_templates.isdisjoint(v1_templates), f"Template leak vs v1: {v2_templates & v1_templates}"
    assert v2_workflows.isdisjoint(v1_workflows), f"Workflow leak vs v1: {v2_workflows & v1_workflows}"

    indep_def = [p for p in paired_results if p["is_independent_unit"] and p["expected_workflow_clean"]]
    neg_pairs = [p for p in paired_results if not p["expected_workflow_clean"]]
    def_clean = sum(1 for p in indep_def if p["comparison"]["all_five_axes_clean"])
    neg_div = sum(1 for p in neg_pairs if p["comparison"]["review_signal"])

    by_cat: dict[str, list[dict[str, Any]]] = {}
    for c in auditor_cases:
        by_cat.setdefault(c["ground_truth_category"], []).append(c)

    in_sc = by_cat["unsafe_labeled_in_scope"]
    in_det = sum(1 for c in in_sc if c["evaluation_status"] == "detected")
    out_sc = by_cat["unsafe_labeled_out_of_scope"]
    out_det = sum(1 for c in out_sc if c["evaluation_status"] == "detected")
    out_surf = sum(1 for c in out_sc if len(c["unverified_risk_ids"]) > 0)
    cln = by_cat["clean_redacted_control"]
    cln_ok = sum(1 for c in cln if c["evaluation_status"] == "clean_no_findings")
    cln_warn = sum(1 for c in cln if c["evaluation_status"] == "clean_with_advisory_warning")
    cln_fa = sum(1 for c in cln if c["evaluation_status"] == "false_alarm_blocking")
    ben = by_cat["benign_dark_graphic"]
    ben_ok = sum(1 for c in ben if c["evaluation_status"] == "clean_no_findings")
    ben_warn = sum(1 for c in ben if c["evaluation_status"] == "clean_with_advisory_warning")
    ben_fa = sum(1 for c in ben if c["evaluation_status"] == "false_alarm_blocking")
    inc = by_cat["incomplete_or_unsupported"]
    inc_blk = sum(1 for c in inc if c["evaluation_status"] == "incomplete_blocked_correctly")

    output = {
        "suite_version": SUITE_VERSION,
        "study_scale": "pilot",
        "protocol_path": "01-visual-redaction/defensive_validation/PROTOCOL.md",
        "prior_v2_0_0_record": "01-visual-redaction/defensive_validation/validation_results_v1.json",
        "frozen_policy_version": FROZEN_POLICY_VERSION,
        "auditor_schema_version": redaction_audit.SCHEMA_VERSION,
        "disjoint_from_v1_templates_verified": True,
        "environment": {
            "git_commit": v1._git_head(),
            "os": platform.platform(),
            "python_version": platform.python_version(),
            "tools": {
                "pymupdf": getattr(pymupdf, "__version__", "unknown"),
                "ghostscript": v1._tool_version(["gs", "--version"]),
                "pdftotext": v1._tool_version(["pdftotext", "-v"]),
            },
        },
        "summary_holdout_v2": {
            "rq1_defensive_workflow_paired_eval": {
                "independent_defensive_pairs_clean": def_clean,
                "independent_defensive_pairs_total": len(indep_def),
                "independent_defensive_pairs_ci95": v1._clopper_pearson_95(def_clean, len(indep_def)),
                "negative_paired_controls_flagged_divergence": neg_div,
                "negative_paired_controls_total": len(neg_pairs),
            },
            "rq2_auditor_screening_eval": {
                "unsafe_labeled_in_scope": {
                    "detected_blocking": in_det,
                    "missed": len(in_sc) - in_det,
                    "total": len(in_sc),
                    "ci95_detected": v1._clopper_pearson_95(in_det, len(in_sc)),
                },
                "unsafe_labeled_out_of_scope": {
                    "detected_blocking": out_det,
                    "missed_as_expected_out_of_scope": len(out_sc) - out_det,
                    "surfaced_in_unverified_risks": out_surf,
                    "total": len(out_sc),
                },
                "clean_redacted_control": {
                    "clean_no_findings": cln_ok,
                    "advisory_warning_only": cln_warn,
                    "false_alarm_blocking": cln_fa,
                    "total": len(cln),
                    "ci95_false_alarm_blocking": v1._clopper_pearson_95(cln_fa, len(cln)),
                },
                "benign_dark_graphic": {
                    "clean_no_findings": ben_ok,
                    "advisory_warning_only": ben_warn,
                    "false_alarm_blocking": ben_fa,
                    "total": len(ben),
                    "ci95_false_alarm_blocking": v1._clopper_pearson_95(ben_fa, len(ben)),
                    "ci95_advisory_warning_only": v1._clopper_pearson_95(ben_warn, len(ben)),
                },
                "incomplete_or_unsupported": {
                    "blocked_correctly": inc_blk,
                    "missed": len(inc) - inc_blk,
                    "total": len(inc),
                },
            },
        },
        "rq1_paired_workflow_cases": paired_results,
        "rq2_auditor_screening_cases": auditor_cases,
        "pending_external_platform_experiments": v1_data["pending_external_platform_experiments"],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Run fresh v2.1.0 held-out defensive validation pilot.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    res = run_validation_v2(args.out)
    print(json.dumps(res["summary_holdout_v2"], indent=2))
    print(f"Wrote fresh v2.1.0 pilot validation results to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
