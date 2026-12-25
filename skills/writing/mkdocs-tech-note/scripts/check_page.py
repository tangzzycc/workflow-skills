#!/usr/bin/env python3
"""Open built pages at desktop and phone width, report rendering problems, and save screenshots.

  python3 check_page.py SITE_DIR "ai-infra/note name/" [more pages] --out /tmp/shots

Reports horizontal overflow, broken images, MathJax errors and script errors. Needs Playwright with
Chromium; set PLAYWRIGHT_BROWSERS_PATH when the browser lives in a project directory.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import re
import sys
import threading
import urllib.parse
from pathlib import Path

SCROLL_JS = """async () => {
  for (let y = 0; y < document.body.scrollHeight; y += 600) { scrollTo(0, y); await new Promise(r => setTimeout(r, 60)); }
  scrollTo(0, 0);
}"""
STATE_JS = """() => ({
  overflow: document.documentElement.scrollWidth - innerWidth,
  broken: [...document.images].filter(i => !i.naturalWidth).map(i => i.getAttribute('src')),
  math: document.querySelectorAll('mjx-merror').length,
})"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("site", type=Path, help="mkdocs output directory")
    ap.add_argument("pages", nargs="+", help="page paths relative to the site root")
    ap.add_argument("--out", type=Path, help="write PNG slices of the article here")
    ap.add_argument("--widths", default="1440,390")
    args = ap.parse_args(argv)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit("Playwright is not installed; page rendering was not checked")

    handler = functools.partial(Quiet, directory=str(args.site.resolve()))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    bad = False
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for page_path in args.pages:
            url = f"http://127.0.0.1:{server.server_port}/" + urllib.parse.quote(page_path.strip("/") + "/")
            for width in (int(w) for w in args.widths.split(",")):
                page = browser.new_page(viewport={"width": width, "height": 1000})
                script_errors: list[str] = []
                page.on("pageerror", lambda e: script_errors.append(str(e)))
                reply = page.goto(url, wait_until="networkidle")
                if not reply or reply.status != 200:
                    sys.exit(f"no such page: {page_path}")
                page.wait_for_timeout(2000)
                page.evaluate(SCROLL_JS)
                page.wait_for_timeout(500)
                s = page.evaluate(STATE_JS)
                ok = s["overflow"] <= 0 and not s["broken"] and not s["math"] and not script_errors
                bad |= not ok
                print(f"{'ok  ' if ok else 'FAIL'} {width:>4}px {page_path}", "" if ok else {**s, "script": script_errors})
                box = page.locator("article").first.bounding_box()
                if args.out and box:
                    args.out.mkdir(parents=True, exist_ok=True)
                    stem = re.sub(r"[^\w.-]+", "_", page_path.strip("/").split("/")[-1])
                    n = max(1, round(box["height"] / (3200 if width > 500 else 5000)))
                    step = box["height"] / n
                    for i in range(n):
                        clip = {"x": max(0, box["x"] - 10), "y": box["y"] + i * step,
                                "width": min(width, box["width"] + 20), "height": step}
                        page.screenshot(path=str(args.out / f"{stem}_{width}_{i}.png"), full_page=True, clip=clip)
                page.close()
        browser.close()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
