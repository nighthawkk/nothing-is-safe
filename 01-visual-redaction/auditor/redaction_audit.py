"""Unified pre-publication redaction & container safety auditor for PNG, JPEG, and PDF files."""

from __future__ import annotations

import argparse
import importlib.util
import json
import struct
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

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


def _audit_image_pixels(img_arr: np.ndarray) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    f = img_arr.astype(np.float64)
    gray = 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2] if f.ndim == 3 else f
    h, w = gray.shape

    # 1. Check for translucent alpha-highlighter boxes (dark region with residual contrast delta > 0)
    dark_mask = gray < 70.0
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
            if 0.5 < delta <= 55.0:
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


def audit_file(path: Path | str) -> dict[str, Any]:
    """Run all applicable redaction safety checks on a PNG, JPEG, or PDF file."""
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
    elif raw.startswith(b"%PDF") or ext == ".pdf":
        file_type = "pdf"
        pdf_mod = _load_module("pdf_overlay", TRACK_DIR / "02-blackbox-pdf-highlighter" / "pdf_overlay.py")
        pdf_res = pdf_mod.audit_pdf_redaction(p)
        if pdf_res["vulnerable"]:
            findings.append(
                {
                    "severity": "CRITICAL",
                    "code": "PDF_TEXT_UNDER_OVERLAY",
                    "detail": f"Recovered {len(pdf_res['recovered_text'])} text span(s) beneath dark PDF rectangles.",
                    "recovered_text": pdf_res["recovered_text"],
                    "overlays": pdf_res["findings"],
                }
            )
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
    parser = argparse.ArgumentParser(description="Defensive Pre-Publication Redaction Auditor (PNG/JPEG/PDF)")
    parser.add_argument("target", type=Path, help="Input file (.png, .jpg, .pdf)")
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
