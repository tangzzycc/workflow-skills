#!/usr/bin/env python3
"""Build figures from a kit.cjs module: collect labels, embed font subsets, write SVGs, lint, preview.

Usage: python3 build_figures.py <module.cjs> --out DIR [--only NAME] [--check] [--work DIR]

The module exports {name: {h, w?, seed?, title, desc, draw(k, palette)}}. SVGs go to DIR/<name>.svg;
--check keeps them in the work directory. Needs Node.js 18+ and fonttools[woff]. With Playwright the
script also measures text overlaps in Chromium and writes PNG previews; without it that step is skipped.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parents[1] / "mkdocs-tech-note/scripts/audit_note.py"

OVERLAP_JS = """() => {
  const svg = document.querySelector('svg'), W = svg.viewBox.baseVal.width, H = svg.viewBox.baseVal.height;
  const T = [];
  for (const e of svg.querySelectorAll('text')) {
    const g = e.closest('[data-role=math-label]'), b = e.getBBox(), f = +e.getAttribute('font-size'), y = +e.getAttribute('y');
    T.push({s: e.textContent, g, x0: b.x, x1: b.x + b.width, y0: y - f * .74, y1: y + f * .16});
  }
  const out = [];
  T.forEach((a, i) => {
    if (a.x0 < 6 || a.x1 > W - 6 || a.y0 < 6 || a.y1 > H - 6) out.push('outside canvas: ' + a.s);
    T.slice(i + 1).forEach(b => {
      if (a.g && a.g === b.g) return;
      if (Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0) > .5 && Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0) > .5)
        out.push('text overlap: ' + a.s + ' / ' + b.s);
    });
  });
  return out;
}"""


def find_node() -> str:
    node = os.environ.get("NODE") or shutil.which("node")
    if node:
        return node
    try:
        import playwright
    except ImportError:
        sys.exit("Node.js 18+ not found: put node on PATH or set NODE=/path/to/node")
    return str(Path(playwright.__file__).parent / "driver/node")


def pack_fonts(text: str, out: Path) -> None:
    src = out.with_suffix(".txt")
    src.write_text(text, encoding="utf-8")
    subprocess.run([sys.executable, str(HERE / "prepare_fonts.py"), "--text-file", str(src), "--output", str(out)],
                   check=True, stdout=subprocess.DEVNULL)


def run_kit(node: str, module: Path, fonts: Path, work: Path, mode: str, only: str) -> dict:
    cmd = [node, str(HERE / "kit.cjs"), str(module), str(fonts), str(work), mode] + ([only] if only else [])
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stderr)
    return json.loads(done.stdout)


def load_audit():
    if not AUDIT.exists():
        return None
    spec = importlib.util.spec_from_file_location("audit_note", AUDIT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def browser_checks(svgs: dict[str, Path], width: int) -> dict[str, list[str]] | None:
    """Text overlaps per figure, plus a PNG next to each SVG. None when no browser is available."""
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        return None
    found: dict[str, list[str]] = {}
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Error:
            return None
        page = browser.new_page(viewport={"width": width, "height": 900}, device_scale_factor=1.5)
        for name, svg in svgs.items():
            style = f"<style>body{{margin:0}}svg{{width:{width}px;height:auto;display:block}}</style>"
            page.set_content(style + svg.read_text(encoding="utf-8"))
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(150)
            found[name] = page.evaluate(OVERLAP_JS)
            page.locator("svg").screenshot(path=str(svg.with_suffix(".png")))
        browser.close()
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("module", type=Path)
    ap.add_argument("--out", type=Path, required=True, help="directory that receives <name>.svg")
    ap.add_argument("--only", default="", help="build figures whose name contains this text")
    ap.add_argument("--check", action="store_true", help="do not copy results to --out")
    ap.add_argument("--work", type=Path, help="keep intermediate SVG and PNG files here")
    ap.add_argument("--width", type=int, default=825, help="display width used for previews (default: 825)")
    args = ap.parse_args(argv)

    sys.dont_write_bytecode = True
    work = args.work or Path(tempfile.mkdtemp(prefix="figures-"))
    work.mkdir(parents=True, exist_ok=True)
    node, module = find_node(), args.module.resolve()
    flat = lambda name: name.replace("/", "__")

    base = work / "base.fonts.json"
    pack_fonts("A", base)
    for name, info in run_kit(node, module, base, work, "record", args.only).items():
        pack_fonts(info["text"], work / f"{flat(name)}.fonts.json")
    report = run_kit(node, module, base, work, "write", args.only)
    svgs = {name: work / f"{flat(name)}.svg" for name in report}
    if not svgs:
        sys.exit("no figure matches")

    audit = load_audit()
    overlaps = browser_checks(svgs, args.width)
    if overlaps is None:
        print("note: no Chromium available, text overlaps were not measured and no PNG was written")
    failed = 0
    for name, info in report.items():
        issues = info["warnings"] + (overlaps or {}).get(name, [])
        if audit:
            issues += [e.split("] ", 1)[-1] for e in audit.audit_svg(svgs[name])]
        failed += bool(issues)
        shown = svgs[name].with_suffix(".png") if overlaps is not None and args.work else ""
        print(f"{'FAIL' if issues else 'ok  '} {name}: {info['chars']} chars, {info['labels']} labels {shown}".rstrip())
        for issue in issues:
            print("      -", issue)
        if not args.check:
            dest = args.out / f"{name}.svg"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(svgs[name], dest)
    if not args.work:
        shutil.rmtree(work)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
