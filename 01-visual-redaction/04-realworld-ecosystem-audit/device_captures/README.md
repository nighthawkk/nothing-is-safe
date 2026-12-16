# Optional Proprietary OS & Chat Platform Capture Protocol

Headless Linux sandboxes cannot natively execute proprietary GUI tools (macOS Preview, Apple iOS Markup, Google Android Markup, Adobe Acrobat Pro) or upload media to live messaging apps (Slack, Discord, WhatsApp). To measure those closed-source platforms reproducibly without inventing or assuming behavior:

1. Generate fresh synthetic templates:
   ```bash
   python3 01-visual-redaction/04-realworld-ecosystem-audit/device_captures/generate_templates.py
   ```
   This creates `templates/template_secret_card.png` and `templates/template_secret_memo.pdf`.

2. Redact or crop those synthetic templates on the target OS/app using its default UI tools:
   - **macOS Preview / iOS Markup / Android Markup:** draw a default black marker stroke (`opacity=95%–100%`) or filled box over `SYNTH-KEY-8492-A7`, export PNG/JPEG/PDF, or crop above `Y=300` and save in place.
   - **Messaging pipelines (Slack / Discord / WhatsApp):** upload naive marker-redacted or cropped PNGs using default upload compression and download the served file.

3. Save the exported files under `01-visual-redaction/04-realworld-ecosystem-audit/device_captures/samples/` using descriptive names (for example `ios_markup_marker.jpg`, `macos_preview_redacted.pdf`, `discord_reencoded.webp`) and run:
   ```bash
   python3 01-visual-redaction/04-realworld-ecosystem-audit/device_captures/audit_device_captures.py
   ```

The auditor checks every sample via `redaction_audit.py` and `exiftool` and writes structured findings to `capture_results.json`.
