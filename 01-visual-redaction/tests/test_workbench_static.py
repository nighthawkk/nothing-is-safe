"""Local Playwright verification of the assembled Track 01 static workbench bundle."""

from __future__ import annotations

import functools
import http.server
import re
import shutil
import socketserver
import threading
from pathlib import Path

import pytest

TRACK_DIR = Path(__file__).resolve().parents[1]
DEMO_HTML = TRACK_DIR / "demo" / "index.html"
PAPER_DIR = TRACK_DIR / "paper"


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


def _assemble_pages_bundle(site_dir: Path) -> None:
    """Mirror .github/workflows/pages.yml locally without deploying."""
    (site_dir / "figures").mkdir(parents=True, exist_ok=True)
    shutil.copy2(DEMO_HTML, site_dir / "index.html")
    for fname in ("paper.pdf", "paper_anonymous.pdf", "paper.md"):
        src = PAPER_DIR / fname
        if src.exists():
            shutil.copy2(src, site_dir / fname)
    for fig in (PAPER_DIR / "figures").glob("*.png"):
        shutil.copy2(fig, site_dir / "figures" / fig.name)


def _start_static_server(directory: Path):
    handler = functools.partial(_QuietHandler, directory=str(directory))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def test_workbench_static_ui_accessibility_and_v2_semantics(tmp_path: Path):
    playwright = pytest.importorskip("playwright.sync_api")

    site_dir = tmp_path / "_site"
    _assemble_pages_bundle(site_dir)
    httpd, port = _start_static_server(site_dir)
    base_url = f"http://127.0.0.1:{port}"

    console_errors: list[str] = []
    page_errors: list[str] = []
    post_requests: list[str] = []

    try:
        with playwright.sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
            page = context.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.on("request", lambda req: post_requests.append(req.url) if req.method == "POST" else None)

            page.goto(f"{base_url}/index.html", wait_until="networkidle")

            # 1. Verify no legacy blanket safety strings exist in rendered text
            body_text = page.locator("body").inner_text()
            assert "PASS · SAFE" not in body_text
            assert "Zero redaction leaks" not in body_text
            assert "Download Sanitized PNG" not in body_text

            # 2. Verify local paper link resolves HTTP 200 and external links are intact
            pdf_resp = page.request.get(f"{base_url}/paper.pdf")
            assert pdf_resp.status == 200
            hrefs = page.locator(".top-links a").evaluate_all("els => els.map(e => e.getAttribute('href'))")
            assert "https://arxiv.org/abs/2612.30426" in hrefs
            assert "./paper.pdf" in hrefs
            assert "https://doi.org/10.5281/zenodo.25390185" in hrefs
            assert "https://github.com/nighthawkk/nothing-is-safe" in hrefs

            # 3. Verify every demo card has the 3-item spec strip (Known inputs / What is measured / Cannot establish)
            spec_count = page.locator(".demo-spec").count()
            assert spec_count == 7  # 1A, 1B, 2, 3A, 3B, 4, 5
            for idx in range(spec_count):
                txt = page.locator(".demo-spec").nth(idx).inner_text()
                assert "KNOWN INPUTS" in txt.upper()
                assert "WHAT IS MEASURED" in txt.upper()
                assert "WHAT THE RESULT CANNOT ESTABLISH" in txt.upper()

            # 4. Wide layout check: no horizontal overflow
            overflow_wide = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            assert overflow_wide <= 2

            # 5. Keyboard navigation across tabs + ARIA attributes + live status announcements
            first_tab = page.locator("#btn-tab-swirl-blur")
            first_tab.focus()
            page.keyboard.press("ArrowRight")
            assert page.locator("#btn-tab-depix").get_attribute("aria-selected") == "true"
            assert page.locator("#tab-depix").evaluate("el => el.classList.contains('active')")

            page.keyboard.press("ArrowRight")
            assert page.locator("#btn-tab-highlighter-width").get_attribute("aria-selected") == "true"
            # Verify verified directory sizes & metric definitions in Tab 3B
            tab3_text = page.locator("#tab-highlighter-width").inner_text()
            assert "N = 120" in tab3_text
            assert "N = 500" in tab3_text
            assert "N = 1,000" in tab3_text
            assert "Ink-mask F1" in tab3_text
            assert "Character accuracy" in tab3_text
            assert "Exact-token accuracy" in tab3_text
            assert "Candidate reduction" in tab3_text

            # Tab 4 via ArrowRight: test both downloads
            page.keyboard.press("ArrowRight")
            assert page.locator("#btn-tab-acropalypse").get_attribute("aria-selected") == "true"
            with page.expect_download() as dl_vuln_info:
                page.click("#btn-dl-acro-vuln")
            assert dl_vuln_info.value.suggested_filename == "vulnerable_acropalypse.png"

            with page.expect_download() as dl_clean_info:
                page.click("#btn-dl-acro-clean")
            assert dl_clean_info.value.suggested_filename == "cropped_reencoded_no_trailer.png"
            clean_dl_path = tmp_path / "dl_clean.png"
            dl_clean_info.value.save_as(str(clean_dl_path))
            clean_raw = clean_dl_path.read_bytes()
            assert clean_raw.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82")

            # Focus tablist again after clicking download buttons, then test End & ArrowLeft
            page.locator("#btn-tab-acropalypse").focus()
            page.keyboard.press("End")
            assert page.locator("#btn-tab-auditor").get_attribute("aria-selected") == "true"
            assert page.locator("#audit-report").get_attribute("aria-live") == "polite"

            page.keyboard.press("ArrowLeft")
            assert page.locator("#btn-tab-acropalypse").get_attribute("aria-selected") == "true"
            page.keyboard.press("ArrowRight")
            assert page.locator("#btn-tab-auditor").get_attribute("aria-selected") == "true"

            # 6. Test ALL Tab 5 auditor result states (wait on async canvas.toBlob via Playwright expect)
            expect = playwright.expect
            badge = page.locator("#audit-badge-wrap")
            report = page.locator("#audit-report")

            # (a) Clean full-line control -> no_findings with exact required review wording
            page.click("#btn-fix-clean")
            expect(badge).to_contain_text("[NO BLOCKING ISSUES]")
            expect(report).to_contain_text(
                "No blocking issues detected by the checks run. "
                "Review the redacted area and surrounding layout before sharing."
            )
            rep_clean = report.inner_text()
            assert "NOT CHECKED IN STATIC BROWSER (PYTHON CLI ONLY)" in rep_clean.upper()
            assert "WHAT REMAINS UNKNOWN" in rep_clean.upper()

            # (b) Tight-box warning fixture -> warnings prominent, non-blocking
            page.click("#btn-fix-warn")
            expect(badge).to_contain_text("[WARNINGS · REVIEW REQUIRED]")
            expect(report).to_contain_text("VARIABLE_WIDTH_MASK_BOX")
            rep_warn = report.inner_text()
            assert "WARNINGS / ADVISORIES" in rep_warn.upper()

            # (c) Leaky highlighter -> blocking finding, then Full-Line Bar Export -> clean download
            page.click("#btn-fix-hl")
            expect(badge).to_contain_text("[BLOCKING FINDINGS]")
            expect(report).to_contain_text("ALPHA_HIGHLIGHTER_LEAK")
            with page.expect_download() as dl_bar_info:
                page.click("#btn-safe-export")
            assert dl_bar_info.value.suggested_filename == "full_line_bar_export.png"
            expect(badge).to_contain_text("[NO BLOCKING ISSUES]")

            # (d) Pixelated fixture -> blocking finding
            page.click("#btn-fix-pix")
            expect(badge).to_contain_text("[BLOCKING FINDINGS]")
            expect(report).to_contain_text("MOSAIC_PIXELATION_DETECTED")

            # (e) aCropalypse fixture -> blocking finding
            page.click("#btn-fix-acro")
            expect(report).to_contain_text("ACROPALYPSE_TRAILING_BYTES")
            expect(badge).to_contain_text("[BLOCKING FINDINGS]")

            # (f) Static PDF incomplete fixture AND real PDF file upload (zero POST upload when static)
            page.click("#btn-fix-pdf-incomplete")
            expect(badge).to_contain_text("[INCOMPLETE · NOT VERIFIED]")
            expect(report).to_contain_text("Coverage incomplete")
            expect(report).to_contain_text("pdf_annotation_appearance_overlay")

            # Reset to clean state, then upload a real PDF file to prove state transition with zero POST upload
            page.click("#btn-fix-clean")
            expect(badge).to_contain_text("[NO BLOCKING ISSUES]")
            fake_pdf = tmp_path / "dummy.pdf"
            fake_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
            page.set_input_files("#audit-file", str(fake_pdf))
            expect(badge).to_contain_text("[INCOMPLETE · NOT VERIFIED]")
            expect(report).to_contain_text("Coverage incomplete")
            assert post_requests == [], f"Static mode must not POST files, got: {post_requests}"

            # 7. Narrow layout check (390x844 mobile viewport) on Tab 5 and Tab 1
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(150)
            overflow_narrow_tab5 = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            assert overflow_narrow_tab5 <= 2

            # Home key returns to Tab 1
            page.locator("#btn-tab-auditor").focus()
            page.keyboard.press("Home")
            assert page.locator("#btn-tab-swirl-blur").get_attribute("aria-selected") == "true"
            overflow_narrow_tab1 = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            assert overflow_narrow_tab1 <= 2

            # Live status announcement updated (populated on requestAnimationFrame by announceStatus)
            expect(page.locator("#live-status")).to_have_text(re.compile(r"\S+"))

            browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    assert page_errors == [], f"Unexpected JS page errors: {page_errors}"
    # Ignore 404 from /api/health probe on localhost static server if logged, assert no JS console errors
    non_health_errors = [e for e in console_errors if "/api/health" not in e and "404" not in e]
    assert non_health_errors == [], f"Unexpected console errors: {non_health_errors}"
