---
name: pr-deep-dive-note
description: >
  把单个或一组关联 GitHub PR（如 vLLM、AITER、FastFlowLM）写成中文深度笔记（PR deep-dive note）：背景与设计演进、源码修改与执行链路、实测收益，配 sketch-svg 可编辑图。
  适用场景：基于 PR 链接、编号或分支改动写解析笔记。
  不适用场景：上游英文 PR 描述用 vllm-pr-desc-generator；复盘自己的调优用 perf-optimize-report；非 PR 笔记用 mkdocs-tech-note。
---

# PR 深度解析笔记生成

把一个（或一组关联的）GitHub PR 整理成**逻辑连贯、代码可追溯、数据口径严谨**的中文深度技术笔记，重点讲透三件事：**优化设计（Why & How）**、**源码修改（Code Walkthrough）**与**PR 收益（Impact & Validation）**。

以下命令中的 `<skill-dir>` 指本技能所在目录（例如 `~/.agents/skills/pr-deep-dive-note`）。

## 1. 收集 PR 原始证据（不凭标题和片段臆测）

### 场景 A：GitHub PR 链接、短引用或编号（推荐）

使用内置纯标准库脚本拉取 PR 元数据、提交记录、逐文件 patch、统一 diff、评论区讨论与 review 意见（支持完整 URL、`owner/repo#N` 或纯编号 + `--repo`，可一次传多个关联 PR）：

```bash
# 完整 URL 或 owner/repo#N（自动识别仓库）
python3 <skill-dir>/scripts/fetch_pr_note_data.py \
  https://github.com/vllm-project/vllm/pull/35963 \
  --output /tmp/pr_note_data.json

# 纯编号默认 vllm-project/vllm，其他仓库加 --repo；多 PR 串联直接连续传入
python3 <skill-dir>/scripts/fetch_pr_note_data.py \
  ROCm/vllm#1234 ROCm/vllm#1250 \
  --output /tmp/pr_series_data.json
```

### 场景 B：本地分支或提交（PR 未公开或同时有本地源码上下文）

在目标代码仓用 `git log --oneline <base>..HEAD`、`git diff <base>...HEAD` 获取改动。

**关键取证纪律**：
- 只看 diff 的 3 行上下文往往看不懂全局状态流；若本机已有对应仓库或可通过 `gh api` 读取文件，**务必回读被修改核心函数的完整上下文与调用方**。
- 重点阅读 `issue_comments` 与 `review_comments`：真实的性能基准数据、设计重构原因（例如 Maintainer 提出抽象解耦建议）和隐蔽边界坑往往藏在评论区，而非最初的 PR body。

## 2. 围绕三根主线深度剖析（按 PR 复杂度自适应详略）

完整中文骨架与详略分级细则见 [PR 笔记写作模板](references/pr-note-template.md)。**轻量 PR 精炼直给；遇到跨模块架构重构、Graph/调度/KV 改造或底层 Kernel 优化等复杂 PR 时充分展开、宁详勿略**（补齐前置底层原理、用贯穿小算例拆透核心机制、按运行阶段逐层精读源码与 Review 演进）：

1. **优化背景、瓶颈根因与前置原理（Motivation）**：
   - 先讲清 PR 改动前（Before）的真实执行路径与具体瓶颈（如逐 kernel launch 开销、多余 HBM/UMA 往返、动态 shape 无法入图、CPU-GPU 同步空泡、显存/KV 碎片）。
   - 复杂 PR 依赖特定底层约束（如 CUDA/HIP Graph 地址固定、装箱/分片、硬件内存层级、并行语义）时，先用清晰段落与公式补齐前置原理；若能量化理论机会空间，交代符号与单位并标明`（理论估算）`。
2. **优化设计详解与机制配图（Optimization Design）**：
   - 按因果逻辑展开整体架构、核心数据结构与内存/缓存排布、关键算法（复杂机制可拆多个子节并配贯穿小例子逐步推演）、fallback 兜底及跨后端（CUDA / ROCm / CPU）零回归隔离方式。
   - **默认在此节绘制可编辑 SVG 配图**：联动 [sketch-svg](../sketch-svg/SKILL.md) 至少绘制 1 张 Before vs After 架构/数据流对比图（复杂 PR 可追加核心内存/缓冲排布或执行时序 SVG），用具体对象、切片与箭头讲透设计。
   - **提炼 Review 演进与设计取舍**：若评审区出现过重要架构质疑、备选方案对比或重构演进，完整记录“最初方案的局限 → Reviewer 关切 → 最终设计如何收敛”，沉淀最值钱的工程直觉。
3. **核心源码修改逐层剖析（Source Code Changes）**：
   - 先给一张紧凑的**核心文件改动地图**，再**沿着真实运行/调用链路**按阶段拆子节精读（例如 配置门控 → 协议与数据结构 → 初始化/捕获 → 热路径执行与 Kernel/Buffer 操作 → 多卡并行与 Fallback）。
   - 贴精简但自洽的关键代码/diff 片段，标注确切公开文件路径与符号名，讲清 **Before vs After 状态变化、关键不变量（如张量地址稳定、锁序、同步栅栏）与防御细节**，绝不逐行翻译代码。
4. **PR 收益与归因解读（Impact & Evidence）**：
   - **严格区分实测与未测**：只写 PR 描述、评论区或用户本人实测中可核验的数字，补全硬件型号/架构、模型、精度、batch/seq/并发、基线口径与来源；缺失指标明确写“PR 未提供该项实测”，**绝不脑补数字**。
   - **PR 里的解释是待验证的假设**：能用源码、指令差异或单变量实验验证的就验证，不能的写明是作者的说法。发现与实测不符时，正文按实测写，语气中性，差异告诉用户，不自行在 GitHub 上发表评论。
   - **复测有度**：只复测支撑结论的几组，不把 PR 的全部表格重跑一遍。
   - 结合第 1 节瓶颈分析做闭环归因（解释为什么快了这么多、哪些负载吃满红利、哪些场景收益有限）。

### 算子与内核 PR

PR 改的是 GPU 或 NPU 内核时，不用上面的四段骨架，改按[算子笔记](../mkdocs-tech-note/references/kernel-notes.md)的顺序：先讲算法和 kernel 的计算流，再数字节、画 Roofline、看泳道图、逐个参数验证，最后讲 PR 代码。需要实测时用 [rdna-kernel-analysis](../../rocm-rdna/rdna-kernel-analysis/SKILL.md)。读者要学会的是怎样分析一个算子，PR 是例子。

## 3. 配图与排版规范（严禁 Mermaid）

- **严禁生成任何 Mermaid 代码块**。
- **机制 / Before-After / 执行流程 / 时间线图**：一律联动 [sketch-svg](../sketch-svg/SKILL.md) 绘制“少字、重对象、零压线”的可编辑手绘 SVG（可参考 `system-architecture.svg`、`lock-order-timeline.svg`、`memory-layout.svg` 样例；字数、颜色语义和构建方式以该技能为准）。
- **PR 实测性能对比柱状图**：若 PR 给出多组基线 vs 优化实测数据，可调用 [plot_perf.py](../../common/perf-optimize-report/scripts/plot_perf.py) 生成零依赖带百分比标注的 SVG 柱状图。
- **技术术语与行文**：中文正文为主，GPU/NPU 与引擎高频术语（如 `Tile`、`Wave32`、`Warp`、`Lane`、`Block`、`Slot`、`Stride`、`Ping-Pong`、`Prefill`、`Decode`）保留英文不生硬直译；以连贯因果段落为主，克制表格数量。
- **MkDocs Material 站点适配**：若输出到 MkDocs 笔记站点，遵循 [mkdocs-tech-note](../mkdocs-tech-note/SKILL.md) 与 [mkdocs-admonitions](../mkdocs-admonitions/SKILL.md) 的全部红线：
  - YAML Front Matter：`title` 写核心优化主题（不把冰冷 PR 号塞成主标题、绝不写 `$...$`），`description` 25–45 字，`tags` 纯英文去重；
  - 写法遵循 [工程型写法](../mkdocs-tech-note/references/engineering-notes.md)：开头先讲问题，难点的通俗解释放 `??? tip "直观理解：……"`；PR 链接、作者、状态与 Commit 放篇末 `??? info "PR 与源码依据"`；
  - 严禁出现任何本地磁盘路径；MathJax 含下划线正体用 `\mathrm{...}`；嵌套子列表严格 4 空格；提示框用单数 `tip`。

## 4. 交付与验收

- 默认落盘到用户指定路径（未指定时写入当前工作区 `./docs/` 下的合理位置，不要写进本技能目录），临时 JSON 与绘图脚本留在 `/tmp/` 或临时工作目录。
- 若写入 MkDocs 笔记站点，交付前执行严格构建并调用 [audit_note.py](../mkdocs-tech-note/scripts/audit_note.py) 完成 Markdown + HTML + SVG 零压线审计：

```bash
NO_MKDOCS_2_WARNING=1 mkdocs build --strict
python3 <mkdocs-tech-note-dir>/scripts/audit_note.py \
  --md docs/<领域>/<笔记名>.md \
  --html site/<领域>/<笔记名>/index.html
```

- 交付前自检：全文零 Mermaid、零本地路径、所有代码路径与实测数字均可在 PR 证据中追溯、所有 SVG 相对链接有效。
