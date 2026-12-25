# workflow-skills 协作规范

本文件供在本仓库内工作的 AI Agent（Copilot CLI / Codex CLI）与维护者遵循。

## 仓库定位与分层

- `skills/common/`：跨项目通用工作流（优化复盘教程、周报、通用 PR Review、会话统计等）。
- `skills/writing/`：技术笔记、课程组织、SVG 绘图与 MkDocs 排版。
- `skills/vllm/`：硬件无关的 vLLM 源码学习、教程生成、PR 分析与通用贡献流程。
- `skills/rocm-rdna/`：AMD ROCm 与 RDNA（`gfx1150` / `gfx1151` / `gfx1153` 等）相关的开发隔离、Review 与性能分析。
- `skills/fastflowlm/`：开源 `FastFlowLM`（含 `flm-dev-kit/`）与 XDNA2 NPU 的构建、调试、验证与异构协作。
- `profiles/`：声明式挂载配置（TOML）；本机私有覆盖请写到 `*.local.toml`（已被 `.gitignore` 忽略）。
- `scripts/`：纯 Python 3.11+ 标准库工具链，不要引入第三方依赖。

## 技能编写与移植规则

细节见 [docs/authoring-guide.md](docs/authoring-guide.md)。核心硬约束如下：

1. **目录结构固定为两级**：`skills/<layer>/<skill-name>/SKILL.md`，`name` 字段必须与目录名完全一致且为英文 kebab-case（`^[a-z0-9]+(-[a-z0-9]+)*$`，长度不超过 64）。
2. **中文正文 + 双语触发描述**：
   - 正文使用简体中文，保留英文技术术语、CLI 命令、文件名与代码标识符。
   - `description` 使用“中文主干 + 核心英文关键词”，把适用场景与不适用边界写在最前，兼顾中英文提问与 Codex 列表截断。
   - 若技能产出面向英文上游仓库（如 PR 描述、Review 评论、代码注释），在正文中明确区分“与用户交流用中文，外部产出用英文”。
3. **严禁硬编码个人或单工具路径**：
   - 禁止在 `SKILL.md` 或配套脚本中写死 `/home/<user>/...`、`/Users/...`、`~/.claude/skills/...`、`~/.codex/skills/...`。
   - 引用技能内脚本与参考文档统一使用相对路径（如 `scripts/foo.py`、`references/bar.md`）或占位符 `<skill-dir>`。
4. **双端显式调用同步**：若某技能只允许用户显式调用（`/name` 或 `$name`），必须同时在 `SKILL.md` frontmatter 中设置 `disable-model-invocation: true`（Copilot），并在 `agents/openai.yaml` 中设置 `policy.allow_implicit_invocation: false`（Codex）。
5. **保持仓库自包含、不重复托管上游代码仓自有技能**：例如 `vllm/.agents/skills/` 已由上游维护，不要复制到本仓库造成重名和漂移；默认配置不依赖外部仓库路径。技能正文可以指引去读框架仓库自带的技能（见 `inference-perf-tuning` 的 `find_framework_skills.py`），但只写名字和用途，不复制内容，也不写本机路径。
6. **配图规范（禁用 Mermaid）**：所有涉及技术配图的技能一律禁止生成 Mermaid，统一联动 `sketch-svg`（模型架构图联动 `model-architecture-diagram`）生成可编辑手绘 SVG；实测性能柱状对比图使用 `perf-optimize-report/scripts/plot_perf.py`。

## 变更后的必跑验证

修改任何脚本、profile 或技能文件后，运行：

```bash
python3 -m unittest discover -s tests -v
python3 scripts/validate.py --profile profiles/default.toml
python3 scripts/sync.py --dry-run
```

新增、删除或重命名技能后，同步更新对应分层目录的 `README.md`、根目录 `README.md` 与 `README_zh.md`（保持中英文两份结构与技能表一致）及相关 `profiles/*.toml`。
