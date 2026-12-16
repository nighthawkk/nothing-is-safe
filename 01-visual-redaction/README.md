# Track 01 · Visual & Document Redaction

Image filters, translucent overlays, and naive file cropping often *look* destructive to the human eye while preserving enough mathematical or structural information to recover sensitive content.

---

## Labs in This Track

### `01-blur-pixelation-swirl/` — Blur, Pixelation & Swirl Filters (`Planned`)
- **The Myth:** Applying Gaussian blur, mosaic pixelation, or a swirl distortion permanently destroys text and faces.
- **Technical Attack Mechanics:**
  - *Gaussian / box blur:* Convolution with a known kernel is invertible within noise bounds using Wiener or Richardson–Lucy deconvolution combined with character/document priors.
  - *Mosaic pixelation:* Deterministic block averaging over aligned grids leaks exact block means; matching against rendered glyph templates (Depix-style) or solving linear constraints recovers characters.
  - *Swirl / geometric warps:* Coordinate remappings are near-bijective — inverting the polar angle/radius mapping restores the original spatial geometry.
- **Planned Synthetic Demo:** Generate a synthetic token/invoice image, apply blur, pixelation, and swirl across varying radii/noise levels, and chart the exact threshold where recovery succeeds.
- **How We Evolve:** Replace sensitive regions completely with a solid flat color (or independent cryptographic noise) over a generously padded bounding box — never apply image filters to redact data.

---

### `02-blackbox-pdf-highlighter/` — Black Boxes, Highlighters & Font Width Leaks (`Planned`)
- **The Myth:** Drawing a black rectangle or dark highlighter stroke over text — even after flattening to an image — makes it unrecoverable.
- **Technical Attack Mechanics:**
  - *PDF object overlays:* Naive PDF annotations place black rectangles *above* intact text streams, allowing direct text extraction.
  - *Highlighter alpha blending:* Mobile markup tools often default to `<100%` opacity; histogram/gamma stretching amplifies tiny RGB deltas under the black stroke.
  - *Proportional font width oracle:* Even a 100%-opaque flattened black box leaks the exact pixel width and kerning of the masked string, allowing a font-metrics solver to narrow down dictionary candidates (names, amounts, domains).
- **Planned Synthetic Demo:** A 3-in-1 synthetic redaction auditor: (1) PDF underlying stream extractor, (2) alpha-boost enhancer, and (3) proportional-font width solver on flattened screenshots.
- **How We Evolve:** Use true redaction tools that strip underlying PDF glyphs/objects completely, and mask flattened text with uniform full-line or padded fixed-width bars that conceal string length.

---

### `03-acropalypse-png-crop/` — *aCropalypse* PNG Cropping Recovery (`Planned`)
- **The Myth:** Cropping a screenshot removes the cropped-out region from the file.
- **Technical Attack Mechanics:** In-place file overwrite bugs without truncation (CVE-2023-21036, *aCropalypse*) leave the original image's trailing `IDAT`/DEFLATE compressed stream intact after the new `IEND` chunk. By scanning for valid DEFLATE blocks and resetting the LZ77 window with dummy/background back-references, the lower cropped portion can be reconstructed.
- **Planned Synthetic Demo:** Self-contained simulator producing a cropped PNG with trailing original DEFLATE bytes, plus a raw bitstream resynchronizer that reconstructs the hidden lower half.
- **How We Evolve:** Always write cropped/redacted outputs to a fresh file or buffer and strip any bytes after format EOF markers (`IEND`, `EOI`).
