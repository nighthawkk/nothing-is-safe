"""Unified pre-publication redaction and container screening auditor for PNG, JPEG, WebP, and PDF files.

Reporting contract (schema_version "2.0"):
- Separates automated findings from check coverage and policy-gate decisions.
- Never certifies a file as "safe to publish"; absence of automated findings is not a privacy guarantee.
- Records completed, not_applicable, skipped, unsupported, and failed checks with explicit reasons.
- Distinguishes blocking findings (CRITICAL/HIGH/MEDIUM) from non-blocking warnings (LOW/INFO).
- Treats incomplete required coverage as non-successful (exit code 3 or 4) in policy-gate mode.
"""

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
from typing import Any, Iterable

import numpy as np
from PIL import Image, ImageDraw
from pypdf import PdfReader

logging.getLogger("pypdf").setLevel(logging.ERROR)

try:
    from scipy import ndimage  # type: ignore[import-untyped]
except Exception:  # pragma: no cover
    ndimage = None  # type: ignore[assignment]

try:
    import pymupdf  # type: ignore[import-untyped]
    pymupdf.TOOLS.mupdf_display_errors(False)
except Exception:  # pragma: no cover
    pymupdf = None  # type: ignore[assignment]

SCHEMA_VERSION = "2.0"
POLICY_VERSION = "2.1.0"

BLOCKING_SEVERITIES: tuple[str, ...] = ("CRITICAL", "HIGH", "MEDIUM")
WARNING_SEVERITIES: tuple[str, ...] = ("LOW", "INFO")
ALL_SEVERITIES: tuple[str, ...] = BLOCKING_SEVERITIES + WARNING_SEVERITIES

# Documented CLI exit codes for automation (see REPORTING_CONTRACT.md)
EXIT_OK = 0
EXIT_BLOCKED_FINDINGS = 1
EXIT_USAGE_OR_IO_ERROR = 2
EXIT_BLOCKED_INCOMPLETE = 3
EXIT_BLOCKED_FINDINGS_AND_INCOMPLETE = 4

PNG_SIG = b"\x89PNG\r\n\x1a\n"
SCRIPT_DIR = Path(__file__).resolve().parent
TRACK_DIR = SCRIPT_DIR.parent

NON_GUARANTEE_NOTICE = (
    "Automated screening cannot certify publication safety. "
    "Review the redacted area, surrounding layout, and unverified risks before sharing."
)

# Canonical check catalog: every report enumerates all entries so callers can distinguish
# completed checks, not-applicable checks, required checks that did not run, and inherent unknowns.
CHECK_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "id": "png_container_structure",
        "category": "container",
        "applies_to": ("png",),
        "required_when_applicable": True,
        "description": "Checks PNG IEND termination and post-IEND trailing bytes (aCropalypse pattern).",
    },
    {
        "id": "png_crop_offset_metadata",
        "category": "metadata",
        "applies_to": ("png",),
        "required_when_applicable": True,
        "description": "Checks PNG oFFs and caNv chunks for retained virtual-canvas crop geometry.",
    },
    {
        "id": "png_text_exif_metadata",
        "category": "metadata",
        "applies_to": ("png",),
        "required_when_applicable": True,
        "description": "Checks PNG tEXt, iTXt, zTXt, and eXIf metadata chunks.",
    },
    {
        "id": "jpeg_container_structure",
        "category": "container",
        "applies_to": ("jpeg",),
        "required_when_applicable": True,
        "description": "Checks JPEG EOI (0xFFD9) termination and trailing bytes.",
    },
    {
        "id": "jpeg_exif_metadata",
        "category": "metadata",
        "applies_to": ("jpeg",),
        "required_when_applicable": True,
        "description": "Checks for JPEG APP1 EXIF headers that may retain thumbnails or device tags.",
    },
    {
        "id": "webp_container_structure",
        "category": "container",
        "applies_to": ("webp",),
        "required_when_applicable": True,
        "description": "Checks RIFF/WEBP declared payload size and trailing bytes.",
    },
    {
        "id": "webp_metadata",
        "category": "metadata",
        "applies_to": ("webp",),
        "required_when_applicable": True,
        "description": "Checks WebP EXIF and XMP metadata chunks.",
    },
    {
        "id": "raster_translucent_mask",
        "category": "raster_pixels",
        "applies_to": ("png", "jpeg", "webp"),
        "required_when_applicable": True,
        "description": "Screens dark rectangular mask regions for residual low-contrast ink and narrow solid boxes.",
    },
    {
        "id": "raster_mosaic_periodicity",
        "category": "raster_pixels",
        "applies_to": ("png", "jpeg", "webp"),
        "required_when_applicable": True,
        "description": "Screens raster images for deterministic b x b zero-interior-gradient mosaic grids.",
    },
    {
        "id": "pdf_text_under_overlay",
        "category": "pdf_structure",
        "applies_to": ("pdf",),
        "required_when_applicable": True,
        "description": "Checks whether PDF text operators survive beneath dark vector rectangles or colored annotations.",
    },
    {
        "id": "pdf_annotation_appearance_overlay",
        "category": "pdf_structure",
        "applies_to": ("pdf",),
        "required_when_applicable": True,
        "description": "Renders PDF annotation /AP appearance streams to catch dark overlays lacking explicit /C color entries.",
    },
    {
        "id": "pdf_incremental_revisions",
        "category": "pdf_structure",
        "applies_to": ("pdf",),
        "required_when_applicable": True,
        "description": "Compares prior %%EOF incremental PDF revisions against the latest page text.",
    },
    {
        "id": "pdf_embedded_image_under_overlay",
        "category": "pdf_structure",
        "applies_to": ("pdf",),
        "required_when_applicable": True,
        "description": "Checks whether embedded PDF image XObjects retain unexcised content beneath dark overlays.",
    },
    {
        "id": "pdf_metadata_present",
        "category": "metadata",
        "applies_to": ("pdf",),
        "required_when_applicable": True,
        "description": "Checks PDF Info dictionary fields and XMP XML metadata streams.",
    },
    # Inherently unverified / out-of-scope risk classes for file-only automated screening.
    {
        "id": "semantic_width_side_channel",
        "category": "side_channel",
        "applies_to": ("png", "jpeg", "webp", "pdf"),
        "required_when_applicable": False,
        "description": "Proportional-font width and anchor-gap candidate narrowing analysis.",
        "unsupported_reason": (
            "File-only screening cannot determine whether an opaque redaction box leaks secret length "
            "or proportional-font glyph widths without the candidate universe, font metrics, and surrounding context."
        ),
    },
    {
        "id": "visual_edge_and_context_review",
        "category": "visual_review",
        "applies_to": ("png", "jpeg", "webp", "pdf"),
        "required_when_applicable": False,
        "description": "Visual inspection of feathered stroke edges, adjacent labels, reflections, and layout.",
        "unsupported_reason": (
            "Automated checks cannot verify that feathered stroke edges, partial coverage, adjacent captions, "
            "or surrounding layout do not expose sensitive information; manual visual review is required."
        ),
    },
    {
        "id": "blur_and_geometric_warp_inversion",
        "category": "signal_filter",
        "applies_to": ("png", "jpeg", "webp", "pdf"),
        "required_when_applicable": False,
        "description": "Detection of arbitrary Gaussian/IIR blur or geometric warp (swirl) obfuscation.",
        "unsupported_reason": (
            "Automated file-only screening does not reliably detect arbitrary blur or geometric warps "
            "across general images without ground-truth redacted-region masks."
        ),
    },
)

KNOWN_CHECK_IDS: frozenset[str] = frozenset(spec["id"] for spec in CHECK_CATALOG)


def _load_module(name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(name, str(file_path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {file_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse_png_chunks(raw: bytes) -> tuple[list[dict[str, Any]], int | None]:
    chunks: list[dict[str, Any]] = []
    pos = 8
    iend_end = None
    while pos + 12 <= len(raw):
        clen = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8].decode("latin1", errors="replace")
        chunk_end = pos + 12 + clen
        if chunk_end > len(raw):
            break
        chunks.append(
            {
                "type": ctype,
                "length": clen,
                "data": raw[pos + 8 : pos + 8 + clen],
                "end": chunk_end,
            }
        )
        if ctype == "IEND":
            iend_end = chunk_end
            break
        pos = chunk_end
    return chunks, iend_end


def _check_png_container_structure(raw: bytes) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if not raw.startswith(PNG_SIG):
        raise ValueError("Invalid PNG signature.")
    _, iend_end = _parse_png_chunks(raw)
    if iend_end is None:
        findings.append(
            {
                "severity": "HIGH",
                "code": "PNG_TRUNCATED",
                "check_id": "png_container_structure",
                "detail": "Missing IEND chunk.",
            }
        )
        return findings

    trailing = len(raw) - iend_end
    if trailing > 0:
        findings.append(
            {
                "severity": "CRITICAL",
                "code": "ACROPALYPSE_TRAILING_BYTES",
                "check_id": "png_container_structure",
                "detail": f"Found {trailing} trailing bytes after IEND (CVE-2023-21036 pattern).",
                "trailing_bytes": trailing,
            }
        )
    return findings


def _check_png_crop_offset_metadata(raw: bytes) -> list[dict[str, Any]]:
    if not raw.startswith(PNG_SIG):
        raise ValueError("Invalid PNG signature.")
    findings: list[dict[str, Any]] = []
    chunks, _ = _parse_png_chunks(raw)
    for ch in chunks:
        ctype = ch["type"]
        clen = ch["length"]
        data = ch["data"]
        if ctype == "oFFs" and clen >= 9:
            ox, oy, unit = struct.unpack(">iiB", data[:9])
            if ox != 0 or oy != 0:
                findings.append(
                    {
                        "severity": "MEDIUM",
                        "code": "PNG_OFFS_CROP_OFFSET",
                        "check_id": "png_crop_offset_metadata",
                        "detail": (
                            f"PNG oFFs chunk retains virtual-canvas crop offset "
                            f"({ox}, {oy}, unit={unit})."
                        ),
                        "offset_x": ox,
                        "offset_y": oy,
                        "unit": unit,
                    }
                )
        elif ctype == "caNv" and clen >= 16:
            cw, ch_h, ox, oy = struct.unpack(">IIII", data[:16])
            if ox != 0 or oy != 0 or cw != 0 or ch_h != 0:
                findings.append(
                    {
                        "severity": "MEDIUM",
                        "code": "PNG_OFFS_CROP_OFFSET",
                        "check_id": "png_crop_offset_metadata",
                        "detail": (
                            f"PNG caNv chunk retains virtual-canvas crop geometry "
                            f"({cw}x{ch_h}+{ox}+{oy})."
                        ),
                        "canvas_width": cw,
                        "canvas_height": ch_h,
                        "offset_x": ox,
                        "offset_y": oy,
                    }
                )
    return findings


def _check_png_text_exif_metadata(raw: bytes) -> list[dict[str, Any]]:
    if not raw.startswith(PNG_SIG):
        raise ValueError("Invalid PNG signature.")
    chunks, _ = _parse_png_chunks(raw)
    metadata_chunks = [ch["type"] for ch in chunks if ch["type"] in ("tEXt", "iTXt", "zTXt", "eXIf")]
    if not metadata_chunks:
        return []
    return [
        {
            "severity": "LOW",
            "code": "PNG_METADATA_PRESENT",
            "check_id": "png_text_exif_metadata",
            "detail": f"Found unstripped PNG metadata chunks: {', '.join(sorted(set(metadata_chunks)))}.",
            "chunks": metadata_chunks,
        }
    ]


def _check_jpeg_container_structure(raw: bytes) -> list[dict[str, Any]]:
    if not raw.startswith(b"\xff\xd8"):
        raise ValueError("Invalid JPEG SOI marker.")
    findings: list[dict[str, Any]] = []
    eoi = raw.rfind(b"\xff\xd9")
    if eoi == -1:
        findings.append(
            {
                "severity": "HIGH",
                "code": "JPEG_TRUNCATED",
                "check_id": "jpeg_container_structure",
                "detail": "Missing JPEG EOI marker (0xFFD9).",
            }
        )
        return findings
    trailing = len(raw) - (eoi + 2)
    if trailing > 0:
        findings.append(
            {
                "severity": "CRITICAL",
                "code": "JPEG_TRAILING_BYTES",
                "check_id": "jpeg_container_structure",
                "detail": f"Found {trailing} trailing bytes after JPEG EOI marker (0xFFD9).",
                "trailing_bytes": trailing,
            }
        )
    return findings


def _check_jpeg_exif_metadata(raw: bytes) -> list[dict[str, Any]]:
    if not raw.startswith(b"\xff\xd8"):
        raise ValueError("Invalid JPEG SOI marker.")
    if b"Exif\x00\x00" in raw[:65536]:
        return [
            {
                "severity": "MEDIUM",
                "code": "JPEG_EXIF_PRESENT",
                "check_id": "jpeg_exif_metadata",
                "detail": "EXIF APP1 metadata present (may contain embedded uncropped thumbnail or device tags).",
            }
        ]
    return []


def _check_webp_container_structure(raw: bytes) -> list[dict[str, Any]]:
    if len(raw) < 12 or raw[:4] != b"RIFF" or raw[8:12] != b"WEBP":
        raise ValueError("Invalid RIFF/WEBP header.")
    riff_size = struct.unpack("<I", raw[4:8])[0]
    declared_end = 8 + riff_size
    if len(raw) > declared_end + 1:
        trailing = len(raw) - declared_end
        return [
            {
                "severity": "CRITICAL",
                "code": "WEBP_TRAILING_BYTES",
                "check_id": "webp_container_structure",
                "detail": f"Found {trailing} trailing bytes beyond declared RIFF/WEBP container size.",
                "trailing_bytes": trailing,
            }
        ]
    return []


def _check_webp_metadata(raw: bytes) -> list[dict[str, Any]]:
    if len(raw) < 12 or raw[:4] != b"RIFF" or raw[8:12] != b"WEBP":
        raise ValueError("Invalid RIFF/WEBP header.")
    riff_size = struct.unpack("<I", raw[4:8])[0]
    declared_end = 8 + riff_size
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
    if not meta_chunks:
        return []
    return [
        {
            "severity": "LOW",
            "code": "WEBP_METADATA_PRESENT",
            "check_id": "webp_metadata",
            "detail": f"Found unstripped WebP metadata chunks: {', '.join(sorted(set(meta_chunks)))}.",
            "chunks": meta_chunks,
        }
    ]


def _check_raster_translucent_mask(img_arr: np.ndarray) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    f = img_arr.astype(np.float64)
    gray = 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2] if f.ndim == 3 else f
    h, w = gray.shape
    dark_mask = gray < 85.0

    candidate_boxes: list[tuple[int, int, int, int]] = []
    if ndimage is not None and h >= 12 and w >= 24:
        opened = ndimage.binary_opening(dark_mask, structure=np.ones((7, 13), dtype=bool))
        labeled, num_regions = ndimage.label(opened)
        for region_idx in range(1, num_regions + 1):
            comp = labeled == region_idx
            ys, xs = np.where(comp)
            bx0, bx1 = int(xs.min()), int(xs.max()) + 1
            by0, by1 = int(ys.min()), int(ys.max()) + 1
            bw, bh = bx1 - bx0, by1 - by0
            if bw < 24 or bh < 12:
                continue
            fill_ratio = float(np.mean(comp[by0:by1, bx0:bx1]))
            if fill_ratio < 0.70:
                continue
            candidate_boxes.append((bx0, by0, bx1, by1))
    else:  # pragma: no cover - fallback when scipy is absent
        col_dark = np.sum(dark_mask, axis=0)
        dark_cols = np.where(col_dark >= 14)[0]
        if len(dark_cols) >= 24:
            splits = np.where(np.diff(dark_cols) > 3)[0] + 1
            for run in np.split(dark_cols, splits):
                if len(run) < 24:
                    continue
                bx0, bx1 = int(run[0]), int(run[-1]) + 1
                rows = np.where(np.mean(dark_mask[:, bx0:bx1], axis=1) > 0.7)[0]
                if len(rows) < 12:
                    continue
                by0, by1 = int(rows[0]), int(rows[-1]) + 1
                candidate_boxes.append((bx0, by0, bx1, by1))

    for bx0, by0, bx1, by1 in candidate_boxes:
        bw, bh = bx1 - bx0, by1 - by0
        # Inset by 2 px on sufficiently large boxes to avoid 1-2 px border anti-aliasing
        # while retaining interior content (such as white text inside a dark UI banner).
        ix0, ix1 = (bx0 + 2, bx1 - 2) if bw >= 16 else (bx0, bx1)
        iy0, iy1 = (by0 + 2, by1 - 2) if bh >= 12 else (by0, by1)
        roi = f[iy0:iy1, ix0:ix1]
        if roi.size == 0:
            continue
        delta = (
            float(np.max(roi.max(axis=(0, 1)) - roi.min(axis=(0, 1))))
            if f.ndim == 3
            else float(roi.max() - roi.min())
        )
        if 0.5 < delta <= 80.0:
            findings.append(
                {
                    "severity": "HIGH",
                    "code": "ALPHA_HIGHLIGHTER_LEAK",
                    "check_id": "raster_translucent_mask",
                    "detail": (
                        f"Dark mask box [{bx0},{by0},{bx1},{by1}] retains "
                        f"{int(round(delta))} 8-bit contrast levels."
                    ),
                    "bbox": [bx0, by0, bx1, by1],
                    "delta_levels": int(round(delta)),
                }
            )
        elif delta <= 0.5 and bw < int(w * 0.45):
            # Non-blocking advisory warning: an opaque solid rectangle may be benign art or a tight mask.
            findings.append(
                {
                    "severity": "INFO",
                    "code": "VARIABLE_WIDTH_MASK_BOX",
                    "check_id": "raster_translucent_mask",
                    "detail": (
                        f"Opaque solid dark box [{bx0},{by0},{bx1},{by1}] (width={bw}px) has no detected "
                        "interior contrast; if this masks proportional text, tight width can leak length/kerning."
                    ),
                    "bbox": [bx0, by0, bx1, by1],
                    "box_width_px": bw,
                }
            )

    return findings


def _check_raster_mosaic_periodicity(img_arr: np.ndarray) -> list[dict[str, Any]]:
    f = img_arr.astype(np.float64)
    gray = 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2] if f.ndim == 3 else f
    h, w = gray.shape
    if h < 32 or w < 32:
        return []
    col_jumps = np.mean(np.abs(np.diff(gray, axis=1)), axis=0)
    row_jumps = np.mean(np.abs(np.diff(gray, axis=0)), axis=1)
    tot_c = float(np.sum(col_jumps))
    tot_r = float(np.sum(row_jumps))
    if tot_c <= 1.0 or tot_r <= 1.0:
        return []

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
            return [
                {
                    "severity": "HIGH",
                    "code": "MOSAIC_PIXELATION_DETECTED",
                    "check_id": "raster_mosaic_periodicity",
                    "detail": f"Deterministic {b}x{b} mosaic grid detected; reversible via block-matching solver.",
                    "block_size": b,
                }
            ]
    return []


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
        reader = PdfReader(io.BytesIO(pdf_bytes))
        for page in reader.pages:
            text_parts.append(page.extract_text() or "")
    joined = "\n".join(text_parts)
    return set(re.findall(r"[A-Za-z0-9][A-Za-z0-9@._:-]{2,}", joined))


def _check_pdf_incremental_revisions(raw: bytes) -> list[dict[str, Any]]:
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
        return []

    latest_tokens = _extract_pdf_tokens(raw[: eof_ends[-1]])
    leaked: set[str] = set()
    for end in prior_ends:
        try:
            prev_tokens = _extract_pdf_tokens(raw[:end])
        except Exception:
            continue
        leaked.update(prev_tokens - latest_tokens)

    if not leaked:
        return []
    leaked_sorted = sorted(leaked)
    return [
        {
            "severity": "CRITICAL",
            "code": "PDF_INCREMENTAL_REVISION_LEAK",
            "check_id": "pdf_incremental_revisions",
            "detail": (
                f"PDF contains {len(eof_ends)} incremental revisions; "
                f"prior revision(s) retain {len(leaked_sorted)} removed token(s)."
            ),
            "revision_count": len(eof_ends),
            "leaked_tokens": leaked_sorted[:25],
        }
    ]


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


def _collect_dark_rects_on_page(
    page: Any,
    include_appearance: bool,
    min_w: float,
    min_h: float,
) -> tuple[list[Any], list[Any], list[Any]]:
    """Return (vector_drawing_dark_rects, colored_annot_dark_rects, appearance_stream_dark_rects)."""
    drawing_rects: list[Any] = []
    colored_annot_rects: list[Any] = []
    ap_rects: list[Any] = []
    for d in page.get_drawings():
        fill = d.get("fill")
        rect = d.get("rect")
        if fill is not None and rect is not None and len(fill) >= 3:
            lum = 0.299 * float(fill[0]) + 0.587 * float(fill[1]) + 0.114 * float(fill[2])
            if lum < 0.20 and rect.width >= min_w and rect.height >= min_h:
                drawing_rects.append(rect)
    for annot in page.annots() or []:
        colors = annot.colors or {}
        fill = colors.get("fill") or colors.get("stroke")
        rect = annot.rect
        if rect.width < min_w or rect.height < min_h:
            continue
        if fill and len(fill) >= 3:
            lum = 0.299 * float(fill[0]) + 0.587 * float(fill[1]) + 0.114 * float(fill[2])
            if lum < 0.25:
                colored_annot_rects.append(rect)
        elif include_appearance and _annot_has_dark_appearance(annot):
            ap_rects.append(rect)
    return drawing_rects, colored_annot_rects, ap_rects


def _span_color_luminance(color_int: Any) -> float:
    """Convert a PyMuPDF 24-bit sRGB integer span color into [0, 1] relative luminance."""
    try:
        c = int(color_int)
    except Exception:
        return 0.0
    r = ((c >> 16) & 0xFF) / 255.0
    g = ((c >> 8) & 0xFF) / 255.0
    b = (c & 0xFF) / 255.0
    return 0.299 * r + 0.587 * g + 0.114 * b


def _extract_span_luminances(page: Any) -> list[tuple[Any, float]]:
    """Return list of (span_rect, srgb_luminance) pairs for text spans on a PDF page."""
    spans: list[tuple[Any, float]] = []
    try:
        text_dict = page.get_text("dict")
    except Exception:
        return spans
    for blk in text_dict.get("blocks", []):
        if blk.get("type") != 0:
            continue
        for line in blk.get("lines", []):
            for sp in line.get("spans", []):
                bbox = sp.get("bbox")
                if not bbox:
                    continue
                srect = pymupdf.Rect(bbox)
                if srect.is_empty:
                    continue
                spans.append((srect, _span_color_luminance(sp.get("color", 0))))
    return spans


def _word_min_span_luminance(wrect: Any, span_lums: list[tuple[Any, float]]) -> float:
    """Return the minimum declared text luminance among spans overlapping wrect (0.0 if unknown)."""
    matched: list[float] = []
    w_area = max(wrect.get_area(), 1e-6)
    for srect, lum in span_lums:
        inter = wrect & srect
        if not inter.is_empty and (inter.get_area() / w_area) >= 0.30:
            matched.append(lum)
    return min(matched) if matched else 0.0


def _word_is_visibly_rendered_light_on_dark(
    page: Any,
    overlap_rect: Any,
    rendered_cache: dict[str, Any],
) -> bool:
    """Verify rendered pixels inside overlap_rect show bright visible foreground text on a dark background.

    Requires BOTH dark background pixels (p10 <= 65) and genuinely visible bright glyph strokes
    rendered ON TOP (p98 >= 145 and p98 - p10 >= 90). A dark rectangle drawn ON TOP of white text
    renders uniformly dark (p98 < 65) and therefore returns False (remains blocked).
    """
    if "gray" not in rendered_cache:
        dpi = 144
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        arr = (
            np.frombuffer(pix.samples, dtype=np.uint8)
            .reshape(pix.height, pix.width, pix.n)[:, :, :3]
            .astype(np.float64)
        )
        rendered_cache["gray"] = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        rendered_cache["scale_x"] = pix.width / max(float(page.rect.width), 1e-6)
        rendered_cache["scale_y"] = pix.height / max(float(page.rect.height), 1e-6)
        rendered_cache["x0"] = float(page.rect.x0)
        rendered_cache["y0"] = float(page.rect.y0)

    gray = rendered_cache["gray"]
    h, w = gray.shape
    sx = rendered_cache["scale_x"]
    sy = rendered_cache["scale_y"]
    px0 = max(0, min(w - 1, int(np.floor((overlap_rect.x0 - rendered_cache["x0"]) * sx))))
    px1 = max(px0 + 1, min(w, int(np.ceil((overlap_rect.x1 - rendered_cache["x0"]) * sx))))
    py0 = max(0, min(h - 1, int(np.floor((overlap_rect.y0 - rendered_cache["y0"]) * sy))))
    py1 = max(py0 + 1, min(h, int(np.ceil((overlap_rect.y1 - rendered_cache["y0"]) * sy))))
    sub = gray[py0:py1, px0:px1]
    if sub.size < 16:
        return False
    p10 = float(np.percentile(sub, 10))
    p98 = float(np.percentile(sub, 98))
    return p10 <= 65.0 and p98 >= 145.0 and (p98 - p10) >= 90.0


def _words_covered_by_rects(
    page: Any,
    rects: list[Any],
    page_idx: int,
    *,
    allow_visible_light_on_dark: bool = False,
) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    if not rects:
        return hits
    words = page.get_text("words")
    span_lums = _extract_span_luminances(page) if allow_visible_light_on_dark else []
    rendered_cache: dict[str, Any] = {}
    for drect in rects:
        covered = []
        for w in words:
            wrect = pymupdf.Rect(w[:4])
            if wrect.is_empty:
                continue
            inter = wrect & drect
            if not inter.is_empty and (inter.get_area() / max(wrect.get_area(), 1e-6)) >= 0.45:
                if allow_visible_light_on_dark:
                    # Policy v2.1.0: exempt static vector dark banners ONLY when the overlapping text
                    # has light foreground luminance (>= 0.55) AND renders visibly bright on top of
                    # the dark fill in the actual page pixmap (never exempts hidden white text covered
                    # by a dark rectangle drawn later in z-order).
                    if _word_min_span_luminance(wrect, span_lums) >= 0.55 and _word_is_visibly_rendered_light_on_dark(
                        page, inter, rendered_cache
                    ):
                        continue
                covered.append(str(w[4]))
        if covered:
            hits.append(
                {
                    "page": page_idx,
                    "box_bbox": [round(float(v), 2) for v in (drect.x0, drect.y0, drect.x1, drect.y1)],
                    "recovered_text": " ".join(covered),
                }
            )
    return hits


def _check_pdf_text_under_overlay(pdf_path: Path) -> list[dict[str, Any]]:
    if pymupdf is not None:
        hits: list[dict[str, Any]] = []
        with pymupdf.open(str(pdf_path)) as doc:
            for page_idx, page in enumerate(doc):
                drawing_rects, colored_annot_rects, _ = _collect_dark_rects_on_page(
                    page, include_appearance=False, min_w=14.0, min_h=7.0
                )
                hits.extend(
                    _words_covered_by_rects(page, drawing_rects, page_idx, allow_visible_light_on_dark=True)
                )
                hits.extend(
                    _words_covered_by_rects(page, colored_annot_rects, page_idx, allow_visible_light_on_dark=False)
                )
        recovered_spans = [h["recovered_text"] for h in hits]
    else:
        pdf_mod = _load_module("pdf_overlay", TRACK_DIR / "02-blackbox-pdf-highlighter" / "pdf_overlay.py")
        pdf_res = pdf_mod.audit_pdf_redaction(pdf_path)
        recovered_spans = list(pdf_res.get("recovered_text", []))
        hits = list(pdf_res.get("findings", []))

    if not recovered_spans:
        return []
    return [
        {
            "severity": "CRITICAL",
            "code": "PDF_TEXT_UNDER_OVERLAY",
            "check_id": "pdf_text_under_overlay",
            "detail": f"Recovered {len(recovered_spans)} text span(s) beneath dark PDF rectangles or colored annotations.",
            "recovered_text": recovered_spans,
            "overlays": hits,
        }
    ]


def _check_pdf_annotation_appearance_overlay(pdf_path: Path) -> list[dict[str, Any]]:
    if pymupdf is None:
        raise RuntimeError("pymupdf unavailable")
    hits: list[dict[str, Any]] = []
    with pymupdf.open(str(pdf_path)) as doc:
        for page_idx, page in enumerate(doc):
            _, _, ap_rects = _collect_dark_rects_on_page(page, include_appearance=True, min_w=14.0, min_h=7.0)
            hits.extend(_words_covered_by_rects(page, ap_rects, page_idx, allow_visible_light_on_dark=False))
    recovered_spans = [h["recovered_text"] for h in hits]
    if not recovered_spans:
        return []
    return [
        {
            "severity": "CRITICAL",
            "code": "PDF_TEXT_UNDER_OVERLAY",
            "check_id": "pdf_annotation_appearance_overlay",
            "detail": (
                f"Recovered {len(recovered_spans)} text span(s) beneath dark PDF annotation "
                "/AP appearance-stream overlays."
            ),
            "recovered_text": recovered_spans,
            "overlays": hits,
        }
    ]


def _check_pdf_embedded_images(pdf_path: Path) -> list[dict[str, Any]]:
    if pymupdf is None:
        raise RuntimeError("pymupdf unavailable")
    findings: list[dict[str, Any]] = []
    with pymupdf.open(str(pdf_path)) as doc:
        for page_idx, page in enumerate(doc):
            drawing_rects, colored_annot_rects, ap_rects = _collect_dark_rects_on_page(
                page, include_appearance=True, min_w=16.0, min_h=8.0
            )
            dark_rects = drawing_rects + colored_annot_rects + ap_rects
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
                                "check_id": "pdf_embedded_image_under_overlay",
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
    return findings


def _check_pdf_metadata(pdf_path: Path) -> list[dict[str, Any]]:
    if pymupdf is None:
        raise RuntimeError("pymupdf unavailable")
    with pymupdf.open(str(pdf_path)) as doc:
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
        if not populated:
            return []
        return [
            {
                "severity": "LOW",
                "code": "PDF_METADATA_PRESENT",
                "check_id": "pdf_metadata_present",
                "detail": f"Unstripped PDF metadata fields present: {', '.join(populated)}.",
                "fields": populated,
            }
        ]


def _detect_file_type(path: Path, raw: bytes) -> str:
    ext = path.suffix.lower()
    if raw.startswith(PNG_SIG) or ext == ".png":
        return "png"
    if raw.startswith(b"\xff\xd8") or ext in (".jpg", ".jpeg"):
        return "jpeg"
    if (len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP") or ext == ".webp":
        return "webp"
    if raw.startswith(b"%PDF") or ext == ".pdf":
        return "pdf"
    raise ValueError(f"Unsupported file format: {path}")


def audit_file(
    path: Path | str,
    *,
    policy_mode: str = "gate",
    fail_on_incomplete: bool = True,
    fail_on_warnings: bool = False,
    skip_checks: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Run all applicable redaction screening checks on a PNG, JPEG, WebP, or PDF file.

    Returns a schema_version "2.0" report separating findings, coverage, and policy decisions.
    """
    if policy_mode not in ("gate", "report"):
        raise ValueError(f"Invalid policy_mode: {policy_mode!r} (expected 'gate' or 'report')")

    skip_set = set(skip_checks or ())
    unknown_skips = sorted(skip_set - KNOWN_CHECK_IDS)
    if unknown_skips:
        raise ValueError(f"Unknown check ID(s) in skip_checks: {', '.join(unknown_skips)}")

    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {p}")

    raw = p.read_bytes()
    file_type = _detect_file_type(p, raw)

    # Decode raster image lazily once when applicable; record decode errors per raster check.
    raster_arr: np.ndarray | None = None
    raster_decode_error: str | None = None
    if file_type in ("png", "jpeg", "webp"):
        try:
            with Image.open(p) as im:
                raster_arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
        except Exception as exc:
            raster_decode_error = f"{type(exc).__name__}: {exc}"

    findings: list[dict[str, Any]] = []
    check_records: list[dict[str, Any]] = []

    def _run_check(spec: dict[str, Any]) -> None:
        cid = spec["id"]
        category = spec["category"]
        applies = file_type in spec["applies_to"]

        if not applies:
            check_records.append(
                {
                    "id": cid,
                    "category": category,
                    "required": False,
                    "status": "not_applicable",
                    "reason": f"Not applicable to {file_type} files.",
                    "findings_count": 0,
                }
            )
            return

        required = bool(spec["required_when_applicable"])

        # Inherently unsupported file-only risk classes
        if not required and "unsupported_reason" in spec:
            check_records.append(
                {
                    "id": cid,
                    "category": category,
                    "required": False,
                    "status": "unsupported",
                    "reason": spec["unsupported_reason"],
                    "findings_count": 0,
                }
            )
            return

        if cid in skip_set:
            check_records.append(
                {
                    "id": cid,
                    "category": category,
                    "required": required,
                    "status": "skipped",
                    "reason": "Skipped by caller configuration.",
                    "findings_count": 0,
                }
            )
            return

        # Dependency availability checks for required checks
        if cid in ("pdf_annotation_appearance_overlay", "pdf_embedded_image_under_overlay", "pdf_metadata_present") and pymupdf is None:
            dep_reasons = {
                "pdf_annotation_appearance_overlay": "Optional dependency pymupdf is unavailable; PDF annotation /AP appearance streams were not inspected.",
                "pdf_embedded_image_under_overlay": "Optional dependency pymupdf is unavailable; embedded PDF image XObjects were not inspected.",
                "pdf_metadata_present": "Optional dependency pymupdf is unavailable; full PDF Info and XMP metadata were not inspected.",
            }
            check_records.append(
                {
                    "id": cid,
                    "category": category,
                    "required": required,
                    "status": "unsupported",
                    "reason": dep_reasons[cid],
                    "findings_count": 0,
                }
            )
            return

        if cid in ("raster_translucent_mask", "raster_mosaic_periodicity") and raster_decode_error is not None:
            check_records.append(
                {
                    "id": cid,
                    "category": category,
                    "required": required,
                    "status": "failed",
                    "reason": f"Image decode failed: {raster_decode_error}",
                    "findings_count": 0,
                }
            )
            return

        try:
            if cid == "png_container_structure":
                cf = _check_png_container_structure(raw)
            elif cid == "png_crop_offset_metadata":
                cf = _check_png_crop_offset_metadata(raw)
            elif cid == "png_text_exif_metadata":
                cf = _check_png_text_exif_metadata(raw)
            elif cid == "jpeg_container_structure":
                cf = _check_jpeg_container_structure(raw)
            elif cid == "jpeg_exif_metadata":
                cf = _check_jpeg_exif_metadata(raw)
            elif cid == "webp_container_structure":
                cf = _check_webp_container_structure(raw)
            elif cid == "webp_metadata":
                cf = _check_webp_metadata(raw)
            elif cid == "raster_translucent_mask":
                assert raster_arr is not None
                cf = _check_raster_translucent_mask(raster_arr)
            elif cid == "raster_mosaic_periodicity":
                assert raster_arr is not None
                cf = _check_raster_mosaic_periodicity(raster_arr)
            elif cid == "pdf_text_under_overlay":
                cf = _check_pdf_text_under_overlay(p)
            elif cid == "pdf_annotation_appearance_overlay":
                cf = _check_pdf_annotation_appearance_overlay(p)
            elif cid == "pdf_incremental_revisions":
                cf = _check_pdf_incremental_revisions(raw)
            elif cid == "pdf_embedded_image_under_overlay":
                cf = _check_pdf_embedded_images(p)
            elif cid == "pdf_metadata_present":
                cf = _check_pdf_metadata(p)
            else:  # pragma: no cover
                raise RuntimeError(f"Unhandled check id: {cid}")
        except Exception as exc:
            check_records.append(
                {
                    "id": cid,
                    "category": category,
                    "required": required,
                    "status": "failed",
                    "reason": f"{type(exc).__name__}: {exc}",
                    "findings_count": 0,
                }
            )
            return

        for f_item in cf:
            f_copy = dict(f_item)
            f_copy["check_id"] = cid
            f_copy["blocking"] = f_copy["severity"] in BLOCKING_SEVERITIES
            findings.append(f_copy)

        check_records.append(
            {
                "id": cid,
                "category": category,
                "required": required,
                "status": "completed",
                "reason": None,
                "findings_count": len(cf),
            }
        )

    for spec in CHECK_CATALOG:
        _run_check(spec)

    # Summarize findings separately from coverage and blocking policy
    severity_counts = {sev: sum(1 for f in findings if f["severity"] == sev) for sev in ALL_SEVERITIES}
    blocking_findings = [f for f in findings if f["severity"] in BLOCKING_SEVERITIES]
    warning_findings = [f for f in findings if f["severity"] in WARNING_SEVERITIES]

    completed_checks = [c["id"] for c in check_records if c["status"] == "completed"]
    not_applicable_checks = [c["id"] for c in check_records if c["status"] == "not_applicable"]
    skipped_checks = [c["id"] for c in check_records if c["status"] == "skipped"]
    unsupported_checks = [c["id"] for c in check_records if c["status"] == "unsupported"]
    failed_checks = [c["id"] for c in check_records if c["status"] == "failed"]

    required_checks = [c for c in check_records if c["required"]]
    required_completed = [c["id"] for c in required_checks if c["status"] == "completed"]
    required_incomplete_records = [c for c in required_checks if c["status"] != "completed"]
    required_incomplete = [c["id"] for c in required_incomplete_records]

    unverified_risks = [
        {"check_id": c["id"], "category": c["category"], "reason": c["reason"]}
        for c in check_records
        if (not c["required"] and c["status"] == "unsupported") or (c["required"] and c["status"] != "completed")
    ]

    findings_outcome = "findings_detected" if findings else "no_findings"
    coverage_outcome = "complete" if not required_incomplete else "incomplete"

    if coverage_outcome == "incomplete" and findings:
        outcome = "findings_detected_incomplete"
    elif coverage_outcome == "incomplete":
        outcome = "incomplete"
    elif findings:
        outcome = "findings_detected"
    else:
        outcome = "no_findings"

    block_reasons: list[str] = []
    if blocking_findings:
        block_reasons.append("blocking_findings")
    if fail_on_warnings and warning_findings:
        block_reasons.append("warning_findings")
    if fail_on_incomplete and coverage_outcome == "incomplete":
        block_reasons.append("incomplete_required_coverage")

    gate_would_block = len(block_reasons) > 0
    blocked = gate_would_block if policy_mode == "gate" else False

    if "incomplete_required_coverage" in block_reasons:
        policy_decision = "block_incomplete"
    elif "blocking_findings" in block_reasons or "warning_findings" in block_reasons:
        policy_decision = "block"
    elif warning_findings:
        policy_decision = "allow_with_warnings"
    else:
        policy_decision = "no_blocking_findings"

    if outcome == "no_findings":
        summary = (
            "No blocking issues or warnings detected by the completed checks. "
            "Review the redacted area and surrounding layout before sharing."
        )
    elif outcome == "findings_detected" and not blocking_findings:
        summary = (
            f"Completed required checks with {len(warning_findings)} non-blocking warning(s) and 0 blocking findings. "
            "Review warnings, redacted regions, and unverified risks before sharing."
        )
    elif outcome == "findings_detected":
        summary = (
            f"Detected {len(blocking_findings)} blocking finding(s) and {len(warning_findings)} warning(s) "
            "across completed checks."
        )
    elif outcome == "incomplete":
        summary = (
            f"Coverage incomplete: {len(required_incomplete)} required check(s) did not complete "
            f"({', '.join(required_incomplete)}). Do not treat absence of findings as a clean result."
        )
    else:
        summary = (
            f"Detected {len(findings)} finding(s) ({len(blocking_findings)} blocking, {len(warning_findings)} warning) "
            f"AND coverage is incomplete ({len(required_incomplete)} required check(s) did not complete: "
            f"{', '.join(required_incomplete)})."
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "file": str(p),
        "file_type": file_type,
        "outcome": outcome,
        "findings_outcome": findings_outcome,
        "coverage_outcome": coverage_outcome,
        "findings_count": len(findings),
        "blocking_findings_count": len(blocking_findings),
        "warning_findings_count": len(warning_findings),
        "severity_counts": severity_counts,
        "publication_safety_guarantee": False,
        "notice": NON_GUARANTEE_NOTICE,
        "summary": summary,
        "policy": {
            "version": POLICY_VERSION,
            "mode": policy_mode,
            "blocking_severities": list(BLOCKING_SEVERITIES),
            "warning_severities": list(WARNING_SEVERITIES),
            "fail_on_incomplete": fail_on_incomplete,
            "fail_on_warnings": fail_on_warnings,
            "decision": policy_decision,
            "blocked": blocked,
            "gate_would_block": gate_would_block,
            "block_reasons": block_reasons,
        },
        "coverage": {
            "status": coverage_outcome,
            "required_total": len(required_checks),
            "required_completed": len(required_completed),
            "required_incomplete": len(required_incomplete),
            "completed_checks": completed_checks,
            "not_applicable_checks": not_applicable_checks,
            "skipped_checks": skipped_checks,
            "unsupported_checks": unsupported_checks,
            "required_incomplete_checks": required_incomplete,
            "failed_checks": failed_checks,
            "unverified_risks": unverified_risks,
        },
        "checks": check_records,
        "findings": findings,
    }


def compute_exit_code(report: dict[str, Any]) -> int:
    """Compute documented CLI exit code from a schema 2.0 report."""
    policy = report["policy"]
    if policy["mode"] == "report":
        return EXIT_OK
    reasons = set(policy.get("block_reasons", []))
    has_finding_block = ("blocking_findings" in reasons) or ("warning_findings" in reasons)
    has_incomplete_block = "incomplete_required_coverage" in reasons
    if has_finding_block and has_incomplete_block:
        return EXIT_BLOCKED_FINDINGS_AND_INCOMPLETE
    if has_incomplete_block:
        return EXIT_BLOCKED_INCOMPLETE
    if has_finding_block:
        return EXIT_BLOCKED_FINDINGS
    return EXIT_OK


def attach_legacy_v1_migration_shim(report: dict[str, Any]) -> dict[str, Any]:
    """Attach an opt-in deprecation migration block without reintroducing safe_to_publish."""
    out = dict(report)
    decision = report["policy"]["decision"]
    if decision == "block_incomplete":
        legacy_label = "BLOCKED_INCOMPLETE"
    elif decision == "block":
        legacy_label = "BLOCKED_FINDINGS"
    elif decision == "allow_with_warnings":
        legacy_label = "NO_BLOCKING_FINDINGS_WITH_WARNINGS"
    else:
        legacy_label = "NO_BLOCKING_FINDINGS"

    out["legacy_v1_migration"] = {
        "deprecated": True,
        "removed_fields": ["safe_to_publish", "status"],
        "legacy_gate_label": legacy_label,
        "gate_passed": not report["policy"]["blocked"],
        "migration_note": (
            "Field 'safe_to_publish' and binary 'PASS'/'FAIL' status were removed in schema 2.0 "
            "because passing automated checks does not establish publication safety. "
            "Migrate to 'outcome', 'coverage_outcome', 'policy.decision', 'policy.blocked', and 'checks'."
        ),
    }
    return out


def format_human_report(report: dict[str, Any]) -> str:
    """Render an unambiguous human-readable summary separating findings, coverage, and unknowns."""
    cov = report["coverage"]
    pol = report["policy"]
    lines = [
        f"[OUTCOME: {report['outcome']}] {report['file']} ({report['file_type']})",
        (
            f"  Findings: {report['findings_outcome']} "
            f"(blocking={report['blocking_findings_count']}, warnings={report['warning_findings_count']}, "
            f"total={report['findings_count']})"
        ),
        (
            f"  Coverage: {report['coverage_outcome']} "
            f"({cov['required_completed']}/{cov['required_total']} required checks completed)"
        ),
        (
            f"  Policy ({pol['mode']} v{pol['version']}): decision={pol['decision']} "
            f"| blocked={pol['blocked']}"
            + (f" | reasons={','.join(pol['block_reasons'])}" if pol["block_reasons"] else "")
        ),
        f"  Summary: {report['summary']}",
        f"  Notice: {report['notice']}",
    ]

    blocking = [f for f in report["findings"] if f.get("blocking")]
    warnings = [f for f in report["findings"] if not f.get("blocking")]

    if blocking:
        lines.append("  Blocking Findings (CRITICAL/HIGH/MEDIUM):")
        for f in blocking:
            lines.append(f"    - [{f['severity']}] {f['code']} ({f['check_id']}): {f['detail']}")

    if warnings:
        lines.append("  Warnings / Advisories (LOW/INFO, non-blocking unless --fail-on-warnings):")
        for f in warnings:
            lines.append(f"    - [{f['severity']}] {f['code']} ({f['check_id']}): {f['detail']}")

    incomplete_entries = [c for c in report["checks"] if c["required"] and c["status"] != "completed"]
    if incomplete_entries:
        lines.append("  Incomplete Required Checks:")
        for c in incomplete_entries:
            lines.append(f"    - [{c['status'].upper()}] {c['id']}: {c['reason']}")

    completed_ids = cov["completed_checks"]
    lines.append(f"  Completed Checks ({len(completed_ids)}): {', '.join(completed_ids) if completed_ids else 'none'}")

    non_req_unsupported = [c for c in report["checks"] if (not c["required"]) and c["status"] == "unsupported"]
    if non_req_unsupported:
        lines.append("  Unverified / Unsupported Risk Classes (manual review required):")
        for c in non_req_unsupported:
            lines.append(f"    - {c['id']}: {c['reason']}")

    return "\n".join(lines)


def safe_redact_image(
    in_path: Path | str,
    out_path: Path | str,
    box: tuple[int, int, int, int],
    full_line: bool = True,
    pad_px: int = 8,
) -> dict[str, Any]:
    """Apply opaque full-line raster redaction, strip metadata, export a clean PNG, and run post-export screening.

    Note: Passing post-export screening verifies the automated checks run on the output file
    and does not guarantee publication safety without visual review of the final image.
    """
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

        # Strip EXIF/PNG text metadata by exporting a fresh RGB Image with zero pnginfo
        clean_im = Image.fromarray(np.asarray(rgb, dtype=np.uint8), mode="RGB")
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        clean_im.save(out, format="PNG", compress_level=6)

    post_audit = audit_file(out_path)
    return {
        "schema_version": SCHEMA_VERSION,
        "input": str(in_path),
        "output": str(out_path),
        "redacted_bbox": [rx0, ry0, rx1, ry1],
        "full_line_width_hidden": full_line,
        "publication_safety_guarantee": False,
        "post_audit": post_audit,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Pre-publication redaction and container screening auditor (PNG/JPEG/WebP/PDF). "
            "Exit codes (gate mode): 0=no policy block (not a safety guarantee), "
            "1=blocking findings, 2=usage/input error, 3=incomplete required coverage, "
            "4=blocking findings AND incomplete required coverage."
        )
    )
    parser.add_argument("target", type=Path, help="Input file (.png, .jpg, .jpeg, .webp, .pdf)")
    parser.add_argument("--json", action="store_true", help="Emit schema 2.0 JSON report")
    parser.add_argument(
        "--policy-mode",
        choices=("gate", "report"),
        default="gate",
        help="gate (default): exit non-zero on policy blocks/incomplete coverage; report: emit report and exit 0",
    )
    parser.add_argument(
        "--fail-on-warnings",
        action="store_true",
        help="Treat LOW/INFO warnings as policy-blocking in gate mode",
    )
    parser.add_argument(
        "--allow-incomplete",
        action="store_true",
        help="Do not block in gate mode when required checks are skipped, unsupported, or failed",
    )
    parser.add_argument(
        "--skip-check",
        action="append",
        default=[],
        metavar="CHECK_ID",
        help="Skip a named check (repeatable; skipping a required check marks coverage incomplete)",
    )
    parser.add_argument(
        "--legacy-v1-compat",
        action="store_true",
        help="Attach deprecated v1 migration helper block (does NOT re-enable safe_to_publish)",
    )
    parser.add_argument(
        "--safe-redact-box",
        type=str,
        default=None,
        help="Optional x0,y0,x1,y1 box to overwrite with a full-line opaque bar into --out",
    )
    parser.add_argument("--out", type=Path, default=None, help="Output PNG path when using --safe-redact-box")
    args = parser.parse_args(argv)

    if args.safe_redact_box:
        try:
            parts = [int(v.strip()) for v in args.safe_redact_box.split(",")]
            if len(parts) != 4:
                raise ValueError("--safe-redact-box must be x0,y0,x1,y1")
            out_path = args.out or args.target.with_name(f"{args.target.stem}_redacted_export.png")
            res = safe_redact_image(args.target, out_path, tuple(parts))  # type: ignore[arg-type]
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            sys.exit(EXIT_USAGE_OR_IO_ERROR)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(
                f"[REDACTED EXPORT] {res['output']} -> outcome={res['post_audit']['outcome']} "
                f"policy={res['post_audit']['policy']['decision']}"
            )
            print(f"  Notice: {res['post_audit']['notice']}")
        sys.exit(compute_exit_code(res["post_audit"]))

    try:
        report = audit_file(
            args.target,
            policy_mode=args.policy_mode,
            fail_on_incomplete=not args.allow_incomplete,
            fail_on_warnings=args.fail_on_warnings,
            skip_checks=args.skip_check,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(EXIT_USAGE_OR_IO_ERROR)

    if args.legacy_v1_compat:
        print(
            "DEPRECATION WARNING: --legacy-v1-compat is a temporary migration aid. "
            "Field 'safe_to_publish' was permanently removed in schema 2.0.",
            file=sys.stderr,
        )
        report = attach_legacy_v1_migration_shim(report)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_human_report(report))

    sys.exit(compute_exit_code(report))


if __name__ == "__main__":
    main()
