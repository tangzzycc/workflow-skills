#!/usr/bin/env python3
"""Automated quality & zero-collision auditor for MkDocs Material technical notes.

Checks:
1. Markdown source: English tags, no LaTeX $ in headings, no 3-space nested bullets,
   no MathJax v3 \\text{...\\_...} backslash bug, no local filesystem path leaks.
2. Built HTML (--html): zero raw !!!/???/tips admonitions, zero unparsed tables/fences
   inside admonitions, zero raw $$/$...$ or HTML inside arithmatex, zero raw LaTeX
   leaked into right-hand TOC sidebar, zero broken local links or images.
3. Referenced SVGs: XML validity, embedded Comic Shanns + WenKaiSketch fonts, zero
   combining diacritics (U+0300..U+036F), zero raw LaTeX tokens, painter-order-aware
   text-vs-stroke collision check, visible-character and height limits, and (when fontTools
   is installed) exact glyph coverage.
4. Writing style of the Markdown source (reported as WARN, never fails the audit; skip it for
   faithful translations with --translation): boxes before the opening paragraphs, long
   descriptions, numbered headings, hype words, exclamation marks, heavy bold, long sentences.

Standard library only (Python 3.11+); uses fontTools automatically if available.
"""

from __future__ import annotations

import argparse
import base64
import html
import io
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote

try:
    from fontTools.ttLib import TTFont  # type: ignore
except ImportError:
    TTFont = None

# Split tokens so static portability scanners do not mistake regexes for literal user paths.
LOCAL_PATH_RE = re.compile(
    r"(?:~/|" + "/" + r"home/|" + "/" + r"Users/|本地\s*vLLM|本地源码|本地代码库|本地仓库路径)"
)
RAW_SVG_MATH_RE = re.compile(
    r"_\{|\^\{|\^T|\^2|\^-|->|<=|\balpha_|\bbeta_|\bdelta\b|\btheta\b|\bsqrt\(|(?<!\w)[a-z]_[a-z0-9]\b"
)

# Visible non-space characters allowed per figure. Whole-network figures carry "poster" or
# "network" in the file name.
FIGURE_CHAR_LIMIT = 190
NETWORK_CHAR_LIMIT = 400
MAX_FIGURE_HEIGHT = 900
TRANSLATED_RE = re.compile(r"瓦片|波前|着色器引擎|预填充|工作组")
CODE_LANGS = {"python", "py", "cpp", "c++", "c", "cuda", "hip", "asm", "rust", "js", "ts"}
MAX_CODE_LINES = 25
HYPE_RE = re.compile(r"彻底|极致|完美|碾压|暴降|暴涨|绝技|黄金比例|第一性原理|颠覆|神器|杀手锏|一网打尽|丝滑")


def parse_frontmatter(md_text: str) -> tuple[dict[str, object], str]:
    if not md_text.startswith("---\n"):
        return {}, md_text
    end = md_text.find("\n---\n", 4)
    if end == -1:
        return {}, md_text
    fm_block = md_text[4:end]
    body = md_text[end + 5 :]
    data: dict[str, object] = {}
    cur_list_key: str | None = None
    for line in fm_block.splitlines():
        if re.match(r"^\s*-\s+", line) and cur_list_key:
            val = re.sub(r"^\s*-\s+", "", line).strip().strip("'\"")
            data.setdefault(cur_list_key, []).append(val)  # type: ignore[union-attr]
        elif ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip().strip("'\"")
            if v:
                data[k] = v
                cur_list_key = None
            else:
                data[k] = []
                cur_list_key = k
    return data, body


def audit_markdown(md_path: Path) -> list[str]:
    errs: list[str] = []
    raw = md_path.read_text(encoding="utf-8")
    fm, _ = parse_frontmatter(raw)

    tags = fm.get("tags", [])
    if isinstance(tags, list):
        seen: set[str] = set()
        for t in tags:
            if re.search(r"[\u4e00-\u9fff]", str(t)):
                errs.append(f"[MD] Non-English tag in front matter: {t!r}")
            low = str(t).lower()
            if low in seen:
                errs.append(f"[MD] Duplicate tag in front matter: {t!r}")
            seen.add(low)

    in_fence = False
    for idx, line in enumerate(raw.splitlines(), start=1):
        s = line.lstrip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if re.match(r"^#{1,6}\s+.*\$", line):
            errs.append(f"[MD:L{idx}] Heading contains '$' math (breaks MkDocs TOC): {line.strip()[:80]}")
        if re.match(r"^   [-*] ", line):
            errs.append(f"[MD:L{idx}] 3-space nested sub-bullet (must be 4 spaces in Python-Markdown): {line[:80]}")
        for hit in re.findall(r"\\text\{[^}]*\\_[^}]*\}", line):
            errs.append(f"[MD:L{idx}] MathJax v3 literal backslash bug {hit} (use \\mathrm{{...}})")
        if LOCAL_PATH_RE.search(line):
            errs.append(f"[MD:L{idx}] Potential local path leak: {line.strip()[:90]}")
    return errs


def style_notes(md_path: Path) -> list[str]:
    """Advisory checks for original notes: what makes a note tiring to read."""
    fm, body = parse_frontmatter(md_path.read_text(encoding="utf-8"))
    notes: list[str] = []
    desc = str(fm.get("description", ""))
    if len(desc) > 60:
        notes.append(f"description has {len(desc)} characters, aim for 25-45")

    prose: list[str] = []
    numbered: list[str] = []
    in_fence = in_math = False
    opening_seen = False
    code_len, long_code = -1, 0
    for line in body.splitlines():
        s = line.strip()
        if s.startswith(("```", "~~~")):
            in_fence = not in_fence
            if in_fence:
                lang = re.match(r"[`~]+\s*\{?\.?([\w+-]*)", s)
                code_len = 0 if lang and lang.group(1).lower() in CODE_LANGS else -1
            else:
                long_code += code_len > MAX_CODE_LINES
            continue
        if in_fence and code_len >= 0:
            code_len += 1
        if s.startswith("$$"):
            in_math = in_math != (s.count("$$") == 1)
            continue
        if in_fence or in_math or not s:
            continue
        if re.match(r"^#{2,6}\s+\d+(\.\d+)*[.、]\D", s):
            numbered.append(s)
        if s.startswith("#"):
            continue
        if not opening_seen:
            opening_seen = True
            if re.match(r"^(!!!|\?\?\?)", s):
                notes.append(f"note opens with a box instead of the problem: {s[:50]}")
        if not s.startswith(("|", "<", "[![", "![", "!!!", "???")):
            prose.append(s)
    if numbered:
        notes.append(f"{len(numbered)} numbered headings, e.g. {numbered[0][:40]}")
    text = "\n".join(prose)
    plain = re.sub(r"`[^`]*`|\$[^$]*\$|\]\([^)]*\)", "", text)
    if long_code:
        notes.append(f"{long_code} code blocks over {MAX_CODE_LINES} lines, split them and explain each part")
    for label, hits in (("hype words", HYPE_RE.findall(plain)), ("literally translated terms", TRANSLATED_RE.findall(plain)),
                        ("exclamation marks", re.findall("！", plain))):
        if hits:
            notes.append(f"{len(hits)} {label}: {'、'.join(sorted(set(hits)))}")
    bold = len(re.findall(r"\*\*[^*\n]+\*\*", text))
    if bold > 6 and bold * 1000 > 4 * len(plain):
        notes.append(f"{bold} bold spans in {len(plain)} characters, keep one or two per section")
    long = [x for x in re.split(r"[。！？\n]", plain) if sum("\u4e00" <= c <= "\u9fff" for c in x) > 90]
    if long:
        notes.append(f"{len(long)} sentences over 90 Chinese characters, e.g. {long[0].strip()[:40]}")
    return notes


def audit_html(html_path: Path, *, require_overview: bool = False) -> tuple[list[str], list[Path]]:
    errs: list[str] = []
    svg_paths: list[Path] = []
    raw = html_path.read_text(encoding="utf-8")

    for m in re.finditer(r'<nav class="md-nav md-nav--secondary"[^>]*>(.*?)</nav>', raw, re.S):
        toc = m.group(1)
        if "\\(" in toc or "\\[" in toc or "$$" in toc:
            errs.append("[HTML] Raw LaTeX leaked inside right-hand TOC sidebar")

    art_m = re.search(r"<article\b[^>]*>(.*?)</article>", raw, re.S)
    if not art_m:
        return ["[HTML] Missing <article> tag"], []
    art = art_m.group(1)

    no_code = re.sub(r"<(pre|code)\b[^>]*>.*?</\1>", " ", art, flags=re.S)
    raw_adm = re.findall(
        r"(?:^|>|\s)(?:!!!|\?\?\?\+?)\s*(?:note|tip|tips|warning|example|question|info|abstract)\b",
        no_code,
    )
    if raw_adm:
        errs.append(f"[HTML] Unparsed admonition syntax: {raw_adm[:5]}")
    for blk in re.findall(
        r'<(?:div class="admonition [^"]+"|details class="[^"]+")>.*?</(?:div|details)>',
        art,
        re.S,
    ):
        blk_nc = re.sub(r"<(pre|code)\b[^>]*>.*?</\1>", " ", blk, flags=re.S)
        if "| --- |" in blk_nc or "```" in blk_nc:
            errs.append("[HTML] Unparsed table or code fence inside admonition/details block")

    for _, content in re.findall(r'<(span|div)\s+class="arithmatex">(.*?)</\1>', art, re.S):
        if "<em" in content or "<strong" in content or "<br" in content:
            errs.append(f"[HTML] HTML tag leaked inside arithmatex: {content[:80]}")
        txt = html.unescape(content)
        cleaned = re.sub(r"\\[{}]", "", txt)
        if cleaned.count("{") != cleaned.count("}"):
            errs.append(f"[HTML] Unbalanced braces inside math: {txt[:80]}")
        if re.search(r"(?<!\\)%", txt):
            errs.append(f"[HTML] Unescaped '%' inside math: {txt[:80]}")

    stripped = re.sub(r'<(span|div)\s+class="arithmatex">.*?</\1>', " ", art, flags=re.S)
    stripped = re.sub(r"<(pre|code|script|style)\b[^>]*>.*?</\1>", " ", stripped, flags=re.S)
    text_only = html.unescape(re.sub(r"<[^>]+>", " ", stripped))
    if "$$" in text_only:
        idx = text_only.index("$$")
        errs.append(f"[HTML] Unparsed '$$' block: {text_only[max(0, idx - 30):idx + 60]}")
    for dm in re.finditer(r"\$[^$\n]{1,120}\$", text_only):
        errs.append(f"[HTML] Unparsed inline math: {dm.group(0)}")
    if LOCAL_PATH_RE.search(text_only):
        errs.append("[HTML] Local path leaked in rendered article text")

    imgs = re.findall(r'<img\b[^>]*src="([^"]+)"', art)
    if require_overview:
        first_h2 = art.find("<h2")
        if not re.search(r"<img\b", art[:first_h2] if first_h2 >= 0 else art):
            errs.append("[HTML] No overview figure before the first section")
    for src in imgs:
        if src.startswith(("http://", "https://", "data:")):
            continue
        target = (html_path.parent / unquote(src)).resolve()
        if not target.exists():
            errs.append(f"[HTML] Broken local image: {src}")
        elif target.suffix.lower() == ".svg":
            svg_paths.append(target)

    for href in re.findall(r'<a\b[^>]*href="([^"]+)"', art):
        if href.startswith(("http://", "https://", "#", "mailto:")):
            continue
        path_part = unquote(href.split("#", 1)[0])
        if not path_part:
            continue
        target = (html_path.parent / path_part).resolve()
        if target.is_dir():
            target = target / "index.html"
        if not target.exists():
            errs.append(f"[HTML] Broken local link: {href}")

    return errs, svg_paths


def _parse_path_segs(d: str) -> list[tuple[float, float, float, float]]:
    tokens = re.findall(r"[MLCQZmlcqz]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?", d)
    segs: list[tuple[float, float, float, float]] = []
    i = 0
    cx = cy = sx = sy = 0.0
    cmd: str | None = None
    while i < len(tokens):
        t = tokens[i]
        if t.isalpha():
            cmd = t
            i += 1
            if cmd in ("Z", "z"):
                segs.append((cx, cy, sx, sy))
                cx, cy = sx, sy
            continue
        if cmd == "M":
            cx, cy = float(tokens[i]), float(tokens[i + 1])
            sx, sy = cx, cy
            i += 2
            cmd = "L"
        elif cmd == "L":
            nx, ny = float(tokens[i]), float(tokens[i + 1])
            segs.append((cx, cy, nx, ny))
            cx, cy = nx, ny
            i += 2
        elif cmd == "C":
            x1, y1, x2, y2, nx, ny = [float(tokens[i + k]) for k in range(6)]
            px, py = cx, cy
            for s in (0.25, 0.5, 0.75, 1.0):
                u = 1.0 - s
                qx = u**3 * cx + 3 * u**2 * s * x1 + 3 * u * s**2 * x2 + s**3 * nx
                qy = u**3 * cy + 3 * u**2 * s * y1 + 3 * u * s**2 * y2 + s**3 * ny
                segs.append((px, py, qx, qy))
                px, py = qx, qy
            cx, cy = nx, ny
            i += 6
        else:
            i += 1
    return segs


def _seg_hits_box(x1: float, y1: float, x2: float, y2: float, bx0: float, by0: float, bx1: float, by1: float) -> bool:
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x1 - bx0), (dx, bx1 - x1), (-dy, y1 - by0), (dy, by1 - y1)):
        if p == 0:
            if q < 0:
                return False
        else:
            r = q / p
            if p < 0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def audit_svg(svg_path: Path) -> list[str]:
    errs: list[str] = []
    raw = svg_path.read_text(encoding="utf-8")
    try:
        rt = ET.fromstring(raw)
    except ET.ParseError as exc:
        return [f"[SVG:{svg_path.name}] Invalid XML: {exc}"]

    unesc = html.unescape(raw)
    if "WenKaiSketch" not in unesc:
        return []

    if "Comic Shanns" not in unesc or "font-license" not in unesc:
        errs.append(f"[SVG:{svg_path.name}] Missing embedded Comic Shanns or font-license metadata")

    vb = [float(v) for v in rt.attrib.get("viewBox", "0 0 1000 600").split()]
    w_svg, h_svg = vb[2], vb[3]
    if h_svg > MAX_FIGURE_HEIGHT:
        errs.append(f"[SVG:{svg_path.name}] Figure is {h_svg:.0f} tall (> {MAX_FIGURE_HEIGHT}); split it by topic")

    fonts: dict[str, tuple[dict[int, str], dict[str, tuple[int, int]], int]] = {}
    if TTFont is not None:
        for blk in re.findall(r"@font-face\s*\{([^}]+)\}", unesc, re.S):
            fm = re.search(r"font-family:\s*['\"]?([^'\";]+)['\"]?", blk)
            bm = re.search(r"base64,([A-Za-z0-9+/=\s]+)", blk)
            if fm and bm:
                tt = TTFont(io.BytesIO(base64.b64decode(re.sub(r"\s+", "", bm.group(1)))))
                fonts[fm.group(1).strip()] = (tt.getBestCmap(), tt["hmtx"].metrics, tt["head"].unitsPerEm)

    def meas(txt: str, fs: float) -> float:
        w = 0.0
        for ch in txt:
            cp = ord(ch)
            if fonts:
                for fam in ("Comic Shanns", "WenKaiSketch"):
                    if fam in fonts and cp in fonts[fam][0]:
                        w += fonts[fam][1][fonts[fam][0][cp]][0] / fonts[fam][2] * fs
                        break
                else:
                    w += (0.55 if cp < 128 or ch in "·×±−–—" else 1.0) * fs
            else:
                w += (0.55 if cp < 128 or ch in "·×±−–—" else 1.0) * fs
        return w

    els: list[tuple] = []
    seen: set[ET.Element] = set()
    for g in rt:
        if g.tag.endswith("g") and g.attrib.get("data-role") == "math-label":
            xs0, xs1, ys0, ys1, txts = [], [], [], [], []
            for ch in g:
                if not ch.tag.endswith("text") or not (ch.text or "").strip():
                    continue
                seen.add(ch)
                t = ch.text or ""
                txts.append(t)
                if re.search(r"[_^]\{|\}_|\}\^", t) or RAW_SVG_MATH_RE.search(t):
                    errs.append(f"[SVG:{svg_path.name}] Raw LaTeX token left in math-label: {t!r}")
                if t.startswith(" ") and ch.attrib.get("{http://www.w3.org/XML/1998/namespace}space") != "preserve":
                    errs.append(f"[SVG:{svg_path.name}] Leading space in math-label <text> stripped by SVG2: {t!r}")
                for c in t:
                    if 0x0300 <= ord(c) <= 0x036F:
                        errs.append(f"[SVG:{svg_path.name}] Combining mark U+{ord(c):04X} in {t!r}")
                    if fonts and not c.isspace() and not any(ord(c) in fonts[k][0] for k in ("Comic Shanns", "WenKaiSketch")):
                        errs.append(f"[SVG:{svg_path.name}] Missing embedded glyph {c!r}")
                x, y, fs = float(ch.attrib.get("x", 0)), float(ch.attrib.get("y", 0)), float(ch.attrib.get("font-size", 14))
                w = meas(t, fs)
                xs0.append(x)
                xs1.append(x + w)
                ys0.append(y - fs * 0.76)
                ys1.append(y + fs * 0.20)
            if xs0:
                els.append(("text", (min(xs0), min(ys0), max(xs1), max(ys1)), "".join(txts)))
        elif g.tag.endswith("text") and g not in seen:
            t = g.text or ""
            if not t.strip():
                continue
            for c in t:
                if 0x0300 <= ord(c) <= 0x036F:
                    errs.append(f"[SVG:{svg_path.name}] Combining mark U+{ord(c):04X} in {t!r}")
                if fonts and not c.isspace() and not any(ord(c) in fonts[k][0] for k in ("Comic Shanns", "WenKaiSketch")):
                    errs.append(f"[SVG:{svg_path.name}] Missing embedded glyph {c!r}")
            if re.search(r"[_^]\{|\}_|\}\^", t) or RAW_SVG_MATH_RE.search(t):
                errs.append(f"[SVG:{svg_path.name}] Raw LaTeX token left in text: {t!r}")
            x, y, fs = float(g.attrib.get("x", 0)), float(g.attrib.get("y", 0)), float(g.attrib.get("font-size", 14))
            anc = g.attrib.get("text-anchor", "start")
            w = meas(t, fs)
            x0 = x - w / 2 if anc == "middle" else (x - w if anc == "end" else x)
            if x0 < 2 or x0 + w > w_svg - 2 or y - fs * 0.76 < 2 or y + fs * 0.20 > h_svg - 2:
                errs.append(f"[SVG:{svg_path.name}] Text out of viewBox: {t!r}")
            els.append(("text", (x0, y - fs * 0.76, x0 + w, y + fs * 0.20), t))
        elif g.tag.endswith("g"):
            for p in g:
                if not p.tag.endswith("path"):
                    continue
                st, fl = p.attrib.get("stroke", "none"), p.attrib.get("fill", "none")
                segs = _parse_path_segs(p.attrib.get("d", ""))
                if not segs:
                    continue
                xs = [v for s in segs for v in (s[0], s[2])]
                ys = [v for s in segs for v in (s[1], s[3])]
                bb = (min(xs), min(ys), max(xs), max(ys))
                if fl != "none":
                    els.append(("fill", bb))
                if st != "none":
                    els.append(("stroke", segs, bb))

    for ti, item in enumerate(els):
        if item[0] != "text":
            continue
        bx0, by0, bx1, by1 = item[1]
        txt = item[2]
        if txt.strip() in ("+", "⊙", "×", "⊕", "−", "="):
            continue
        px0, py0, px1, py1 = bx0 - 2.0, by0 - 2.0, bx1 + 2.0, by1 + 2.0
        for si, sitem in enumerate(els):
            if sitem[0] != "stroke":
                continue
            _, segs, sbb = sitem
            if sbb[2] < px0 or sbb[0] > px1 or sbb[3] < py0 or sbb[1] > py1:
                continue
            if si < ti and any(
                els[fi][0] == "fill"
                and els[fi][1][0] <= bx0 + 1.5
                and els[fi][1][2] >= bx1 - 1.5
                and els[fi][1][1] <= by0 + 1.5
                and els[fi][1][3] >= by1 - 1.5
                for fi in range(si + 1, ti)
            ):
                continue
            if any(_seg_hits_box(x1, y1, x2, y2, px0, py0, px1, py1) for x1, y1, x2, y2 in segs):
                errs.append(f"[SVG:{svg_path.name}] Visible text-on-line hit: {txt[:45]!r}")
                break

    # Keep explanations in the prose: figures carry objects and short labels.
    labels = [item[2].strip() for item in els if item[0] == "text" and item[2].strip()]
    visible = sum(len(re.sub(r"\s", "", s)) for s in labels)
    network = re.search(r"poster|network", svg_path.stem) is not None
    limit = NETWORK_CHAR_LIMIT if network else FIGURE_CHAR_LIMIT
    if visible > limit:
        kind = "whole-network figure" if network else "mechanism SVG"
        errs.append(f"[SVG:{svg_path.name}] Text-heavy {kind} ({visible} visible characters > {limit}); "
                    "move explanations to the prose or split the figure")
    prose_hits = [
        s
        for s in labels
        if sum(1 for c in s if "\u4e00" <= c <= "\u9fff") > 22 or re.search(r"因为|所以|从而|因此|通过.{2,}实现|。", s)
    ]
    if len(prose_hits) > 1:  # one legend line is acceptable
        errs.append(f"[SVG:{svg_path.name}] {len(prose_hits)} prose-like sentences inside SVG: {prose_hits[0][:36]!r}")

    return errs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit a MkDocs Material note and its referenced SVGs.")
    parser.add_argument("--md", required=True, type=Path, help="Source Markdown file path.")
    parser.add_argument("--html", type=Path, help="Built HTML index.html path under site/.")
    parser.add_argument("--svg", action="append", default=[], type=Path, help="Extra SVG path(s) to audit directly.")
    parser.add_argument("--require-overview", action="store_true", help="Require an overview figure before the first section.")
    parser.add_argument("--translation", action="store_true", help="Faithful translation: skip the writing-style warnings.")
    args = parser.parse_args(argv)

    errors: list[str] = []
    errors.extend(audit_markdown(args.md))

    svg_set: list[Path] = list(args.svg)
    if args.html:
        h_errs, h_svgs = audit_html(args.html, require_overview=args.require_overview)
        errors.extend(h_errs)
        for p in h_svgs:
            if p not in svg_set:
                svg_set.append(p)

    for sp in svg_set:
        if sp.is_file():
            errors.extend(audit_svg(sp))

    mode = "fontTools" if TTFont is not None else "stdlib-approx"
    print(f"Audited MD={args.md.name} | HTML={'yes' if args.html else 'no'} | SVGs={len(svg_set)} ({mode})")
    for note in [] if args.translation else style_notes(args.md):
        print("  WARN", note)
    if errors:
        print(f"FAIL ({len(errors)} issues):")
        for e in errors[:25]:
            print("  -", e)
        return 1
    print("PASS: 0 issues found!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
