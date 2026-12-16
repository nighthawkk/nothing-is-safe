"""CLI runner for Lab 01-03: aCropalypse (CVE-2023-21036) trailing-DEFLATE crop recovery."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

import acropalypse_recover
import buggy_cropper


def run_demo(out_dir: Path, secret_code: str = "TOKEN-9F4A-77C2", crop_height: int = 200) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    orig_path = out_dir / "original_screenshot.png"
    vuln_path = out_dir / "cropped_vulnerable.png"
    clean_path = out_dir / "cropped_sanitized.png"
    rec_path = out_dir / "acropalypse_recovered.png"

    orig_img = buggy_cropper.generate_synthetic_screenshot(secret_code=secret_code, width=640, height=480)
    orig_path.write_bytes(buggy_cropper.save_png_bytes(orig_img, idat_chunk_size=32768))

    crop_stats = buggy_cropper.vulnerable_inplace_crop(orig_path, vuln_path, crop_box=(0, 0, 640, crop_height))
    vuln_bytes = vuln_path.read_bytes()
    audit = acropalypse_recover.audit_png_trailing(vuln_bytes)

    recovered_arr, rec_stats = acropalypse_recover.recover_acropalypse(
        vuln_bytes, orig_width=640, orig_height=480, channels=3
    )
    Image.fromarray(recovered_arr).save(rec_path)

    # Compare recovered bottom rows against original image
    orig_arr = np.asarray(orig_img, dtype=np.uint8)
    srow = rec_stats["start_recovered_row"] + 2
    if srow < 480:
        mae = float(np.mean(np.abs(orig_arr[srow:].astype(np.float64) - recovered_arr[srow:].astype(np.float64))))
    else:
        mae = 0.0

    san_stats = buggy_cropper.sanitize_png(vuln_path, clean_path)
    clean_audit = acropalypse_recover.audit_png_trailing(clean_path.read_bytes())

    print(
        f"[aCropalypse] orig={crop_stats['orig_bytes']}B | crop={crop_stats['cropped_bytes']}B | "
        f"trailing={audit['trailing_bytes']}B | vulnerable={audit['is_vulnerable']}"
    )
    print(
        f"[Recovery]    resync=(byte={rec_stats['resync_byte_offset']}, bit={rec_stats['resync_bit_shift']}) | "
        f"rows={rec_stats['recovered_rows']}/{rec_stats['total_rows']} ({rec_stats['recovery_pct']}%) | "
        f"bottom MAE={mae:.2f}"
    )
    print(
        f"[Sanitized]   stripped={san_stats['stripped_bytes']}B | trailing={clean_audit['trailing_bytes']}B | "
        f"vulnerable={clean_audit['is_vulnerable']}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Lab 01-03: aCropalypse PNG Crop Recovery")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).parent / "outputs")
    parser.add_argument("--secret", default="TOKEN-9F4A-77C2")
    parser.add_argument("--crop-height", type=int, default=200)
    args = parser.parse_args()
    run_demo(args.out_dir, secret_code=args.secret, crop_height=args.crop_height)


if __name__ == "__main__":
    main()
