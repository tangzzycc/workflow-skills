#!/usr/bin/env python3
"""Shared utilities for discovering, parsing, and resolving workflow-skills."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
VALID_LAYERS = ("common", "writing", "vllm", "rocm-rdna", "fastflowlm")
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_SKILL_NAME_LEN = 64
CODEX_INITIAL_BUDGET_CHARS = 8000
CODEX_BUDGET_WARN_CHARS = 6500


@dataclass(frozen=True)
class SkillEntry:
    name: str
    path: Path
    source: str
    layer: str | None = None
    is_external: bool = False


@dataclass
class FrontmatterResult:
    data: dict[str, Any] = field(default_factory=dict)
    body: str = ""
    raw: str = ""
    error: str | None = None


@dataclass
class ProfileResolution:
    profile_path: Path
    description: str = ""
    skills: list[SkillEntry] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def default_profile_path(repo_root: Path = REPO_ROOT) -> Path:
    local_override = repo_root / "profiles" / "default.local.toml"
    if local_override.is_file():
        return local_override
    return repo_root / "profiles" / "default.toml"


def _parse_scalar(value: str) -> Any:
    s = value.strip()
    if not s:
        return ""
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        if len(s) >= 2:
            inner = s[1:-1]
            if s.startswith('"'):
                inner = inner.replace('\\"', '"').replace("\\n", "\n")
            return inner
    lower = s.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    if lower in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    return s


def parse_simple_yaml(raw: str) -> dict[str, Any]:
    """Minimal stdlib YAML parser for SKILL.md frontmatter and openai.yaml."""
    result: dict[str, Any] = {}
    lines = raw.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent != 0 or ":" not in line:
            i += 1
            continue
        key, _, rest = line.partition(":")
        key = key.strip()
        rest_stripped = rest.strip()

        if rest_stripped in (">", ">-", ">+", "|", "|-", "|+"):
            is_folded = rest_stripped.startswith(">")
            block_lines: list[str] = []
            i += 1
            block_indent: int | None = None
            while i < len(lines):
                sub = lines[i]
                if not sub.strip():
                    block_lines.append("")
                    i += 1
                    continue
                sub_indent = len(sub) - len(sub.lstrip(" "))
                if sub_indent == 0:
                    break
                if block_indent is None:
                    block_indent = sub_indent
                block_lines.append(sub[min(sub_indent, block_indent) :])
                i += 1
            while block_lines and block_lines[-1] == "":
                block_lines.pop()
            if is_folded:
                paragraphs: list[str] = []
                buf: list[str] = []
                for bl in block_lines:
                    if bl == "":
                        if buf:
                            paragraphs.append(" ".join(buf))
                            buf = []
                    else:
                        buf.append(bl.strip())
                if buf:
                    paragraphs.append(" ".join(buf))
                result[key] = "\n\n".join(paragraphs)
            else:
                result[key] = "\n".join(block_lines)
            continue

        if not rest_stripped:
            # Nested mapping or list
            i += 1
            nested_dict: dict[str, Any] = {}
            nested_list: list[Any] = []
            is_list = False
            while i < len(lines):
                sub = lines[i]
                sub_stripped = sub.strip()
                if not sub_stripped or sub_stripped.startswith("#"):
                    i += 1
                    continue
                sub_indent = len(sub) - len(sub.lstrip(" "))
                if sub_indent == 0:
                    break
                if sub_stripped.startswith("- "):
                    is_list = True
                    nested_list.append(_parse_scalar(sub_stripped[2:]))
                elif ":" in sub_stripped:
                    nk, _, nv = sub_stripped.partition(":")
                    nested_dict[nk.strip()] = _parse_scalar(nv)
                i += 1
            result[key] = nested_list if is_list else nested_dict
            continue

        result[key] = _parse_scalar(rest_stripped)
        i += 1
    return result


def parse_yaml_mapping(raw: str, *, force_stdlib: bool = False) -> tuple[dict[str, Any] | None, str | None]:
    if not force_stdlib:
        try:
            import yaml  # type: ignore

            loaded = yaml.safe_load(raw)
            if loaded is None:
                return {}, None
            if not isinstance(loaded, dict):
                return None, "YAML root must be a mapping"
            return loaded, None
        except ImportError:
            pass
        except Exception as exc:
            return None, f"Invalid YAML: {exc}"
    try:
        return parse_simple_yaml(raw), None
    except Exception as exc:
        return None, f"Invalid YAML (stdlib parser): {exc}"


def parse_frontmatter(text: str, *, force_stdlib: bool = False) -> FrontmatterResult:
    cleaned = text.lstrip("\ufeff")
    lines = cleaned.splitlines()
    if not lines or lines[0].strip() != "---":
        return FrontmatterResult(body=cleaned, error="Missing YAML frontmatter opening '---'")

    end_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() in ("---", "..."):
            end_idx = idx
            break
    if end_idx is None:
        return FrontmatterResult(body=cleaned, error="Unterminated YAML frontmatter (missing closing '---')")

    raw_yaml = "\n".join(lines[1:end_idx])
    body = "\n".join(lines[end_idx + 1 :])
    data, err = parse_yaml_mapping(raw_yaml, force_stdlib=force_stdlib)
    if err is not None or data is None:
        return FrontmatterResult(body=body, raw=raw_yaml, error=err or "Failed to parse YAML frontmatter")
    return FrontmatterResult(data=data, body=body, raw=raw_yaml, error=None)


def read_skill_frontmatter(skill_dir: Path, *, force_stdlib: bool = False) -> FrontmatterResult:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return FrontmatterResult(error=f"Missing SKILL.md in {skill_dir}")
    try:
        content = skill_md.read_text(encoding="utf-8")
    except OSError as exc:
        return FrontmatterResult(error=f"Cannot read {skill_md}: {exc}")
    return parse_frontmatter(content, force_stdlib=force_stdlib)


def discover_local_skills(repo_root: Path = REPO_ROOT) -> tuple[list[SkillEntry], list[Path]]:
    """Return valid two-level local skills and any misplaced SKILL.md paths."""
    skills_root = repo_root / "skills"
    if not skills_root.is_dir():
        return [], []

    entries: list[SkillEntry] = []
    misplaced: list[Path] = []
    for skill_md in sorted(skills_root.rglob("SKILL.md")):
        rel = skill_md.relative_to(skills_root)
        parts = rel.parts
        if len(parts) != 3 or parts[0] not in VALID_LAYERS:
            misplaced.append(skill_md)
            continue
        layer, skill_name, _ = parts
        entries.append(
            SkillEntry(
                name=skill_name,
                path=skill_md.parent.resolve(),
                source=f"local:{layer}",
                layer=layer,
                is_external=False,
            )
        )
    return entries, misplaced


def resolve_path_spec(path_str: str, base_dir: Path) -> Path:
    expanded = os.path.expanduser(os.path.expandvars(path_str))
    p = Path(expanded)
    if not p.is_absolute():
        p = base_dir / p
    return p.resolve()


def load_profile(profile_path: Path, repo_root: Path = REPO_ROOT) -> ProfileResolution:
    res = ProfileResolution(profile_path=profile_path)
    if not profile_path.is_file():
        res.errors.append(f"Profile file not found: {profile_path}")
        return res

    try:
        config = tomllib.loads(profile_path.read_text(encoding="utf-8"))
    except Exception as exc:
        res.errors.append(f"Failed to parse TOML profile {profile_path}: {exc}")
        return res

    meta = config.get("meta", {})
    if isinstance(meta, dict):
        res.description = str(meta.get("description", ""))

    seen: dict[str, SkillEntry] = {}

    def _add_skill(entry: SkillEntry) -> None:
        if entry.name in seen:
            prev = seen[entry.name]
            res.errors.append(
                f"Duplicate skill name '{entry.name}': "
                f"{prev.path} ({prev.source}) vs {entry.path} ({entry.source})"
            )
            return
        seen[entry.name] = entry
        res.skills.append(entry)

    local_cfg = config.get("local", {})
    if local_cfg is not None:
        if not isinstance(local_cfg, dict):
            res.errors.append("[local] section must be a table")
        else:
            layers = local_cfg.get("layers", [])
            exclude = set(local_cfg.get("exclude", []))
            include = local_cfg.get("include", [])

            for layer in layers:
                if layer not in VALID_LAYERS:
                    res.errors.append(f"Unknown layer '{layer}' in [local].layers (valid: {', '.join(VALID_LAYERS)})")
                    continue
                layer_dir = repo_root / "skills" / layer
                if not layer_dir.is_dir():
                    res.warnings.append(f"Layer directory does not exist yet: {layer_dir}")
                    continue
                for child in sorted(layer_dir.iterdir()):
                    if not child.is_dir():
                        continue
                    if not (child / "SKILL.md").is_file():
                        continue
                    if child.name in exclude:
                        continue
                    _add_skill(
                        SkillEntry(
                            name=child.name,
                            path=child.resolve(),
                            source=f"local:{layer}",
                            layer=layer,
                            is_external=False,
                        )
                    )

            for item in include:
                parts = Path(item).parts
                if len(parts) != 2 or parts[0] not in VALID_LAYERS:
                    res.errors.append(
                        f"Invalid [local].include entry '{item}': expected '<layer>/<skill-name>'"
                    )
                    continue
                layer, skill_name = parts
                skill_dir = repo_root / "skills" / layer / skill_name
                if not (skill_dir / "SKILL.md").is_file():
                    res.errors.append(f"Included local skill not found: {skill_dir / 'SKILL.md'}")
                    continue
                if skill_name in seen and seen[skill_name].path == skill_dir.resolve():
                    continue
                _add_skill(
                    SkillEntry(
                        name=skill_name,
                        path=skill_dir.resolve(),
                        source=f"local:{layer}",
                        layer=layer,
                        is_external=False,
                    )
                )

    externals = config.get("external", [])
    if externals is not None:
        if not isinstance(externals, list):
            res.errors.append("[[external]] entries must be an array of tables")
        else:
            for ext in externals:
                if not isinstance(ext, dict):
                    res.errors.append("Each [[external]] entry must be a table")
                    continue
                ext_name = str(ext.get("name", "external"))
                raw_root = ext.get("root")
                optional = bool(ext.get("optional", False))
                ext_skills = ext.get("skills", [])
                if not raw_root:
                    res.errors.append(f"External source '{ext_name}' is missing 'root'")
                    continue
                ext_root = resolve_path_spec(str(raw_root), repo_root)
                if not ext_root.is_dir():
                    msg = f"External source '{ext_name}' root not found: {ext_root}"
                    if optional:
                        res.warnings.append(f"{msg} (optional, skipped)")
                    else:
                        res.errors.append(msg)
                    continue

                for spec in ext_skills:
                    if isinstance(spec, str):
                        rel_path = spec
                        alias = None
                    elif isinstance(spec, dict) and "path" in spec:
                        rel_path = str(spec["path"])
                        alias = str(spec["as"]) if spec.get("as") else None
                    else:
                        res.errors.append(
                            f"Invalid skill spec in external '{ext_name}': {spec!r}"
                        )
                        continue
                    skill_dir = (ext_root / rel_path).resolve()
                    if not (skill_dir / "SKILL.md").is_file():
                        msg = f"External skill missing SKILL.md: {skill_dir}"
                        if optional:
                            res.warnings.append(f"{msg} (optional, skipped)")
                        else:
                            res.errors.append(msg)
                        continue
                    target_name = alias or skill_dir.name
                    _add_skill(
                        SkillEntry(
                            name=target_name,
                            path=skill_dir,
                            source=f"external:{ext_name}",
                            layer=None,
                            is_external=True,
                        )
                    )

    return res
