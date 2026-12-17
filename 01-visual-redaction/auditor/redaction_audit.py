"""Unified pre-publication redaction & container safety auditor for PNG, JPEG, WebP, and PDF files."""

from __future__ import annotations

import argparse
import importlib.util
import io
import json
import logging
import re
import struct
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from pypdf import PdfReader

logging.getLogger("pypdf").setLevel(logging.ERROR)

try:
    import pymupdf  # type: ignore[import-untyped]
    pymupdf.TOOLS.mupdf_display_errors(False)
except Exception:  # pragma: no cover
    pymupdf = None  # type: ignore[assignment]

PNG_SIG = b"\x89PNG\r\n\x1a\n"
SCRIPT_DIR = Path(__file__).resolve().parent
TRACK_DIR = SCRIPT_DIR.parent


def _load_module(name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(name, str(file_path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {file_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _audit_png_bytes(raw: bytes) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    pos = 8
    iend_end = None
    metadata_chunks: list[str] = []

    while pos + 12 <= len(raw):
        clen = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8].decode("latin1", errors="replace")
        chunk_end = pos + 12 + clen
        if chunk_end > len(raw):
            break
        if ctype in ("tEXt", "iTXt", "zTXt", "eXIf"):
            metadata_chunks.append(ctype)
        if ctype == "oFFs" and clen >= 9:
            ox, oy, unit = struct.unpack(">iiB", raw[pos + 8 : pos + 17])
            if ox != 0 or oy != 0:
                findings.append(
                    {
                        "severity": "MEDIUM",
                        "code": "PNG_OFFS_CROP_OFFSET",
                        "detail": (
                            f"PNG oFFs chunk retains virtual-canvas crop offset "
                            f"({ox}, {oy}, unit={unit})."
                        ),
                        "offset_x": ox,
                        "offset_y": oy,
                        "unit": unit,
                    }
                )
        if ctype == "caNv" and clen >= 16:
            cw, ch, ox, oy = struct.unpack(">IIII", raw[pos + 8 : pos + 24])
            if ox != 0 or oy != 0 or cw != 0 or ch != 0:
                findings.append(
                    {
                        "severity": "MEDIUM",
                        "code": "PNG_OFFS_CROP_OFFSET",
                        "detail": (
                            f"PNG caNv chunk retains virtual-canvas crop geometry "
                            f"({cw}x{ch}+{ox}+{oy})."
                        ),
                        "canvas_width": cw,
                        "canvas_height": ch,
                        "offset_x": ox,
                        "offset_y": oy,
                    }
                )
        if ctype == "IEND":
            iend_end = chunk_end
            break
        pos = chunk_end

    if iend_end is None:
        findings.append({"severity": "HIGH", "code": "PNG_TRUNCATED", "detail": "Missing IEND chunk."})
        return findings

    trailing = len(raw) - iend_end
    if trailing > 0:
        findings.append(
            {
                "severity": "CRITICAL",
                "code": "ACROPALYPSE_TRAILING_BYTES",
                "detail": f"Found {trailing} trailing bytes after IEND (CVE-2023-21036 pattern).",
                "trailing_bytes": trailing,
            }
        )

    if metadata_chunks:
        findings.append(
            {
                "severity": "LOW",
                "code": "PNG_METADATA_PRESENT",
                "detail": f"Found unstripped PNG metadata chunks: {', '.join(sorted(set(metadata_chunks)))}.",
                "chunks": metadata_chunks,
            }
        )
    return findings


def _audit_jpeg_bytes(raw: bytes) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    eoi = raw.rfind(b"\xff\xd9")
    if eoi != -1:
        trailing = len(raw) - (eoi + 2)
        if trailing > 0:
            findings.append(
                {
                    "severity": "CRITICAL",
                    "code": "JPEG_TRAILING_BYTES",
                    "detail": f"Found {trailing} trailing bytes after JPEG EOI marker (0xFFD9).",
                    "trailing_bytes": trailing,
                }
            )
    if b"Exif\x00\x00" in raw[:65536]:
        findings.append(
            {
                "severity": "MEDIUM",
                "code": "JPEG_EXIF_PRESENT",
                "detail": "EXIF APP1 metadata present (may contain embedded uncropped thumbnail or device tags).",
            }
        )
    return findings


def _audit_webp_bytes(raw: bytes) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if len(raw) < 12 or raw[:4] != b"RIFF" or raw[8:12] != b"WEBP":
        return findings
    riff_size = struct.unpack("<I", raw[4:8])[0]
    declared_end = 8 + riff_size
    if len(raw) > declared_end + 1:
        trailing = len(raw) - declared_end
        findings.append(
            {
                "severity": "CRITICAL",
                "code": "WEBP_TRAILING_BYTES",
                "detail": f"Found {trailing} trailing bytes beyond declared RIFF/WEBP container size.",
                "trailing_bytes": trailing,
            }
        )

    pos = 12
    meta_chunks: list[str] = []
    limit = min(len(raw), declared_end)
    while pos + 8 <= limit:
        fourcc = raw[pos : pos + 4].decode("latin1", errors="replace")
        clen = struct.unpack("<I", raw[pos + 4 : pos + 8])[0]
        if fourcc in ("EXIF", "XMP "):
            meta_chunks.append(fourcc.strip())
        step = 8 + clen + (clen & 1)
        if step <= 8 or pos + step > len(raw):
            break
        pos += step

    if meta_chunks:
        findings.append(
            {
                "severity": "LOW",
                "code": "WEBP_METADATA_PRESENT",
                "detail": f"Found unstripped WebP metadata chunks: {', '.join(sorted(set(meta_chunks)))}.",
                "chunks": meta_chunks,
            }
        )
    return findings


def _extract_pdf_tokens(pdf_bytes: bytes) -> set[str]:
    text_parts: list[str] = []
    if pymupdf is not None:
        try:
            with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
                for page in doc:
                    text_parts.append(page.get_text("text"))
        except Exception:
            text_parts = []
    if not text_parts:
        try:
            reader = PdfReader(io.BytesIO(pdf_bytes))
            for page in reader.pages:
                text_parts.append(page.extract_text() or "")
        except Exception:
            return set()
    joined = "\n".join(text_parts)
    return set(re.findall(r"[A-Za-z0-9][A-Za-z0-9@._:-]{2,}", joined))


def _audit_pdf_incremental_revisions(raw: bytes) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    eof_ends: list[int] = []
    idx = 0
    while True:
        pos = raw.find(b"%%EOF", idx)
        if pos == -1:
            break
        end = pos + 5
        while end < len(raw) and raw[end : end + 1] in (b"\r", b"\n"):
            end += 1
        eof_ends.append(end)
        idx = pos + 5

    prior_ends = eof_ends[1:-1] if b"/Linearized" in raw[:1024] else eof_ends[:-1]
    if not prior_ends:
        return findings

    latest_tokens = _extract_pdf_tokens(raw[: eof_ends[-1]])
    leaked: set[str] = set()
    for end in prior_ends:
        prev_tokens = _extract_pdf_tokens(raw[:end])
        leaked.update(prev_tokens - latest_tokens)

    if leaked:
        leaked_sorted = sorted(leaked)
        findings.append(
            {
                "severity": "CRITICAL",
                "code": "PDF_INCREMENTAL_REVISION_LEAK",
                "detail": (
                    f"PDF contains {len(eof_ends)} incremental revisions; "
                    f"prior revision(s) retain {len(leaked_sorted)} removed token(s)."
                ),
                "revision_count": len(eof_ends),
                "leaked_tokens": leaked_sorted[:25],
            }
        )
    return findings


def _audit_pdf_embedded_images_and_metadata(pdf_path: Path) -> list[dict[str, Any]]:
    if pymupdf is None:
        return []
    findings: list[dict[str, Any]] = []
    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception:
        return findings

    try:
        meta = doc.metadata or {}
        populated = [
            k
            for k in ("author", "creator", "title", "subject", "keywords")
            if isinstance(meta.get(k), str) and meta[k].strip()
        ]
        try:
            has_xmp = bool(doc.get_xml_metadata().strip())
        except Exception:
            has_xmp = False
        if has_xmp:
            populated.append("XMP")
        if populated:
            findings.append(
                {
                    "severity": "LOW",
                    "code": "PDF_METADATA_PRESENT",
                    "detail": f"Unstripped PDF metadata fields present: {', '.join(populated)}.",
                    "fields": populated,
                }
            )

        for page_idx, page in enumerate(doc):
            dark_rects: list[Any] = []
            for d in page.get_drawings():
                fill = d.get("fill")
                rect = d.get("rect")
                if fill is not None and rect is not None and len(fill) >= 3:
                    lum = 0.299 * float(fill[0]) + 0.587 * float(fill[1]) + 0.114 * float(fill[2])
                    if lum < 0.20 and rect.width >= 16.0 and rect.height >= 8.0:
                        dark_rects.append(rect)
            for annot in page.annots() or []:
                colors = annot.colors or {}
                fill = colors.get("fill") or colors.get("stroke")
                rect = annot.rect
                if rect.width < 16.0 or rect.height < 8.0:
                    continue
                is_dark = False
                if fill and len(fill) >= 3:
                    lum = 0.299 * float(fill[0]) + 0.587 * float(fill[1]) + 0.114 * float(fill[2])
                    is_dark = lum < 0.25
                elif _annot_has_dark_appearance(annot):
                    is_dark = True
                if is_dark:
                    dark_rects.append(rect)

            if not dark_rects:
                continue

            for info in page.get_image_info(xrefs=True):
                xref = int(info.get("xref", 0))
                if xref <= 0:
                    continue
                img_rect = pymupdf.Rect(info["bbox"])
                if img_rect.width <= 0 or img_rect.height <= 0:
                    continue
                for drect in dark_rects:
                    overlap = img_rect & drect
                    if overlap.is_empty or overlap.width < 12.0 or overlap.height < 8.0:
                        continue
                    try:
                        img_dict = doc.extract_image(xref)
                        with Image.open(io.BytesIO(img_dict["image"])) as im:
                            arr = np.asarray(im.convert("RGB"), dtype=np.float64)
                    except Exception:
                        continue
                    ih, iw = arr.shape[:2]
                    px0 = max(0, min(iw - 1, int(np.floor(((overlap.x0 - img_rect.x0) / img_rect.width) * iw))))
                    px1 = max(px0 + 1, min(iw, int(np.ceil(((overlap.x1 - img_rect.x0) / img_rect.width) * iw))))
                    py0 = max(0, min(ih - 1, int(np.floor(((overlap.y0 - img_rect.y0) / img_rect.height) * ih))))
                    py1 = max(py0 + 1, min(ih, int(np.ceil(((overlap.y1 - img_rect.y0) / img_rect.height) * ih))))
                    if px1 - px0 >= 8 and py1 - py0 >= 8:
                        px0 += 1
                        px1 -= 1
                        py0 += 1
                        py1 -= 1
                    sub = arr[py0:py1, px0:px1]
                    if sub.size == 0:
                        continue
                    delta = float(np.max(sub.max(axis=(0, 1)) - sub.min(axis=(0, 1))))
                    gray_sub = 0.299 * sub[:, :, 0] + 0.587 * sub[:, :, 1] + 0.114 * sub[:, :, 2]
                    if delta > 8.0 and float(np.std(gray_sub)) > 1.5:
                        findings.append(
                            {
                                "severity": "HIGH",
                                "code": "PDF_EMBEDDED_IMAGE_UNDER_OVERLAY",
                                "detail": (
                                    f"Page {page_idx + 1} dark rectangle covers unexcised embedded "
                                    f"image XObject (xref={xref}, contrast delta={int(round(delta))})."
                                ),
                                "page": page_idx,
                                "xref": xref,
                                "bbox": [round(float(v), 2) for v in (overlap.x0, overlap.y0, overlap.x1, overlap.y1)],
                                "delta_levels": int(round(delta)),
                            }
                        )
                        break
    finally:
        doc.close()
    return findings


def _audit_image_pixels(img_arr: np.ndarray) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    f = img_arr.astype(np.float64)
    gray = 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2] if f.ndim == 3 else f
    h, w = gray.shape

    # 1. Check for translucent alpha-highlighter boxes (dark region with residual contrast delta > 0)
    dark_mask = gray < 85.0
    col_dark = np.sum(dark_mask, axis=0)
    dark_cols = np.where(col_dark >= 14)[0]
    if len(dark_cols) >= 24:
        # Split contiguous column runs
        splits = np.where(np.diff(dark_cols) > 3)[0] + 1
        runs = np.split(dark_cols, splits)
        for run in runs:
            if len(run) < 24:
                continue
            bx0, bx1 = int(run[0]), int(run[-1]) + 1
            rows = np.where(np.mean(dark_mask[:, bx0:bx1], axis=1) > 0.7)[0]
            if len(rows) < 12:
                continue
            by0, by1 = int(rows[0]), int(rows[-1]) + 1
            roi = f[by0:by1, bx0:bx1]
            delta = float(np.max(roi.max(axis=(0, 1)) - roi.min(axis=(0, 1)))) if f.ndim == 3 else float(roi.max() - roi.min())
            if 0.5 < delta <= 80.0:
                findings.append(
                    {
                        "severity": "HIGH",
                        "code": "ALPHA_HIGHLIGHTER_LEAK",
                        "detail": f"Dark mask box [{bx0},{by0},{bx1},{by1}] retains {int(round(delta))} 8-bit contrast levels.",
                        "bbox": [bx0, by0, bx1, by1],
                        "delta_levels": int(round(delta)),
                    }
                )
            elif delta <= 0.5:
                # Perfectly flat solid box; still warn if narrow/tight width might leak length!
                box_w = bx1 - bx0
                if box_w < int(w * 0.45):
                    findings.append(
                        {
                            "severity": "INFO",
                            "code": "VARIABLE_WIDTH_MASK_BOX",
                            "detail": (
                                f"Opaque solid box [{bx0},{by0},{bx1},{by1}] (width={box_w}px) has no residual ink, "
                                "but variable width may leak string length under proportional fonts."
                            ),
                            "bbox": [bx0, by0, bx1, by1],
                            "box_width_px": box_w,
                        }
                    )

    # 2. Check for mosaic pixelation periodicity (zero-gradient interior across periodic block size b in 4..18)
    if h >= 32 and w >= 32:
        col_jumps = np.mean(np.abs(np.diff(gray, axis=1)), axis=0)
        row_jumps = np.mean(np.abs(np.diff(gray, axis=0)), axis=1)
        tot_c = float(np.sum(col_jumps))
        tot_r = float(np.sum(row_jumps))
        if tot_c > 1.0 and tot_r > 1.0:
            for b in range(18, 3, -1):
                c_hit = False
                for ox in range(b):
                    mask_c = ((np.arange(len(col_jumps)) + 1) % b) != ox
                    if float(np.sum(col_jumps[mask_c])) / tot_c < 1e-3:
                        c_hit = True
                        break
                r_hit = False
                for oy in range(b):
                    mask_r = ((np.arange(len(row_jumps)) + 1) % b) != oy
                    if float(np.sum(row_jumps[mask_r])) / tot_r < 1e-3:
                        r_hit = True
                        break
                if c_hit and r_hit:
                    findings.append(
                        {
                            "severity": "HIGH",
                            "code": "MOSAIC_PIXELATION_DETECTED",
                            "detail": f"Deterministic {b}x{b} mosaic grid detected; reversible via block-matching solver.",
                            "block_size": b,
                        }
                    )
                    break

    return findings


def _annot_has_dark_appearance(annot: Any) -> bool:
    """Detect dark strokes inside PDF annotation /AP streams (e.g., iOS Quartz /Stamp PencilKit overlays)."""
    try:
        pix = annot.get_pixmap(dpi=72, alpha=False)
        if pix.width < 8 or pix.height < 4 or pix.n < 3:
            return False
        arr = (
            np.frombuffer(pix.samples, dtype=np.uint8)
            .reshape(pix.height, pix.width, pix.n)[:, :, :3]
            .astype(np.float64)
        )
        lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        return float(np.mean(lum < 80.0)) >= 0.05
    except Exception:
        return False


def _collect_pymupdf_text_overlays(pdf_path: Path) -> list[dict[str, Any]]:
    if pymupdf is None:
        return []
    hits: list[dict[str, Any]] = []
    try:
        with pymupdf.open(str(pdf_path)) as doc:
            for page_idx, page in enumerate(doc):
                dark_rects: list[Any] = []
                for d in page.get_drawings():
                    fill = d.get("fill")
                    rect = d.get("rect")
                    if fill is not None and rect is not None and len(fill) >= 3:
                        lum = 0.299 * float(fill[0]) + 0.587 * float(fill[1]) + 0.114 * float(fill[2])
                        if lum < 0.20 and rect.width >= 14.0 and rect.height >= 7.0:
                            dark_rects.append(rect)
                for annot in page.annots() or []:
                    colors = annot.colors or {}
                    fill = colors.get("fill") or colors.get("stroke")
                    rect = annot.rect
                    if rect.width < 14.0 or rect.height < 7.0:
                        continue
                    is_dark = False
                    if fill and len(fill) >= 3:
                        lum = 0.299 * float(fill[0]) + 0.587 * float(fill[1]) + 0.114 * float(fill[2])
                        is_dark = lum < 0.25
                    elif _annot_has_dark_appearance(annot):
                        is_dark = True
                    if is_dark:
                        dark_rects.append(rect)
                if not dark_rects:
                    continue
                words = page.get_text("words")
                for drect in dark_rects:
                    covered = []
                    for w in words:
                        wrect = pymupdf.Rect(w[:4])
                        if wrect.is_empty:
                            continue
                        inter = wrect & drect
                        if not inter.is_empty and (inter.get_area() / max(wrect.get_area(), 1e-6)) >= 0.45:
                            covered.append(str(w[4]))
                    if covered:
                        hits.append(
                            {
                                "page": page_idx,
                                "box_bbox": [round(float(v), 2) for v in (drect.x0, drect.y0, drect.x1, drect.y1)],
                                "recovered_text": " ".join(covered),
                            }
                        )
    except Exception:
        return []
    return hits


def audit_file(path: Path | str) -> dict[str, Any]:
    """Run all applicable redaction safety checks on a PNG, JPEG, WebP, or PDF file."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {p}")

    ext = p.suffix.lower()
    raw = p.read_bytes()
    findings: list[dict[str, Any]] = []
    file_type = "unknown"

    if raw.startswith(PNG_SIG) or ext == ".png":
        file_type = "png"
        findings.extend(_audit_png_bytes(raw))
        with Image.open(p) as im:
            findings.extend(_audit_image_pixels(np.asarray(im.convert("RGB"), dtype=np.uint8)))
    elif raw.startswith(b"\xff\xd8") or ext in (".jpg", ".jpeg"):
        file_type = "jpeg"
        findings.extend(_audit_jpeg_bytes(raw))
        with Image.open(p) as im:
            findings.extend(_audit_image_pixels(np.asarray(im.convert("RGB"), dtype=np.uint8)))
    elif (len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP") or ext == ".webp":
        file_type = "webp"
        findings.extend(_audit_webp_bytes(raw))
        with Image.open(p) as im:
            findings.extend(_audit_image_pixels(np.asarray(im.convert("RGB"), dtype=np.uint8)))
    elif raw.startswith(b"%PDF") or ext == ".pdf":
        file_type = "pdf"
        if pymupdf is not None:
            overlay_hits = _collect_pymupdf_text_overlays(p)
            recovered_spans = [h["recovered_text"] for h in overlay_hits]
        else:
            pdf_mod = _load_module("pdf_overlay", TRACK_DIR / "02-blackbox-pdf-highlighter" / "pdf_overlay.py")
            pdf_res = pdf_mod.audit_pdf_redaction(p)
            recovered_spans = list(pdf_res.get("recovered_text", []))
            overlay_hits = list(pdf_res.get("findings", []))
        if recovered_spans:
            findings.append(
                {
                    "severity": "CRITICAL",
                    "code": "PDF_TEXT_UNDER_OVERLAY",
                    "detail": f"Recovered {len(recovered_spans)} text span(s) beneath dark PDF rectangles.",
                    "recovered_text": recovered_spans,
                    "overlays": overlay_hits,
                }
            )
        findings.extend(_audit_pdf_incremental_revisions(raw))
        findings.extend(_audit_pdf_embedded_images_and_metadata(p))
    else:
        raise ValueError(f"Unsupported file format: {p}")

    blocking = [f for f in findings if f["severity"] in ("CRITICAL", "HIGH", "MEDIUM")]
    return {
        "file": str(p),
        "file_type": file_type,
        "status": "FAIL" if blocking else "PASS",
        "safe_to_publish": len(blocking) == 0,
        "findings_count": len(findings),
        "findings": findings,
    }


def safe_redact_image(
    in_path: Path | str,
    out_path: Path | str,
    box: tuple[int, int, int, int],
    full_line: bool = True,
    pad_px: int = 8,
) -> dict[str, Any]:
    """Perform provably safe raster redaction: opaque padded full-line mask, strip metadata, clean PNG export."""
    with Image.open(in_path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        x0, y0, x1, y1 = box
        ry0 = max(0, y0 - pad_px)
        ry1 = min(h, y1 + pad_px)
        if full_line:
            rx0, rx1 = 0, w
        else:
            rx0 = max(0, x0 - pad_px)
            rx1 = min(w, x1 + pad_px)

        draw = ImageDraw.Draw(rgb)
        draw.rectangle((rx0, ry0, rx1, ry1), fill=(0, 0, 0))

        # Strip all EXIF/PNG text metadata by exporting a fresh RGB Image with zero pnginfo
        clean_im = Image.fromarray(np.asarray(rgb, dtype=np.uint8), mode="RGB")
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        clean_im.save(out, format="PNG", compress_level=6)

    post_audit = audit_file(out_path)
    return {
        "input": str(in_path),
        "output": str(out_path),
        "redacted_bbox": [rx0, ry0, rx1, ry1],
        "full_line_width_hidden": full_line,
        "post_audit": post_audit,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Defensive Pre-Publication Redaction Auditor (PNG/JPEG/WebP/PDF)")
    parser.add_argument("target", type=Path, help="Input file (.png, .jpg, .webp, .pdf)")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    parser.add_argument(
        "--safe-redact-box",
        type=str,
        default=None,
        help="Optional x0,y0,x1,y1 box to safely redact into --out",
    )
    parser.add_argument("--out", type=Path, default=None, help="Output PNG path when using --safe-redact-box")
    args = parser.parse_args()

    if args.safe_redact_box:
        parts = [int(v.strip()) for v in args.safe_redact_box.split(",")]
        if len(parts) != 4:
            raise SystemExit("--safe-redact-box must be x0,y0,x1,y1")
        out_path = args.out or args.target.with_name(f"{args.target.stem}_safely_redacted.png")
        res = safe_redact_image(args.target, out_path, tuple(parts))  # type: ignore[arg-type]
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"[SAFE REDACT] {res['output']} -> status={res['post_audit']['status']}")
        return

    report = audit_file(args.target)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"[{report['status']}] {report['file']} ({report['file_type']}) | findings={report['findings_count']}")
        for f in report["findings"]:
            print(f"  - [{f['severity']}] {f['code']}: {f['detail']}")
    sys.exit(0 if report["safe_to_publish"] else 1)


if __name__ == "__main__":
    main()
