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

The auditor executes `redaction_audit.py`, inspects `exiftool` tags and embedded `ThumbnailImage` payloads, tests PDF text survival (`pymupdf` + `pdftotext`), recovers alpha-highlighter deltas, runs compression-tolerant Depix decoding, attempts *aCropalypse* DEFLATE reconstruction, and writes structured results to `capture_results.json`.
