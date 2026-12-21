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
    is_chat_hl = any(k in name_low for k in ("probe_chat_highlighter", "discord_highlighter", "whatsapp_std_highlighter", "whatsapp_hd_highlighter", "telegram_highlighter"))
    if hl_findings or is_chat_hl:
        rois = []
        if is_chat_hl and (DIR / "templates" / "probe_chat_highlighter.png").exists():
            ref_hl = np.asarray(Image.open(DIR / "templates" / "probe_chat_highlighter.png").convert("RGB"), dtype=np.float64)
            work = arr.astype(np.float64)
            if (w, h) != (760, 260):
                work = np.asarray(Image.fromarray(arr).resize((760, 260), Image.Resampling.BILINEAR), dtype=np.float64)
            for label, (x0, y0, x1, y1), tref in (("band_95", (24, 96, 364, 176), 6.0), ("band_98", (396, 96, 736, 176), 2.5)):
                ix0, iy0, ix1, iy1 = x0 + 6, y0 + 6, x1 - 6, y1 - 6
                r_roi = ref_hl[iy0:iy1, ix0:ix1]
                r_lum = 0.299 * r_roi[:, :, 0] + 0.587 * r_roi[:, :, 1] + 0.114 * r_roi[:, :, 2]
                true_ink = r_lum < tref
                c_roi = work[iy0:iy1, ix0:ix1]
                c_lum = 0.299 * c_roi[:, :, 0] + 0.587 * c_roi[:, :, 1] + 0.114 * c_roi[:, :, 2]
                int_delta = int(round(float(np.max(c_roi.max(axis=(0, 1)) - c_roi.min(axis=(0, 1))))))
                span = float(c_lum.max() - c_lum.min())
                if int_delta == 0 or span <= 1e-6:
                    ink_f1 = 0.0
                else:
                    norm = (c_lum - float(c_lum.min())) / span * 255.0
                    th = highlighter._otsu_threshold(norm)
                    pred_ink = norm < th
                    tp = int(np.sum(pred_ink & true_ink))
                    fp = int(np.sum(pred_ink & ~true_ink))
                    fn = int(np.sum(~pred_ink & true_ink))
                    ink_f1 = (2.0 * tp) / max(2 * tp + fp + fn, 1)
                rois.append({
                    "band": label,
                    "bbox": [x0, y0, x1, y1],
                    "interior_delta_levels": int_delta,
                    "ink_f1_pct": round(ink_f1 * 100.0, 2),
                    "recoverable": int_delta > 0 and ink_f1 > 0.5,
                })
        else:
            for f in hl_findings:
                bbox = tuple(int(v) for v in f["bbox"])
                _, info = highlighter.recover_alpha_highlighter(arr, bbox=bbox)
                rois.append({
                    "bbox": list(bbox),
                    "delta_levels": info["delta_levels"],
                    "recoverable": info["recoverable"],
                })
        if rois:
            out["highlighter_recovery"] = rois

    if "ios_markup_highlighter" in name_low and (w, h) == (760, 420):
        gray_full = 0.299 * arr[:, :, 0].astype(np.float64) + 0.587 * arr[:, :, 1].astype(np.float64) + 0.114 * arr[:, :, 2].astype(np.float64)
        core = gray_full[168:195, 70:288]
        edge_left = gray_full[168:195, 34:52]
        edge_right = gray_full[168:195, 307:343]
        out["multipass_stroke_analysis"] = {
            "core_median_lum": round(float(np.median(core)), 2),
            "core_max_lum": round(float(np.max(core)), 2),
            "feathered_left_max_lum": round(float(np.max(edge_left)), 2),
            "feathered_right_max_lum": round(float(np.max(edge_right)), 2),
        }

    if any(k in name_low for k in ("black_shape", "pen_tight")) and (w, h) == (760, 420):
        import math
        from PIL import ImageDraw, ImageFont
        import multifont_corpus  # type: ignore[import-not-found]

        tb = arr[244:268, :]
        g = 0.299 * tb[:, :, 0].astype(np.float64) + 0.587 * tb[:, :, 1].astype(np.float64) + 0.114 * tb[:, :, 2].astype(np.float64)
        col_min = np.min(g, axis=0)
        # Left anchor: rightmost dark column of "for" (x<=250); right anchor: leftmost dark column of "under" after white gap
        lx = max(x for x in range(240, 251) if col_min[x] < 180)
        white_after = [x for x in range(370, 382) if col_min[x] > 230]
        if white_after:
            rx = min(x for x in range(max(white_after) + 1, 390) if col_min[x] < 180)
            obs_gap = int(rx - lx)
            font = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 18)
            prefix = "Disbursement approved for "
            suffix = " under audit ref #4092."
            cands = multifont_corpus.build_corpora(n=1000, seed=42)["names"]
            w_pre = int(round(font.getlength(prefix.rstrip())))
            gaps = []
            for c in cands:
                im_c = Image.new("RGB", (760, 60), (255, 255, 255))
                dc = ImageDraw.Draw(im_c)
                dc.text((34, 18), prefix + c + suffix, font=font, fill=(15, 23, 42))
                ac = np.asarray(im_c)
                gc = 0.299 * ac[:, :, 0] + 0.587 * ac[:, :, 1] + 0.114 * ac[:, :, 2]
                w_mid = int(round(font.getlength(prefix + c + " ")))
                lc = np.where(np.min(gc[:, 34 : 34 + w_pre + 2], axis=0) < 180)[0] + 34
                rc = np.where(np.min(gc[:, 34 + w_mid - 2 : 700], axis=0) < 180)[0] + 34 + w_mid - 2
                gaps.append(int(rc[0] - lc[-1]))
            gaps_arr = np.array(gaps)
            m0 = [c for c, gg in zip(cands, gaps_arr) if abs(gg - obs_gap) <= 0]
            m1 = [c for c, gg in zip(cands, gaps_arr) if abs(gg - obs_gap) <= 1]
            out["width_oracle_recovery"] = {
                "target": "Ananya Verma",
                "corpus_size": 1000,
                "font": "Liberation Sans 18pt",
                "observed_anchor_gap_px": obs_gap,
                "tol_0_matches": len(m0),
                "tol_0_elim_pct": round((1.0 - len(m0) / 1000.0) * 100.0, 2),
                "tol_0_leaked_bits": round(math.log2(1000) - math.log2(max(len(m0), 1)), 2),
                "tol_1_matches": len(m1),
                "tol_1_elim_pct": round((1.0 - len(m1) / 1000.0) * 100.0, 2),
                "tol_1_leaked_bits": round(math.log2(1000) - math.log2(max(len(m1), 1)), 2),
                "target_in_exact_matches": "Ananya Verma" in m0,
            }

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


def _display_path(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(DIR.resolve()))
    except ValueError:
        return str(p)


def audit_directory(samples_dir: Path, out_json: Path) -> dict[str, Any]:
    exts = {".png", ".jpg", ".jpeg", ".webp", ".pdf"}
    files = sorted(p for p in samples_dir.iterdir() if p.is_file() and p.suffix.lower() in exts)
    records: list[dict[str, Any]] = []
    for p in files:
        rep = redaction_audit.audit_file(p)
        rep["filename"] = p.name
        rep["file"] = _display_path(p)
        rep["file_bytes"] = p.stat().st_size
        rep["exif_tags"] = _exif_summary(p)
        rep["exif_thumbnail"] = _extract_exif_thumbnail_info(p)
        rep["targeted_recovery"] = _run_targeted_recovery(p, rep)
        records.append(rep)

    payload = {
        "schema_version": redaction_audit.SCHEMA_VERSION,
        "samples_dir": _display_path(samples_dir),
        "sample_count": len(records),
        "blocking_count": sum(1 for r in records if r["blocking_findings_count"] > 0),
        "no_blocking_count": sum(
            1
            for r in records
            if r["blocking_findings_count"] == 0 and r["coverage_outcome"] == "complete"
        ),
        "warnings_only_count": sum(
            1
            for r in records
            if r["blocking_findings_count"] == 0
            and r["warning_findings_count"] > 0
            and r["coverage_outcome"] == "complete"
        ),
        "incomplete_count": sum(1 for r in records if r["coverage_outcome"] != "complete"),
        "publication_safety_guarantee": False,
        "samples": records,
    }
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit optional OS/platform redaction captures.")
    parser.add_argument("--samples-dir", type=Path, default=DIR / "samples")
    parser.add_argument("--out", type=Path, default=DIR / "capture_results_v2.json")
    args = parser.parse_args()

    args.samples_dir.mkdir(parents=True, exist_ok=True)
    res = audit_directory(args.samples_dir, args.out)
    print(
        f"Audited {res['sample_count']} capture(s): "
        f"blocking={res['blocking_count']}, no_blocking={res['no_blocking_count']} "
        f"(warnings_only={res['warnings_only_count']}), incomplete={res['incomplete_count']}"
    )
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
