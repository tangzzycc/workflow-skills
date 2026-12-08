---
name: vllm-pr-desc-generator
description: >
  根据本地 Git Diff 或 GitHub PR 链接/编号，按 vLLM 最新官方模板（Overview / Claims / Validation / Details + Checklist）生成精简、终态结论式的英文 PR 标题与描述（vLLM PR title & description generator）。
  适用场景：准备提 vLLM / ROCm-vLLM PR、更新已有 PR 描述，或代码修改/rebase 后同步刷新 PR 说明。
  不适用场景：做深入的技术解读报告或学习他人 PR 时使用 PR summary/review 技能；写给自己的长篇优化教程使用 perf-optimize-report。
---

# vLLM PR 描述生成器

从本地分支改动或已有 GitHub PR 生成符合 `vllm-project/vllm` 最新模板（`.github/PULL_REQUEST_TEMPLATE.md`）的精简英文 PR 标题与描述。

**语言分工约定**：与用户的沟通过程、缺项提示与摘要说明使用**简体中文**；生成的 PR 标题与正文默认使用**英文**（除非用户明确要求中文）。

以下命令中的 `<skill-dir>` 指本技能所在目录（例如 `~/.agents/skills/vllm-pr-desc-generator`）。

## 核心原则：精简、只写终态结论

PR 描述面向时间紧张的 Maintainer，目标是在 1 分钟内扫完看懂：
- **只保留最终方案、关键根因/权衡与最终实测结果**。
- **彻底删除开发流水账**：不写“一开始试了 X，后来发现 Y，又改成了 Z”，不堆砌中间迭代日志与废弃方案。更新已有描述时直接按终态覆写受影响段落，不追加 changelog。

## 工作流

### 1. 获取改动数据（二选一）

- **场景 A：基于本地分支/工作区（尚未创建 PR 或准备更新草稿）**
  - 在目标 vLLM 仓库直接读取 `git status`、`git log --oneline <base>..HEAD`、`git diff <base>...HEAD`（以及未提交变更）。
  - 同时核对仓库内最新的 `.github/PULL_REQUEST_TEMPLATE.md` 是否与下文模板一致；若上游模板有变以上游为准。
- **场景 B：基于已有 GitHub PR 编号或 URL**
  - 运行内置脚本拉取 PR 元数据、diff 与评审讨论（默认 `vllm-project/vllm`，若为 `ROCm/vllm` 等仓库加 `--repo <owner/repo>`）：
    ```bash
    python3 <skill-dir>/scripts/fetch_pr_data.py <PR_NUMBER> \
      --output /tmp/vllm_pr_<PR_NUMBER>.json
    ```
  - 重点阅读 `diff`、`files`、`pr.title`、`pr.body` 与 `review_comments`。

### 2. 确定 PR 标题

格式：`[Type][Scope] Concise English description`（标签紧密拼接不加空格）：
- **Type 标签**：`[Bugfix]`、`[Feature]`、`[Perf]`、`[Refactor]`、`[CI]` / `[CI/Build]`、`[Test]`、`[Docs]`、`[Misc]`
- **Scope 标签**：`[Model]`、`[Frontend]`、`[Core]`、`[Kernel]`、`[Model Runner V2]` / `[MRV2]`、`[Attention]`、`[Multimodal]`、`[Quantization]`、`[MoE]`、`[Spec Decode]`、`[LoRA]`、`[KV Connector]`、`[ROCm]`、`[XPU]`、`[CPU]`

### 3. 按模板生成 PR 正文

风格示范见 [example-pr-desc.md](references/example-pr-desc.md)。严格按以下顺序组织：

```markdown
**Title:** `[Type][Scope] Concise description`

## Overview

<1-2 lines: what changed and why. Link issues/PRs e.g. "Fixes #1234".>

## Claims

<2-4 concrete, verifiable bullets: bug fixed / feature added / measured gain.>

## Validation

<Copy-pasteable commands + compact baseline vs changed table. Never invent numbers; use <TODO: ...> if unmeasured.>

## Details

<Root cause / design choices / tradeoffs / cross-backend impact (e.g. why CUDA/CPU are unaffected for ROCm PRs). Wrap long logs in <details>.>

---

<details>
<summary> Pull Request Checklist </summary>

- [x] I used vLLM's `/pr-checklist` skill. (Mandatory for agents, optional for humans).
- [x] AI assistance was used during the creation of this PR.

- [x] **Design Fit:** Minimizes impact on core components, reuses existing functionality, and justifies added complexity.
- [x] **Testing and Validation:** Validates the change and ensures any added tests are meaningful and reliable, with CI coverage or documented CI resource constraints and validation performed outside CI.
- [x] **Code Quality and Style:** Keeps code and comments clear and concise, and updates relevant documentation and examples.
- [x] **Pull Request Contents:** Includes a brief summary and relevant links, supports claims with evidence, explains root causes and implementation trade-offs, and follows the contributing guide.
</details>
```

### 4. 排版与事实硬约束

- **禁止硬换行（No hard wrapping）**：普通段落与列表项不要按 80/100/120 列手动折行，每段/每条保持单行交给 GitHub 自动换行（代码块与表格除外）。
- **绝不编造测试数字**：只写 diff/日志/用户明确提供的实测值；缺少验证数据时显式留 `<TODO: add ...>` 占位符并在中文回复中提醒用户补齐。
- **CI 覆盖缺口如实说明**：如 RDNA 消费级 GPU 等无法由上游 CI 跑到的路径，在 Validation 中注明本地验证环境与命令。
- **交付方式**：直接输出完整 Markdown，或按用户要求保存到指定文件（不要写进本技能目录）。
