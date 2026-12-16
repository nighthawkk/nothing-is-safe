"""Pillar 4: 6-font, 3-entity (N=1,000) vector PDF vs. raster PNG proportional width oracle."""

from __future__ import annotations

import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont

AUDIT_DIR = Path(__file__).resolve().parent
TRACK_DIR = AUDIT_DIR.parent
LAB2_DIR = TRACK_DIR / "02-blackbox-pdf-highlighter"
if str(LAB2_DIR) not in sys.path:
    sys.path.insert(0, str(LAB2_DIR))

import font_width_oracle  # type: ignore[import-not-found]

FONT_SPECS: list[dict[str, str]] = [
    {"key": "carlito", "label": "Carlito (Calibri-metric)", "family": "Carlito"},
    {"key": "caladea", "label": "Caladea (Cambria-metric)", "family": "Caladea"},
    {"key": "roboto", "label": "Roboto", "family": "Roboto"},
    {"key": "liberation_sans", "label": "Liberation Sans (Arial-metric)", "family": "Liberation Sans"},
    {"key": "liberation_serif", "label": "Liberation Serif (Times-metric)", "family": "Liberation Serif"},
    {"key": "dejavu_sans", "label": "DejaVu Sans", "family": "DejaVu Sans"},
]

FIRST_40 = [
    "Aarav", "Elena", "Liam", "Maya", "Noah", "Priya", "Oliver", "Sophia",
    "Ethan", "Riya", "Lucas", "Nadia", "Mason", "Ananya", "Caleb", "Claire",
    "Devon", "Hannah", "Julian", "Kavya", "Marcus", "Tessa", "Victor", "Zara",
    "Adrian", "Meera", "Simon", "Nora", "Felix", "Diya", "Gavin", "Sonia",
    "Arthur", "Neha", "Daniel", "Rohan", "Sarah", "Kiran", "Owen", "Tara",
]

LAST_25 = [
    "Vance", "Patel", "Mercer", "Kulkarni", "Sterling", "Iyer", "Bennett", "Rao",
    "Kowalski", "Sinha", "Caldwell", "Nair", "Thorne", "Bhat", "Harrington", "Mehta",
    "Gallagher", "Desai", "Whitaker", "Menon", "Fletcher", "Verma", "Donovan", "Joshi",
    "Subramanian",
]

MONTHS_25 = [
    "Jan 04, 2025", "Jan 19, 2025", "Feb 02, 2025", "Feb 14, 2025", "Mar 08, 2025",
    "Mar 27, 2025", "Apr 11, 2025", "Apr 29, 2025", "May 05, 2025", "May 18, 2025",
    "Jun 09, 2025", "Jun 23, 2025", "Jul 14, 2025", "Jul 30, 2025", "Aug 12, 2025",
    "Aug 25, 2025", "Sep 03, 2025", "Sep 17, 2025", "Oct 14, 2025", "Oct 29, 2025",
    "Nov 06, 2025", "Nov 21, 2025", "Dec 01, 2025", "Dec 15, 2025", "Dec 28, 2025",
]

CASE_CODES_40 = [f"C-{102 + i * 73}" if i % 3 else f"REF-{1041 + i * 19}" for i in range(40)]


def resolve_font_path(family: str) -> str:
    out = subprocess.check_output(["fc-match", "-f", "%{file}", family], text=True).strip()
    if not out or not Path(out).exists():
        raise FileNotFoundError(f"Font family not found: {family}")
    return out


def build_corpora(n: int = 1000, seed: int = 42) -> dict[str, list[str]]:
    names = [f"{f} {l}" for f in FIRST_40 for l in LAST_25]
    emails = [f"{f.lower()}.{l.lower()}@acme-synth.example" for f in FIRST_40 for l in LAST_25]
    dates_ids = [f"{m} ({code})" for m in MONTHS_25 for code in CASE_CODES_40]

    rng = random.Random(seed)
    for arr in (names, emails, dates_ids):
        assert len(arr) == 1000 and len(set(arr)) == 1000
        rng.shuffle(arr)

    return {
        "names": names[:n],
        "emails": emails[:n],
        "dates_ids": dates_ids[:n],
    }


def _memo_parts(entity_kind: str) -> tuple[str, str]:
    if entity_kind == "emails":
        return "Reviewer contact: ", " (status: approved)."
    if entity_kind == "dates_ids":
        return "Audit window: ", " closed locally."
    return "Disbursement approved for ", " under audit ref #4092."


def _measure_raster_gap(text: str, prefix: str, suffix: str, font: ImageFont.FreeTypeFont, x0: int = 28, y0: int = 32) -> float:
    w_pre = font.getlength(prefix)
    w_pre_sec = font.getlength(prefix + text)
    bx0 = int(math.floor(x0 + w_pre)) - 1
    bx1 = int(math.ceil(x0 + w_pre_sec)) + 1

    full = prefix + text + suffix
    pw = int(math.ceil(x0 + font.getlength(full) + 40))
    ph = max(92, int(font.size * 3.4))
    im = Image.new("L", (pw, ph), 255)
    d = ImageDraw.Draw(im)
    d.text((x0, y0), full, font=font, fill=0)
    arr = np.asarray(im, dtype=np.uint8)

    band = arr[max(0, y0 - 2) : min(ph, y0 + int(font.size) + 8), :] < 200
    col_ink = np.any(band, axis=0)
    left_ink = np.where(col_ink[:bx0])[0]
    right_ink = np.where(col_ink[bx1:])[0]
    la = int(left_ink[-1]) if len(left_ink) else bx0
    ra = int(bx1 + right_ink[0]) if len(right_ink) else bx1
    return float(ra - la)


def _render_tight_raster_memo(text: str, prefix: str, suffix: str, font: ImageFont.FreeTypeFont, x0: int = 28, y0: int = 32) -> np.ndarray:
    full = prefix + text + suffix
    pw = max(720, int(math.ceil(x0 + font.getlength(full) + 40)))
    ph = max(92, int(font.size * 3.4))
    im = Image.new("RGB", (pw, ph), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.text((x0, y0), full, font=font, fill=(0, 0, 0))

    bx0 = int(math.floor(x0 + font.getlength(prefix))) - 1
    bx1 = int(math.ceil(x0 + font.getlength(prefix + text))) + 1
    by0 = max(0, y0 - 2)
    by1 = min(ph, y0 + int(font.size) + 6)
    d.rectangle((bx0, by0, bx1, by1), fill=(0, 0, 0))
    return np.asarray(im, dtype=np.uint8)


def eval_raster_oracle(
    font_path: str,
    entity_kind: str,
    candidates: list[str],
    targets: list[str],
    font_size: int = 22,
    tolerances: tuple[float, ...] = (0.0, 1.0, 2.0),
) -> dict[str, Any]:
    font = ImageFont.truetype(font_path, size=font_size)
    prefix, suffix = _memo_parts(entity_kind)
    cand_gaps = np.array([_measure_raster_gap(c, prefix, suffix, font) for c in candidates], dtype=np.float64)
    n_total = len(candidates)
    h0 = math.log2(n_total)

    observed = []
    for t in targets:
        img = _render_tight_raster_memo(t, prefix, suffix, font)
        _, obs_gap = font_width_oracle._detect_observed_gap(img, font_size=font_size)
        observed.append(obs_gap)
    obs_arr = np.array(observed, dtype=np.float64)

    by_tol = []
    for tol in tolerances:
        counts = np.sum(np.abs(cand_gaps[None, :] - obs_arr[:, None]) <= tol, axis=1)
        counts = np.maximum(counts, 1)
        rem_bits = np.log2(counts)
        mean_cnt = float(np.mean(counts))
        mean_rem = float(np.mean(rem_bits))
        by_tol.append({
            "tolerance_px": tol,
            "mean_matches": round(mean_cnt, 2),
            "median_matches": round(float(np.median(counts)), 1),
            "elimination_pct": round((1.0 - mean_cnt / n_total) * 100.0, 2),
            "remaining_bits": round(mean_rem, 3),
            "leaked_bits": round(max(0.0, h0 - mean_rem), 3),
        })

    return {
        "font_size_pt": font_size,
        "initial_entropy_bits": round(h0, 3),
        "by_tolerance": by_tol,
        "fixed_width_safe": {"matches": n_total, "leaked_bits": 0.0},
    }


def eval_vector_pdf_oracle(
    font_path: str,
    entity_kind: str,
    candidates: list[str],
    sample_indices: list[int],
    font_size: float = 11.0,
    tolerances_pt: tuple[float, ...] = (0.05, 0.25),
) -> dict[str, Any]:
    """Generate real vector PDFs via PyMuPDF apply_redactions() and measure surviving TJ anchor gaps in points."""
    prefix, suffix = _memo_parts(entity_kind)
    n_total = len(candidates)
    h0 = math.log2(n_total)

    cand_gaps = np.empty(n_total, dtype=np.float64)
    lines_per_page = 40
    left_x = 48.0

    # Batch-compile all N=1,000 lines into a multi-page redacted PDF and measure actual surviving vector coordinates
    with pymupdf.open() as doc:
        for start in range(0, n_total, lines_per_page):
            page = doc.new_page(width=792, height=840)
            page.insert_font(fontname="F0", fontfile=font_path)
            batch = candidates[start : start + lines_per_page]
            y_positions: list[float] = []
            for li, cand in enumerate(batch):
                y = 32.0 + li * 19.0
                y_positions.append(y)
                full = prefix + cand + suffix
                page.insert_text((left_x, y), full, fontname="F0", fontsize=font_size)

            # Apply real PyMuPDF vector redactions over each secret span using PDF glyph positions
            rawdict = page.get_text("rawdict")
            pre_len = len(prefix)
            line_redactions: dict[int, tuple[float, float]] = {}
            for li, cand in enumerate(batch):
                y_target = y_positions[li]
                line_chars = []
                for blk in rawdict.get("blocks", []):
                    for ln in blk.get("lines", []):
                        for sp in ln.get("spans", []):
                            if abs(sp["origin"][1] - y_target) < 4.0:
                                for ch in sp.get("chars", []):
                                    line_chars.append(ch)
                if len(line_chars) >= pre_len + len(cand) + 1:
                    sec_chars = line_chars[pre_len : pre_len + len(cand)]
                    rx0 = min(c["bbox"][0] for c in sec_chars) - 0.5
                    rx1 = max(c["bbox"][2] for c in sec_chars) + 0.5
                    ry0 = min(c["bbox"][1] for c in sec_chars) - 1.0
                    ry1 = max(c["bbox"][3] for c in sec_chars) + 1.0
                    page.add_redact_annot(pymupdf.Rect(rx0, ry0, rx1, ry1), fill=(0, 0, 0))
                    line_redactions[li] = (rx0, rx1)
            page.apply_redactions()

            # Read ACTUAL surviving anchor glyph x-coordinates directly from the redacted PDF!
            red_raw = page.get_text("rawdict")
            for li, cand in enumerate(batch):
                y_target = y_positions[li]
                rx0, rx1 = line_redactions[li]
                line_spans = []
                for blk in red_raw.get("blocks", []):
                    for ln in blk.get("lines", []):
                        for sp in ln.get("spans", []):
                            if abs(sp["origin"][1] - y_target) < 4.0:
                                line_spans.append(sp)
                left_chars = []
                right_chars = []
                for sp in line_spans:
                    for ch in sp.get("chars", []):
                        if not ch["c"].isspace():
                            if ch["bbox"][2] <= rx0 + 1.5:
                                left_chars.append(ch)
                            elif ch["bbox"][0] >= rx1 - 1.5:
                                right_chars.append(ch)
                if left_chars and right_chars:
                    gap_pt = float(right_chars[0]["bbox"][0] - left_chars[-1]["bbox"][2])
                else:
                    gap_pt = 0.0
                cand_gaps[start + li] = gap_pt

    assert np.all(cand_gaps > 5.0), f"Invalid zero/tiny gap detected for {entity_kind} / {font_path}: min={cand_gaps.min()}"

    obs_gaps = cand_gaps[sample_indices]
    by_tol = []
    for tol in tolerances_pt:
        counts = np.sum(np.abs(cand_gaps[None, :] - obs_gaps[:, None]) <= tol, axis=1)
        counts = np.maximum(counts, 1)
        rem_bits = np.log2(counts)
        mean_cnt = float(np.mean(counts))
        mean_rem = float(np.mean(rem_bits))
        by_tol.append({
            "tolerance_pt": tol,
            "mean_matches": round(mean_cnt, 2),
            "median_matches": round(float(np.median(counts)), 1),
            "elimination_pct": round((1.0 - mean_cnt / n_total) * 100.0, 2),
            "remaining_bits": round(mean_rem, 3),
            "leaked_bits": round(max(0.0, h0 - mean_rem), 3),
        })

    return {
        "font_size_pt": font_size,
        "initial_entropy_bits": round(h0, 3),
        "by_tolerance": by_tol,
        "fixed_width_safe": {"matches": n_total, "leaked_bits": 0.0},
    }


def run_all() -> dict[str, Any]:
    corpora = build_corpora(n=1000, seed=42)
    rng = random.Random(777)
    sample_idxs = sorted(rng.sample(range(1000), 30))

    fonts_info = []
    for sp in FONT_SPECS:
        fonts_info.append({**sp, "path": resolve_font_path(sp["family"])})

    matrix_results: list[dict[str, Any]] = []
    for fspec in fonts_info:
        for ent_kind in ("names", "emails", "dates_ids"):
            cands = corpora[ent_kind]
            targs = [cands[i] for i in sample_idxs]
            rast = eval_raster_oracle(fspec["path"], ent_kind, cands, targs, font_size=22)
            vect = eval_vector_pdf_oracle(fspec["path"], ent_kind, cands, sample_idxs, font_size=11.0)
            matrix_results.append({
                "font_key": fspec["key"],
                "font_label": fspec["label"],
                "entity": ent_kind,
                "raster_22pt": rast,
                "vector_pdf_11pt": vect,
            })

    # Font-size sensitivity sweep on Carlito (Calibri) and Roboto over N=1,000 names
    size_sweep: list[dict[str, Any]] = []
    names = corpora["names"]
    name_targs = [names[i] for i in sample_idxs]
    for fk in ("carlito", "roboto"):
        fspec = next(x for x in fonts_info if x["key"] == fk)
        for pt in (11, 14, 18, 22):
            r = eval_raster_oracle(fspec["path"], "names", names, name_targs, font_size=pt, tolerances=(0.0, 1.0))
            size_sweep.append({
                "font_key": fk,
                "font_label": fspec["label"],
                "font_size_pt": pt,
                "tol_0_elim_pct": r["by_tolerance"][0]["elimination_pct"],
                "tol_0_leaked_bits": r["by_tolerance"][0]["leaked_bits"],
                "tol_1_elim_pct": r["by_tolerance"][1]["elimination_pct"],
                "tol_1_leaked_bits": r["by_tolerance"][1]["leaked_bits"],
            })

    return {
        "n_candidates": 1000,
        "sample_targets": len(sample_idxs),
        "initial_entropy_bits": round(math.log2(1000), 3),
        "fonts": fonts_info,
        "matrix": matrix_results,
        "size_sweep": size_sweep,
    }


if __name__ == "__main__":
    print(json.dumps(run_all(), indent=2))
