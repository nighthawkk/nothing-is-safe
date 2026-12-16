"""CLI runner for Lab 01-02: PDF Overlay, Alpha Highlighter & Flattened Black-Box Width Oracle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

import font_width_oracle
import highlighter
import pdf_overlay


def run_demo(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. PDF overlay audit
    naive_pdf = pdf_overlay.generate_naive_redacted_pdf(out_dir / "naive_redacted.pdf")
    safe_pdf = pdf_overlay.generate_safe_redacted_pdf(out_dir / "safe_redacted.pdf")
    naive_audit = pdf_overlay.audit_pdf_redaction(naive_pdf)
    safe_audit = pdf_overlay.audit_pdf_redaction(safe_pdf)
    print(f"[PDF Overlay] naive vulnerable={naive_audit['vulnerable']} | recovered={naive_audit['recovered_text']}")
    print(f"[PDF Safe]    safe vulnerable={safe_audit['vulnerable']} | recovered={safe_audit['recovered_text']}")

    # 2. Alpha highlighter contrast stretch
    ref_img, bbox = highlighter.render_highlighter_fixture()
    masked_98 = highlighter.apply_alpha_highlighter(ref_img, bbox, alpha=0.98)
    rec_98, info_98 = highlighter.recover_alpha_highlighter(masked_98, bbox=bbox, ref_arr=ref_img)
    masked_100 = highlighter.apply_alpha_highlighter(ref_img, bbox, alpha=1.00)
    _, info_100 = highlighter.recover_alpha_highlighter(masked_100, bbox=bbox, ref_arr=ref_img)
    Image.fromarray(masked_98).save(out_dir / "highlighter_98pct.png")
    Image.fromarray(rec_98).save(out_dir / "highlighter_98pct_recovered.png")
    print(
        f"[Highlighter 98%] delta_levels={info_98['delta_levels']} | "
        f"recoverable={info_98['recoverable']} | bin_acc={info_98['binary_accuracy']*100:.1f}%"
    )
    print(
        f"[Highlighter 100%] delta_levels={info_100['delta_levels']} | recoverable={info_100['recoverable']}"
    )

    # 3. Flattened 100%-opaque black-box proportional font width oracle
    directory = font_width_oracle.build_synthetic_directory(n=500, seed=42)
    target = directory[17]
    tight_img, _ = font_width_oracle.render_redacted_memo(target, mode="tight_box", font_size=22)
    safe_img, _ = font_width_oracle.render_redacted_memo(target, mode="safe_fixed", font_size=22)
    Image.fromarray(tight_img).save(out_dir / "blackbox_tight.png")
    Image.fromarray(safe_img).save(out_dir / "blackbox_safe_fixed.png")

    tight_res = font_width_oracle.crack_blackbox_width(tight_img, directory, font_size=22, tolerance_px=1.0)
    safe_res = font_width_oracle.crack_blackbox_width(safe_img, directory, font_size=22, tolerance_px=1.0)
    print(
        f"[Width Oracle - Tight Box] target='{target}' | gap={tight_res['observed_anchor_gap_px']}px | "
        f"matches={tight_res['matching_count']}/{tight_res['total_candidates']} "
        f"({tight_res['reduction_pct']}% eliminated, leaked={tight_res['leaked_entropy_bits']} bits) | "
        f"in_matches={target in tight_res['matches']} | sample={tight_res['matches'][:5]}"
    )
    print(
        f"[Width Oracle - Safe Fixed] matches={safe_res['matching_count']}/{safe_res['total_candidates']} "
        f"| leaked={safe_res['leaked_entropy_bits']} bits"
    )
    (out_dir / "lab02_report.json").write_text(
        json.dumps({"pdf_naive": naive_audit, "pdf_safe": safe_audit, "highlighter_98": info_98, "width_tight": tight_res}, indent=2)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Lab 01-02: PDF Overlay, Alpha Highlighter & Font-Width Oracle")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).parent / "outputs")
    args = parser.parse_args()
    run_demo(args.out_dir)


if __name__ == "__main__":
    main()
