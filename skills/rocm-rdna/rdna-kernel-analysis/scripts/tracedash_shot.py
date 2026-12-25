#!/usr/bin/env python3
"""Screenshot an A/B comparison in TraceDash for a note.

  python3 tracedash_shot.py wave OUT.png DIR_A NAME_A DIR_B NAME_B             # ATT captures, wave lanes
  python3 tracedash_shot.py step OUT_PREFIX TRACE_A NAME_A TRACE_B NAME_B [--label "Decode × 1"]
                                                                               # -> PREFIX-step.png, PREFIX-layer.png

wave shows the waves of both kernels on one time axis with the three kinds of waiting coloured apart.
step shows one request, one step and one expanded layer of two Torch Profiler traces.
Starts its own TraceDash with a temporary data directory and stops it at the end. Pass --tracedash when the
executable is not on PATH. Needs Playwright with Chromium.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

READY = '#step-compare[data-ready="1"]'


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=("wave", "step"))
    ap.add_argument("out")
    for side in "ab":
        ap.add_argument(f"path_{side}")
        ap.add_argument(f"name_{side}")
    ap.add_argument("--label", default="", help="step type to select, as shown in the step menu")
    ap.add_argument("--tracedash", default=shutil.which("tracedash"), help="TraceDash executable")
    args = ap.parse_args()
    if not args.tracedash:
        sys.exit("tracedash not found: pass --tracedash /path/to/tracedash")
    from playwright.sync_api import sync_playwright

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    sides = ((args.path_a, args.name_a), (args.path_b, args.name_b))

    def call(path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body else None
        req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read())

    def select(page, selector: str, item: str) -> None:
        """Options may carry a suffix after the capture id."""
        value = page.evaluate("([s, i]) => [...document.querySelectorAll(s + ' option')].find(o => o.value.startsWith(i)).value", [selector, item])
        page.select_option(selector, value)

    with tempfile.TemporaryDirectory() as data_dir, tempfile.TemporaryDirectory() as traces:
        command = "kernel-lab" if args.mode == "wave" else "serve"
        server = subprocess.Popen([args.tracedash, command, "--host", "127.0.0.1", "--port", str(port), "--data-dir", data_dir],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    urllib.request.urlopen(base, timeout=5).close()
                    break
                except OSError:
                    time.sleep(0.3)
            else:
                sys.exit("TraceDash did not start")
            ids = []
            for path, name in sides:
                if args.mode == "wave":
                    ids.append(call("/api/kernel-lab/import-dir", {"path": os.path.abspath(path), "name": name})["capture_id"])
                else:  # the importer only accepts this suffix
                    copy = f"{traces}/{name}.pt.trace.json.gz"
                    shutil.copy(path, copy)
                    got = call("/api/profiles/import-path", {"directory": traces, "paths": [copy]})
                    ids.append(got["profiles"][0]["profile_id"])
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport={"width": 1320, "height": 1000}, device_scale_factor=2)
                page.on("pageerror", lambda e: print("page error:", e))
                page.add_init_script('localStorage.setItem("tracedash_theme","daylight");localStorage.setItem("tracedash_lang","zh")')
                page.goto(base + ("/#kernel-lab" if args.mode == "wave" else "/"), wait_until="networkidle")
                page.add_style_tag(content=".topbar,header{position:static !important}")
                page.wait_for_timeout(2500)
                if args.mode == "wave":
                    page.locator('[data-kl-page="diff"]').first.click()
                    page.wait_for_timeout(2500)
                    select(page, "#kl-diff-base", ids[0])
                    select(page, "#kl-diff-cand", ids[1])
                    page.click("#kl-btn-run-diff")
                    page.wait_for_selector("#kl-ab-host .kl-mix", timeout=180000)
                    page.wait_for_timeout(2000)
                    page.locator("#kl-ab-host").screenshot(path=args.out)
                    print(args.out)
                else:
                    page.locator('[data-view="trace_lab"]').first.click()
                    page.wait_for_selector("#diff-a", timeout=60000)
                    page.wait_for_timeout(3000)
                    select(page, "#diff-a", ids[0])
                    select(page, "#diff-b", ids[1])
                    page.click("#btn-run-diff")
                    page.wait_for_selector(READY, timeout=120000)
                    if args.label:
                        page.select_option("#step-label", label=args.label)
                        page.wait_for_selector(READY, timeout=120000)
                    page.wait_for_timeout(800)
                    page.evaluate("document.querySelector('#step-compare .table-wrap').style.display = 'none'")
                    layer = page.locator("#step-layer-box")
                    top, bottom = page.locator("#step-compare").bounding_box(), layer.bounding_box()
                    layer.evaluate("e => { e.style.visibility = 'hidden'; }")
                    clip = {"x": top["x"], "y": top["y"], "width": top["width"], "height": bottom["y"] - top["y"] + 4}
                    page.screenshot(path=args.out + "-step.png", full_page=True, clip=clip)
                    layer.evaluate("e => { e.style.visibility = ''; e.style.background = '#fff'; e.style.padding = '4px 10px'; }")
                    layer.screenshot(path=args.out + "-layer.png")
                    print(args.out + "-step.png", args.out + "-layer.png")
                browser.close()
        finally:
            server.terminate()
            server.wait()


if __name__ == "__main__":
    main()
