#!/usr/bin/env python3
"""Scaffold a new dual-compatible (Copilot CLI + Codex CLI) Chinese skill."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from skill_lib import MAX_SKILL_NAME_LEN, REPO_ROOT, SKILL_NAME_RE, VALID_LAYERS

ALLOWED_RESOURCES = ("references", "scripts", "assets")


def render_skill_md(
    name: str,
    description: str,
    *,
    explicit_only: bool = False,
) -> str:
    extra_fm = "disable-model-invocation: true\n" if explicit_only else ""
    title = " ".join(part.capitalize() for part in name.split("-"))
    return f"""---
name: {name}
description: >
  {description}
{extra_fm}---

# {title}

用一两句话说明本技能的目标、适用边界与交付物。

## 适用边界

- **适用**：说明在什么具体任务下使用。
- **不适用**：说明哪些相近任务不应触发本技能。

## 工作流

1. **收集事实与上下文**：先核查目标仓库、分支、配置与实际证据，不凭记忆猜测。
2. **执行核心步骤**：写出最关键的不可变约束与执行顺序。
3. **验证与交付**：说明如何验证结果，以及交付给用户的最终格式。

## 输出约定

- 与用户交流和分析说明默认使用**简体中文**，保留英文技术术语、命令与代码标识符。
- 若涉及上游开源仓库的代码注释、PR 描述或 Review 评论，明确以英文输出。
"""


def render_openai_yaml(name: str, *, explicit_only: bool = False) -> str:
    display_name = " ".join(part.capitalize() for part in name.split("-"))
    lines = [
        "interface:",
        f'  display_name: "{display_name}"',
        f'  short_description: "{display_name} workflow"',
    ]
    if explicit_only:
        lines.extend(
            [
                "",
                "policy:",
                "  allow_implicit_invocation: false",
            ]
        )
    return "\n".join(lines) + "\n"


def create_skill(
    layer: str,
    name: str,
    *,
    repo_root: Path = REPO_ROOT,
    description: str | None = None,
    resources: list[str] | None = None,
    explicit_only: bool = False,
    with_openai_yaml: bool = False,
) -> Path:
    if layer not in VALID_LAYERS:
        raise ValueError(f"Invalid layer '{layer}'; choose from: {', '.join(VALID_LAYERS)}")
    if not SKILL_NAME_RE.match(name) or len(name) > MAX_SKILL_NAME_LEN:
        raise ValueError(f"Invalid skill name '{name}': must be lowercase kebab-case (<= {MAX_SKILL_NAME_LEN} chars)")

    # Prevent duplicate names across layers
    for existing_layer in VALID_LAYERS:
        existing_dir = repo_root / "skills" / existing_layer / name
        if existing_dir.exists():
            raise FileExistsError(f"Skill '{name}' already exists at {existing_dir}")

    target_dir = repo_root / "skills" / layer / name
    target_dir.mkdir(parents=True, exist_ok=False)

    desc = description or f"TODO: 描述 {name} 的核心能力与英文关键词。适用场景：...；不适用场景：..."
    (target_dir / "SKILL.md").write_text(
        render_skill_md(name, desc, explicit_only=explicit_only),
        encoding="utf-8",
    )

    for res in resources or []:
        if res not in ALLOWED_RESOURCES:
            raise ValueError(f"Invalid resource '{res}'; choose from: {', '.join(ALLOWED_RESOURCES)}")
        (target_dir / res).mkdir(exist_ok=True)

    if explicit_only or with_openai_yaml:
        agents_dir = target_dir / "agents"
        agents_dir.mkdir(exist_ok=True)
        (agents_dir / "openai.yaml").write_text(
            render_openai_yaml(name, explicit_only=explicit_only),
            encoding="utf-8",
        )

    return target_dir


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create a new skill skeleton in workflow-skills.")
    parser.add_argument("layer", choices=VALID_LAYERS, help="Target skill layer")
    parser.add_argument("name", help="Skill name (lowercase kebab-case)")
    parser.add_argument("--description", default=None, help="Initial bilingual description")
    parser.add_argument(
        "--resources",
        default="",
        help="Comma-separated optional subdirs to create: references,scripts,assets",
    )
    parser.add_argument(
        "--explicit-only",
        action="store_true",
        help="Disable implicit invocation for both Copilot (frontmatter) and Codex (agents/openai.yaml)",
    )
    parser.add_argument(
        "--openai-yaml",
        action="store_true",
        help="Generate agents/openai.yaml even when not explicit-only",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    resources = [r.strip() for r in args.resources.split(",") if r.strip()]
    try:
        created = create_skill(
            args.layer,
            args.name,
            repo_root=REPO_ROOT,
            description=args.description,
            resources=resources,
            explicit_only=args.explicit_only,
            with_openai_yaml=args.openai_yaml,
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Created skill scaffold at: {created}")
    print("Next steps:")
    print(f"  1. Edit {created / 'SKILL.md'}")
    print(f"  2. Update skills/{args.layer}/README.md")
    print("  3. Run: python3 scripts/validate.py --profile profiles/default.toml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
