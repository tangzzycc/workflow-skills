#!/usr/bin/env python3
"""Click through the interactive model structure pages of a built site and report what is broken.

  python3 check_structure.py SITE_DIR                       # every model
  python3 check_structure.py SITE_DIR --only qwen4 --shots /tmp/shots

Checks: every flow YAML has an entry on the overview; every link of the overview opens; every part and module
opens under its own address with a title and finite numbers; formulas render; every frame drawn for a module
is clickable; no script errors; no horizontal overflow. It cannot judge whether a drawing is right: look at it.

Needs Playwright with Chromium; set PLAYWRIGHT_BROWSERS_PATH when the browser lives in a project directory.
Exit code 1 when something is broken.
"""
from __future__ import annotations

import argparse
import functools
import http.server
import sys
import threading
from pathlib import Path

LINKS = "[...document.querySelectorAll('a')].map((a) => a.href).filter((h) => h.includes('/structure/model/') && h.includes('#'))"
STATE = """() => {
  const card = document.querySelector('.kf-detail'), text = card.innerText + document.querySelector('.mp-stage').textContent;
  return {title: (card.querySelector('h2') || {}).textContent || '', bad: (text.match(/NaN|undefined|Infinity|\\[object/) || [''])[0], on: document.querySelectorAll('.mp-ring, .mp-area.is-on').length};
}"""
MATH = """() => [...document.querySelectorAll('.mp-math')].flatMap((m) => {
  const all = [...m.querySelectorAll('.kf-tex')], edge = m.getBoundingClientRect().right;
  return [all.some((t) => !t.querySelector('mjx-container')) && 'formula not rendered', m.querySelector('mjx-merror') && 'formula error',
    all.some((t) => t.getBoundingClientRect().right > edge) && 'formula too wide'].filter(Boolean);
})"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("site", type=Path, help="mkdocs output directory")
    ap.add_argument("--base", default="models/structure/", help="path of the overview inside the site")
    ap.add_argument("--flows", type=Path, help="directory of the flow YAML files, to find models missing from the overview")
    ap.add_argument("--only", nargs="*", default=[], help="model ids")
    ap.add_argument("--shots", type=Path, help="write a picture of every module here")
    args = ap.parse_args(argv)
    if not (args.site / args.base / "index.html").exists():
        ap.error(f"no {args.base}index.html under {args.site}")
    try:
        from playwright.sync_api import TimeoutError as Late, sync_playwright
    except ImportError:
        sys.exit("Playwright is not installed; the pages were not checked")
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(args.site.resolve())))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    root, problems = f"http://127.0.0.1:{server.server_port}/{args.base}", []

    def bad(where: str, message: str) -> None:
        problems.append(f"{where}: {message}")
        print("BAD", problems[-1])

    with sync_playwright() as p:
        page = p.chromium.launch().new_page(viewport={"width": 1440, "height": 1000})
        page.on("pageerror", lambda e: bad(page.url.split("#")[-1], f"script error {e}"))

        def opened(url: str) -> bool:
            page.goto("about:blank")
            page.goto(url)
            try:
                page.wait_for_selector(".mp-stage svg[data-ready]", timeout=20000)
                return True
            except Late:
                bad(url.split("#")[-1], "the figure does not appear")
                return False

        page.goto(root)
        page.wait_for_timeout(800)
        links = sorted(set(page.evaluate(LINKS)))
        listed = {u.split("#")[1].split("/")[0].split("?")[0] for u in links}
        for w in (390, 900, 1440):
            page.set_viewport_size({"width": w, "height": 900})
            if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
                bad("overview", f"horizontal overflow at {w}")
        page.set_viewport_size({"width": 1440, "height": 1000})
        for f in sorted(args.flows.glob("*.yml")) if args.flows else []:
            if f.stem not in listed:
                bad(f.stem, "has a YAML file but is missing on the overview, rebuild the data")
        links = [u for u in links if not args.only or u.split("#")[1].split("/")[0].split("?")[0] in args.only]
        for url in links:
            if opened(url) and (found := page.evaluate(STATE)["bad"]):
                bad(url.split("#")[1], f"shows {found}")

        for name in sorted(listed & set(args.only) if args.only else listed):
            if not opened(f"{root}model/#{name}"):
                continue
            info = page.evaluate("""(name) => { const f = MODEL_FLOWS.find((x) => x.id === name); return {
              parts: f.lanes.flatMap((l) => l.nodes.map((n) => n.id)), modules: (f.modules || []).map((m) => m.id),
              areas: [...document.querySelectorAll('.mp-area')].map((a) => a.dataset.module)}; }""", name)
            if not info["modules"]:
                bad(name, "no modules, large frames do not open")
            for m in set(info["modules"]) - set(info["areas"]):
                bad(f"{name}/{m}", "no clickable area on the figure")
            for node in info["parts"] + info["modules"]:
                page.evaluate("(h) => { location.hash = h; }", f"{name}/{node}")
                try:
                    page.wait_for_function("(h) => location.hash.slice(1).split('?')[0] === h && document.querySelector('.mp-ring, .mp-area.is-on')", arg=f"{name}/{node}", timeout=4000)
                except Late:
                    bad(f"{name}/{node}", "does not open under its own address")
                    continue
                state = page.evaluate(STATE)
                if state["bad"] or not state["title"].strip():
                    bad(f"{name}/{node}", f"shows {state['bad'] or 'no title'}")
                if node in info["modules"]:
                    page.wait_for_timeout(350)
                    for message in page.evaluate(MATH):
                        bad(f"{name}/{node}", message)
                    if args.shots:
                        page.locator(".mp-main").screenshot(path=str(args.shots / f"{name}-{node}.png"))
            for w in (390, 900):
                page.set_viewport_size({"width": w, "height": 900})
                if page.evaluate("document.documentElement.scrollWidth > innerWidth"):
                    bad(name, f"horizontal overflow at {w}")
            page.set_viewport_size({"width": 1440, "height": 1000})
            print(f"{name}: {len(info['parts'])} parts, {len(info['modules'])} modules")
    print(f"{len(links)} links, {len(listed)} models on the overview, {len(problems)} problems")
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
