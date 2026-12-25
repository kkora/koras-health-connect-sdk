"""Render the public provider setup guide PDF from its HTML source with a local headless Chromium browser.

Usage: python tooling/render_onboarding_guide.py [--browser PATH]

Source: docs/guide/provider-onboarding/setup-guide.html (the reviewed public edition). Output: the PDF next to it.
The HTML is a local file with no external resources, so rendering makes no network requests.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "docs" / "guide" / "provider-onboarding"
SOURCE = FOLDER / "setup-guide.html"
OUTPUT = FOLDER / "KORAS-Health-Connect-SDK-Provider-Account-and-API-Setup-Guide.pdf"
CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "google-chrome",
    "chromium",
    "chromium-browser",
)


def find_browser(explicit: str | None) -> str:
    for candidate in ([explicit] if explicit else []) + list(CANDIDATES):
        if candidate and (Path(candidate).exists() or shutil.which(candidate)):
            return candidate
    raise SystemExit("no Chromium-based browser found; pass --browser")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser")
    args = parser.parse_args()
    browser = find_browser(args.browser)
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(  # local browser, local file
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-pdf-header-footer",
                f"--user-data-dir={profile}",
                f"--print-to-pdf={OUTPUT}",
                SOURCE.resolve().as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )
    data = OUTPUT.read_bytes()
    if not data.startswith(b"%PDF"):
        raise SystemExit("rendering did not produce a PDF")
    pages = data.count(b"/Type /Page") - data.count(b"/Type /Pages")
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({len(data)} bytes, {pages} pages)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
