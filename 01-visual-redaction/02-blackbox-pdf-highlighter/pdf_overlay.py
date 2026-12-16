"""Lab 01-02 (Part A): Naive PDF overlay redaction generator and content-stream auditor."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pypdf import PdfReader
from pypdf.generic import ContentStream
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas


def generate_naive_redacted_pdf(
    output_path: Path | str,
    secrets: dict[str, str] | None = None,
) -> Path:
    """Create a synthetic memo PDF with black rectangles drawn over intact text streams."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if secrets is None:
        secrets = {
            "Authorization Token": "SYNTH-TOK-7741-B9E2",
            "Reviewer Contact": "elena.vance@acme-synth.example",
            "Audit Transfer Ref": "TX-90421-DEMO",
        }

    c = canvas.Canvas(str(out), pagesize=letter)
    width, height = letter

    c.setFont("Helvetica-Bold", 16)
    c.drawString(72, height - 72, "SYNTHETIC INTERNAL AUDIT MEMO (NAIVE REDACTION)")
    c.setFont("Helvetica", 11)
    c.drawString(72, height - 96, "Fixture: All names, domains (.example), and tokens are synthetic test values.")
    c.line(72, height - 108, width - 72, height - 108)

    y = height - 150
    redaction_boxes: list[tuple[float, float, float, float]] = []
    for label, val in secrets.items():
        c.setFont("Helvetica-Bold", 11)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(72, y, f"{label}:")

        val_x = 220.0
        c.setFont("Courier-Bold", 11)
        c.drawString(val_x, y, val)
        text_w = c.stringWidth(val, "Courier-Bold", 11)
        # Queue black rectangle covering the text visually without removing it from stream
        redaction_boxes.append((val_x - 3, y - 4, text_w + 8, 16))
        y -= 34

    # Draw opaque black overlays AFTER the text operators (broken redaction!)
    c.setFillColorRGB(0, 0, 0)
    for bx, by, bw, bh in redaction_boxes:
        c.rect(bx, by, bw, bh, stroke=0, fill=1)

    c.save()
    return out


def generate_safe_redacted_pdf(
    output_path: Path | str,
    labels: list[str] | None = None,
) -> Path:
    """Create a synthetic memo PDF where sensitive spans are physically omitted before export."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if labels is None:
        labels = ["Authorization Token", "Reviewer Contact", "Audit Transfer Ref"]

    c = canvas.Canvas(str(out), pagesize=letter)
    width, height = letter

    c.setFont("Helvetica-Bold", 16)
    c.drawString(72, height - 72, "SYNTHETIC INTERNAL AUDIT MEMO (SAFE REDACTION)")
    c.setFont("Helvetica", 11)
    c.drawString(72, height - 96, "Fixture: Sensitive spans stripped prior to PDF generation.")
    c.line(72, height - 108, width - 72, height - 108)

    y = height - 150
    for label in labels:
        c.setFont("Helvetica-Bold", 11)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(72, y, f"{label}:")
        c.setFillColorRGB(0, 0, 0)
        # Uniform fixed-width opaque bar, NO underlying secret text written into PDF stream
        c.rect(217, y - 4, 240, 16, stroke=0, fill=1)
        y -= 34

    c.save()
    return out


def _bbox_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return (ax0 < bx1) and (ax1 > bx0) and (ay0 < by1) and (ay1 > by0)


def audit_pdf_redaction(pdf_path: Path | str) -> dict[str, Any]:
    """Audit a PDF for dark filled rectangles overlapping intact underlying text streams."""
    path = Path(pdf_path)
    reader = PdfReader(str(path))
    findings: list[dict[str, Any]] = []
    dark_boxes: list[dict[str, Any]] = []
    text_spans: list[dict[str, Any]] = []

    for page_idx, page in enumerate(reader.pages):
        # 1. Inspect graphics operators for dark filled rectangles
        cs = ContentStream(page.get_contents(), reader)
        fill_rgb = (0.0, 0.0, 0.0)
        fill_stack: list[tuple[float, float, float]] = []
        pending_rect: tuple[float, float, float, float] | None = None

        for operands, operator in cs.operations:
            op = operator.decode("latin1") if isinstance(operator, bytes) else str(operator)
            if op == "q":
                fill_stack.append(fill_rgb)
            elif op == "Q" and fill_stack:
                fill_rgb = fill_stack.pop()
            elif op == "rg" and len(operands) == 3:
                fill_rgb = tuple(float(v) for v in operands)  # type: ignore[assignment]
            elif op == "g" and len(operands) == 1:
                v = float(operands[0])
                fill_rgb = (v, v, v)
            elif op == "k" and len(operands) == 4:
                c_v, m_v, y_v, k_v = (float(v) for v in operands)
                r = (1.0 - c_v) * (1.0 - k_v)
                g = (1.0 - m_v) * (1.0 - k_v)
                b = (1.0 - y_v) * (1.0 - k_v)
                fill_rgb = (r, g, b)
            elif op == "re" and len(operands) == 4:
                rx, ry, rw, rh = (float(v) for v in operands)
                x0, x1 = min(rx, rx + rw), max(rx, rx + rw)
                y0, y1 = min(ry, ry + rh), max(ry, ry + rh)
                pending_rect = (x0, y0, x1, y1)
            elif op in ("f", "F", "f*", "B", "B*", "b", "b*") and pending_rect is not None:
                lum = 0.299 * fill_rgb[0] + 0.587 * fill_rgb[1] + 0.114 * fill_rgb[2]
                bw = pending_rect[2] - pending_rect[0]
                bh = pending_rect[3] - pending_rect[1]
                # Filter out hairlines/rules; keep text-covering bars
                if lum < 0.20 and bw >= 16.0 and bh >= 8.0:
                    dark_boxes.append({"page": page_idx, "bbox": pending_rect, "luminance": round(lum, 4)})
                pending_rect = None
            elif op in ("n", "S", "s"):
                pending_rect = None

        # 2. Extract positioned text spans via pypdf visitor
        def visitor(text: str, cm: list[float], tm: list[float], font_dict: Any, font_size: float) -> None:
            clean = text.strip()
            if not clean:
                return
            tx = float(tm[4])
            ty = float(tm[5])
            fs = float(font_size) if font_size else 11.0
            approx_w = max(8.0, len(clean) * fs * 0.52)
            tbox = (tx, ty - 2.0, tx + approx_w, ty + fs)
            text_spans.append({"page": page_idx, "text": clean, "bbox": tbox})

        page.extract_text(visitor_text=visitor)

    # 3. Cross-reference dark boxes against text spans on the same page
    recovered_texts: list[str] = []
    for box in dark_boxes:
        overlapped = [
            sp["text"]
            for sp in text_spans
            if sp["page"] == box["page"] and _bbox_overlap(box["bbox"], sp["bbox"])
        ]
        if overlapped:
            joined = " ".join(overlapped)
            recovered_texts.append(joined)
            findings.append(
                {
                    "page": box["page"],
                    "box_bbox": [round(v, 2) for v in box["bbox"]],
                    "recovered_text": joined,
                }
            )

    return {
        "file": str(path),
        "pages": len(reader.pages),
        "dark_redaction_boxes": len(dark_boxes),
        "vulnerable": len(findings) > 0,
        "recovered_text": recovered_texts,
        "findings": findings,
    }
