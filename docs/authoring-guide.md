# Skill 编写与维护指南

本指南用于统一本仓库全部技能的编写风格、双端兼容性与可维护性。

## 1. 单个技能的目录解剖

```text
skills/<layer>/<skill-name>/
├── SKILL.md                 # 必需：YAML frontmatter + 精炼指令正文
├── agents/
│   └── openai.yaml          # 可选：Codex UI 元数据与调用策略（Copilot 会安全忽略）
├── references/              # 可选：按需读取的规则、模板、领域知识（渐进式披露）
├── scripts/                 # 可选：确定性辅助脚本（尽量使用标准库，接受参数而非写死路径）
└── assets/                  # 可选：输出所需的字体、模板、参考图等静态资源
```

**渐进式披露原则**：

1. **名称 + 描述**：始终出现在初始技能列表中，保持简短、有区分度。
2. **`SKILL.md` 正文**：触发技能后才载入，聚焦工作流、硬约束与参考文件路由。
3. **`references/` / `scripts/`**：仅在具体分支需要时才读取或执行。

## 2. YAML Frontmatter 规范

```yaml
---
name: example-skill
description: >
  用一句话说明解决什么问题、包含哪些核心英文触发词（如 vLLM / ROCm / FastFlowLM / XDNA）。
  适用场景：用户要求 xxx 时触发。
  不适用场景：xxx 时不要触发（避免与相近技能冲突）。
disable-model-invocation: false
---
```

- `name`：英文 kebab-case（`a-z`、`0-9`、`-`），长度 ≤ 64，必须与目录名完全一致。
- `description`：
  - **中文主干 + 核心英文关键词**：兼顾中文提问与英文报错/术语检索。
  - **关键信息前置**：Codex 初始技能列表默认预算为上下文的 2%（最多 8,000 字符），超限时优先截断尾部描述，因此核心用途和关键词务必放在前 1–2 句，单条建议控制在 350 字符以内。
  - **写明排除边界**：尤其是多个“学习/文档/分析”类技能并存时，明确各自边界。

## 3. 正文语言与输出语言约定

- 正文默认使用**简体中文**，便于本人长期审阅与迭代；保留英文技术术语、CLI 命令、路径与代码标识符。
- 若技能会产生面向英文开源社区的产物（如 PR 描述、GitHub Review 评论、代码注释），在正文中明确声明：
  > 与用户沟通、分析过程和中文报告使用简体中文；提交到上游仓库的 PR 描述、行内评论与代码注释使用英文。
- 涉及技术配图时**禁用 Mermaid**，统一联动 `sketch-svg`（或模型架构图联动 `model-architecture-diagram`）生成可编辑手绘 SVG；性能对比柱状图使用 `perf-optimize-report/scripts/plot_perf.py`。

## 4. Copilot CLI 与 Codex CLI 兼容清单

| 维度 | GitHub Copilot CLI | OpenAI Codex CLI | 本仓统一做法 |
| --- | --- | --- | --- |
| 全局发现路径 | `~/.agents/skills/`、`~/.copilot/skills/` | `~/.agents/skills/`、`~/.codex/skills/` | 统一软链到 `~/.agents/skills/` |
| 项目发现路径 | `.github/skills/`、`.agents/skills/`、`.claude/skills/` | `.agents/skills/` | 统一挂载到 `.agents/skills/` |
| 显式调用方式 | `/skill-name` | `$skill-name` 或 `/skills` | 名称统一英文 kebab-case |
| 仅显式调用开关 | frontmatter `disable-model-invocation: true` | `agents/openai.yaml` 中 `policy.allow_implicit_invocation: false` | 两处同步设置，`validate.py` 自动校验一致性 |
| 同名冲突行为 | 首个命中覆盖后者 | 两者同时出现在选择器中 | 禁止与上游代码仓已有技能重名 |

## 5. 可移植性检查（移植第三方技能必做）

从其他仓库移植技能时，必须完成以下清理：

1. 删除所有个人绝对路径（如 `/home/<user>/...`、`/Users/...`）与单工具写死路径（如 `~/.claude/skills/...`），改为相对路径或 `<skill-dir>`。
2. 检查配套脚本是否存在隐含仓库外路径依赖（例如读取父级目录中的字体、配置文件或输出网站目录），将其改为显式 CLI 参数或随技能打包。
3. 核对硬件/框架前提（例如 CDNA `MI355X`/`aiter` vs RDNA `gfx1150`/`gfx1151`，CUDA `nvidia-smi` vs ROCm `rocm-smi`/UMA）。
4. 运行 `python3 scripts/validate.py --profile profiles/default.toml` 通过后再提交。
