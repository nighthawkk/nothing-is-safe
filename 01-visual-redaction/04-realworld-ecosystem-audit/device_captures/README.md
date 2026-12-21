# Proprietary Device & Messaging Capture Protocol

Headless Linux sandboxes cannot natively execute mobile/desktop GUI markup editors (iOS/iPadOS Markup, Android Markup, Google Photos, Samsung Gallery) or upload images through live chat servers (Discord, WhatsApp, Telegram). To measure those closed-source platforms reproducibly using strictly synthetic data:

## 1. Synthetic Templates & Pre-Baked Probes (`templates/`)

Run `generate_templates.py` (or download directly from `templates/`):
```bash
python3 01-visual-redaction/04-realworld-ecosystem-audit/device_captures/generate_templates.py
```

| File | Purpose | Secret / Signal Payload |
| :--- | :--- | :--- |
| `template_secret_card.png` | OS markup & cropping test | Monospace key (`SYNTH-KEY-8492-A7`), proportional name (`Ananya Verma`), bottom zone (`CROP-TOKEN-5519-Z3`) |
| `template_secret_memo.pdf` | Mobile PDF markup & export test | `SYNTH-TOK-7741-B9E2`, `maya.patel@acme-synth.example`, `Ananya Verma` |
| `probe_chat_highlighter.png` | Chat codec survival vs. 95%/98% alpha marker | Disjoint 95% (`Delta=12`, `SYNTH-HL95-4821`) & 98% (`Delta=5`, `SYNTH-HL98-7390`) bands |
| `probe_chat_pixelated_8px.png` | Chat codec & scaler survival under Depix | 8×8 pixelated strip (`K7M4-P9R2`) |
| `probe_chat_acropalypse.png` | Chat PNG passthrough vs. trailer sanitization | 35% crop (`640×168`) retaining ~142 KiB post-`IEND` `IDAT` data (`CROP-TOKEN-5519-Z3`) |
| `probe_chat_exif_thumb.jpg` | EXIF thumbnail & `UserComment` stripping test | Top-half crop (`640×220`) with uncropped `160×120` embedded thumbnail showing `EXIF-SECRET-9182` |

## 2. Capture Checklist

- **iOS / iPadOS Markup:** Open `template_secret_card.png` and `template_secret_memo.pdf` in Photos/Files Markup, draw default Highlighter/Pen black strokes (`100%` opacity and default opacity) over `SYNTH-KEY-8492-A7`, crop above `Y=300` on a separate copy, and save (`ios_markup_highlighter.png`, `ios_markup_pen.png`, `ios_markup_crop.png`, `ios_markup_memo.pdf`).
- **Android Markup / Google Photos / Samsung Gallery:** Repeat highlighter (`android_markup_highlighter.png`), mosaic/pixelize (`android_gallery_mosaic.png`), and crop (`android_photos_crop.png`).
- **Discord & WhatsApp / Telegram (Default vs. HD / Send as Photo):** Upload the 4 `probe_chat_*` files as standard images (and HD where offered), download the delivered files from the chat client, and name them by platform and mode (e.g., `discord_highlighter.png`, `whatsapp_std_pixelated.jpg`, `whatsapp_hd_highlighter.jpg`, `telegram_exif_thumb.jpg`).

## 3. Automated Audit & Targeted Recovery

Place collected samples under `01-visual-redaction/04-realworld-ecosystem-audit/device_captures/samples/` and run:
```bash
python3 01-visual-redaction/04-realworld-ecosystem-audit/device_captures/audit_device_captures.py
```

The auditor executes `redaction_audit.py` (Schema v2.0), inspects `exiftool` tags and embedded `ThumbnailImage` payloads, tests PDF text survival (`pymupdf` + `pdftotext`), recovers alpha-highlighter deltas (6-px eroded Interior Ink F1), runs compression-tolerant Depix decoding, evaluates tight-box proportional font-width leakage, inspects multi-pass iOS highlighter core/edge luminance, attempts *aCropalypse* DEFLATE reconstruction, and writes new results to `capture_results_v2.json` by default (preserving the historical `v1.0.1-track01` record [`capture_results.json`](./capture_results.json) verbatim).

## 4. Checked-In Live Captures (`samples/`, 15 Files)

Fifteen synthetic captures manually collected across **5 platforms** and **9 distinct app/workflow pairings** (Windows: Snipping Tool, Photos, Microsoft Edge PDF; Android: Markup Pen, Photos Crop; iOS: Photos Markup Highlighter, Files PDF Markup; Discord Desktop/Web; WhatsApp Standard Desktop/Web) are checked into `samples/` and recorded in the historical v1.0.1 file [`capture_results.json`](./capture_results.json) (summary merged into [`realworld_results.json`](../../benchmarks/realworld_results.json) under `pillar5_device_and_chat_captures`). Because these 15 files are a targeted convenience set rather than a random population sample, they report descriptive counts only and do not establish a population false-negative rate:

- **v1 Automated Failures (6/15):** `win_edge_pdf_draw.pdf` (`1/1` covered secret under `/Ink`, `3/3` template targets in full PDF text), `ios_markup_memo.pdf` (`2/2` covered secrets under PencilKit `/Stamp` `/AP` stream with empty `/C`, `3/3` in full PDF text), `discord_highlighter.png` (`100.0%` / `94.3%` pixel-level Interior Ink F1 on 1 two-band probe), `discord_pixelated.png` (`1/1` reused token `K7M4-P9R2`, `9/9` chars), `whatsapp_std_highlighter.jpeg` (`97.6%` [97.59%] / `89.3%` [89.33%] pixel-level Interior Ink F1 on 1 two-band probe), and `whatsapp_std_pixelated.jpeg` (`1/1` reused token `K7M4-P9R2`, `9/9` chars, `diff=0`).
- **v1 Automated Passes with Separate Targeted Findings (3/15):** `win_snipping_black_shape.png` and `android_pen_tight.jpg` (opaque cores, yet `129 px` anchor gap retains `28/1,000` exact-match candidates, `log₂(1000/28) ≈ 5.16` bits uniform candidate reduction; `62/1,000` at `±1 px` sensitivity), plus `ios_markup_highlighter_3pass.jpeg` (opaque core `median=0`, feathered stroke end luminance variation `max=36/24`, no proven text recovery). Under Schema v2.0, `win_snipping_black_shape.png` emits non-blocking `INFO` `VARIABLE_WIDTH_MASK_BOX` warnings while all raster exports explicitly record unverified width and visual-edge risks.
- **v1 Automated Passes with No Observed Issue Under Tested Probes (6/15):** Single tested crop captures (`win_photos_crop_inplace.png`, `android_crop.jpg`: 0 trailing bytes and 0 EXIF thumbnails observed on 1 export each; no platform-wide patch claim inferred) and single-upload container probes (`discord_acropalypse.png`, `discord_exif_thumb.jpg`, `whatsapp_std_acropalypse.jpeg`, `whatsapp_std_exif_thumb.jpeg`: 143,118 trailing bytes and 160×120 EXIF thumbnail stripped on 4/4 tested uploads).

