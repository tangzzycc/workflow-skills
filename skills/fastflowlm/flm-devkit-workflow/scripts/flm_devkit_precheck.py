#!/usr/bin/env python3
"""General-purpose static contract precheck for FastFlowLM / flm-dev-kit repositories.

Standard library only (Python 3.11+). Zero hardcoded personal paths or model-specific assumptions.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REQUIRED_SYMBOLIC_FLAG = "-Wl,-Bsymbolic-functions"
METADATA_JSON_RELPATHS = [
    "src/model_list.json",
    "flm-dev-kit/FLM_DLL/engines.json",
    "flm-dev-kit/FLM_Xclbin/build_units.json",
    "flm-dev-kit/FLM_Xclbin/kernel_assignment.json",
]
# Directories under FLM_DLL/detail that are pure source pools without a Makefile (e.g. vision_common)
NON_BUILD_UNIT_DIRS = {"vision_common"}
NOTICE_EXTS = {".c", ".cc", ".cpp", ".h", ".hpp", ".py", ".sh", ".ps1", ".cmake", ".mk", ".md", ".html"}
VENDORED_PARTS = {"nlohmann", "aiebu", "external_libs"}
NOTICE_RE = re.compile(r"Copyright\s+(?:\(c\)|©|\d{4})|SPDX-License-Identifier:|Generated\s+by", re.I)


def _run_git(repo: Path, args: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        return proc.returncode, proc.stdout
    except FileNotFoundError:
        return 127, ""


def _changed_files(repo: Path, diff_base: str | None) -> tuple[list[str], list[str]]:
    files: set[str] = set()
    added: set[str] = set()
    if diff_base:
        rc, out = _run_git(repo, ["diff", "--name-only", f"{diff_base}...HEAD"])
        if rc == 0:
            files.update(line.strip() for line in out.splitlines() if line.strip())
        rc, out = _run_git(repo, ["diff", "--diff-filter=A", "--name-only", f"{diff_base}...HEAD"])
        if rc == 0:
            added.update(line.strip() for line in out.splitlines() if line.strip())
    # Always include unstaged + staged working-tree changes
    for cmd in (["diff", "--name-only"], ["diff", "--cached", "--name-only"]):
        rc, out = _run_git(repo, cmd)
        if rc == 0:
            files.update(line.strip() for line in out.splitlines() if line.strip())
    rc, out = _run_git(repo, ["diff", "--cached", "--diff-filter=A", "--name-only"])
    if rc == 0:
        added.update(line.strip() for line in out.splitlines() if line.strip())
    return sorted(files), sorted(added)


def check_makefiles_symbolic(repo: Path) -> list[str]:
    """Every FLM_DLL/detail/*/Makefile must contain -Wl,-Bsymbolic-functions on a non-comment line."""
    errors: list[str] = []
    detail_dir = repo / "flm-dev-kit" / "FLM_DLL" / "detail"
    if not detail_dir.is_dir():
        return errors
    for unit_dir in sorted(p for p in detail_dir.iterdir() if p.is_dir()):
        if unit_dir.name in NON_BUILD_UNIT_DIRS:
            continue
        mk = unit_dir / "Makefile"
        if not mk.is_file():
            continue
        lines = mk.read_text(encoding="utf-8", errors="replace").splitlines()
        active_lines = [ln.split("#", 1)[0] for ln in lines]
        has_flag = any(REQUIRED_SYMBOLIC_FLAG in ln for ln in active_lines)
        if not has_flag:
            errors.append(
                f"缺少非注释行的符号防劫持标志 {REQUIRED_SYMBOLIC_FLAG}: "
                f"{mk.relative_to(repo).as_posix()}"
            )
    return errors


def check_metadata_json(repo: Path) -> list[str]:
    errors: list[str] = []
    for rel in METADATA_JSON_RELPATHS:
        p = repo / rel
        if not p.is_file():
            continue
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"JSON 语法无效 ({rel}): {exc}")
    return errors


def check_new_file_notices(repo: Path, added_files: list[str]) -> list[str]:
    """Mirror devkit_check.py: newly added flm-dev-kit/ source files need a copyright/SPDX notice in lines 1..15."""
    warnings: list[str] = []
    for rel in added_files:
        if not rel.startswith("flm-dev-kit/"):
            continue
        p = repo / rel
        if not p.is_file():
            continue
        if any(part in VENDORED_PARTS for part in p.parts):
            continue
        if p.suffix.lower() not in NOTICE_EXTS and p.name != "Makefile":
            continue
        head = "\n".join(p.read_text(encoding="utf-8", errors="replace").splitlines()[:15])
        if not NOTICE_RE.search(head):
            warnings.append(
                f"新增 flm-dev-kit 文件前 15 行缺少版权/SPDX 声明（上游 devkit-static 门禁要求）: {rel}"
            )
    return warnings


def check_diff_contracts(repo: Path, changed: list[str], added: list[str] | None = None) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    manual_bins = [
        f for f in changed
        if (f.startswith("src/lib/") or f.startswith("src/xclbins/"))
        and not f.endswith(("libaiebu.a", "aiebu_static.lib"))
    ]
    if manual_bins:
        errors.append(
            "检测到直接修改预编译二进制目录（应由上游 CI devkit_swap.py 生成 Swap Commit，禁止手改）: "
            + ", ".join(manual_bins[:6])
            + (f" 等共 {len(manual_bins)} 项" if len(manual_bins) > 6 else "")
        )

    if any(f.endswith("causal_lm.hpp") for f in changed):
        warnings.append(
            "改动触及 causal_lm.hpp：任何虚函数增删改均须全量重编全部 FLM_DLL 引擎库，"
            "并用 `readelf -sW <lib>.so | grep _ZTV` 核验所有 .so 虚表尺寸一致。"
        )

    touched_xclbin = any(f.startswith("flm-dev-kit/FLM_Xclbin/") and not f.endswith(".md") for f in changed)
    touched_rtp_lock = "flm-dev-kit/FLM_Xclbin/rtp_addresses.lock.txt" in changed
    touched_seq = any(f.endswith("_sequence.hpp") or f.endswith("_sequence.cpp") for f in changed)
    if touched_xclbin and not touched_rtp_lock:
        warnings.append(
            "改动触及 FLM_Xclbin/ 源码但未变更 rtp_addresses.lock.txt："
            "重编 .xclbin 后请务必 diff 生成的 rtp_addresses.txt 与锁文件及引擎 *_sequence.{hpp,cpp}。"
        )
    if touched_rtp_lock and not touched_seq:
        warnings.append(
            "改动更新了 rtp_addresses.lock.txt 但未见 *_sequence.{hpp,cpp} 同步修改："
            "请确认受影响引擎的硬编码 RTP 偏移已同步更新。"
        )

    if added:
        warnings.extend(check_new_file_notices(repo, added))

    # Scan changed C++ engine files for risky XRT buffer copy-assignment / bit-hack rsqrt
    copy_buf_re = re.compile(r"\bbuffer\s*<[^>]+>\s+\w+\s*=\s*(?!std::move\b|buffer\s*<)[a-zA-Z_][\w.>-]*\s*;")
    for rel in changed:
        if not rel.endswith((".cpp", ".cc", ".hpp", ".h")):
            continue
        p = repo / rel
        if not p.is_file():
            continue
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        for idx, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("//"):
                continue
            if rel.startswith("flm-dev-kit/FLM_DLL/") and copy_buf_re.search(stripped):
                warnings.append(
                    f"疑似 XRT buffer<T> 值拷贝（可能触发 is_owner_=false 悬垂，建议显式 std::move 或确认视图生命周期）: "
                    f"{rel}:{idx}"
                )
            if rel.startswith("flm-dev-kit/FLM_Xclbin/") and "0x5f3759df" in stripped.lower():
                warnings.append(
                    f"内核出现手搓 rsqrt 魔数近似（应统一调用单元内 flm_rsqrt()）: {rel}:{idx}"
                )

    return errors, warnings


def run_precheck(repo: Path, diff_base: str | None = None) -> dict[str, Any]:
    repo = repo.resolve()
    changed, added = _changed_files(repo, diff_base)
    errors: list[str] = []
    warnings: list[str] = []

    errors.extend(check_makefiles_symbolic(repo))
    errors.extend(check_metadata_json(repo))
    d_err, d_warn = check_diff_contracts(repo, changed, added)
    errors.extend(d_err)
    warnings.extend(d_warn)

    return {
        "repo": str(repo),
        "diff_base": diff_base,
        "changed_files_count": len(changed),
        "errors": errors,
        "warnings": warnings,
        "ok": len(errors) == 0,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Static contract precheck for FastFlowLM / flm-dev-kit")
    parser.add_argument("--repo", default=".", help="Path to FastFlowLM repository root (default: cwd)")
    parser.add_argument("--diff-base", default=None, help="Optional git base ref (e.g. origin/main)")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as non-zero exit")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    args = parser.parse_args(argv)

    result = run_precheck(Path(args.repo), args.diff_base)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Precheck repo: {result['repo']} (changed files: {result['changed_files_count']})")
        for e in result["errors"]:
            print(f"[ERROR] {e}")
        for w in result["warnings"]:
            print(f"[WARN]  {w}")
        if not result["errors"] and not result["warnings"]:
            print("[OK] All FastFlowLM dev-kit static contracts passed.")

    if result["errors"] or (args.strict and result["warnings"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
