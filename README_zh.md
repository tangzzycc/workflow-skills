# workflow-skills

[English](./README.md) | **简体中文**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=flat-square)
![Dependencies](https://img.shields.io/badge/Dependencies-stdlib%20only-2ea44f?style=flat-square)
![Compatible](https://img.shields.io/badge/Agents-Copilot%20CLI%20%7C%20Codex%20CLI-2f80ed?style=flat-square)
![Skills](https://img.shields.io/badge/Skills-16-6f42c1?style=flat-square)

面向 **GitHub Copilot CLI** 与 **OpenAI Codex CLI** 的自包含、分层式 AI Agent Skills 管理仓库。

全部技能按工作域组织在 `skills/` 下，通过声明式 TOML 配置与纯 Python 标准库工具链扁平软链挂载到 `~/.agents/skills/`（或指定项目的 `.agents/skills/`）。

## 分层设计

- **`skills/common/`** — 跨项目 AI-Infra 分析与通用工程工作流
- **`skills/writing/`** — 技术文档写作、MkDocs 排版与手绘 SVG 绘图
- **`skills/vllm/`** — 硬件无关的 vLLM 源码学习、特性/模型教程与 PR 工作流
- **`skills/rocm-rdna/`** — AMD ROCm 与消费级/APU RDNA（`gfx1150` / `gfx1151` / `gfx1153`）专项工作流
- **`skills/fastflowlm/`** — 开源 FastFlowLM（`flm-dev-kit`）与 AMD XDNA 2 NPU 专项工作流

## 已收录技能

| 分层 | 技能 | 简介 | 默认挂载 |
| --- | --- | --- | --- |
| `common` | [model-architecture-diagram](skills/common/model-architecture-diagram/SKILL.md) | 检索公开模型原版架构参考、核对配置/源码，并联动 `sketch-svg` 绘制可编辑中文 SVG 架构图 | 全局 |
| `common` | [model-compute-simulation](skills/common/model-compute-simulation/SKILL.md) | 构建算子级计算模板并估算张量形状、FLOPs 与 MFU（内置 NVIDIA、MI355X 与 RDNA `gfx1151`/`gfx1150`/`gfx1103` 规格），支持 Trace 反校验 | 全局 |
| `common` | [llm-torch-profiler-analysis](skills/common/llm-torch-profiler-analysis/SKILL.md) | 分析 Torch Profiler Chrome trace，输出 Kernel 归因、Overlap 机会与 Fusion 候选三表 | 全局 |
| `common` | [torch-profiler-layer-track](skills/common/torch-profiler-layer-track/SKILL.md) | 为 Perfetto trace 添加已核验 0-based `L0/L1/...` 层号引导与 ≤10 条紧凑 GPU 显示轨道（不改动时间戳） | 全局 |
| `common` | [llm-serving-capacity-planner](skills/common/llm-serving-capacity-planner/SKILL.md) | 解析 vLLM / SGLang 启动日志，拆解权重、KV Cache 与 Graph 显存占用并估算并发上限（含 ROCm UMA） | 全局 |
| `common` | [perf-optimize-report](skills/common/perf-optimize-report/SKILL.md) | 将本轮会话的性能优化整理为“Motivation → 实现 → 实测收益 + 原理补课”中文教程与零依赖 SVG 性能图 | 全局 |
| `writing` | [mkdocs-tech-note](skills/writing/mkdocs-tech-note/SKILL.md) | MkDocs Material 深度技术笔记写作：原理型与工程型两套写法、折叠框里的直观解释、渲染排错清单与构建后审计脚本 | 全局 + 笔记仓 |
| `writing` | [pr-deep-dive-note](skills/writing/pr-deep-dive-note/SKILL.md) | 拉取单个或关联 GitHub PR，系统撰写详解优化设计、核心源码修改与实测收益的中文深度技术笔记（联动 `sketch-svg` 与 `plot_perf.py`） | 全局 |
| `writing` | [sketch-svg](skills/writing/sketch-svg/SKILL.md) | Excalidraw / Rough.js 手绘风格可编辑 SVG 技术图（内嵌 Comic Shanns + 霞鹜文楷），带绘图组件、一键构建检查脚本与 5 张样例 | 全局 |
| `writing` | [mkdocs-admonitions](skills/writing/mkdocs-admonitions/SKILL.md) | MkDocs Material 原生提示框（`!!!`）与折叠块（`???`）排版规范及 HTML 渲染核查 | 笔记仓（`profiles/notes.toml`） |
| `vllm` | [vllm-feature-tutorial](skills/vllm/vllm-feature-tutorial/SKILL.md) | 基于本地 vLLM 源码为特性与子系统生成中文深度代码走读教程（支持联动 `sketch-svg`） | 全局 |
| `vllm` | [vllm-model-tutorial](skills/vllm/vllm-model-tutorial/SKILL.md) | 聚焦模型结构、创新机制与张量数据流，结合本地 vLLM 源码与 `sketch-svg` 可编辑 SVG 配图撰写适合人类阅读的中文深度教程 | 全局 |
| `vllm` | [vllm-pr-desc-generator](skills/vllm/vllm-pr-desc-generator/SKILL.md) | 根据本地 Git diff 或 GitHub PR，按 vLLM 最新模板生成精简终态英文 PR 标题与描述 | 全局 |
| `fastflowlm` | [xdna2-kernel-design](skills/fastflowlm/xdna2-kernel-design/SKILL.md) | 通用 AMD XDNA 2 (AIE2P) 空间数据流算子设计与优化（`mlir-aie` / IRON / `FLM_Xclbin`），内置 L1/L2/三级 Roofline/TOPS 预算脚本 | 全局 |
| `fastflowlm` | [flm-devkit-workflow](skills/fastflowlm/flm-devkit-workflow/SKILL.md) | 通用 `FastFlowLM` / `flm-dev-kit` 构建、静默契约预检脚本（`-Wl,-Bsymbolic-functions`、RTP 锁、ABI、XRT BO）与上游 CI Swap Commit PR 交付 | 全局 |
| `fastflowlm` | [flm-npu-debugging-and-profiling](skills/fastflowlm/flm-npu-debugging-and-profiling/SKILL.md) | 通用 XDNA 2 NPU 与 FastFlowLM 运行期挂死（ERT != 4）、乱码、DPM 限频与 Decode 带宽利用率排障剖析 | 全局 |

## 目录结构

```text
workflow-skills/
├── AGENTS.md                 # AI 协作与仓库维护规范
├── README.md                 # 英文说明（默认展示）
├── README_zh.md              # 简体中文说明
├── docs/
│   └── authoring-guide.md    # 中文 Skill 编写、双语触发描述与双端兼容规范
├── profiles/
│   ├── default.toml          # 默认全局挂载清单
│   └── notes.toml            # MkDocs 笔记站点项目级挂载清单
├── scripts/
│   ├── skill_lib.py          # 共享 profile / frontmatter 解析库（纯 Python 3.11+ 标准库）
│   ├── sync.py               # 扁平软链同步工具（全局 / 项目局部 / --status / --clean / --exclude-git）
│   ├── validate.py           # frontmatter、链接完整性、路径可移植性与上下文预算校验
│   └── new_skill.py          # 新建技能脚手架
├── skills/
│   ├── common/               # L1：跨项目 AI-Infra 分析与通用工程技能
│   ├── writing/              # L2：技术笔记、排版与 SVG 绘图技能
│   ├── vllm/                 # L3a：硬件无关的 vLLM 学习与贡献技能
│   ├── rocm-rdna/            # L3b：ROCm / RDNA 平台专项工作流
│   └── fastflowlm/           # L3c：FastFlowLM / XDNA 2 NPU 专项工作流
└── tests/
    └── test_scripts.py       # 单元测试与回归测试
```

## 快速开始

需要 **Python 3.11+**（纯标准库实现，无需 `pip install`）。

### 1. 校验技能与挂载清单

```bash
python3 scripts/validate.py --profile profiles/default.toml --strict
```

### 2. 同步到 Copilot CLI 与 Codex CLI

GitHub Copilot CLI 与 OpenAI Codex CLI 均原生扫描 `~/.agents/skills/<skill-name>/SKILL.md` 并支持软链接。

```bash
# 预览同步计划（不修改磁盘）
python3 scripts/sync.py --dry-run

# 将默认清单同步到 ~/.agents/skills/
python3 scripts/sync.py

# 查看当前挂载状态（含断链、漂移与非托管项检查）
python3 scripts/sync.py --status

# 仅清理本仓库创建的软链接（不影响其他已有技能）
python3 scripts/sync.py --clean
```

### 3. 按项目局部挂载（不污染目标仓库 Git 状态）

对于仅在特定站点/项目使用的技能（如 `mkdocs-admonitions`），可挂载到目标仓库的 `.agents/skills/` 并自动登记到 `.git/info/exclude`：

```bash
python3 scripts/sync.py \
  --profile profiles/notes.toml \
  --target /path/to/notes-repo/.agents/skills \
  --exclude-git
```

### 4. 新建一个技能

```bash
# 在指定分层下生成标准中文 Skill 模板
python3 scripts/new_skill.py fastflowlm flm-build-verify --resources references,scripts

# 创建仅显式调用（/name 与 $name）的技能，同时配置 Copilot 与 Codex 策略
python3 scripts/new_skill.py rocm-rdna rdna-roofline-triage --explicit-only
```

## 开发与验证

```bash
python3 -m unittest discover -s tests -v
python3 scripts/validate.py --profile profiles/default.toml --strict
python3 scripts/validate.py --profile profiles/notes.toml --strict
python3 scripts/sync.py --dry-run
```
