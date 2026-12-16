"""CLI runner for Lab 01-01: Swirl, Gaussian Blur, and Mosaic Pixelation reversal."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image

import blur_lab
import common
import depix_lab
import swirl_lab


def run_demo(out_dir: Path, token: str = "KEY-8492-A7", swirl_strength: float = 2.8, blur_sigma: float = 3.0, block_size: int = 6) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Swirl demo on synthetic document card
    card = common.render_document_card()
    swirled = swirl_lab.apply_swirl(card, strength=swirl_strength)
    est_s, blind_rec = swirl_lab.blind_estimate_swirl(swirled)
    exact_rec = swirl_lab.invert_swirl(swirled, strength=swirl_strength)
    Image.fromarray(card).save(out_dir / "swirl_original.png")
    Image.fromarray(swirled).save(out_dir / "swirl_distorted.png")
    Image.fromarray(blind_rec).save(out_dir / "swirl_blind_recovered.png")
    print(
        f"[Swirl] true={swirl_strength:.2f} | est={est_s:.2f} | "
        f"distorted PSNR={common.psnr(card, swirled):.2f} dB -> "
        f"blind PSNR={common.psnr(card, blind_rec):.2f} dB (exact={common.psnr(card, exact_rec):.2f} dB)"
    )

    # 2. Gaussian blur deconvolution + beam decoding
    strip = common.render_token_strip(token, font_size=36, pad=24)
    blurred = blur_lab.apply_gaussian_blur(strip, sigma=blur_sigma)
    kernel = blur_lab.gaussian_kernel_2d(sigma=blur_sigma)
    rl_rec = blur_lab.richardson_lucy(blurred, kernel, iterations=25)
    decoded_blur, _, mse_blur = blur_lab.decode_blurred_text_beam(blurred, sigma=blur_sigma)
    Image.fromarray(strip).save(out_dir / "blur_original.png")
    Image.fromarray(blurred).save(out_dir / "blur_blurred.png")
    Image.fromarray(rl_rec).save(out_dir / "blur_rl_deconvolved.png")
    print(
        f"[Blur sigma={blur_sigma:.1f}] truth='{token}' -> decoded='{decoded_blur}' "
        f"(acc={common.char_accuracy(token, decoded_blur)*100:.1f}%, "
        f"RL PSNR={common.psnr(strip, rl_rec):.2f} dB vs blurred={common.psnr(strip, blurred):.2f} dB, mse={mse_blur:.6f})"
    )

    # 3. Mosaic pixelation Depix-style block-matching beam decoder
    pixelated = depix_lab.apply_pixelation(strip, block_size=block_size, offset_x=3, offset_y=2)
    decoded_pix, _, pix_info = depix_lab.decode_pixelated_text_beam(pixelated)
    Image.fromarray(pixelated).save(out_dir / "pixel_mosaic.png")
    print(
        f"[Pixelation b={block_size}] detected=(b={pix_info['detected_block_size']}, ox={pix_info['detected_offset_x']}, oy={pix_info['detected_offset_y']}) | "
        f"truth='{token}' -> decoded='{decoded_pix}' (acc={common.char_accuracy(token, decoded_pix)*100:.1f}%)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Lab 01-01: Swirl, Gaussian Blur & Mosaic Pixelation Reversal")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).parent / "outputs")
    parser.add_argument("--token", default="KEY-8492-A7")
    parser.add_argument("--swirl", type=float, default=2.8)
    parser.add_argument("--sigma", type=float, default=3.0)
    parser.add_argument("--block", type=int, default=6)
    args = parser.parse_args()
    run_demo(args.out_dir, token=args.token, swirl_strength=args.swirl, blur_sigma=args.sigma, block_size=args.block)


if __name__ == "__main__":
    main()
