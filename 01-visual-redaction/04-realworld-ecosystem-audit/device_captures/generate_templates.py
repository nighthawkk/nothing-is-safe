"""Generate deterministic synthetic templates for optional proprietary device/platform capture testing."""

from __future__ import annotations

import io
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = DIR / "templates"
TRACK_DIR = DIR.parents[1]

for sub in ("01-blur-pixelation-swirl", "02-blackbox-pdf-highlighter", "03-acropalypse-png-crop"):
    p = str(TRACK_DIR / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import buggy_cropper  # type: ignore[import-not-found]
import common  # type: ignore[import-not-found]
import depix_lab  # type: ignore[import-not-found]
import highlighter  # type: ignore[import-not-found]

SANS_FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
SANS_BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
MONO_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def _build_highlighter_probe(out_path: Path) -> Path:
    w, h = 760, 260
    im = Image.new("RGB", (w, h), (248, 250, 252))
    d = ImageDraw.Draw(im)
    hdr = ImageFont.truetype(SANS_BOLD, 18)
    lbl = ImageFont.truetype(SANS_FONT, 15)
    mono = ImageFont.truetype(MONO_FONT, 24)

    d.rectangle((0, 0, w, 44), fill=(226, 232, 240))
    d.text((20, 12), "SYNTHETIC MESSAGING PROBE: ALPHA HIGHLIGHTER (95% & 98%)", font=hdr, fill=(90, 102, 120))

    # Side-by-side layout keeps column runs disjoint for automatic dark-box detection
    box1 = (24, 96, 364, 176)
    box2 = (396, 96, 736, 176)
    d.text((24, 66), "Band 1: 95% Black Marker (Delta=12)", font=lbl, fill=(90, 102, 120))
    d.text((396, 66), "Band 2: 98% Black Marker (Delta=5)", font=lbl, fill=(90, 102, 120))

    for box, bg, txt in ((box1, (248, 248, 248), "SYNTH-HL95-4821"), (box2, (255, 255, 255), "SYNTH-HL98-7390")):
        d.rectangle(box, fill=bg, outline=bg)
        tw = d.textlength(txt, font=mono)
        tx = box[0] + int(((box[2] - box[0]) - tw) / 2)
        ty = box[1] + 26
        d.text((tx, ty), txt, font=mono, fill=(0, 0, 0))

    d.text((24, 208), "Upload to Discord / WhatsApp / Telegram / Slack without cropping, then re-download.", font=lbl, fill=(90, 102, 120))

    arr = np.asarray(im, dtype=np.uint8)
    arr = highlighter.apply_alpha_highlighter(arr, box1, alpha=0.95)
    arr = highlighter.apply_alpha_highlighter(arr, box2, alpha=0.98)
    Image.fromarray(arr).save(out_path, format="PNG")
    return out_path


def _build_pixelated_probe(out_path: Path) -> Path:
    tok = "K7M4-P9R2"
    strip = common.render_token_strip(tok, font_size=36, pad=24)
    h, w = strip.shape[:2]
    b = 8
    w_pad = ((w + b - 1) // b) * b
    h_pad = ((h + b - 1) // b) * b
    canvas_arr = np.full((h_pad, w_pad, 3), 255, dtype=np.uint8)
    canvas_arr[:h, :w] = strip
    pix = depix_lab.apply_pixelation(canvas_arr, block_size=b, offset_x=0, offset_y=0)
    Image.fromarray(pix).save(out_path, format="PNG")
    return out_path


def _build_acropalypse_probe(out_path: Path) -> Path:
    orig_im = buggy_cropper.generate_synthetic_screenshot(secret_code="CROP-TOKEN-5519-Z3", width=640, height=480)
    raw_png = buggy_cropper.save_png_bytes(orig_im, idat_chunk_size=32768)
    with tempfile.TemporaryDirectory() as td:
        orig_tmp = Path(td) / "orig.png"
        orig_tmp.write_bytes(raw_png)
        buggy_cropper.vulnerable_inplace_crop(orig_tmp, out_path, crop_box=(0, 0, 640, 168))
    return out_path


def _build_exif_thumb_probe(out_path: Path) -> Path:
    w, h = 640, 480
    full = Image.new("RGB", (w, h), (248, 250, 252))
    d = ImageDraw.Draw(full)
    hdr = ImageFont.truetype(SANS_BOLD, 24)
    mono = ImageFont.truetype(MONO_FONT, 34)
    d.rectangle((0, 0, w, 64), fill=(30, 58, 138))
    d.text((24, 18), "PUBLIC HEADER ONLY (BOTTOM CROPPED)", font=hdr, fill=(248, 250, 252))
    d.text((24, 108), "Public Calibration Card Top Half", font=hdr, fill=(51, 65, 85))
    d.rectangle((24, 240, w - 24, 456), fill=(15, 23, 42), outline=(234, 179, 8), width=4)
    d.text((48, 268), "CROPPED PRIVATE REGION", font=hdr, fill=(250, 204, 21))
    d.text((48, 336), "EXIF-SECRET-9182", font=mono, fill=(248, 250, 252))

    top_crop = full.crop((0, 0, w, 220))
    top_crop.save(out_path, format="JPEG", quality=92)

    with tempfile.TemporaryDirectory() as td:
        thumb_path = Path(td) / "thumb.jpg"
        full.resize((160, 120), Image.Resampling.LANCZOS).save(thumb_path, format="JPEG", quality=85)
        subprocess.check_call(
            [
                "exiftool",
                "-overwrite_original",
                "-q",
                "-Artist=Synthetic Capture",
                "-Software=Calibration Probe",
                "-UserComment=SYNTH-EXIF-COMMENT-4092",
                f"-ThumbnailImage<={thumb_path}",
                str(out_path),
            ]
        )
    return out_path


def generate_templates(out_dir: Path = TEMPLATES_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / "template_secret_card.png"
    pdf_path = out_dir / "template_secret_memo.pdf"

    # 1. PNG template combining monospace token, proportional identity string, and textured bottom crop target
    w, h = 760, 420
    im = Image.new("RGB", (w, h), (248, 250, 252))
    d = ImageDraw.Draw(im)
    hdr = ImageFont.truetype(SANS_BOLD, 20)
    body = ImageFont.truetype(SANS_FONT, 18)
    mono = ImageFont.truetype(MONO_FONT, 30)

    d.rectangle((0, 0, w, 52), fill=(20, 30, 48))
    d.text((20, 14), "SYNTHETIC REDACTION CAPTURE TEMPLATE", font=hdr, fill=(241, 245, 249))
    d.text((24, 78), "Public Header: Synthetic Non-Sensitive Calibration Fixture", font=body, fill=(51, 65, 85))

    d.rectangle((20, 120, w - 20, 210), fill=(255, 255, 255), outline=(203, 213, 225), width=1)
    d.text((34, 134), "API Token (redact/blur/pixelate/highlight below):", font=body, fill=(71, 85, 105))
    d.text((34, 166), "SYNTH-KEY-8492-A7", font=mono, fill=(15, 23, 42))

    d.rectangle((20, 228, w - 20, 290), fill=(255, 255, 255), outline=(203, 213, 225), width=1)
    d.text((34, 248), "Disbursement approved for Ananya Verma under audit ref #4092.", font=body, fill=(15, 23, 42))

    d.rectangle((20, 308, w - 20, 396), fill=(18, 24, 38), outline=(71, 85, 105), width=2)
    d.text((36, 322), "CROP TEST ZONE (Crop above Y=300 in OS editor)", font=body, fill=(250, 204, 21))
    d.text((36, 350), "CROP-TOKEN-5519-Z3", font=mono, fill=(248, 250, 252))
    im.save(png_path, format="PNG")

    # 2. PDF template for testing macOS Preview / Acrobat / iOS Markup redaction exports
    c = canvas.Canvas(str(pdf_path), pagesize=letter)
    pw, ph = letter
    c.setFont("Helvetica-Bold", 15)
    c.drawString(72, ph - 72, "SYNTHETIC PDF REDACTION CAPTURE TEMPLATE")
    c.setFont("Helvetica", 11)
    c.drawString(72, ph - 96, "All tokens and identities are local synthetic calibration strings.")
    c.line(72, ph - 108, pw - 72, ph - 108)

    c.setFont("Helvetica-Bold", 11)
    c.drawString(72, ph - 148, "Synthetic Authorization Token:")
    c.setFont("Courier-Bold", 12)
    c.drawString(250, ph - 148, "SYNTH-TOK-7741-B9E2")

    c.setFont("Helvetica-Bold", 11)
    c.drawString(72, ph - 182, "Synthetic Reviewer Contact:")
    c.setFont("Courier-Bold", 12)
    c.drawString(250, ph - 182, "maya.patel@acme-synth.example")

    c.setFont("Helvetica", 11)
    c.drawString(72, ph - 216, "Disbursement approved for Ananya Verma under audit ref #4092.")
    c.save()

    # 3. Four pre-baked chat/platform upload probes
    hl_probe = _build_highlighter_probe(out_dir / "probe_chat_highlighter.png")
    pix_probe = _build_pixelated_probe(out_dir / "probe_chat_pixelated_8px.png")
    acro_probe = _build_acropalypse_probe(out_dir / "probe_chat_acropalypse.png")
    exif_probe = _build_exif_thumb_probe(out_dir / "probe_chat_exif_thumb.jpg")

    return [png_path, pdf_path, hl_probe, pix_probe, acro_probe, exif_probe]


if __name__ == "__main__":
    paths = generate_templates()
    print("Generated templates and probes:")
    for p in paths:
        print(f"  {p} ({p.stat().st_size:,} bytes)")
