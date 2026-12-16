"""Generate deterministic synthetic templates for optional proprietary device/platform capture testing."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = DIR / "templates"

SANS_FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
SANS_BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
MONO_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def generate_templates(out_dir: Path = TEMPLATES_DIR) -> tuple[Path, Path]:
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

    return png_path, pdf_path


if __name__ == "__main__":
    png_p, pdf_p = generate_templates()
    print(f"Generated templates:\n  {png_p}\n  {pdf_p}")
