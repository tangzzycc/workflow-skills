#!/usr/bin/env python3
"""Sync layered local & external skills as flat symlinks for Copilot CLI and Codex CLI."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from skill_lib import REPO_ROOT, SkillEntry, default_profile_path, load_profile

MANIFEST_NAME = ".workflow-skills-manifest.json"
DEFAULT_TARGET = Path("~/.agents/skills")
GIT_EXCLUDE_START = "# >>> workflow-skills managed >>>"
GIT_EXCLUDE_END = "# <<< workflow-skills managed <<<"


def load_manifest(target_dir: Path) -> dict[str, Any]:
    manifest_path = target_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        return {"version": 1, "source_repo": str(REPO_ROOT), "profile": "", "links": {}}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("links"), dict):
            return data
    except Exception:
        pass
    return {"version": 1, "source_repo": str(REPO_ROOT), "profile": "", "links": {}}


def save_manifest(target_dir: Path, profile_path: Path, links: dict[str, str], repo_root: Path) -> None:
    manifest_path = target_dir / MANIFEST_NAME
    payload = {
        "version": 1,
        "source_repo": str(repo_root),
        "profile": str(profile_path),
        "links": dict(sorted(links.items())),
    }
    manifest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def find_git_repo_info(target_dir: Path) -> tuple[Path, Path] | None:
    """Return (repo_root, git_dir) for target_dir or its nearest existing parent."""
    probe = target_dir
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    try:
        top = subprocess.check_output(
            ["git", "-C", str(probe), "rev-parse", "--show-toplevel"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        git_dir_raw = subprocess.check_output(
            ["git", "-C", str(probe), "rev-parse", "--git-dir"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    repo_top = Path(top).resolve()
    git_dir = Path(git_dir_raw)
    if not git_dir.is_absolute():
        git_dir = (probe / git_dir).resolve()
    return repo_top, git_dir


def update_git_exclude(
    target_dir: Path,
    managed_names: list[str],
    *,
    dry_run: bool = False,
) -> tuple[str | None, str | None]:
    """Update .git/info/exclude with managed skill symlink paths."""
    git_info = find_git_repo_info(target_dir)
    if git_info is None:
        return None, f"--exclude-git requested, but {target_dir} is not inside a git repository"

    repo_top, git_dir = git_info
    target_resolved = target_dir.resolve()
    try:
        rel_target = target_resolved.relative_to(repo_top)
    except ValueError:
        return None, f"Target {target_resolved} is outside git repo root {repo_top}"

    exclude_file = git_dir / "info" / "exclude"
    existing = exclude_file.read_text(encoding="utf-8") if exclude_file.is_file() else ""

    lines = existing.splitlines()
    new_lines: list[str] = []
    skipping = False
    for line in lines:
        if line.strip() == GIT_EXCLUDE_START:
            skipping = True
            continue
        if skipping:
            if line.strip() == GIT_EXCLUDE_END:
                skipping = False
            continue
        new_lines.append(line)

    while new_lines and new_lines[-1] == "":
        new_lines.pop()

    entries = [f"/{(rel_target / name).as_posix()}" for name in sorted(managed_names)]
    if entries:
        entries.append(f"/{(rel_target / MANIFEST_NAME).as_posix()}")
        if new_lines:
            new_lines.append("")
        new_lines.append(GIT_EXCLUDE_START)
        new_lines.extend(entries)
        new_lines.append(GIT_EXCLUDE_END)

    updated = ("\n".join(new_lines) + "\n") if new_lines else ""
    if dry_run:
        action = "update" if entries else "clear"
        return f"[DRY-RUN] Would {action} git exclude entries in {exclude_file}", None

    exclude_file.parent.mkdir(parents=True, exist_ok=True)
    exclude_file.write_text(updated, encoding="utf-8")
    action = f"Updated {len(entries)} entries" if entries else "Cleared managed block"
    return f"{action} in {exclude_file}", None


def show_status(target_dir: Path) -> int:
    print(f"Target directory: {target_dir}")
    if not target_dir.exists():
        print("  (directory does not exist yet)")
        return 0

    manifest = load_manifest(target_dir)
    managed: dict[str, str] = manifest.get("links", {})
    if manifest.get("profile"):
        print(f"Managed profile : {manifest['profile']}")

    seen_names: set[str] = set()
    issues = 0
    for name, expected_target in sorted(managed.items()):
        seen_names.add(name)
        link_path = target_dir / name
        if not link_path.exists() and not link_path.is_symlink():
            print(f"  [MISSING]   {name} -> {expected_target}")
            issues += 1
        elif not link_path.is_symlink():
            print(f"  [CONFLICT]  {name} (not a symlink; expected -> {expected_target})")
            issues += 1
        elif not link_path.exists():
            print(f"  [BROKEN]    {name} -> {os.readlink(link_path)}")
            issues += 1
        else:
            actual = str(link_path.resolve())
            expected = str(Path(expected_target).resolve())
            if actual == expected:
                print(f"  [OK]        {name} -> {actual}")
            else:
                print(f"  [DRIFTED]   {name} -> {actual} (expected {expected})")
                issues += 1

    unmanaged = []
    for child in sorted(target_dir.iterdir()):
        if child.name == MANIFEST_NAME or child.name in seen_names:
            continue
        unmanaged.append(child)
    if unmanaged:
        print("Unmanaged entries:")
        for child in unmanaged:
            kind = "symlink" if child.is_symlink() else ("dir" if child.is_dir() else "file")
            extra = f" -> {os.readlink(child)}" if child.is_symlink() else ""
            print(f"  [UNMANAGED] {child.name} ({kind}{extra})")
    elif not managed:
        print("  (empty)")

    return 1 if issues else 0


def clean_target(target_dir: Path, *, dry_run: bool = False, exclude_git: bool = False) -> int:
    manifest_path = target_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        print(f"No managed manifest found in {target_dir}; nothing to clean.")
        return 0

    manifest = load_manifest(target_dir)
    managed: dict[str, str] = manifest.get("links", {})
    removed = 0
    for name in sorted(managed):
        dest = target_dir / name
        if dest.is_symlink():
            print(f"[REMOVE] {dest}")
            if not dry_run:
                dest.unlink()
            removed += 1
        elif dest.exists():
            print(f"[SKIP]   {dest} is not a symlink; refusing to delete", file=sys.stderr)

    if dry_run:
        print(f"[DRY-RUN] Would remove {removed} managed symlink(s) and {manifest_path}")
    else:
        manifest_path.unlink(missing_ok=True)
        print(f"Removed {removed} managed symlink(s).")

    if exclude_git:
        msg, err = update_git_exclude(target_dir, [], dry_run=dry_run)
        if err:
            print(f"ERROR: {err}", file=sys.stderr)
            return 1
        if msg:
            print(msg)
    return 0


def sync_profile(
    profile_path: Path,
    target_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
    dry_run: bool = False,
    force: bool = False,
    exclude_git: bool = False,
) -> int:
    resolution = load_profile(profile_path, repo_root=repo_root)
    for w in resolution.warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    if resolution.errors:
        for e in resolution.errors:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1

    manifest = load_manifest(target_dir)
    prev_managed: dict[str, str] = manifest.get("links", {})
    desired: dict[str, SkillEntry] = {entry.name: entry for entry in resolution.skills}

    conflicts: list[str] = []
    actions: list[tuple[str, str, Path | None]] = []

    for name, entry in sorted(desired.items()):
        dest = target_dir / name
        src = entry.path.resolve()
        if dest.is_symlink():
            if dest.exists() and dest.resolve() == src:
                actions.append(("KEEP", name, src))
            elif name in prev_managed or not dest.exists() or force:
                actions.append(("UPDATE", name, src))
            else:
                conflicts.append(
                    f"Unmanaged symlink already exists at {dest} -> {os.readlink(dest)} "
                    f"(use --force to replace)"
                )
        elif dest.exists():
            conflicts.append(
                f"Real file/directory already exists at {dest}; refusing to overwrite"
            )
        else:
            actions.append(("CREATE", name, src))

    stale_names = [name for name in sorted(prev_managed) if name not in desired]
    for name in stale_names:
        dest = target_dir / name
        if dest.is_symlink():
            actions.append(("REMOVE", name, None))

    if conflicts:
        for c in conflicts:
            print(f"ERROR: {c}", file=sys.stderr)
        return 1

    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)

    new_links: dict[str, str] = {}
    counts = {"CREATE": 0, "UPDATE": 0, "KEEP": 0, "REMOVE": 0}
    for op, name, src in actions:
        dest = target_dir / name
        counts[op] += 1
        if op == "REMOVE":
            print(f"[REMOVE] {name} ({dest})")
            if not dry_run:
                dest.unlink(missing_ok=True)
            continue
        assert src is not None
        new_links[name] = str(src)
        tag = f"[{op:6s}]"
        if op == "KEEP":
            print(f"{tag} {name} -> {src}")
        else:
            print(f"{tag} {name} -> {src}")
            if not dry_run:
                if dest.is_symlink():
                    dest.unlink()
                os.symlink(src, dest)

    if not dry_run:
        save_manifest(target_dir, profile_path.resolve(), new_links, repo_root.resolve())

    if exclude_git:
        msg, err = update_git_exclude(target_dir, list(new_links.keys()), dry_run=dry_run)
        if err:
            print(f"ERROR: {err}", file=sys.stderr)
            return 1
        if msg:
            print(msg)

    prefix = "[DRY-RUN] " if dry_run else ""
    print(
        f"{prefix}Sync complete ({target_dir}): "
        f"{counts['CREATE']} created, {counts['UPDATE']} updated, "
        f"{counts['KEEP']} unchanged, {counts['REMOVE']} removed."
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sync workflow-skills into ~/.agents/skills or a project .agents/skills directory."
    )
    parser.add_argument(
        "--profile",
        type=Path,
        default=None,
        help="Path to TOML profile (default: profiles/default.local.toml if present, else profiles/default.toml)",
    )
    parser.add_argument(
        "--target",
        type=Path,
        default=DEFAULT_TARGET,
        help="Target skills directory (default: ~/.agents/skills)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without modifying disk")
    parser.add_argument("--force", action="store_true", help="Replace unmanaged symlinks (never real dirs)")
    parser.add_argument(
        "--exclude-git",
        action="store_true",
        help="Manage entries for mounted symlinks in the target repo's .git/info/exclude",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true", help="Show current mount status in target directory")
    mode.add_argument("--clean", action="store_true", help="Remove only symlinks managed by this tool")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    target_dir = Path(os.path.expanduser(os.path.expandvars(str(args.target))))

    if args.status:
        return show_status(target_dir)
    if args.clean:
        return clean_target(target_dir, dry_run=args.dry_run, exclude_git=args.exclude_git)

    profile_path = args.profile
    if profile_path is None:
        profile_path = default_profile_path(REPO_ROOT)
    elif not profile_path.is_absolute():
        profile_path = (REPO_ROOT / profile_path).resolve() if (REPO_ROOT / profile_path).exists() else profile_path.resolve()

    return sync_profile(
        profile_path,
        target_dir,
        repo_root=REPO_ROOT,
        dry_run=args.dry_run,
        force=args.force,
        exclude_git=args.exclude_git,
    )


if __name__ == "__main__":
    raise SystemExit(main())
