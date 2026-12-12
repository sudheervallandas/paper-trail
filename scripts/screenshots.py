"""Render the static site to PNG with headless Chromium (Playwright's own browser). Dev tool only.

    pip install -r requirements-dev.txt && playwright install chromium
    python scripts/screenshots.py [site_dir] [out_dir]
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
site = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site"
out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "docs" / "screenshots"
out.mkdir(parents=True, exist_ok=True)
PAGES = {"decisions": "index.html", "audit": "audit.html",
         "explain-INV-1013": "explain/INV-1013.html", "explain-INV-1011": "explain/INV-1011.html",
         "explain-INV-1005": "explain/INV-1005.html"}
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
    for name, rel in PAGES.items():
        page.goto((site / rel).resolve().as_uri())
        page.screenshot(path=str(out / f"{name}.png"), full_page=True)
        print(out / f"{name}.png")
    browser.close()
