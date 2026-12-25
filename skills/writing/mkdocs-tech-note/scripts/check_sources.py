#!/usr/bin/env python3
"""Check the GitHub source links and code excerpts of a note against the pinned commit.

  python3 check_sources.py note.md [more.md ...] [--repo OWNER/NAME=/path/to/clone] [--list]

Links: the ref must be a commit or a tag, the file must exist there, the line range must be inside it.
Excerpts: every fenced code block is compared with the files linked in the same section. A block counts
as an excerpt when at least half of its lines occur in one of them; its other lines are then reported.
Lines with an elision mark (...) and lines holding only a comment are skipped; whitespace is ignored, so
joined or re-indented lines still match.

--list prints the first and last source line of every link, to judge whether it supports the sentence.
Files come from raw.githubusercontent.com and are cached; --repo reads a local clone with git show.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote, unquote

LINK_RE = re.compile(
    r"https://github\.com/([\w.-]+/[\w.-]+)/blob/([^/\s)]+)/([^\s)#?]+)(?:\?plain=1)?(?:#L(\d+)(?:-L(\d+))?)?"
)
MUTABLE_REFS = {"main", "master", "develop", "dev", "HEAD", "latest"}
CODE_LANGS = {"python", "py", "cpp", "c++", "c", "h", "hpp", "cuda", "hip", "rust", "go", "js", "ts", "asm", "llvm", "diff"}
COMMENT_RE = re.compile(r"\s(?:#|//)\s.*$")


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


class Sources:
    def __init__(self, repos: dict[str, str], cache: Path) -> None:
        self.repos, self.cache = repos, cache
        self.seen: dict[tuple[str, str, str], list[str] | None] = {}

    def lines(self, repo: str, ref: str, path: str) -> list[str] | None:
        key = (repo, ref, path)
        if key not in self.seen:
            text = self._read(repo, ref, path)
            self.seen[key] = None if text is None else text.split("\n")
        return self.seen[key]

    def _read(self, repo: str, ref: str, path: str) -> str | None:
        if repo in self.repos:
            r = subprocess.run(["git", "-C", self.repos[repo], "show", f"{ref}:{path}"], capture_output=True)
            return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None
        cached = self.cache / repo / ref / path
        if not cached.exists():
            url = f"https://raw.githubusercontent.com/{repo}/{ref}/{quote(path)}"
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    data = r.read()
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    return None
                raise
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(data)
        return cached.read_text(encoding="utf-8", errors="replace")


def sections(text: str) -> list[tuple[int, list[str]]]:
    """Split at level 2-4 headings outside code fences. Returns (first line number, lines)."""
    out: list[tuple[int, list[str]]] = [(1, [])]
    fence = False
    for no, line in enumerate(text.split("\n"), 1):
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        elif not fence and re.match(r"#{2,4} ", line):
            out.append((no, []))
        out[-1][1].append(line)
    return out


def code_blocks(start: int, lines: list[str]) -> list[tuple[int, str, list[str]]]:
    out: list[tuple[int, str, list[str]]] = []
    cur: tuple[int, str, list[str]] | None = None
    for no, line in enumerate(lines, start):
        s = line.strip()
        if s.startswith(("```", "~~~")):
            if cur is None:
                m = re.match(r"[`~]{3,}\s*\{?\.?([\w+-]*)", s)
                cur = (no, (m.group(1) if m else "").lower(), [])
            else:
                out.append(cur)
                cur = None
        elif cur is not None:
            cur[2].append(line)
    return out


def excerpt_lines(lang: str, lines: list[str]) -> list[str]:
    kept = []
    for line in lines:
        if lang == "diff":
            if line.startswith(("-", "@@", "+++")):
                continue
            line = line[1:]
        s = line.strip()
        if not s or "..." in s or "…" in s or s.startswith(("#", "//", "/*", "*")) and not s.startswith(("#if", "#def", "#end", "#inc", "#pra")):
            continue
        s = COMMENT_RE.sub("", " " + s).strip()
        if len(squash(s)) > 3:
            kept.append(s)
    return kept


def check_note(path: Path, src: Sources, show: bool = False) -> tuple[list[str], list[str], int, int]:
    """Return (errors, warnings, number of links, number of excerpts)."""
    errors: list[str] = []
    warnings: list[str] = []
    links = excerpts = 0
    text = path.read_text(encoding="utf-8")
    everywhere: dict[tuple[str, str, str], None] = {}
    todo = []
    for start, lines in sections(text):
        here: dict[tuple[str, str, str], None] = {}
        for no, line in enumerate(lines, start):
            for m in LINK_RE.finditer(line):
                repo, ref, file = m.group(1), m.group(2), unquote(m.group(3))
                a, b = int(m.group(4) or 0), int(m.group(5) or m.group(4) or 0)
                links += 1
                if ref in MUTABLE_REFS:
                    errors.append(f"L{no}: link to branch {ref!r} is not pinned: {repo}/{file}")
                got = src.lines(repo, ref, file)
                if got is None:
                    errors.append(f"L{no}: {repo}@{ref[:10]} has no readable file {file}")
                    continue
                here[(repo, ref, file)] = everywhere[(repo, ref, file)] = None
                if not a:
                    continue
                if b > len(got) or a > b:
                    errors.append(f"L{no}: {file}#L{a}-L{b} is outside the file ({len(got)} lines)")
                    continue
                if not got[a - 1].strip():
                    warnings.append(f"L{no}: {file}#L{a} starts on an empty line")
                if show:
                    print(f"  L{no} {file.split('/')[-1]}:{a}-{b} | {got[a - 1].strip()[:70]} ... {got[b - 1].strip()[:50]}")
        todo += [(here, *blk) for blk in code_blocks(start, lines)]
    for here, no, lang, lines in todo:
        want = excerpt_lines(lang, lines) if lang in CODE_LANGS else []
        if len(want) < 2:
            continue
        best: tuple[int, str, list[str]] | None = None
        for key in here or everywhere:
            flat = squash("\n".join(src.lines(*key) or []))
            missing = [w for w in want if squash(w) not in flat]
            if best is None or len(missing) < best[0]:
                best = (len(missing), key[2], missing)
        if best is None or best[0] * 2 > len(want):
            warnings.append(f"L{no}: {lang} block matches no file linked nearby; mark it as pseudocode or add the link")
            continue
        excerpts += 1
        for w in best[2]:
            warnings.append(f"L{no}: not in {best[1].split('/')[-1]}: {w[:90]}")
    return errors, warnings, links, excerpts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("notes", nargs="+", type=Path)
    ap.add_argument("--repo", action="append", default=[], metavar="OWNER/NAME=PATH")
    ap.add_argument("--cache", type=Path, default=Path(tempfile.gettempdir()) / "note-sources")
    ap.add_argument("--list", action="store_true", help="print the linked source lines")
    args = ap.parse_args(argv)
    src = Sources(dict(r.split("=", 1) for r in args.repo), args.cache)
    failed = False
    for note in args.notes:
        errors, warnings, links, excerpts = check_note(note, src, args.list)
        failed |= bool(errors)
        print(f"{'FAIL' if errors else 'PASS'} {note.name}: {links} source links, {excerpts} excerpts")
        for e in errors:
            print("  -", e)
        for w in warnings:
            print("  WARN", w)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
