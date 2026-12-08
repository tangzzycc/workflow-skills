#!/usr/bin/env python3
"""Validate workflow-skills layout, SKILL.md frontmatter, links, portability, and budgets."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from skill_lib import (
    CODEX_BUDGET_WARN_CHARS,
    CODEX_INITIAL_BUDGET_CHARS,
    MAX_SKILL_NAME_LEN,
    REPO_ROOT,
    SKILL_NAME_RE,
    SkillEntry,
    discover_local_skills,
    load_profile,
    parse_yaml_mapping,
    read_skill_frontmatter,
)

# Relative Markdown link pattern: [label](target) (excluding images with http/data URIs)
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")

# Hardcoded paths that hurt portability across machines and Copilot/Codex
HARDCODED_PATH_PATTERNS = (
    (re.compile(r"/home/[a-zA-Z0-9._-]+/"), "Hardcoded /home/<user>/ absolute path"),
    (re.compile(r"/Users/[a-zA-Z0-9._-]+/"), "Hardcoded /Users/<user>/ absolute path"),
    (re.compile(r"~/.claude/skills"), "Hardcoded ~/.claude/skills path"),
    (re.compile(r"~/.codex/skills"), "Hardcoded ~/.codex/skills path"),
)

PLACEHOLDER_DESC_MARKERS = ("TODO:", "<填写", "REPLACE_ME")


def strip_code_spans(markdown: str) -> str:
    """Remove fenced code blocks and inline code spans before scanning links."""
    out_lines: list[str] = []
    in_fence = False
    fence_marker = ""
    for line in markdown.splitlines():
        stripped = line.lstrip()
        if not in_fence:
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = True
                fence_marker = stripped[:3]
                continue
            out_lines.append(re.sub(r"`[^`]*`", "", line))
        else:
            if stripped.startswith(fence_marker):
                in_fence = False
                fence_marker = ""
    return "\n".join(out_lines)


def check_relative_links(md_path: Path) -> list[str]:
    errors: list[str] = []
    try:
        text = md_path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"{md_path}: cannot read ({exc})"]

    cleaned = strip_code_spans(text)
    for match in MD_LINK_RE.finditer(cleaned):
        raw_target = match.group(1).strip()
        if not raw_target:
            continue
        if raw_target.startswith("<") and ">" in raw_target:
            target = raw_target[1 : raw_target.index(">")].strip()
        else:
            target = raw_target.split()[0].strip()

        if (
            not target
            or target.startswith("#")
            or target.startswith(("http://", "https://", "mailto:", "data:"))
            or "<" in target
            or "{" in target
        ):
            continue

        file_part = target.split("#", 1)[0].split("?", 1)[0]
        if not file_part:
            continue

        resolved = (md_path.parent / file_part).resolve()
        if not resolved.exists():
            errors.append(f"{md_path}: broken relative link '{target}'")
    return errors


def check_hardcoded_paths(skill_dir: Path) -> list[str]:
    errors: list[str] = []
    candidates: list[Path] = [skill_dir / "SKILL.md"]
    for sub in ("references", "scripts"):
        sub_dir = skill_dir / sub
        if sub_dir.is_dir():
            for p in sorted(sub_dir.rglob("*")):
                if p.is_file() and p.suffix.lower() in (".md", ".py", ".sh", ".js", ".cjs", ".mjs", ".yaml", ".yml"):
                    candidates.append(p)

    for path in candidates:
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for pattern, reason in HARDCODED_PATH_PATTERNS:
                if pattern.search(line):
                    errors.append(f"{path}:{lineno}: {reason} -> {line.strip()[:100]}")
    return errors


def check_explicit_only_consistency(skill_dir: Path, fm_data: dict) -> list[str]:
    warnings: list[str] = []
    copilot_explicit_only = fm_data.get("disable-model-invocation") is True
    codex_explicit_only = False

    openai_yaml = skill_dir / "agents" / "openai.yaml"
    if openai_yaml.is_file():
        data, err = parse_yaml_mapping(openai_yaml.read_text(encoding="utf-8"))
        if err:
            warnings.append(f"{openai_yaml}: failed to parse YAML ({err})")
        elif isinstance(data, dict):
            policy = data.get("policy")
            if isinstance(policy, dict) and policy.get("allow_implicit_invocation") is False:
                codex_explicit_only = True

    if copilot_explicit_only and not codex_explicit_only:
        warnings.append(
            f"{skill_dir}: Copilot sets 'disable-model-invocation: true', "
            f"but agents/openai.yaml does not set policy.allow_implicit_invocation: false (Codex)"
        )
    elif codex_explicit_only and not copilot_explicit_only:
        warnings.append(
            f"{skill_dir}: Codex sets policy.allow_implicit_invocation: false, "
            f"but SKILL.md frontmatter does not set 'disable-model-invocation: true' (Copilot)"
        )
    return warnings


def validate_skill_entry(
    entry: SkillEntry,
    *,
    check_portability: bool = True,
    check_links: bool = True,
) -> tuple[list[str], list[str], int]:
    """Validate one skill and return (errors, warnings, approx_initial_list_chars)."""
    errors: list[str] = []
    warnings: list[str] = []
    fm = read_skill_frontmatter(entry.path)
    if fm.error:
        errors.append(f"{entry.path / 'SKILL.md'}: {fm.error}")
        return errors, warnings, 0

    name = fm.data.get("name")
    desc = fm.data.get("description")

    if not isinstance(name, str) or not name.strip():
        errors.append(f"{entry.path / 'SKILL.md'}: missing required frontmatter field 'name'")
        name_str = entry.name
    else:
        name_str = name.strip()
        if len(name_str) > MAX_SKILL_NAME_LEN:
            errors.append(f"{entry.path / 'SKILL.md'}: name '{name_str}' exceeds {MAX_SKILL_NAME_LEN} chars")
        if not SKILL_NAME_RE.match(name_str):
            errors.append(
                f"{entry.path / 'SKILL.md'}: name '{name_str}' must be lowercase kebab-case (a-z, 0-9, -)"
            )
        if name_str != entry.name:
            errors.append(
                f"{entry.path / 'SKILL.md'}: frontmatter name '{name_str}' does not match "
                f"target/directory name '{entry.name}'"
            )

    desc_str = ""
    if not isinstance(desc, str) or not desc.strip():
        errors.append(f"{entry.path / 'SKILL.md'}: missing required frontmatter field 'description'")
    else:
        desc_str = " ".join(desc.split())
        if len(desc_str) > 1024:
            errors.append(f"{entry.path / 'SKILL.md'}: description is too long ({len(desc_str)} > 1024 chars)")
        elif len(desc_str) > 500:
            warnings.append(
                f"{entry.path / 'SKILL.md'}: description is {len(desc_str)} chars (>500; may be truncated by Codex)"
            )
        for marker in PLACEHOLDER_DESC_MARKERS:
            if marker in desc_str:
                warnings.append(f"{entry.path / 'SKILL.md'}: description still contains placeholder '{marker}'")

    if check_links:
        errors.extend(check_relative_links(entry.path / "SKILL.md"))
        refs_dir = entry.path / "references"
        if refs_dir.is_dir():
            for ref_md in sorted(refs_dir.rglob("*.md")):
                errors.extend(check_relative_links(ref_md))

    if check_portability:
        errors.extend(check_hardcoded_paths(entry.path))
        warnings.extend(check_explicit_only_consistency(entry.path, fm.data))

    approx_chars = len(name_str) + len(desc_str) + len(f"~/.agents/skills/{entry.name}/SKILL.md") + 20
    return errors, warnings, approx_chars


def validate_repo(
    repo_root: Path = REPO_ROOT,
    profile_path: Path | None = None,
    *,
    strict: bool = False,
) -> int:
    errors: list[str] = []
    warnings: list[str] = []

    local_skills, misplaced = discover_local_skills(repo_root)
    for bad in misplaced:
        errors.append(
            f"Misplaced SKILL.md: {bad} (expected skills/<layer>/<skill-name>/SKILL.md)"
        )

    local_by_name: dict[str, SkillEntry] = {}
    for entry in local_skills:
        if entry.name in local_by_name:
            errors.append(
                f"Duplicate local skill name '{entry.name}': "
                f"{local_by_name[entry.name].path} vs {entry.path}"
            )
        else:
            local_by_name[entry.name] = entry

        e, w, _ = validate_skill_entry(entry, check_portability=True, check_links=True)
        errors.extend(e)
        warnings.extend(w)

    profile_chars = 0
    profile_skill_count = 0
    if profile_path is not None:
        res = load_profile(profile_path, repo_root=repo_root)
        errors.extend(res.errors)
        warnings.extend(res.warnings)
        profile_skill_count = len(res.skills)
        for entry in res.skills:
            # Local skills were already deeply checked above; external skills check frontmatter + name match
            if entry.is_external:
                e, w, chars = validate_skill_entry(entry, check_portability=False, check_links=False)
                errors.extend(e)
                warnings.extend(w)
                profile_chars += chars
            else:
                _, _, chars = validate_skill_entry(entry, check_portability=False, check_links=False)
                profile_chars += chars

        if profile_chars > CODEX_INITIAL_BUDGET_CHARS:
            warnings.append(
                f"Profile '{profile_path.name}' initial skill list is ~{profile_chars} chars, "
                f"exceeding Codex default 8,000-char budget (consider trimming descriptions or moving niche skills to project profiles)"
            )
        elif profile_chars > CODEX_BUDGET_WARN_CHARS:
            warnings.append(
                f"Profile '{profile_path.name}' initial skill list is ~{profile_chars} chars "
                f"(approaching Codex default 8,000-char budget)"
            )

    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)

    summary = f"Validated {len(local_skills)} local skill(s)"
    if profile_path is not None:
        summary += (
            f" and profile '{profile_path.name}' "
            f"({profile_skill_count} mounted skill(s), ~{profile_chars}/{CODEX_INITIAL_BUDGET_CHARS} chars)"
        )
    summary += f": {len(errors)} error(s), {len(warnings)} warning(s)."
    print(summary)

    if errors or (strict and warnings):
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate workflow-skills repository and profiles.")
    parser.add_argument(
        "--profile",
        type=Path,
        default=None,
        help="Optional profile TOML to validate (including external whitelisted skills and budget)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail on warnings as well as errors",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    profile_path = args.profile
    if profile_path is not None and not profile_path.is_absolute():
        profile_path = (REPO_ROOT / profile_path).resolve() if (REPO_ROOT / profile_path).exists() else profile_path.resolve()
    return validate_repo(REPO_ROOT, profile_path=profile_path, strict=args.strict)


if __name__ == "__main__":
    raise SystemExit(main())
