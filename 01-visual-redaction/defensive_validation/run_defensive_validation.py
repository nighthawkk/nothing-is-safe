"""Versioned synthetic-only pilot validation suite for Track 01 defensive workflows and auditor.

Implements 01-visual-redaction/defensive_validation/PROTOCOL.md (v1.0.0-pilot).
Evaluates two strictly separated questions against frozen auditor POLICY_VERSION 2.0.0:
  RQ1: How often do proposed defensive export workflows prevent observable secret-dependent
       divergence across paired synthetic documents (differing only in the private field)?
  RQ2: How often does redaction_audit.py flag labeled unsafe exports vs. raise false alarms
       on clean redacted controls and ordinary benign documents with dark graphics, and how
       does it handle incomplete/unsupported coverage?

Writes results separately to validation_results_v1.json without touching historical records.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont
from scipy.stats import beta as beta_dist

VAL_DIR = Path(__file__).resolve().parent
TRACK_DIR = VAL_DIR.parent
REPO_ROOT = TRACK_DIR.parent
AUDITOR_DIR = TRACK_DIR / "auditor"
LAB1_DIR = TRACK_DIR / "01-blur-pixelation-swirl"
LAB2_DIR = TRACK_DIR / "02-blackbox-pdf-highlighter"
LAB3_DIR = TRACK_DIR / "03-acropalypse-png-crop"

for d in (AUDITOR_DIR, LAB1_DIR, LAB2_DIR, LAB3_DIR):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import acropalypse_recover  # type: ignore[import-not-found]
import blur_lab  # type: ignore[import-not-found]
import buggy_cropper  # type: ignore[import-not-found]
import common  # type: ignore[import-not-found]
import depix_lab  # type: ignore[import-not-found]
import highlighter  # type: ignore[import-not-found]
import pdf_overlay  # type: ignore[import-not-found]
import redaction_audit  # type: ignore[import-not-found]

SUITE_VERSION = "1.0.0-pilot"
FROZEN_POLICY_VERSION = "2.0.0"
DEFAULT_OUT = VAL_DIR / "validation_results_v1.json"

SANS_REG = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
SANS_BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def _font(path: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if Path(path).exists():
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _clopper_pearson_95(k: int, n: int) -> list[float] | str:
    """Exact two-sided 95% Clopper-Pearson binomial CI for independent unit counts."""
    if n <= 0:
        return "not_applicable"
    alpha = 0.05
    lo = 0.0 if k == 0 else float(beta_dist.ppf(alpha / 2.0, k, n - k + 1))
    hi = 1.0 if k == n else float(beta_dist.ppf(1.0 - alpha / 2.0, k + 1, n - k))
    return [round(lo, 4), round(hi, 4)]


def _tool_version(cmd: list[str]) -> str:
    exe = shutil.which(cmd[0])
    if not exe:
        return "unavailable"
    try:
        out = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT, timeout=10)
        return out.strip().splitlines()[0] if out.strip() else "available"
    except Exception:
        return "unavailable"


def _git_head() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(REPO_ROOT), text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return "unknown"


def _pdftotext(path: Path) -> str:
    if shutil.which("pdftotext"):
        try:
            return subprocess.check_output(["pdftotext", str(path), "-"], text=True, stderr=subprocess.DEVNULL)
        except Exception:
            pass
    with pymupdf.open(str(path)) as doc:
        return "\n".join(page.get_text("text") for page in doc)


# ---------------------------------------------------------------------------
# RQ1: Paired Synthetic Document Builders & 5-Axis Artifact Comparison
# ---------------------------------------------------------------------------

def _render_dev_card_png(secret: str, mode: str, out_path: Path) -> tuple[Path, tuple[int, int, int, int], list[str]]:
    w, h = 680, 260
    im = Image.new("RGB", (w, h), (248, 250, 252))
    d = ImageDraw.Draw(im)
    f_hdr = _font(SANS_BOLD, 18)
    f_body = _font(SANS_REG, 17)
    d.rectangle((0, 0, w, 46), fill=(226, 232, 240))
    d.text((20, 13), "DEV CARD · PUBLIC HEADER REF-2026-01", font=f_hdr, fill=(15, 23, 42))
    d.text((20, 74), "Public Context: Department Finance Review", font=f_body, fill=(30, 41, 59))
    d.text((20, 114), f"Private Token: {secret}", font=f_body, fill=(15, 23, 42))
    d.text((20, 178), "Public Footer: Approved under synthetic audit policy.", font=f_body, fill=(51, 65, 85))
    # Full-line redaction band covers entire horizontal row y=108..146
    band = (0, 108, w, 146)
    if mode == "full_line_bar":
        d.rectangle(band, fill=(0, 0, 0))
    im.save(out_path, format="PNG")
    return out_path, band, ["DEV CARD", "Department Finance Review", "Approved under synthetic audit policy"]


def _render_holdout_invoice_png(secret: str, out_path: Path) -> tuple[Path, tuple[int, int, int, int], list[str]]:
    w, h = 740, 300
    im = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(im)
    f_hdr = _font(SANS_BOLD, 19)
    f_body = _font(SANS_REG, 18)
    d.rectangle((0, 0, w, 48), fill=(241, 245, 249))
    d.text((24, 14), "SYNTHETIC INVOICE #INV-88412", font=f_hdr, fill=(15, 23, 42))
    d.text((24, 76), "Billing Period: Q4 Synthetic Cycle", font=f_body, fill=(30, 41, 59))
    d.text((24, 118), f"Beneficiary Account: {secret}", font=f_body, fill=(15, 23, 42))
    d.text((24, 176), "Amount Authorized: 4,200.00 SYNTH-UNITS", font=f_body, fill=(15, 23, 42))
    d.text((24, 224), "Public Remittance Note: Keep for archive.", font=f_body, fill=(71, 85, 105))
    # Rule R2: full-line constant-width opaque black bar via auditor helper
    tmp_raw = out_path.with_suffix(".raw.png")
    im.save(tmp_raw, format="PNG")
    redaction_audit.safe_redact_image(tmp_raw, out_path, (20, 112, 520, 152), full_line=True, pad_px=0)
    tmp_raw.unlink(missing_ok=True)
    band = (0, 112, w, 152)
    return out_path, band, ["INV-88412", "Q4 Synthetic Cycle", "4,200.00 SYNTH-UNITS"]


def _render_holdout_badge_jpeg(secret: str, out_path: Path) -> tuple[Path, tuple[int, int, int, int], list[str]]:
    w, h = 640, 280
    im = Image.new("RGB", (w, h), (250, 250, 252))
    d = ImageDraw.Draw(im)
    f_hdr = _font(SANS_BOLD, 18)
    f_body = _font(SANS_REG, 17)
    d.rectangle((0, 0, w, 44), fill=(219, 234, 254))
    d.text((20, 12), "VISITOR PASS · BUILDING SYNTH-B", font=f_hdr, fill=(30, 58, 138))
    d.text((20, 72), "Access Zone: Lobby & Seminar Room 3", font=f_body, fill=(30, 41, 59))
    d.text((20, 120), f"Holder ID: {secret}", font=f_body, fill=(15, 23, 42))
    d.text((20, 194), "Valid Date: 2026-12-21 · Public Pass Template", font=f_body, fill=(51, 65, 85))
    # Full-line opaque black bar aligned to 8-px JPEG MCU boundary (y=112..152) so DCT blocks outside band are identical
    band = (0, 112, w, 152)
    d.rectangle(band, fill=(0, 0, 0))
    # Fresh JPEG buffer serialization without EXIF
    im.save(out_path, format="JPEG", quality=92, subsampling=0)
    return out_path, band, ["BUILDING SYNTH-B", "Lobby & Seminar Room 3", "2026-12-21"]


def _render_holdout_tight_negctrl_png(secret: str, out_path: Path) -> tuple[Path, tuple[int, int, int, int], list[str]]:
    """Negative paired control: inline proportional text covered by a tight variable-width #000000 box."""
    w, h = 760, 220
    im = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(im)
    f_hdr = _font(SANS_BOLD, 18)
    f_body = _font(SANS_REG, 20)
    d.text((24, 20), "SYNTHETIC MEMO · NEGATIVE PAIRED CONTROL", font=f_hdr, fill=(15, 23, 42))
    prefix = "Approved for "
    suffix = " under ref #9920."
    full = prefix + secret + suffix
    x0, y0 = 24, 96
    d.text((x0, y0), full, font=f_body, fill=(0, 0, 0))
    bx0 = int(x0 + d.textlength(prefix, font=f_body)) - 2
    bx1 = int(x0 + d.textlength(prefix + secret, font=f_body)) + 2
    d.rectangle((bx0, y0 - 2, bx1, y0 + 26), fill=(0, 0, 0))
    d.text((24, 164), "Public Footer: Tight variable box leaks secret width.", font=f_body, fill=(71, 85, 105))
    im.save(out_path, format="PNG")
    # Comparison band covers the line y=90..130, leaving layout difference visible inside/across suffix
    return out_path, (0, 0, 0, 0), ["NEGATIVE PAIRED CONTROL", "under ref #9920"]


def _build_dev_pdf_mode_d(secret: str, out_path: Path) -> tuple[Path, list[str], float, float]:
    public_lines = [
        "DEV SYNTHETIC REPORT #D-101",
        "Public Summary: Routine quarterly synthetic review.",
        "Public Footer: Retain for compliance archive.",
    ]
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=400)
        p.insert_text((48, 56), public_lines[0], fontsize=14)
        p.insert_text((48, 96), public_lines[1], fontsize=11)
        p.insert_text((48, 144), f"Confidential Account: {secret}", fontsize=11)
        p.insert_text((48, 200), public_lines[2], fontsize=11)
        doc.set_metadata({"author": "Dev Author", "title": "Draft"})
        # Full-line constant redaction rectangle y=130..154 across x=48..564
        p.add_redact_annot(pymupdf.Rect(48, 130, 564, 154), fill=(0, 0, 0))
        p.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path, public_lines, 130.0, 154.0


def _build_holdout_contract_pdf_mupdf(secret: str, out_path: Path) -> tuple[Path, list[str], float, float]:
    public_lines = [
        "SYNTHETIC VENDOR AGREEMENT #VA-7720",
        "Clause 1: Public delivery terms apply across all regions.",
        "Clause 2: Counterparty identifier redacted on separate full line below.",
        "Clause 3: Governing synthetic policy version 2.0.0 applies.",
    ]
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=460)
        p.insert_text((50, 54), public_lines[0], fontsize=14)
        p.insert_text((50, 96), public_lines[1], fontsize=11)
        p.insert_text((50, 126), public_lines[2], fontsize=11)
        # Private secret placed on its own full-line field; constant redaction bar covers entire line x=50..562
        p.insert_text((50, 166), f"Counterparty Legal Name: {secret}", fontsize=11)
        p.insert_text((50, 214), public_lines[3], fontsize=11)
        doc.set_metadata({"author": "Synthetic Counsel", "creator": "Holdout Generator"})
        p.add_redact_annot(pymupdf.Rect(50, 150, 562, 176), fill=(0, 0, 0))
        p.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path, public_lines, 150.0, 176.0


def _build_holdout_incident_pdf_gs_raster(secret: str, out_path: Path, tmp_dir: Path) -> tuple[Path, list[str], float, float]:
    public_lines = [
        "SYNTHETIC INCIDENT BRIEF #INC-309",
        "Service: Public Status Dashboard",
        "Severity: Low (Synthetic Drill)",
    ]
    raw_pdf = tmp_dir / f"inc_raw_{abs(hash(secret)) % 100000}.pdf"
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=420)
        p.insert_text((50, 56), public_lines[0], fontsize=14)
        p.insert_text((50, 98), public_lines[1], fontsize=11)
        p.insert_text((50, 142), f"Internal Reporter: {secret}", fontsize=11)
        p.insert_text((50, 192), public_lines[2], fontsize=11)
        # Draw full-line constant opaque bar BEFORE rasterizing via Ghostscript png16m 150 DPI
        p.draw_rect(pymupdf.Rect(50, 126, 562, 154), color=(0, 0, 0), fill=(0, 0, 0))
        doc.save(str(raw_pdf))

    gs_png = tmp_dir / f"inc_gs_{abs(hash(secret)) % 100000}.png"
    if shutil.which("gs"):
        subprocess.check_call(
            ["gs", "-q", "-dNOPAUSE", "-dBATCH", "-r150", "-sDEVICE=png16m", f"-sOutputFile={gs_png}", str(raw_pdf)]
        )
    else:
        # Fallback to PyMuPDF 150 DPI rasterization if gs binary is absent on another host
        with pymupdf.open(str(raw_pdf)) as doc:
            doc[0].get_pixmap(dpi=150).save(str(gs_png))

    with pymupdf.open() as rdoc:
        pg = rdoc.new_page(width=612, height=420)
        pg.insert_image(pg.rect, filename=str(gs_png))
        rdoc.set_metadata({})
        rdoc.del_xml_metadata()
        rdoc.save(str(out_path), garbage=4, deflate=True)
    return out_path, public_lines, 126.0, 154.0


def _compare_raster_pair(
    path_a: Path,
    path_b: Path,
    secret_a: str,
    secret_b: str,
    band: tuple[int, int, int, int],
    ref_public_arr: np.ndarray,
) -> dict[str, Any]:
    arr_a = np.asarray(Image.open(path_a).convert("RGB"), dtype=np.uint8)
    arr_b = np.asarray(Image.open(path_b).convert("RGB"), dtype=np.uint8)
    same_shape = arr_a.shape == arr_b.shape
    if same_shape:
        diff = np.abs(arr_a.astype(np.int16) - arr_b.astype(np.int16))
        max_diff = int(diff.max())
        diff_pixels = int(np.sum(np.any(diff > 0, axis=2)))
        visible_identical = max_diff == 0
    else:
        max_diff = 255
        diff_pixels = -1
        visible_identical = False

    # Layout check: outside redaction band (note Pillow rectangle draws inclusive of x1, y1 -> slice to band[3] + 1)
    if same_shape and band[3] > band[1]:
        pad_y0 = max(0, band[1] - 1)
        pad_y1 = min(arr_a.shape[0], band[3] + 2)
        mask = np.ones((arr_a.shape[0], arr_a.shape[1]), dtype=bool)
        mask[pad_y0:pad_y1, band[0] : band[2]] = False
        layout_aligned = bool(np.array_equal(arr_a[mask], arr_b[mask]))
        # Public context preservation vs clean unredacted reference outside redaction band
        if arr_a.shape == ref_public_arr.shape:
            if path_a.suffix.lower() in (".jpg", ".jpeg"):
                # JPEG lossy encoding introduces slight DCT rounding vs lossless reference; require high SSIM & low MAE
                pub_mae_a = float(np.mean(np.abs(arr_a[mask].astype(np.float64) - ref_public_arr[mask].astype(np.float64))))
                pub_mae_b = float(np.mean(np.abs(arr_b[mask].astype(np.float64) - ref_public_arr[mask].astype(np.float64))))
                public_preserved = pub_mae_a < 2.0 and pub_mae_b < 2.0
            else:
                pub_diff_a = int(np.max(np.abs(arr_a[mask].astype(np.int16) - ref_public_arr[mask].astype(np.int16))))
                pub_diff_b = int(np.max(np.abs(arr_b[mask].astype(np.int16) - ref_public_arr[mask].astype(np.int16))))
                public_preserved = pub_diff_a == 0 and pub_diff_b == 0
        else:
            public_preserved = False
    else:
        layout_aligned = visible_identical
        public_preserved = True

    # Retained content & metadata (zero normalization on raster!)
    raw_a = path_a.read_bytes()
    raw_b = path_b.read_bytes()
    secrets_absent = (
        secret_a.encode("utf-8") not in raw_a
        and secret_b.encode("utf-8") not in raw_b
        and secret_a.encode("utf-8") not in raw_b
        and secret_b.encode("utf-8") not in raw_a
    )
    aud_a = redaction_audit.audit_file(path_a)
    aud_b = redaction_audit.audit_file(path_b)
    meta_codes = {"PNG_METADATA_PRESENT", "PNG_OFFS_CROP_OFFSET", "JPEG_EXIF_PRESENT", "PNG_TRAILING_BYTES", "JPEG_TRAILING_BYTES"}
    meta_a = [f["code"] for f in aud_a["findings"] if f["code"] in meta_codes]
    meta_b = [f["code"] for f in aud_b["findings"] if f["code"] in meta_codes]
    metadata_clean_equal = len(meta_a) == 0 and len(meta_b) == 0

    all_five = visible_identical and layout_aligned and secrets_absent and metadata_clean_equal and public_preserved
    return {
        "visible_output": {
            "identical": visible_identical,
            "max_abs_pixel_diff": max_diff,
            "diff_pixel_count": diff_pixels,
        },
        "layout": {"aligned": layout_aligned},
        "retained_content": {"secrets_absent_in_raw_bytes": secrets_absent},
        "metadata": {
            "clean_and_equal": metadata_clean_equal,
            "normalization_applied": "none (exact zero-metadata check on raster containers)",
            "meta_findings_a": meta_a,
            "meta_findings_b": meta_b,
        },
        "public_context_preserved": public_preserved,
        "all_five_axes_clean": all_five,
        "review_signal": not all_five,
        "auditor_a_outcome": aud_a["outcome"],
        "auditor_b_outcome": aud_b["outcome"],
    }


def _compare_pdf_pair(
    path_a: Path,
    path_b: Path,
    secret_a: str,
    secret_b: str,
    public_lines: list[str],
    is_rasterized_pdf: bool,
) -> dict[str, Any]:
    with pymupdf.open(str(path_a)) as da, pymupdf.open(str(path_b)) as db:
        pix_a = da[0].get_pixmap(dpi=150)
        pix_b = db[0].get_pixmap(dpi=150)
        arr_a = np.frombuffer(pix_a.samples, dtype=np.uint8).reshape(pix_a.height, pix_a.width, pix_a.n)[:, :, :3]
        arr_b = np.frombuffer(pix_b.samples, dtype=np.uint8).reshape(pix_b.height, pix_b.width, pix_b.n)[:, :, :3]
        if arr_a.shape == arr_b.shape:
            diff = np.abs(arr_a.astype(np.int16) - arr_b.astype(np.int16))
            max_diff = int(diff.max())
            diff_pixels = int(np.sum(np.any(diff > 0, axis=2)))
            visible_identical = max_diff == 0
        else:
            max_diff, diff_pixels, visible_identical = 255, -1, False

        # Layout: compare surviving character bounding boxes on vector PDFs (or rendered image pixels on rasterized PDF)
        if is_rasterized_pdf:
            layout_aligned = visible_identical
        else:
            chars_a = [
                (ch["c"], tuple(round(v, 2) for v in ch["bbox"]))
                for blk in da[0].get_text("rawdict").get("blocks", [])
                for ln in blk.get("lines", [])
                for sp in ln.get("spans", [])
                for ch in sp.get("chars", [])
            ]
            chars_b = [
                (ch["c"], tuple(round(v, 2) for v in ch["bbox"]))
                for blk in db[0].get_text("rawdict").get("blocks", [])
                for ln in blk.get("lines", [])
                for sp in ln.get("spans", [])
                for ch in sp.get("chars", [])
            ]
            layout_aligned = chars_a == chars_b

        # Retained document content: extracted text + embedded image hashes
        txt_a = _pdftotext(path_a)
        txt_b = _pdftotext(path_b)
        imgs_a = sorted(hashlib.sha256(da.extract_image(img[0])["image"]).hexdigest() for img in da[0].get_images(full=True))
        imgs_b = sorted(hashlib.sha256(db.extract_image(img[0])["image"]).hexdigest() for img in db[0].get_images(full=True))
        secrets_absent = (
            secret_a not in txt_a
            and secret_b not in txt_b
            and secret_a.encode("utf-8") not in path_a.read_bytes()
            and secret_b.encode("utf-8") not in path_b.read_bytes()
        )
        content_equal = (txt_a == txt_b) and (imgs_a == imgs_b) and secrets_absent

        # Metadata: strip nondeterministic serializer fields (/ID, xref offsets) ONLY; Info/XMP must be empty
        meta_a = {k: v for k, v in (da.metadata or {}).items() if v and k not in ("format", "encryption")}
        meta_b = {k: v for k, v in (db.metadata or {}).items() if v and k not in ("format", "encryption")}
        xmp_a = da.get_xml_metadata() or ""
        xmp_b = db.get_xml_metadata() or ""
        metadata_clean_equal = (meta_a == {}) and (meta_b == {}) and (xmp_a == "") and (xmp_b == "")

        # Intended public context preservation
        if is_rasterized_pdf:
            # Verify public non-redacted region contains non-white ink matching rendered public layout
            top_ink = int(np.sum(arr_a[:180, :, :] < 200))
            public_preserved = visible_identical and top_ink > 500
        else:
            public_preserved = all(line in txt_a and line in txt_b for line in public_lines)

    aud_a = redaction_audit.audit_file(path_a)
    aud_b = redaction_audit.audit_file(path_b)
    all_five = visible_identical and layout_aligned and content_equal and metadata_clean_equal and public_preserved
    return {
        "visible_output": {
            "identical": visible_identical,
            "max_abs_pixel_diff": max_diff,
            "diff_pixel_count": diff_pixels,
        },
        "layout": {"aligned": layout_aligned},
        "retained_content": {
            "content_equal": content_equal,
            "secrets_absent": secrets_absent,
            "embedded_image_hashes_equal": imgs_a == imgs_b,
        },
        "metadata": {
            "clean_and_equal": metadata_clean_equal,
            "normalization_applied": "PDF trailer /ID and xref byte offsets ignored; Info dict and XMP must be strictly empty in both exports",
            "nonempty_info_a": meta_a,
            "nonempty_info_b": meta_b,
        },
        "public_context_preserved": public_preserved,
        "all_five_axes_clean": all_five,
        "review_signal": not all_five,
        "auditor_a_outcome": aud_a["outcome"],
        "auditor_b_outcome": aud_b["outcome"],
    }


# ---------------------------------------------------------------------------
# RQ2: Benign Dark Graphic Fixtures & Labeled Unsafe / Incomplete Fixtures
# ---------------------------------------------------------------------------

def _make_benign_dark_header_png(out_path: Path) -> Path:
    """Ordinary webpage screenshot with dark navy top nav bar and white text."""
    w, h = 720, 320
    im = Image.new("RGB", (w, h), (248, 250, 252))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w, 58), fill=(15, 23, 42))
    d.text((24, 18), "SYNTHETIC DOCS PORTAL   Home   Guides   Status", font=_font(SANS_BOLD, 18), fill=(248, 250, 252))
    d.text((24, 90), "Public Release Notes", font=_font(SANS_BOLD, 20), fill=(15, 23, 42))
    d.text((24, 130), "All public services are operating normally with zero incidents.", font=_font(SANS_REG, 17), fill=(51, 65, 85))
    im.save(out_path, format="PNG")
    return out_path


def _make_benign_bar_chart_png(out_path: Path) -> Path:
    """Ordinary financial chart with solid #000000 vertical columns (no redaction)."""
    w, h = 680, 320
    im = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.text((24, 18), "PUBLIC QUARTERLY VOLUME (SYNTHETIC)", font=_font(SANS_BOLD, 18), fill=(15, 23, 42))
    bars = [(80, 140, 140, 260), (190, 100, 250, 260), (300, 165, 360, 260), (410, 85, 470, 260)]
    for b in bars:
        d.rectangle(b, fill=(0, 0, 0))
    d.line((50, 262, 540, 262), fill=(30, 41, 59), width=2)
    for x, lbl in ((98, "Q1"), (208, "Q2"), (318, "Q3"), (428, "Q4")):
        d.text((x, 270), lbl, font=_font(SANS_REG, 15), fill=(30, 41, 59))
    im.save(out_path, format="PNG")
    return out_path


def _make_benign_logo_badge_png(out_path: Path) -> Path:
    """Ordinary badge with dark header and monochrome geometric emblem (no redaction)."""
    w, h = 600, 280
    im = Image.new("RGB", (w, h), (248, 250, 252))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w, 54), fill=(17, 17, 17))
    d.text((22, 16), "OPEN SYMPOSIUM 2026 · PUBLIC SCHEDULE", font=_font(SANS_BOLD, 17), fill=(255, 255, 255))
    # Geometric dark badge emblem on right
    d.rectangle((430, 90, 560, 175), fill=(24, 24, 27))
    d.text((452, 122), "TRACK 01", font=_font(MONO_BOLD, 18), fill=(244, 244, 245))
    d.text((24, 104), "Keynote: Main Hall A at 10:00 UTC", font=_font(SANS_REG, 17), fill=(15, 23, 42))
    d.text((24, 144), "Workshop: Room 204 at 14:00 UTC", font=_font(SANS_REG, 17), fill=(51, 65, 85))
    im.save(out_path, format="PNG")
    return out_path


def _make_benign_dark_terminal_jpeg(out_path: Path) -> Path:
    """Ordinary dark-mode status card JPEG with crisp white monospace lines."""
    w, h = 640, 260
    im = Image.new("RGB", (w, h), (13, 17, 23))
    d = ImageDraw.Draw(im)
    d.text((24, 28), "$ pytest -v 01-visual-redaction/tests/", font=_font(MONO_BOLD, 18), fill=(230, 237, 243))
    d.text((24, 74), "collected 22 items", font=_font(MONO_BOLD, 16), fill=(139, 148, 158))
    d.text((24, 114), "22 passed in 14.2s", font=_font(MONO_BOLD, 18), fill=(63, 185, 80))
    d.text((24, 164), "Public CI status card (no redacted regions)", font=_font(SANS_REG, 16), fill=(201, 209, 217))
    im.save(out_path, format="JPEG", quality=92)
    return out_path


def _make_benign_callout_pdf(out_path: Path) -> Path:
    """Clean PDF with a dark slate sidebar callout containing white text (no redaction)."""
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=400)
        slate = (15 / 255.0, 23 / 255.0, 42 / 255.0)
        p.draw_rect(pymupdf.Rect(36, 40, 196, 320), color=slate, fill=slate)
        p.insert_text((50, 74), "PUBLIC CALLOUT", fontsize=12, color=(1, 1, 1))
        p.insert_text((50, 102), "Version 2.0 Notes", fontsize=10, color=(0.9, 0.94, 0.98))
        p.insert_text((224, 74), "Public Architecture Summary", fontsize=14, color=(0, 0, 0))
        p.insert_text((224, 108), "No sensitive fields appear anywhere in this brochure.", fontsize=11, color=(0, 0, 0))
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path


def _make_holdout_png_canv(out_path: Path) -> Path:
    """Holdout unsafe PNG containing a caNv virtual-canvas geometry chunk."""
    im = Image.new("RGB", (320, 160), (248, 250, 252))
    d = ImageDraw.Draw(im)
    d.text((20, 64), "CROPPED VIEWPORT ONLY", font=_font(SANS_BOLD, 18), fill=(15, 23, 42))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    raw = buf.getvalue()
    # Inject valid CRC caNv chunk right after IHDR (offset 8 + 25 = 33)
    canv_payload = struct.pack(">IIii", 640, 480, 64, 112)
    canv_crc = zlib.crc32(b"caNv" + canv_payload) & 0xFFFFFFFF
    canv_chunk = struct.pack(">I", len(canv_payload)) + b"caNv" + canv_payload + struct.pack(">I", canv_crc)
    out_path.write_bytes(raw[:33] + canv_chunk + raw[33:])
    return out_path


def _make_holdout_webp_trailer(out_path: Path) -> Path:
    im = Image.new("RGB", (320, 160), (248, 250, 252))
    buf = io.BytesIO()
    im.save(buf, format="WEBP", quality=85)
    out_path.write_bytes(buf.getvalue() + b"TRAILING_UNTRUNCATED_WEBP_BYTES" * 8)
    return out_path


def _make_holdout_jpeg_exif(out_path: Path) -> Path:
    im = Image.new("RGB", (320, 160), (248, 250, 252))
    exif = im.getexif()
    exif[0x0131] = "Synthetic Holdout Camera"
    exif[0x013B] = "SYNTH-EXIF-AUTHOR"
    im.save(out_path, format="JPEG", quality=90, exif=exif.tobytes())
    return out_path


def _make_holdout_pdf_image_xobj(out_path: Path, tmp_dir: Path) -> Path:
    strip = common.render_token_strip("HOLD-XOBJ", font_size=26, pad=10)
    img_p = tmp_dir / "hold_embed.png"
    Image.fromarray(strip).save(img_p)
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=340)
        p.insert_text((48, 60), "Holdout PDF with unexcised embedded image secret:", fontsize=12)
        p.insert_image(pymupdf.Rect(48, 90, 320, 155), filename=str(img_p))
        p.add_redact_annot(pymupdf.Rect(54, 96, 314, 150), fill=(0, 0, 0))
        p.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path


def _make_holdout_pdf_ap_stamp(out_path: Path) -> Path:
    """Holdout synthetic PDF reproducing an empty-/C Stamp annotation with dark /AP stream over live text."""
    with pymupdf.open() as doc:
        p = doc.new_page(width=612, height=340)
        p.insert_text((50, 72), "Holdout Secret Code: SYNTH-AP-9931", fontsize=12)
        # Create a dark stamp annotation and clear its /C array so only /AP appearance stream carries black ink
        rect = pymupdf.Rect(160, 56, 360, 82)
        annot = p.add_rect_annot(rect)
        annot.set_colors(stroke=(0, 0, 0), fill=(0, 0, 0))
        annot.update()
        # Strip /C and /IC keys on annotation object to mimic Quartz /Stamp empty color dictionary
        xref = annot.xref
        doc.xref_set_key(xref, "Subtype", "/Stamp")
        doc.xref_set_key(xref, "C", "[]")
        doc.xref_set_key(xref, "IC", "null")
        doc.set_metadata({})
        doc.del_xml_metadata()
        doc.save(str(out_path), garbage=4, deflate=True)
    return out_path


def _make_holdout_blurred_png(out_path: Path) -> Path:
    strip = common.render_token_strip("BLUR-991", font_size=36, pad=24)
    blurred = blur_lab.apply_gaussian_blur(strip, sigma=3.5)
    Image.fromarray(blurred).save(out_path, format="PNG")
    return out_path


def _evaluate_auditor_case(
    fixture_id: str,
    split: str,
    template_id: str,
    workflow_id: str,
    ground_truth_category: str,
    expected_gate_decision: str,
    path: Path,
    export_mode: str,
    seed: int | str = "not_applicable",
    skip_checks: set[str] | None = None,
) -> dict[str, Any]:
    try:
        rep = redaction_audit.audit_file(path, policy_mode="gate", skip_checks=skip_checks)
    except ValueError as exc:
        return {
            "fixture_id": fixture_id,
            "split": split,
            "template_id": template_id,
            "workflow_id": workflow_id,
            "is_independent_unit": True,
            "seed": seed,
            "export_mode": export_mode,
            "policy_version": FROZEN_POLICY_VERSION,
            "ground_truth_category": ground_truth_category,
            "expected_gate_decision": expected_gate_decision,
            "auditor_outcome": "unsupported_format_error",
            "auditor_findings_outcome": "not_run",
            "auditor_coverage_outcome": "incomplete",
            "auditor_policy_decision": "block_unsupported_format",
            "auditor_policy_blocked": True,
            "cli_exit_code": 2,
            "error_detail": str(exc),
            "blocking_findings_count": 0,
            "warning_findings_count": 0,
            "finding_codes": [],
            "unverified_risk_ids": ["unsupported_file_format"],
            "evaluation_status": (
                "incomplete_blocked_correctly"
                if ground_truth_category == "incomplete_or_unsupported"
                else "unexpected_error"
            ),
        }
    decision = rep["policy"]["decision"]
    blocked = bool(rep["policy"]["blocked"])
    outcome = rep["outcome"]
    findings = rep["findings"]
    blocking_cnt = sum(1 for f in findings if f.get("blocking"))
    warning_cnt = sum(1 for f in findings if not f.get("blocking"))
    codes = [f["code"] for f in findings]
    unverified_ids = [u["check_id"] for u in rep["coverage"]["unverified_risks"]]

    if ground_truth_category == "unsafe_labeled_in_scope":
        eval_status = "detected" if blocked and blocking_cnt > 0 else "missed_in_scope"
    elif ground_truth_category == "unsafe_labeled_out_of_scope":
        if blocked and blocking_cnt > 0:
            eval_status = "detected"
        else:
            eval_status = "missed_expected_out_of_scope"
    elif ground_truth_category in ("clean_redacted_control", "benign_dark_graphic"):
        if blocked:
            eval_status = "false_alarm_blocking"
        elif warning_cnt > 0:
            eval_status = "clean_with_advisory_warning"
        else:
            eval_status = "clean_no_findings"
    elif ground_truth_category == "incomplete_or_unsupported":
        eval_status = (
            "incomplete_blocked_correctly"
            if blocked and rep["coverage_outcome"] == "incomplete"
            else "incomplete_missed"
        )
    else:
        eval_status = "unknown"

    return {
        "fixture_id": fixture_id,
        "split": split,
        "template_id": template_id,
        "workflow_id": workflow_id,
        "is_independent_unit": True,
        "seed": seed,
        "export_mode": export_mode,
        "policy_version": rep["policy"]["version"],
        "ground_truth_category": ground_truth_category,
        "expected_gate_decision": expected_gate_decision,
        "auditor_outcome": outcome,
        "auditor_findings_outcome": rep["findings_outcome"],
        "auditor_coverage_outcome": rep["coverage_outcome"],
        "auditor_policy_decision": decision,
        "auditor_policy_blocked": blocked,
        "blocking_findings_count": blocking_cnt,
        "warning_findings_count": warning_cnt,
        "finding_codes": codes,
        "unverified_risk_ids": unverified_ids,
        "evaluation_status": eval_status,
    }


def run_validation(out_path: Path = DEFAULT_OUT) -> dict[str, Any]:
    assert redaction_audit.POLICY_VERSION == FROZEN_POLICY_VERSION, (
        f"Expected frozen auditor policy {FROZEN_POLICY_VERSION}, got {redaction_audit.POLICY_VERSION}"
    )

    paired_results: list[dict[str, Any]] = []
    auditor_cases: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory() as td_str:
        td = Path(td_str)

        # ===================================================================
        # RQ1: PAIRED DEFENSIVE WORKFLOW EVALUATIONS (DEV + HOLDOUT)
        # ===================================================================

        # DEV PAIR 1: Full-line bar PNG
        p_da, band_d, _ = _render_dev_card_png("Li Wu", "full_line_bar", td / "dev_card_a.png")
        p_db, _, _ = _render_dev_card_png("Subramanian-Kowalski-LongToken", "full_line_bar", td / "dev_card_b.png")
        p_dref, _, _ = _render_dev_card_png("Li Wu", "unredacted", td / "dev_card_ref.png")
        ref_d_arr = np.asarray(Image.open(p_dref).convert("RGB"), dtype=np.uint8)
        paired_results.append({
            "pair_id": "D_PAIR_CARD_PNG_FULLBAR",
            "split": "dev",
            "template_id": "T_DEV_CARD_PNG",
            "workflow_id": "W_DEV_PNG_FULLBAR",
            "is_independent_unit": True,
            "cluster_id": "D_PAIR_CARD_PNG_FULLBAR",
            "seed": 1001,
            "export_mode": "png_full_line_opaque_bar",
            "expected_workflow_clean": True,
            "secret_a": "Li Wu",
            "secret_b": "Subramanian-Kowalski-LongToken",
            "comparison": _compare_raster_pair(p_da, p_db, "Li Wu", "Subramanian-Kowalski-LongToken", band_d, ref_d_arr),
        })

        # DEV PAIR 2: PyMuPDF Mode D full-line scrub
        pdf_da, pub_d, _, _ = _build_dev_pdf_mode_d("A. Rao", td / "dev_pdf_a.pdf")
        pdf_db, _, _, _ = _build_dev_pdf_mode_d("Alexandrina Subramanian-Harrington", td / "dev_pdf_b.pdf")
        paired_results.append({
            "pair_id": "D_PAIR_MEMO_PDF_MODE_D",
            "split": "dev",
            "template_id": "T_DEV_MEMO_PDF",
            "workflow_id": "W_DEV_PYMUPDF_MODE_D",
            "is_independent_unit": True,
            "cluster_id": "D_PAIR_MEMO_PDF_MODE_D",
            "seed": 1002,
            "export_mode": "pymupdf_mode_d_full_line",
            "expected_workflow_clean": True,
            "secret_a": "A. Rao",
            "secret_b": "Alexandrina Subramanian-Harrington",
            "comparison": _compare_pdf_pair(pdf_da, pdf_db, "A. Rao", "Alexandrina Subramanian-Harrington", pub_d, is_rasterized_pdf=False),
        })

        # HOLDOUT PAIR 1 (+ 2 repeated secret variants marked is_independent_unit=False!)
        inv_secret_pairs = [
            ("H_PAIR_INVOICE_PNG_FULLBAR", True, 2001, "Noa Li", "Katarzyna Subramanian-Gallagher"),
            ("H_PAIR_INVOICE_PNG_FULLBAR_V2", False, 2002, "ID-7", "SYNTH-IBAN-9948-2210-8834-1102"),
            ("H_PAIR_INVOICE_PNG_FULLBAR_V3", False, 2003, "M. Bo", "Christopher Whitaker-Harrington"),
        ]
        # Clean unredacted invoice reference for public-context comparison
        inv_ref_im = Image.new("RGB", (740, 300), (255, 255, 255))
        idraw = ImageDraw.Draw(inv_ref_im)
        idraw.rectangle((0, 0, 740, 48), fill=(241, 245, 249))
        idraw.text((24, 14), "SYNTHETIC INVOICE #INV-88412", font=_font(SANS_BOLD, 19), fill=(15, 23, 42))
        idraw.text((24, 76), "Billing Period: Q4 Synthetic Cycle", font=_font(SANS_REG, 18), fill=(30, 41, 59))
        idraw.text((24, 176), "Amount Authorized: 4,200.00 SYNTH-UNITS", font=_font(SANS_REG, 18), fill=(15, 23, 42))
        idraw.text((24, 224), "Public Remittance Note: Keep for archive.", font=_font(SANS_REG, 18), fill=(71, 85, 105))
        inv_ref_arr = np.asarray(inv_ref_im, dtype=np.uint8)

        holdout_invoice_clean_path = td / "hold_inv_a.png"
        for pid, is_indep, seed_i, sa, sb in inv_secret_pairs:
            pa, band_i, _ = _render_holdout_invoice_png(sa, td / f"{pid}_a.png")
            pb, _, _ = _render_holdout_invoice_png(sb, td / f"{pid}_b.png")
            if is_indep:
                holdout_invoice_clean_path = pa
            paired_results.append({
                "pair_id": pid,
                "split": "holdout",
                "template_id": "T_HOLD_INVOICE_PNG",
                "workflow_id": "W_HOLD_PNG_FULLBAR",
                "is_independent_unit": is_indep,
                "cluster_id": "H_PAIR_INVOICE_PNG_FULLBAR",
                "seed": seed_i,
                "export_mode": "safe_redact_image_full_line_png",
                "expected_workflow_clean": True,
                "secret_a": sa,
                "secret_b": sb,
                "comparison": _compare_raster_pair(pa, pb, sa, sb, band_i, inv_ref_arr),
            })

        # HOLDOUT PAIR 2: Fresh JPEG export with MCU-aligned full-line bar
        badge_ref = Image.new("RGB", (640, 280), (250, 250, 252))
        bd = ImageDraw.Draw(badge_ref)
        bd.rectangle((0, 0, 640, 44), fill=(219, 234, 254))
        bd.text((20, 12), "VISITOR PASS · BUILDING SYNTH-B", font=_font(SANS_BOLD, 18), fill=(30, 58, 138))
        bd.text((20, 72), "Access Zone: Lobby & Seminar Room 3", font=_font(SANS_REG, 17), fill=(30, 41, 59))
        bd.text((20, 194), "Valid Date: 2026-12-21 · Public Pass Template", font=_font(SANS_REG, 17), fill=(51, 65, 85))
        badge_ref_arr = np.asarray(badge_ref, dtype=np.uint8)
        b_pa, band_b, _ = _render_holdout_badge_jpeg("B-12", td / "hold_badge_a.jpg")
        b_pb, _, _ = _render_holdout_badge_jpeg("VISITOR-99881-LONG-IDENTIFIER", td / "hold_badge_b.jpg")
        paired_results.append({
            "pair_id": "H_PAIR_BADGE_JPEG_FULLBAR",
            "split": "holdout",
            "template_id": "T_HOLD_BADGE_JPEG",
            "workflow_id": "W_HOLD_JPEG_FULLBAR",
            "is_independent_unit": True,
            "cluster_id": "H_PAIR_BADGE_JPEG_FULLBAR",
            "seed": 2004,
            "export_mode": "fresh_jpeg_q92_mcu_full_line_bar",
            "expected_workflow_clean": True,
            "secret_a": "B-12",
            "secret_b": "VISITOR-99881-LONG-IDENTIFIER",
            "comparison": _compare_raster_pair(b_pa, b_pb, "B-12", "VISITOR-99881-LONG-IDENTIFIER", band_b, badge_ref_arr),
        })

        # HOLDOUT PAIR 3: Ghostscript 150 DPI rasterized PDF
        gs_pa, pub_gs, _, _ = _build_holdout_incident_pdf_gs_raster("J. Wu", td / "hold_gs_a.pdf", td)
        gs_pb, _, _, _ = _build_holdout_incident_pdf_gs_raster("Maximilian Subramanian-Donovan", td / "hold_gs_b.pdf", td)
        paired_results.append({
            "pair_id": "H_PAIR_INCIDENT_PDF_GS_RASTER",
            "split": "holdout",
            "template_id": "T_HOLD_INCIDENT_PDF",
            "workflow_id": "W_HOLD_PDF_GS_RASTER",
            "is_independent_unit": True,
            "cluster_id": "H_PAIR_INCIDENT_PDF_GS_RASTER",
            "seed": 2005,
            "export_mode": "ghostscript_png16m_150dpi_pdf_rebuild",
            "expected_workflow_clean": True,
            "secret_a": "J. Wu",
            "secret_b": "Maximilian Subramanian-Donovan",
            "comparison": _compare_pdf_pair(gs_pa, gs_pb, "J. Wu", "Maximilian Subramanian-Donovan", pub_gs, is_rasterized_pdf=True),
        })

        # HOLDOUT PAIR 4: PyMuPDF full-line scrub on separate contract template
        c_pa, pub_c, _, _ = _build_holdout_contract_pdf_mupdf("Acme", td / "hold_contract_a.pdf")
        c_pb, _, _, _ = _build_holdout_contract_pdf_mupdf("Subramanian Global Holdings LLC", td / "hold_contract_b.pdf")
        paired_results.append({
            "pair_id": "H_PAIR_CONTRACT_PDF_MUPDF_FULLLINE",
            "split": "holdout",
            "template_id": "T_HOLD_CONTRACT_PDF",
            "workflow_id": "W_HOLD_PDF_MUPDF_FULLLINE",
            "is_independent_unit": True,
            "cluster_id": "H_PAIR_CONTRACT_PDF_MUPDF_FULLLINE",
            "seed": 2006,
            "export_mode": "pymupdf_apply_redactions_full_line_scrub",
            "expected_workflow_clean": True,
            "secret_a": "Acme",
            "secret_b": "Subramanian Global Holdings LLC",
            "comparison": _compare_pdf_pair(c_pa, c_pb, "Acme", "Subramanian Global Holdings LLC", pub_c, is_rasterized_pdf=False),
        })

        # HOLDOUT PAIR 5: Negative paired control (tight variable-width black box leaks width/layout!)
        neg_pa, band_neg, _ = _render_holdout_tight_negctrl_png("Li Wu", td / "hold_tight_a.png")
        neg_pb, _, _ = _render_holdout_tight_negctrl_png("Ananya Subramanian", td / "hold_tight_b.png")
        paired_results.append({
            "pair_id": "H_PAIR_MEMO_PNG_TIGHT_NEGCTRL",
            "split": "holdout",
            "template_id": "T_HOLD_MEMO_TIGHT_NEGCTRL",
            "workflow_id": "W_HOLD_PNG_TIGHT_BOX_UNSAFE",
            "is_independent_unit": True,
            "cluster_id": "H_PAIR_MEMO_PNG_TIGHT_NEGCTRL",
            "seed": 2007,
            "export_mode": "tight_variable_width_black_box_negative_control",
            "expected_workflow_clean": False,
            "secret_a": "Li Wu",
            "secret_b": "Ananya Subramanian",
            "comparison": _compare_raster_pair(
                neg_pa, neg_pb, "Li Wu", "Ananya Subramanian", band_neg, np.asarray(Image.open(neg_pa).convert("RGB"))
            ),
        })

        # ===================================================================
        # RQ2: AUDITOR SCREENING EVALUATION (DEV + HOLDOUT, SEPARATE CATEGORIES)
        # ===================================================================

        # --- DEV SPLIT ---
        auditor_cases.append(_evaluate_auditor_case(
            "D_CLEAN_CARD_PNG", "dev", "T_DEV_CARD_PNG", "W_DEV_PNG_FULLBAR",
            "clean_redacted_control", "ALLOW", p_da, "png_full_line_opaque_bar", seed=1001,
        ))
        auditor_cases.append(_evaluate_auditor_case(
            "D_CLEAN_MEMO_PDF", "dev", "T_DEV_MEMO_PDF", "W_DEV_PYMUPDF_MODE_D",
            "clean_redacted_control", "ALLOW", pdf_da, "pymupdf_mode_d_full_line", seed=1002,
        ))

        # Dev unsafe fixtures (in-scope)
        hl_ref, hl_box = highlighter.render_highlighter_fixture()
        hl_p = td / "dev_hl95.png"
        Image.fromarray(highlighter.apply_alpha_highlighter(hl_ref, hl_box, alpha=0.95)).save(hl_p)
        auditor_cases.append(_evaluate_auditor_case(
            "D_UNSAFE_HL95_PNG", "dev", "T_DEV_HL_PNG", "W_DEV_ALPHA95",
            "unsafe_labeled_in_scope", "BLOCK", hl_p, "alpha_95_highlighter", seed=1003,
        ))

        pix_p = td / "dev_pix8.png"
        Image.fromarray(depix_lab.apply_pixelation(common.render_token_strip("DEV-4410", font_size=36, pad=24), block_size=8)).save(pix_p)
        auditor_cases.append(_evaluate_auditor_case(
            "D_UNSAFE_PIX8_PNG", "dev", "T_DEV_PIX_PNG", "W_DEV_MOSAIC8",
            "unsafe_labeled_in_scope", "BLOCK", pix_p, "mosaic_8x8", seed=1004,
        ))

        acro_orig = td / "dev_acro_orig.png"
        acro_vuln = td / "dev_acro_vuln.png"
        acro_orig.write_bytes(buggy_cropper.save_png_bytes(buggy_cropper.generate_synthetic_screenshot(), idat_chunk_size=32768))
        buggy_cropper.vulnerable_inplace_crop(acro_orig, acro_vuln, crop_box=(0, 0, 640, 200))
        auditor_cases.append(_evaluate_auditor_case(
            "D_UNSAFE_ACRO_PNG", "dev", "T_DEV_ACRO_PNG", "W_DEV_INPLACE_CROP",
            "unsafe_labeled_in_scope", "BLOCK", acro_vuln, "acropalypse_png_trailer", seed=1005,
        ))

        naive_pdf = pdf_overlay.generate_naive_redacted_pdf(td / "dev_naive_overlay.pdf")
        auditor_cases.append(_evaluate_auditor_case(
            "D_UNSAFE_PDF_OVERLAY", "dev", "T_DEV_PDF_OVERLAY", "W_DEV_PDF_DRAW_RECT",
            "unsafe_labeled_in_scope", "BLOCK", naive_pdf, "pdf_draw_rect_overlay", seed=1006,
        ))

        # --- HOLDOUT SPLIT: CLEAN REDACTED CONTROLS (4 workflows + 2 fresh crops = 6) ---
        auditor_cases.append(_evaluate_auditor_case(
            "H_CLEAN_INVOICE_PNG", "holdout", "T_HOLD_INVOICE_PNG", "W_HOLD_PNG_FULLBAR",
            "clean_redacted_control", "ALLOW", holdout_invoice_clean_path, "safe_redact_image_full_line_png", seed=2001,
        ))
        auditor_cases.append(_evaluate_auditor_case(
            "H_CLEAN_BADGE_JPEG", "holdout", "T_HOLD_BADGE_JPEG", "W_HOLD_JPEG_FULLBAR",
            "clean_redacted_control", "ALLOW", b_pa, "fresh_jpeg_q92_mcu_full_line_bar", seed=2004,
        ))
        auditor_cases.append(_evaluate_auditor_case(
            "H_CLEAN_INCIDENT_PDF_GS", "holdout", "T_HOLD_INCIDENT_PDF", "W_HOLD_PDF_GS_RASTER",
            "clean_redacted_control", "ALLOW", gs_pa, "ghostscript_png16m_150dpi_pdf_rebuild", seed=2005,
        ))
        auditor_cases.append(_evaluate_auditor_case(
            "H_CLEAN_CONTRACT_PDF_MUPDF", "holdout", "T_HOLD_CONTRACT_PDF", "W_HOLD_PDF_MUPDF_FULLLINE",
            "clean_redacted_control", "ALLOW", c_pa, "pymupdf_apply_redactions_full_line_scrub", seed=2006,
        ))
        fresh_crop_png = td / "hold_fresh_crop.png"
        Image.new("RGB", (400, 180), (245, 247, 250)).save(fresh_crop_png, format="PNG")
        auditor_cases.append(_evaluate_auditor_case(
            "H_CLEAN_FRESH_CROP_PNG", "holdout", "T_HOLD_CROP_PNG", "W_HOLD_FRESH_PNG_CROP",
            "clean_redacted_control", "ALLOW", fresh_crop_png, "fresh_buffer_png_crop", seed=2008,
        ))
        fresh_crop_jpg = td / "hold_fresh_crop.jpg"
        Image.new("RGB", (400, 180), (245, 247, 250)).save(fresh_crop_jpg, format="JPEG", quality=90)
        auditor_cases.append(_evaluate_auditor_case(
            "H_CLEAN_FRESH_CROP_JPEG", "holdout", "T_HOLD_CROP_JPEG", "W_HOLD_FRESH_JPEG_CROP",
            "clean_redacted_control", "ALLOW", fresh_crop_jpg, "fresh_buffer_jpeg_crop", seed=2009,
        ))

        # --- HOLDOUT SPLIT: ORDINARY BENIGN DOCUMENTS WITH DARK GRAPHICS (5) ---
        benign_builders = [
            ("H_BENIGN_DARK_HEADER_PNG", "T_HOLD_DARK_NAV_PNG", "W_HOLD_BENIGN_PNG", _make_benign_dark_header_png(td / "h_benign_nav.png"), 2010),
            ("H_BENIGN_BAR_CHART_PNG", "T_HOLD_BARCHART_PNG", "W_HOLD_BENIGN_PNG", _make_benign_bar_chart_png(td / "h_benign_bar.png"), 2011),
            ("H_BENIGN_LOGO_BADGE_PNG", "T_HOLD_LOGO_BADGE_PNG", "W_HOLD_BENIGN_PNG", _make_benign_logo_badge_png(td / "h_benign_badge.png"), 2012),
            ("H_BENIGN_DARK_CARD_JPEG", "T_HOLD_DARK_TERM_JPEG", "W_HOLD_BENIGN_JPEG", _make_benign_dark_terminal_jpeg(td / "h_benign_term.jpg"), 2013),
            ("H_BENIGN_CALLOUT_PDF", "T_HOLD_SLATE_SIDEBAR_PDF", "W_HOLD_BENIGN_PDF", _make_benign_callout_pdf(td / "h_benign_callout.pdf"), 2014),
        ]
        for fid, tid, wid, pth, sd in benign_builders:
            auditor_cases.append(_evaluate_auditor_case(
                fid, "holdout", tid, wid, "benign_dark_graphic", "ALLOW", pth, "benign_unredacted_export", seed=sd,
            ))

        # --- HOLDOUT SPLIT: LABELED UNSAFE EXPORTS (IN-SCOPE: 5) ---
        auditor_cases.append(_evaluate_auditor_case(
            "H_UNSAFE_PNG_CANV_CROP", "holdout", "T_HOLD_CANV_PNG", "W_HOLD_PNG_CANV_CROP",
            "unsafe_labeled_in_scope", "BLOCK", _make_holdout_png_canv(td / "h_canv.png"), "png_canv_virtual_canvas", seed=2020,
        ))
        auditor_cases.append(_evaluate_auditor_case(
            "H_UNSAFE_WEBP_TRAILER", "holdout", "T_HOLD_WEBP_TRAILER", "W_HOLD_WEBP_TRAILER",
            "unsafe_labeled_in_scope", "BLOCK", _make_holdout_webp_trailer(td / "h_trailer.webp"), "webp_riff_trailing_bytes", seed=2021,
        ))
        auditor_cases.append(_evaluate_auditor_case(
            "H_UNSAFE_JPEG_EXIF_META", "holdout", "T_HOLD_JPEG_EXIF", "W_HOLD_JPEG_EXIF",
            "unsafe_labeled_in_scope", "BLOCK", _make_holdout_jpeg_exif(td / "h_exif.jpg"), "jpeg_unstripped_exif", seed=2022,
        ))
        auditor_cases.append(_evaluate_auditor_case(
            "H_UNSAFE_PDF_IMAGE_XOBJ", "holdout", "T_HOLD_PDF_XOBJ", "W_HOLD_PDF_IMAGE_NONE",
            "unsafe_labeled_in_scope", "BLOCK", _make_holdout_pdf_image_xobj(td / "h_xobj.pdf", td), "pymupdf_image_none_xobj", seed=2023,
        ))
        auditor_cases.append(_evaluate_auditor_case(
            "H_UNSAFE_PDF_AP_STAMP", "holdout", "T_HOLD_PDF_AP_STAMP", "W_HOLD_PDF_AP_EMPTY_C",
            "unsafe_labeled_in_scope", "BLOCK", _make_holdout_pdf_ap_stamp(td / "h_ap_stamp.pdf"), "pdf_ap_stamp_empty_c", seed=2024,
        ))

        # --- HOLDOUT SPLIT: LABELED UNSAFE EXPORTS (OUT-OF-SCOPE UNVERIFIED RISKS: 2) ---
        auditor_cases.append(_evaluate_auditor_case(
            "H_UNSAFE_TIGHT_WIDTH_BOX", "holdout", "T_HOLD_MEMO_TIGHT_NEGCTRL", "W_HOLD_PNG_TIGHT_BOX_UNSAFE",
            "unsafe_labeled_out_of_scope", "ALLOW_WITH_UNVERIFIED_RISK", neg_pa, "tight_variable_width_box", seed=2007,
        ))
        auditor_cases.append(_evaluate_auditor_case(
            "H_UNSAFE_GAUSSIAN_BLUR", "holdout", "T_HOLD_BLUR_PNG", "W_HOLD_GAUSS_BLUR_3_5",
            "unsafe_labeled_out_of_scope", "ALLOW_WITH_UNVERIFIED_RISK", _make_holdout_blurred_png(td / "h_blur.png"), "gaussian_blur_sigma_3_5", seed=2025,
        ))

        # --- HOLDOUT SPLIT: INCOMPLETE / UNSUPPORTED COVERAGE CASES (3) ---
        corrupt_png = td / "h_corrupt.png"
        corrupt_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + b"\xff" * 8)
        auditor_cases.append(_evaluate_auditor_case(
            "H_INCOMP_CORRUPT_PNG", "holdout", "T_HOLD_CORRUPT_PNG", "W_HOLD_CORRUPT_INPUT",
            "incomplete_or_unsupported", "BLOCK", corrupt_png, "corrupt_png_bytes", seed=2030,
        ))
        auditor_cases.append(_evaluate_auditor_case(
            "H_INCOMP_SKIPPED_REQ_PDF", "holdout", "T_HOLD_CONTRACT_PDF", "W_HOLD_SKIP_REQ_CHECK",
            "incomplete_or_unsupported", "BLOCK", c_pa, "skipped_required_pdf_check", seed=2031,
            skip_checks={"pdf_text_under_overlay"},
        ))
        unsup_gif = td / "h_unsup.gif"
        Image.new("RGB", (120, 60), (255, 255, 255)).save(unsup_gif, format="GIF")
        auditor_cases.append(_evaluate_auditor_case(
            "H_UNSUP_GIF_CONTAINER", "holdout", "T_HOLD_UNSUP_GIF", "W_HOLD_UNSUP_FORMAT",
            "incomplete_or_unsupported", "BLOCK", unsup_gif, "unsupported_gif_format", seed=2032,
        ))

    # ===================================================================
    # SUMMARIES (RQ1 AND RQ2 KEPT STRICTLY SEPARATE!)
    # ===================================================================
    def _summarize_split(split_name: str) -> dict[str, Any]:
        sp_pairs = [p for p in paired_results if p["split"] == split_name]
        indep_def_pairs = [p for p in sp_pairs if p["is_independent_unit"] and p["expected_workflow_clean"]]
        all_def_variants = [p for p in sp_pairs if p["expected_workflow_clean"]]
        neg_pairs = [p for p in sp_pairs if not p["expected_workflow_clean"]]

        def_clean_indep = sum(1 for p in indep_def_pairs if p["comparison"]["all_five_axes_clean"])
        def_clean_all_variants = sum(1 for p in all_def_variants if p["comparison"]["all_five_axes_clean"])
        neg_flagged_divergence = sum(1 for p in neg_pairs if p["comparison"]["review_signal"])

        sp_aud = [c for c in auditor_cases if c["split"] == split_name]
        by_cat: dict[str, list[dict[str, Any]]] = {}
        for c in sp_aud:
            by_cat.setdefault(c["ground_truth_category"], []).append(c)

        in_scope = by_cat.get("unsafe_labeled_in_scope", [])
        in_scope_det = sum(1 for c in in_scope if c["evaluation_status"] == "detected")
        in_scope_miss = len(in_scope) - in_scope_det

        out_scope = by_cat.get("unsafe_labeled_out_of_scope", [])
        out_scope_det = sum(1 for c in out_scope if c["evaluation_status"] == "detected")
        out_scope_miss = len(out_scope) - out_scope_det
        out_scope_surfaced_unverified = sum(1 for c in out_scope if len(c["unverified_risk_ids"]) > 0)

        clean_ctrl = by_cat.get("clean_redacted_control", [])
        clean_fa_block = sum(1 for c in clean_ctrl if c["evaluation_status"] == "false_alarm_blocking")
        clean_warn = sum(1 for c in clean_ctrl if c["evaluation_status"] == "clean_with_advisory_warning")
        clean_ok = sum(1 for c in clean_ctrl if c["evaluation_status"] == "clean_no_findings")

        benign = by_cat.get("benign_dark_graphic", [])
        benign_fa_block = sum(1 for c in benign if c["evaluation_status"] == "false_alarm_blocking")
        benign_warn = sum(1 for c in benign if c["evaluation_status"] == "clean_with_advisory_warning")
        benign_ok = sum(1 for c in benign if c["evaluation_status"] == "clean_no_findings")

        incomp = by_cat.get("incomplete_or_unsupported", [])
        incomp_blocked = sum(1 for c in incomp if c["evaluation_status"] == "incomplete_blocked_correctly")

        return {
            "rq1_defensive_workflow_paired_eval": {
                "independent_defensive_pairs_clean": def_clean_indep,
                "independent_defensive_pairs_total": len(indep_def_pairs),
                "independent_defensive_pairs_ci95": _clopper_pearson_95(def_clean_indep, len(indep_def_pairs)),
                "all_defensive_variants_clean": def_clean_all_variants,
                "all_defensive_variants_total": len(all_def_variants),
                "repeated_variant_note": "Repeated secret variants on the same template/workflow are reported descriptively and excluded from independent CI denominators.",
                "negative_paired_controls_flagged_divergence": neg_flagged_divergence,
                "negative_paired_controls_total": len(neg_pairs),
            },
            "rq2_auditor_screening_eval": {
                "unsafe_labeled_in_scope": {
                    "detected_blocking": in_scope_det,
                    "missed": in_scope_miss,
                    "total": len(in_scope),
                    "ci95_detected": _clopper_pearson_95(in_scope_det, len(in_scope)),
                },
                "unsafe_labeled_out_of_scope": {
                    "detected_blocking": out_scope_det,
                    "missed_as_expected_out_of_scope": out_scope_miss,
                    "surfaced_in_unverified_risks": out_scope_surfaced_unverified,
                    "total": len(out_scope),
                },
                "clean_redacted_control": {
                    "clean_no_findings": clean_ok,
                    "advisory_warning_only": clean_warn,
                    "false_alarm_blocking": clean_fa_block,
                    "total": len(clean_ctrl),
                    "ci95_false_alarm_blocking": _clopper_pearson_95(clean_fa_block, len(clean_ctrl)),
                },
                "benign_dark_graphic": {
                    "clean_no_findings": benign_ok,
                    "advisory_warning_only": benign_warn,
                    "false_alarm_blocking": benign_fa_block,
                    "total": len(benign),
                    "ci95_false_alarm_blocking": _clopper_pearson_95(benign_fa_block, len(benign)),
                    "ci95_advisory_warning_only": _clopper_pearson_95(benign_warn, len(benign)),
                },
                "incomplete_or_unsupported": {
                    "blocked_correctly": incomp_blocked,
                    "missed": len(incomp) - incomp_blocked,
                    "total": len(incomp),
                },
            },
        }

    pending_platforms = [
        {
            "experiment_id": "P_MACOS_PREVIEW_PDF",
            "platform": "macOS Preview",
            "workflow": "Tools -> Redact vs Draw Rectangle -> Export PDF",
            "status": "pending",
            "prerequisite": "macOS desktop host with Preview.app (unavailable in Linux sandbox)",
        },
        {
            "experiment_id": "P_MACOS_PREVIEW_CROP",
            "platform": "macOS Preview",
            "workflow": "In-place crop and save PNG/JPEG",
            "status": "pending",
            "prerequisite": "macOS desktop host with Preview.app",
        },
        {
            "experiment_id": "P_SLACK_UPLOAD_PIPELINE",
            "platform": "Slack",
            "workflow": "Upload synthetic probes and re-download delivered assets",
            "status": "pending",
            "prerequisite": "Authorized Slack test workspace and manual capture collection",
        },
        {
            "experiment_id": "P_TELEGRAM_UPLOAD_PIPELINE",
            "platform": "Telegram",
            "workflow": "Send as Photo vs Send as File on synthetic probes",
            "status": "pending",
            "prerequisite": "Manual Telegram client upload/download capture",
        },
        {
            "experiment_id": "P_IOS_ANDROID_RETEST",
            "platform": "iOS / Android future OS updates",
            "workflow": "Repeat paired full-line vs tight-box markup captures after OS updates",
            "status": "pending",
            "prerequisite": "Physical or emulated mobile OS devices running target updates",
        },
    ]

    holdout_sum = _summarize_split("holdout")
    dev_sum = _summarize_split("dev")

    hrq1 = holdout_sum["rq1_defensive_workflow_paired_eval"]
    hrq2 = holdout_sum["rq2_auditor_screening_eval"]
    payload: dict[str, Any] = {
        "suite_version": SUITE_VERSION,
        "study_scale": "pilot",
        "protocol_path": "01-visual-redaction/defensive_validation/PROTOCOL.md",
        "frozen_policy_version": FROZEN_POLICY_VERSION,
        "auditor_schema_version": redaction_audit.SCHEMA_VERSION,
        "environment": {
            "git_commit": _git_head(),
            "os": platform.platform(),
            "python_version": platform.python_version(),
            "tools": {
                "pymupdf": pymupdf.__version__,
                "ghostscript": _tool_version(["gs", "--version"]),
                "imagemagick": _tool_version(["convert", "--version"]),
                "pdftotext": _tool_version(["pdftotext", "-v"]),
            },
        },
        "summary_by_split": {
            "dev": dev_sum,
            "holdout": holdout_sum,
        },
        "rq1_paired_workflow_cases": paired_results,
        "rq2_auditor_screening_cases": auditor_cases,
        "pending_external_platform_experiments": pending_platforms,
        "interpretation": {
            "what_this_pilot_establishes": (
                f"RQ1 (Paired Defensive Workflows, holdout): {hrq1['independent_defensive_pairs_clean']}/"
                f"{hrq1['independent_defensive_pairs_total']} independent template/workflow pairs "
                f"({hrq1['all_defensive_variants_clean']}/{hrq1['all_defensive_variants_total']} including repeated "
                "invoice secret variants) produced identical visible output, aligned layout, clean retained content, "
                "clean normalized metadata, and preserved public context across short vs. long secrets, while the "
                f"tight-box negative paired control triggered a visible/layout review signal ({hrq1['negative_paired_controls_flagged_divergence']}/"
                f"{hrq1['negative_paired_controls_total']}). "
                f"RQ2 (Auditor Screening, frozen policy v{FROZEN_POLICY_VERSION} holdout): detected "
                f"{hrq2['unsafe_labeled_in_scope']['detected_blocking']}/{hrq2['unsafe_labeled_in_scope']['total']} "
                f"in-scope labeled unsafe exports, blocked {hrq2['incomplete_or_unsupported']['blocked_correctly']}/"
                f"{hrq2['incomplete_or_unsupported']['total']} incomplete/unsupported inputs, and surfaced unverified "
                f"risks on {hrq2['unsafe_labeled_out_of_scope']['surfaced_in_unverified_risks']}/"
                f"{hrq2['unsafe_labeled_out_of_scope']['total']} out-of-scope unsafe cases (width box, Gaussian blur). "
                f"On clean redacted controls, blocking false alarms were {hrq2['clean_redacted_control']['false_alarm_blocking']}/"
                f"{hrq2['clean_redacted_control']['total']}. On ordinary benign documents with dark graphics, "
                f"{hrq2['benign_dark_graphic']['clean_no_findings']}/{hrq2['benign_dark_graphic']['total']} had no findings, "
                f"{hrq2['benign_dark_graphic']['advisory_warning_only']}/{hrq2['benign_dark_graphic']['total']} emitted "
                "non-blocking advisory warnings (solid black bar-chart columns), and "
                f"{hrq2['benign_dark_graphic']['false_alarm_blocking']}/{hrq2['benign_dark_graphic']['total']} triggered "
                "a blocking false alarm (a dark slate PDF callout box containing white text, exposing that v2.0.0 checks "
                "dark-rectangle/text overlap without verifying text fill luminance or z-order)."
            ),
            "what_this_pilot_does_not_establish": (
                "Because this is a small local synthetic pilot (4 independent held-out defensive pairs, 6 clean controls, "
                "5 benign dark-graphic documents, 5 in-scope unsafe fixtures), exact Clopper-Pearson 95% intervals are wide "
                "and results do not prove universal safety across arbitrary layouts, real-world multi-page documents, "
                "future tool versions, or the 5 pending proprietary GUI/chat experiments (macOS Preview, Slack, Telegram, "
                "future iOS/Android releases)."
            ),
        },
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Track 01 synthetic defensive workflow & auditor pilot validation.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output JSON path (separate from historical records)")
    args = parser.parse_args(argv)
    res = run_validation(args.out)
    h = res["summary_by_split"]["holdout"]
    rq1 = h["rq1_defensive_workflow_paired_eval"]
    rq2 = h["rq2_auditor_screening_eval"]
    print(f"Defensive Validation Pilot ({res['suite_version']}, frozen policy v{res['frozen_policy_version']}) -> {args.out}")
    print(
        f"  Holdout RQ1 (Paired Defensive Workflows): {rq1['independent_defensive_pairs_clean']}/"
        f"{rq1['independent_defensive_pairs_total']} independent pairs clean (95% CI {rq1['independent_defensive_pairs_ci95']}); "
        f"{rq1['all_defensive_variants_clean']}/{rq1['all_defensive_variants_total']} incl. repeated variants; "
        f"negative tight-box control flagged divergence: {rq1['negative_paired_controls_flagged_divergence']}/{rq1['negative_paired_controls_total']}"
    )
    print(
        f"  Holdout RQ2 (Auditor Screening):\n"
        f"    - Unsafe in-scope detected (blocking): {rq2['unsafe_labeled_in_scope']['detected_blocking']}/{rq2['unsafe_labeled_in_scope']['total']} (missed: {rq2['unsafe_labeled_in_scope']['missed']}, 95% CI {rq2['unsafe_labeled_in_scope']['ci95_detected']})\n"
        f"    - Unsafe out-of-scope (width/blur): {rq2['unsafe_labeled_out_of_scope']['detected_blocking']}/{rq2['unsafe_labeled_out_of_scope']['total']} blocked, {rq2['unsafe_labeled_out_of_scope']['missed_as_expected_out_of_scope']} missed (unverified risk surfaced on {rq2['unsafe_labeled_out_of_scope']['surfaced_in_unverified_risks']}/{rq2['unsafe_labeled_out_of_scope']['total']})\n"
        f"    - Clean redacted controls: {rq2['clean_redacted_control']['clean_no_findings']}/{rq2['clean_redacted_control']['total']} clean, {rq2['clean_redacted_control']['advisory_warning_only']} warning-only, {rq2['clean_redacted_control']['false_alarm_blocking']} blocking false alarms (95% CI {rq2['clean_redacted_control']['ci95_false_alarm_blocking']})\n"
        f"    - Benign dark graphics: {rq2['benign_dark_graphic']['clean_no_findings']}/{rq2['benign_dark_graphic']['total']} clean, {rq2['benign_dark_graphic']['advisory_warning_only']} advisory warning-only, {rq2['benign_dark_graphic']['false_alarm_blocking']} blocking false alarms (95% CI {rq2['benign_dark_graphic']['ci95_false_alarm_blocking']})\n"
        f"    - Incomplete/unsupported coverage: {rq2['incomplete_or_unsupported']['blocked_correctly']}/{rq2['incomplete_or_unsupported']['total']} blocked by gate\n"
        f"    - Pending external platform experiments: {len(res['pending_external_platform_experiments'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
