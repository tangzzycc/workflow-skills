#!/usr/bin/env python3
"""List the agent skills that a framework repository ships, so that its own instructions can be used.

  python3 find_framework_skills.py REPO [REPO ...] [--ref origin/main] [--match REGEX | --all]

Finds every SKILL.md (.agents/skills, .claude/skills, .github/skills, skills/ and nested packages) and prints
its path and description. By default only skills whose name or first sentence is about performance, profiling,
kernels, benchmarks, graphs, caches, quantization, crashes or numerical checks are shown; --all lists the rest. --ref reads another commit without touching the checkout; the
printed command shows how to read a skill in full.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_MATCH = (r"\bperf|profil|bench|kernel|optimi|fusion|\bgraph|\btuned|quanti[sz]|ceiling|latency|\bcache"
                 r"|\bhang|crash|numerical|consistency|backend-ops|serve, debug")


def git(repo: Path, *args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def description(text: str) -> tuple[str, str]:
    """Name and one-line description from the frontmatter; folded and quoted values are flattened."""
    head = re.match(r"---\s*\n(.*?)\n---", text, re.S)
    if not head:
        return "", ""
    fields = {}
    for m in re.finditer(r"^([\w-]+):[ \t]*(.*?)(?=^[\w-]+:|\Z)", head.group(1), re.M | re.S):
        value = re.sub(r"^[>|][+-]?\s*\n", "", m.group(2))
        fields[m.group(1)] = " ".join(value.split()).strip("\"'")
    return fields.get("name", ""), fields.get("description", "")


def skills(repo: Path, ref: str | None) -> list[tuple[str, str, str]]:
    """(path, name, description) of every skill in the repository."""
    out = []
    if ref:
        listing = git(repo, "ls-tree", "-r", "--name-only", ref)
        if listing is None:
            sys.exit(f"{repo}: no such ref {ref}")
        paths = [p for p in listing.splitlines() if p.endswith("/SKILL.md")]
        read = lambda p: git(repo, "show", f"{ref}:{p}") or ""
    else:
        listing = git(repo, "ls-files", "--cached", "--others", "--exclude-standard")
        found = listing.splitlines() if listing is not None else [str(p.relative_to(repo)) for p in repo.rglob("SKILL.md")]
        paths = [p for p in found if p.endswith("/SKILL.md") and (repo / p).is_file()]
        read = lambda p: (repo / p).read_text(encoding="utf-8", errors="replace")
    for path in sorted(paths):
        name, desc = description(read(path))
        if name:
            out.append((path, name, desc))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repos", nargs="+", type=Path)
    ap.add_argument("--ref", help="read this commit or branch instead of the working tree")
    ap.add_argument("--match", default=DEFAULT_MATCH, help="regular expression on the name and first sentence")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args(argv)
    for repo in args.repos:
        repo = repo.expanduser()
        if not repo.is_dir():
            print(f"{repo}: not a directory", file=sys.stderr)
            return 1
        found = skills(repo, args.ref)
        shown = [s for s in found if args.all or re.search(args.match, s[1] + " " + re.split(r"\. (?=[A-Z])", s[2])[0], re.I)]
        commit = (git(repo, "log", "-1", "--format=%h %cs", args.ref or "HEAD") or "not a git repository").strip()
        print(f"## {repo.resolve().name} ({commit}): {len(shown)} of {len(found)} skills")
        for path, name, desc in shown:
            print(f"- {name}: {desc[:260]}{'...' if len(desc) > 260 else ''}\n    {path}")
        if shown and args.ref:
            print(f"read one with: git -C {repo} show {args.ref}:{shown[0][0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
