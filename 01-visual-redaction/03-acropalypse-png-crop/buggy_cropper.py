"""Lab 01-03 (Part A): Synthetic screenshot generator, CVE-2023-21036 in-place cropper & PNG sanitizer."""

from __future__ import annotations

import io
import struct
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

MONO_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SANS_FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
SANS_BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"

PNG_SIG = b"\x89PNG\r\n\x1a\n"


def generate_synthetic_screenshot(
    secret_code: str = "TOKEN-9F4A-77C2",
    width: int = 640,
    height: int = 480,
    seed: int = 42,
) -> Image.Image:
    """Create a rich synthetic UI screenshot whose PNG stream spans multiple DEFLATE blocks."""
    rng = np.random.default_rng(seed)

    # Subtle textured slate background (ensures realistic multi-block zlib entropy ~250-450 KB)
    yy, xx = np.mgrid[0:height, 0:width]
    base_r = 232 + ((xx * 3 + yy * 5) % 9) - 4 + rng.integers(-6, 7, size=(height, width))
    base_g = 236 + ((xx * 5 + yy * 2) % 9) - 4 + rng.integers(-6, 7, size=(height, width))
    base_b = 242 + ((xx * 2 + yy * 7) % 9) - 4 + rng.integers(-6, 7, size=(height, width))
    bg = np.stack([base_r, base_g, base_b], axis=2)
    bg = np.clip(bg, 0, 255).astype(np.uint8)

    img = Image.fromarray(bg, mode="RGB")
    draw = ImageDraw.Draw(img)

    hdr_font = ImageFont.truetype(SANS_BOLD, 20)
    body_font = ImageFont.truetype(SANS_FONT, 16)
    secret_font = ImageFont.truetype(MONO_FONT, 36)
    sub_font = ImageFont.truetype(MONO_FONT, 18)

    # Public upper region (kept after crop)
    draw.rectangle((0, 0, width, 54), fill=(22, 30, 46))
    draw.text((22, 16), "SYNTHETIC WORKSPACE DASHBOARD (PUBLIC TOP HALF)", font=hdr_font, fill=(241, 245, 249))

    for i, label in enumerate([
        "Build Status: PASSING   |   Region: local-sandbox",
        "Public Metrics: 1,420 req/min   |   Latency p95: 18 ms",
        "Crop Line Below -> User assumes bottom card is deleted",
    ]):
        y = 74 + i * 38
        draw.rectangle((22, y, width - 22, y + 30), fill=(255, 255, 255), outline=(198, 206, 218), width=1)
        draw.text((34, y + 6), label, font=body_font, fill=(30, 41, 59))

    # Divider line indicating typical crop boundary around y = 200
    draw.line((18, 204, width - 18, 204), fill=(180, 83, 9), width=2)
    draw.text((22, 212), "--- CROP BOUNDARY (Y=200) ---", font=body_font, fill=(180, 83, 9))

    # Sensitive bottom region (cropped out visually, yet recoverable via trailing DEFLATE bytes)
    draw.rectangle((22, 250, width - 22, height - 22), fill=(18, 24, 38), outline=(56, 72, 98), width=3)
    draw.text((42, 272), "CONFIDENTIAL SYNTHETIC PAYLOAD (CROPPED REGION)", font=hdr_font, fill=(248, 196, 113))
    draw.rectangle((40, 314, width - 40, 404), fill=(248, 250, 252), outline=(203, 213, 225), width=2)
    draw.text((58, 338), secret_code, font=secret_font, fill=(15, 23, 42))
    draw.text((42, 424), "REF: ACROPALYPSE-DEMO-CVE-2023-21036", font=sub_font, fill=(148, 163, 184))

    return img


def save_png_bytes(img: Image.Image, idat_chunk_size: int = 32768) -> bytes:
    """Serialize an RGB Image to PNG with standard zlib compression and bounded IDAT chunks."""
    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=6)
    raw = buf.getvalue()
    # Optionally re-chunk IDAT into fixed chunk sizes so trailing data mimics realistic multi-IDAT files
    if idat_chunk_size <= 0:
        return raw

    pos = 8
    pre_chunks: list[bytes] = []
    idat_payload = bytearray()
    post_chunks: list[bytes] = []
    seen_iend = False
    while pos + 12 <= len(raw):
        clen = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8]
        cdata = raw[pos + 8 : pos + 8 + clen]
        chunk_end = pos + 12 + clen
        if ctype == b"IDAT":
            idat_payload.extend(cdata)
        elif ctype == b"IEND":
            post_chunks.append(raw[pos:chunk_end])
            seen_iend = True
            break
        elif not idat_payload:
            pre_chunks.append(raw[pos:chunk_end])
        else:
            post_chunks.append(raw[pos:chunk_end])
        pos = chunk_end

    if not seen_iend:
        return raw

    out = bytearray(PNG_SIG)
    for c in pre_chunks:
        out.extend(c)
    for i in range(0, len(idat_payload), idat_chunk_size):
        part = bytes(idat_payload[i : i + idat_chunk_size])
        crc = zlib.crc32(b"IDAT" + part) & 0xFFFFFFFF
        out.extend(struct.pack(">I", len(part)) + b"IDAT" + part + struct.pack(">I", crc))
    for c in post_chunks:
        out.extend(c)
    return bytes(out)


def vulnerable_inplace_crop(
    orig_png_path: Path | str,
    out_png_path: Path | str,
    crop_box: tuple[int, int, int, int] = (0, 0, 640, 200),
) -> dict:
    """Simulate CVE-2023-21036: overwrite cropped PNG at offset 0 without truncating original file."""
    orig_bytes = Path(orig_png_path).read_bytes()
    with Image.open(io.BytesIO(orig_bytes)) as im:
        cropped = im.crop(crop_box)
        crop_bytes = save_png_bytes(cropped)

    if len(crop_bytes) >= len(orig_bytes):
        # Pad original screenshot wouldn't be shorter; ensure cropped is smaller
        combined = crop_bytes
        trailing = 0
    else:
        combined = crop_bytes + orig_bytes[len(crop_bytes) :]
        trailing = len(orig_bytes) - len(crop_bytes)

    out_path = Path(out_png_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(combined)
    return {
        "orig_bytes": len(orig_bytes),
        "cropped_bytes": len(crop_bytes),
        "combined_bytes": len(combined),
        "trailing_bytes": trailing,
        "crop_box": crop_box,
    }


def sanitize_png(in_png_path: Path | str, out_png_path: Path | str) -> dict:
    """Strip all trailing bytes after the first valid IEND chunk."""
    raw = Path(in_png_path).read_bytes()
    if not raw.startswith(PNG_SIG):
        raise ValueError("Input file does not start with PNG signature")

    pos = 8
    iend_end = len(raw)
    while pos + 12 <= len(raw):
        clen = struct.unpack(">I", raw[pos : pos + 4])[0]
        ctype = raw[pos + 4 : pos + 8]
        chunk_end = pos + 12 + clen
        if chunk_end > len(raw):
            break
        if ctype == b"IEND":
            iend_end = chunk_end
            break
        pos = chunk_end

    clean = raw[:iend_end]
    out = Path(out_png_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(clean)
    return {
        "input_bytes": len(raw),
        "sanitized_bytes": len(clean),
        "stripped_bytes": len(raw) - len(clean),
    }
