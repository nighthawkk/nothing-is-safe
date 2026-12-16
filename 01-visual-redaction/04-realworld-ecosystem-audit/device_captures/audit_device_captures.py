"""Audit drop-in redacted samples from macOS Preview, iOS/Android Markup, Slack, or Discord."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

DIR = Path(__file__).resolve().parent
TRACK_DIR = DIR.parents[1]
AUDITOR_DIR = TRACK_DIR / "auditor"
if str(AUDITOR_DIR) not in sys.path:
    sys.path.insert(0, str(AUDITOR_DIR))

import redaction_audit  # type: ignore[import-not-found]


def _exif_summary(path: Path) -> dict[str, Any]:
    try:
        out = subprocess.check_output(["exiftool", "-j", str(path)], text=True, stderr=subprocess.DEVNULL)
        rows = json.loads(out)
        if not rows:
            return {}
        rec = rows[0]
        interesting = [
            k for k in rec.keys()
            if k not in ("SourceFile", "FileName", "Directory", "FileSize", "FileModifyDate", "FileAccessDate", "FileInodeChangeDate", "FilePermissions", "ExifToolVersion")
            and any(tag in k.lower() for tag in ("comment", "software", "creator", "author", "producer", "profile", "xmp", "exif", "makernote", "apple", "offset", "crop"))
        ]
        return {k: rec[k] for k in interesting[:20]}
    except Exception:
        return {}


def audit_directory(samples_dir: Path, out_json: Path) -> dict[str, Any]:
    exts = {".png", ".jpg", ".jpeg", ".webp", ".pdf"}
    files = sorted(p for p in samples_dir.iterdir() if p.is_file() and p.suffix.lower() in exts)
    records: list[dict[str, Any]] = []
    for p in files:
        rep = redaction_audit.audit_file(p)
        rep["exif_tags"] = _exif_summary(p)
        records.append(rep)

    payload = {
        "samples_dir": str(samples_dir),
        "sample_count": len(records),
        "failed_count": sum(1 for r in records if r["status"] == "FAIL"),
        "passed_count": sum(1 for r in records if r["status"] == "PASS"),
        "samples": records,
    }
    out_json.write_text(json.dumps(payload, indent=2))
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
