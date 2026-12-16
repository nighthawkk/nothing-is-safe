"""Audit drop-in redacted samples from macOS Preview, iOS/Android Markup, Slack, or Discord."""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from PIL import Image

DIR = Path(__file__).resolve().parent
ECOSYSTEM_DIR = DIR.parent
TRACK_DIR = DIR.parents[1]
AUDITOR_DIR = TRACK_DIR / "auditor"
for p in (
    str(AUDITOR_DIR),
    str(ECOSYSTEM_DIR),
    str(TRACK_DIR / "01-blur-pixelation-swirl"),
    str(TRACK_DIR / "02-blackbox-pdf-highlighter"),
    str(TRACK_DIR / "03-acropalypse-png-crop"),
):
    if p not in sys.path:
        sys.path.insert(0, p)

import acropalypse_recover  # type: ignore[import-not-found]
import common  # type: ignore[import-not-found]
import compression_study  # type: ignore[import-not-found]
import depix_lab  # type: ignore[import-not-found]
import highlighter  # type: ignore[import-not-found]
import redaction_audit  # type: ignore[import-not-found]


def _exif_summary(path: Path) -> dict[str, Any]:
    try:
        out = subprocess.check_output(["exiftool", "-j", str(path)], text=True, stderr=subprocess.DEVNULL)
        rows = json.loads(out)
        if not rows:
            return {}
        rec = rows[0]
        interesting = [
            k
            for k in rec.keys()
            if k
            not in (
                "SourceFile",
                "FileName",
                "Directory",
                "FileSize",
                "FileModifyDate",
                "FileAccessDate",
                "FileInodeChangeDate",
                "FilePermissions",
                "ExifToolVersion",
            )
            and any(
                tag in k.lower()
                for tag in (
                    "comment",
                    "software",
                    "creator",
                    "artist",
                    "author",
                    "producer",
                    "profile",
                    "xmp",
                    "exif",
                    "makernote",
                    "apple",
                    "offset",
                    "crop",
                )
            )
        ]
        return {k: rec[k] for k in interesting[:25]}
    except Exception:
        return {}


def _extract_exif_thumbnail_info(path: Path) -> dict[str, Any]:
    try:
        raw = subprocess.check_output(["exiftool", "-b", "-ThumbnailImage", str(path)], stderr=subprocess.DEVNULL)
        if raw.startswith(b"\xff\xd8"):
            with Image.open(io.BytesIO(raw)) as im:
                w, h = im.size
            return {
                "has_exif_thumbnail": True,
                "thumbnail_bytes": len(raw),
                "thumbnail_size": [w, h],
            }
    except Exception:
        pass
    return {"has_exif_thumbnail": False, "thumbnail_bytes": 0, "thumbnail_size": None}


def _run_targeted_recovery(path: Path, rep: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    ext = path.suffix.lower()
    codes = {f["code"] for f in rep.get("findings", [])}
    name_low = path.name.lower()

    if ext == ".pdf":
        texts: list[str] = []
        try:
            with pymupdf.open(str(path)) as doc:
                for pg in doc:
                    texts.append(pg.get_text("text"))
        except Exception:
            pass
        try:
            pdftxt = subprocess.check_output(["pdftotext", str(path), "-"], text=True, stderr=subprocess.DEVNULL)
            texts.append(pdftxt)
        except Exception:
            pass
        joined = "\n".join(texts)
        targets = ["SYNTH-TOK-7741-B9E2", "maya.patel@acme-synth.example", "Ananya Verma"]
        found = [t for t in targets if t in joined]
        out["pdf_text_survival"] = {"found_secrets": found, "survival_count": len(found), "total_targets": len(targets)}
        return out

    # Image recovery checks
    with Image.open(path) as im:
        arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
    h, w = arr.shape[:2]

    hl_findings = [f for f in rep.get("findings", []) if f.get("code") == "ALPHA_HIGHLIGHTER_LEAK"]
    if hl_findings or "highlighter" in name_low or "markup" in name_low:
        rois = []
        for f in hl_findings:
            bbox = tuple(int(v) for v in f["bbox"])
            _, info = highlighter.recover_alpha_highlighter(arr, bbox=bbox)
            rois.append(
                {
                    "bbox": list(bbox),
                    "delta_levels": info["delta_levels"],
                    "recoverable": info["recoverable"],
                }
            )
        if not rois and "highlighter" in name_low:
            sx, sy = w / 760.0, h / 260.0
            for label, (x0, y0, x1, y1) in (("band_95", (24, 96, 364, 176)), ("band_98", (396, 96, 736, 176))):
                sb = (int(round(x0 * sx)), int(round(y0 * sy)), int(round(x1 * sx)), int(round(y1 * sy)))
                _, info = highlighter.recover_alpha_highlighter(arr, bbox=sb)
                rois.append({"band": label, "bbox": list(sb), "delta_levels": info["delta_levels"], "recoverable": info["recoverable"]})
        if rois:
            out["highlighter_recovery"] = rois

    if "MOSAIC_PIXELATION_DETECTED" in codes or "pix" in name_low or "depix" in name_low:
        ref_strip = common.render_token_strip("K7M4-P9R2", font_size=36, pad=24)
        rh, rw = ref_strip.shape[:2]
        rw_pad = ((rw + 7) // 8) * 8
        rh_pad = ((rh + 7) // 8) * 8
        work_arr = arr
        if (h, w) != (rh_pad, rw_pad):
            work_arr = np.asarray(Image.fromarray(arr).resize((rw_pad, rh_pad), Image.Resampling.BILINEAR), dtype=np.uint8)
        det_b, ox, oy = compression_study.detect_grid_compression_tolerant(work_arr)
        pred, _, depix_info = depix_lab.decode_pixelated_text_beam(
            work_arr, block_size=det_b, offset_x=ox, offset_y=oy, n_chars=9
        )
        out["depix_recovery"] = {
            "detected_grid": [det_b, ox, oy],
            "predicted_token": pred,
            "target_token": "K7M4-P9R2",
            "char_acc_pct": round(common.char_accuracy("K7M4-P9R2", pred) * 100.0, 2),
            "mse": round(float(depix_info["residual_block_mse"]), 6),
        }

    if "ACROPALYPSE_TRAILING_BYTES" in codes:
        try:
            _, stats = acropalypse_recover.recover_acropalypse(path.read_bytes(), orig_width=640, orig_height=480)
            out["acropalypse_recovery"] = stats
        except Exception as exc:
            out["acropalypse_recovery"] = {"error": str(exc)}

    return out


def audit_directory(samples_dir: Path, out_json: Path) -> dict[str, Any]:
    exts = {".png", ".jpg", ".jpeg", ".webp", ".pdf"}
    files = sorted(p for p in samples_dir.iterdir() if p.is_file() and p.suffix.lower() in exts)
    records: list[dict[str, Any]] = []
    for p in files:
        rep = redaction_audit.audit_file(p)
        rep["file_bytes"] = p.stat().st_size
        rep["exif_tags"] = _exif_summary(p)
        rep["exif_thumbnail"] = _extract_exif_thumbnail_info(p)
        rep["targeted_recovery"] = _run_targeted_recovery(p, rep)
        records.append(rep)

    payload = {
        "samples_dir": str(samples_dir),
        "sample_count": len(records),
        "failed_count": sum(1 for r in records if r["status"] == "FAIL"),
        "passed_count": sum(1 for r in records if r["status"] == "PASS"),
        "samples": records,
    }
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit optional OS/platform redaction captures.")
    parser.add_argument("--samples-dir", type=Path, default=DIR / "samples")
    parser.add_argument("--out", type=Path, default=DIR / "capture_results.json")
    args = parser.parse_args()

    args.samples_dir.mkdir(parents=True, exist_ok=True)
    res = audit_directory(args.samples_dir, args.out)
    print(f"Audited {res['sample_count']} capture(s): FAIL={res['failed_count']}, PASS={res['passed_count']}")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
