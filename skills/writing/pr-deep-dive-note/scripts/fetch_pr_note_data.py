#!/usr/bin/env python3
"""Fetch structured GitHub PR metadata, diff, files, comments, and reviews for PR deep-dive notes.

Pure Python 3.11+ standard library. Uses authenticated `gh` CLI when available,
otherwise falls back to the GitHub REST API (optionally via --token / GH_TOKEN / GITHUB_TOKEN).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_REPO = "vllm-project/vllm"
PR_URL_RE = re.compile(
    r"^https?://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/(\d+)(?:[/?#].*)?$"
)
PR_SHORT_RE = re.compile(r"^([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(\d+)$")
PR_NUM_RE = re.compile(r"^#?(\d+)$")


def parse_pr_ref(ref: str, default_repo: str = DEFAULT_REPO) -> tuple[str, int]:
    """Parse a PR URL, 'owner/repo#123', or bare number into (repo, pr_number)."""
    cleaned = ref.strip()
    m = PR_URL_RE.match(cleaned)
    if m:
        return m.group(1), int(m.group(2))
    m = PR_SHORT_RE.match(cleaned)
    if m:
        return m.group(1), int(m.group(2))
    m = PR_NUM_RE.match(cleaned)
    if m:
        return default_repo, int(m.group(1))
    raise ValueError(
        f"Unrecognized PR reference {ref!r}; expected GitHub PR URL, 'owner/repo#123', or PR number"
    )


def run_gh_json(args: list[str]) -> Any:
    result = subprocess.run(["gh", *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed: {result.stderr.strip()}")
    return json.loads(result.stdout)


def gh_available() -> bool:
    try:
        subprocess.run(["gh", "auth", "status"], capture_output=True, check=True)
        return True
    except Exception:
        return False


def api_request(url: str, token: str | None = None, accept: str = "application/vnd.github+json") -> Any:
    headers = {"Accept": accept, "User-Agent": "pr-deep-dive-note"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode(errors="replace")
            if accept.endswith(".diff"):
                return raw
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        raise RuntimeError(f"HTTP {exc.code} for {url}: {body[:300]}") from exc


def fetch_all_pages(url: str, token: str | None = None) -> list[Any]:
    items: list[Any] = []
    page = 1
    while True:
        sep = "&" if "?" in url else "?"
        data = api_request(f"{url}{sep}per_page=100&page={page}", token)
        if not data:
            break
        items.extend(data)
        if len(data) < 100:
            break
        page += 1
        time.sleep(0.25)
    return items


def truncate_diff(diff: str, max_chars: int = 100000) -> str:
    """Truncate a unified diff cleanly while keeping complete lines up to max_chars."""
    if max_chars <= 0 or len(diff) <= max_chars:
        return diff
    lines = diff.splitlines(keepends=True)
    kept: list[str] = []
    total = 0
    for line in lines:
        if total + len(line) > max_chars:
            kept.append(
                f"\n... [diff truncated at {max_chars} chars; total diff length: {len(diff)} chars] ...\n"
            )
            break
        kept.append(line)
        total += len(line)
    return "".join(kept)


def fetch_pr_via_gh(repo: str, pr_number: int, *, include_ci: bool = False) -> dict[str, Any]:
    fields = (
        "number,title,body,author,state,createdAt,updatedAt,mergedAt,closedAt,"
        "labels,assignees,reviewRequests,additions,deletions,changedFiles,"
        "baseRefName,headRefName,url,isDraft,milestone,commits,comments,reviews"
    )
    pr = run_gh_json(["pr", "view", str(pr_number), "--repo", repo, "--json", fields])

    diff_res = subprocess.run(
        ["gh", "pr", "diff", str(pr_number), "--repo", repo],
        capture_output=True,
        text=True,
    )
    diff = diff_res.stdout if diff_res.returncode == 0 else ""

    review_comments = run_gh_json(
        ["api", f"repos/{repo}/pulls/{pr_number}/comments", "--paginate"]
    )
    issue_comments = run_gh_json(
        ["api", f"repos/{repo}/issues/{pr_number}/comments", "--paginate"]
    )
    files = run_gh_json(
        ["api", f"repos/{repo}/pulls/{pr_number}/files", "--paginate"]
    )

    payload: dict[str, Any] = {
        "repo": repo,
        "pr": pr,
        "diff": diff,
        "files": files,
        "issue_comments": issue_comments,
        "review_comments": review_comments,
        "reviews": pr.get("reviews", []),
    }

    if include_ci:
        ci_res = subprocess.run(
            ["gh", "pr", "checks", str(pr_number), "--repo", repo, "--json", "name,state,bucket,link"],
            capture_output=True,
            text=True,
        )
        if ci_res.returncode == 0 and ci_res.stdout.strip():
            payload["checks"] = json.loads(ci_res.stdout)
        else:
            payload["checks"] = []
    return payload


def fetch_pr_via_rest(
    repo: str,
    pr_number: int,
    token: str | None = None,
    *,
    include_ci: bool = False,
) -> dict[str, Any]:
    base = f"https://api.github.com/repos/{repo}"
    pr = api_request(f"{base}/pulls/{pr_number}", token)
    issue = api_request(f"{base}/issues/{pr_number}", token)
    pr["labels"] = issue.get("labels", [])

    try:
        diff = api_request(f"{base}/pulls/{pr_number}", token, accept="application/vnd.github.diff")
    except Exception:
        diff = ""

    commits = fetch_all_pages(f"{base}/pulls/{pr_number}/commits", token)
    files = fetch_all_pages(f"{base}/pulls/{pr_number}/files", token)
    issue_comments = fetch_all_pages(f"{base}/issues/{pr_number}/comments", token)
    review_comments = fetch_all_pages(f"{base}/pulls/{pr_number}/comments", token)
    reviews = fetch_all_pages(f"{base}/pulls/{pr_number}/reviews", token)
    pr["commits"] = [
        {
            "oid": c.get("sha", ""),
            "messageHeadline": (c.get("commit", {}).get("message", "") or "").splitlines()[0]
            if c.get("commit", {}).get("message")
            else "",
        }
        for c in commits
    ]

    payload: dict[str, Any] = {
        "repo": repo,
        "pr": pr,
        "diff": diff,
        "files": files,
        "issue_comments": issue_comments,
        "review_comments": review_comments,
        "reviews": reviews,
    }

    if include_ci:
        head_sha = (pr.get("head") or {}).get("sha")
        if head_sha:
            try:
                runs = api_request(f"{base}/commits/{head_sha}/check-runs?per_page=100", token)
                payload["checks"] = [
                    {
                        "name": r.get("name"),
                        "status": r.get("status"),
                        "conclusion": r.get("conclusion"),
                        "url": r.get("html_url"),
                    }
                    for r in runs.get("check_runs", [])
                ]
            except Exception:
                payload["checks"] = []
        else:
            payload["checks"] = []
    return payload


def summarize_pr_payload(data: dict[str, Any]) -> str:
    pr = data.get("pr", {})
    repo = data.get("repo", "unknown")
    num = pr.get("number", "?")
    title = pr.get("title", "N/A")
    state = pr.get("state", "N/A")
    additions = pr.get("additions", "?")
    deletions = pr.get("deletions", "?")
    n_files = len(data.get("files", []))
    n_comments = len(data.get("issue_comments", [])) + len(data.get("review_comments", []))
    return (
        f"{repo}#{num} [{state}] {title} "
        f"(+{additions} -{deletions}, {n_files} files, {n_comments} comments)"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch GitHub PR data (URL, owner/repo#N, or number) for writing PR deep-dive notes."
    )
    parser.add_argument(
        "pr_refs",
        nargs="+",
        help="One or more PR references: full GitHub PR URL, 'owner/repo#123', or bare PR number",
    )
    parser.add_argument(
        "--repo",
        default=DEFAULT_REPO,
        help=f"Default GitHub repository for bare PR numbers (default: {DEFAULT_REPO})",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="GitHub PAT for REST fallback (defaults to GH_TOKEN / GITHUB_TOKEN if set)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("/tmp/pr_note_data.json"),
        help="Output JSON file path (default: /tmp/pr_note_data.json)",
    )
    parser.add_argument(
        "--max-diff-chars",
        type=int,
        default=100000,
        help="Max characters kept in unified diff per PR (0 = unlimited; default: 100000)",
    )
    parser.add_argument(
        "--include-ci",
        action="store_true",
        help="Also fetch CI check run status",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    token = args.token or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")

    try:
        parsed_refs = [parse_pr_ref(ref, default_repo=args.repo) for ref in args.pr_refs]
        use_gh = gh_available()
        items: list[dict[str, Any]] = []
        for repo, pr_num in parsed_refs:
            if use_gh:
                item = fetch_pr_via_gh(repo, pr_num, include_ci=args.include_ci)
            else:
                item = fetch_pr_via_rest(repo, pr_num, token=token, include_ci=args.include_ci)
            item["diff"] = truncate_diff(item.get("diff", ""), args.max_diff_chars)
            items.append(item)

        output_obj: dict[str, Any] = items[0] if len(items) == 1 else {"prs": items}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(output_obj, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
        )
        for item in items:
            print(f"OK: {summarize_pr_payload(item)}")
        print(f"Saved to: {args.output}")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
