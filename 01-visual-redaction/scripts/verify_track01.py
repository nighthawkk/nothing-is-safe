#!/usr/bin/env python3
"""Single documented local verification command for Track 01.

Runs portable Python tests, auditor v2.0 contract regressions, the deterministic
defensive validation pilot suite, claim-ledger and mutation-rejection checks,
historical evidence SHA-256 immutability checks, offline link checks, and
(when available and not suppressed via --portable-only) the local static
workbench Playwright browser test.

Visibly separates checks run from checks skipped, and explicitly notes
device-dependent manual captures that cannot be reproduced automatically.
"""

from __future__ import annotations

import argparse
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
TRACK_DIR = SCRIPT_DIR.parent
REPO_ROOT = TRACK_DIR.parent


def _run_step(title: str, cmd: list[str]) -> int:
    print(f"\n=== {title} ===", flush=True)
    print("$ " + " ".join(cmd), flush=True)
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT))
    return proc.returncode


def _playwright_chromium_available() -> bool:
    if importlib.util.find_spec("playwright") is None:
        return False
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            "from playwright.sync_api import sync_playwright; "
            "p = sync_playwright().start(); b = p.chromium.launch(headless=True); b.close(); p.stop()",
        ],
        capture_output=True,
        text=True,
    )
    return probe.returncode == 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run all Track 01 local verification checks.")
    parser.add_argument(
        "--portable-only",
        action="store_true",
        help="Skip optional Playwright browser check (visibly reported as skipped).",
    )
    args = parser.parse_args(argv)

    results: list[tuple[str, str]] = []
    any_failed = False

    # Check optional local binaries so skips are visible up front
    opt_bins = {
        "convert (ImageMagick)": shutil.which("convert") is not None,
        "gs (Ghostscript)": shutil.which("gs") is not None,
        "pdftotext": shutil.which("pdftotext") is not None,
        "pdflatex": shutil.which("pdflatex") is not None,
    }
    print("Track 01 Local Verification Environment:", flush=True)
    for name, present in opt_bins.items():
        print(f"  - {name}: {'available' if present else 'NOT installed (dependent checks will skip visibly)'}", flush=True)

    steps: list[tuple[str, list[str]]] = [
        (
            "1. Portable Core, Auditor Contract, Defensive Pilot & Reproducibility Tests",
            [
                sys.executable,
                "-m",
                "pytest",
                "-v",
                "-rs",
                "01-visual-redaction/tests/test_track1.py",
                "01-visual-redaction/tests/test_auditor_contract.py",
                "01-visual-redaction/tests/test_defensive_validation.py",
                "01-visual-redaction/tests/test_reproducibility_and_ledger.py",
            ],
        ),
        (
            "2. Claim-Ledger Consistency & Prose Invariant Verification",
            [sys.executable, "01-visual-redaction/benchmarks/verify_claim_ledger.py"],
        ),
    ]

    for title, cmd in steps:
        rc = _run_step(title, cmd)
        if rc == 0:
            results.append((title, "PASSED"))
        else:
            results.append((title, f"FAILED (exit {rc})"))
            any_failed = True

    browser_title = "3. Static Browser Workbench UI & Accessibility Check (Playwright Chromium)"
    if args.portable_only:
        print(f"\n=== {browser_title} ===")
        print("SKIPPED (--portable-only requested)")
        results.append((browser_title, "SKIPPED (--portable-only)"))
    elif not _playwright_chromium_available():
        print(f"\n=== {browser_title} ===")
        print("SKIPPED (Playwright Chromium not installed locally; install playwright + chromium to enable)")
        results.append((browser_title, "SKIPPED (Playwright Chromium unavailable)"))
    else:
        rc = _run_step(
            browser_title,
            [sys.executable, "-m", "pytest", "-v", "01-visual-redaction/tests/test_workbench_static.py"],
        )
        if rc == 0:
            results.append((browser_title, "PASSED"))
        else:
            results.append((browser_title, f"FAILED (exit {rc})"))
            any_failed = True

    print("\n================ VERIFICATION SUMMARY ================")
    for title, status in results:
        print(f"  [{status}] {title}")
    print("\nDevice-Dependent / External Steps NOT Executed Automatically:")
    print("  - [NOT RUN] Live proprietary OS editor & chat captures (Table X: Windows/Android/iOS/Discord/WhatsApp);")
    print("              stored historical captures were verified by SHA-256 immutability only.")
    print("  - [PENDING] External platform experiments (macOS Preview, Slack, Telegram, future mobile OS updates).")
    print("  - [NOT RUN] Full Pillar 1 GUI binary rerun (GIMP, LibreOffice, Inkscape) and LaTeX/PDF publishing.")
    return 1 if any_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
