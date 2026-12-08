# Tutorial Template and Writing Guide

Contents:
1. Document skeleton
2. Per-optimization section template
3. Background knowledge: what to cover
4. Making it teachable (figures, examples, analogies)
5. Performance data rules

## 1. Document skeleton

```markdown
# <模型/场景> 性能优化复盘：<一句话概括，例如 "DSpark decode 的四处优化">

> **优化对象**: <模型> on <硬件>，<并行配置，例如 TP8 / DEP8>，<workload，例如 AgentX c256>
> **代码版本**: vLLM `<branch>` @ `<short SHA>`（基线：`<base SHA or main>`）
> **相关 PR / 分支**: <links, or "未提交">
> **最后更新**: YYYY-MM-DD

## 0. 一图看懂（TL;DR）
- 一张总览图：本次各优化落在模型 / 系统的哪个位置（通过 `sketch-svg` 绘制可编辑 SVG，高亮改动节点）
- 一张汇总表：优化 | 解决的问题 | 做法一句话 | 收益（相对基线）
- 一张累计收益图（`scripts/plot_perf.py` 生成 SVG）

## 1. 基础知识
（只讲读懂后文所必需的内容，见第 3 节清单；每小节结尾写一句"这和本次优化的关系"）

## 2. 基线：优化前系统是什么样的
- 测试配置（硬件、模型、并行方式、关键启动参数、workload、benchmark 命令）
- 基线性能数字
- 瓶颈在哪里：profile / trace 中看到的现象（kernel 时间占比、空泡、等待），附图

## 3. 优化 A：<名字>
## 4. 优化 B：<名字>
...（每个优化一章，结构见第 2 节；按依赖关系或时间顺序排列）

## N. 综合效果
- 逐步叠加的收益表 / 图（Baseline → +A → +A+B → ...）
- 各优化之间的相互作用（叠加、抵消、依赖）

## N+1. 踩过的坑与被否决的方案
- 本次会话里尝试过但没有采用的方案、失败的原因、得到的教训

## N+2. 遗留问题与后续方向

## 附录
- A. 关键代码位置索引（文件 | 函数 | 作用）
- B. 复现命令（server / benchmark / profile）
- C. 术语表
```

Scale the skeleton to the work: one small optimization does not need every chapter; four
large ones may need sub-chapters. Never drop the per-optimization trio (Motivation / 实现 / 收益).

## 2. Per-optimization section template

```markdown
## 3. 优化 A：<名字>

### 3.1 Motivation：为什么需要它
- 现象：在 profile / benchmark 中看到了什么（附 trace 截取、kernel 时间表或示意图）
- 根因：为什么会这样（结合第 1 章的基础知识推导，最好带一个量化估算，例如
  "这个 GEMM 只有 M=64，算术强度 ≈ X FLOP/Byte，远低于 MI355X 的 ridge point，所以是 memory-bound"）
- 机会：理论上能省多少（上界估算，明确标注为估算）

### 3.2 怎么做的
- 思路一句话
- Before / After 对比图（数据流、kernel 序列、stream 时间线、内存布局，选最能说明问题的一种）
- 关键代码：贴 diff 或改动后的核心片段，标注文件路径，逐行解释"为什么这样写"
- 正确性怎么保证（数值对齐、UT、精度测试）
- 适用条件与限制（开关 / 环境变量、只在哪些配置下生效、ROCm-only 等）

### 3.3 效果如何
- 对比表：指标 | 基线 | 优化后 | 变化
- 图：scripts/plot_perf.py 生成的柱状图，或 before/after 的 trace 时间线
- 解读：收益和 3.1 的估算是否吻合；不吻合的话原因是什么

> **一句话记住**：<这个优化的本质，用最通俗的话说>
```

## 3. Background knowledge: what to cover

Pick only what the optimizations actually rely on. Typical topics:

| 类别 | 例子 |
|------|------|
| vLLM 特性 | V1 / V2 model runner、scheduler 与 continuous batching、chunked prefill、prefix caching、CUDA/HIP graph（piecewise / full）、torch.compile 与 fusion pass、speculative decoding（MTP / EAGLE / DSpark / DFlash）、LoRA、DP / TP / EP / DEP、KV connector、multi-stream overlap |
| FastFlowLM / XDNA2 特性 | `flm-dev-kit` 三产物契约（`.q4nx` / `.xclbin` / `.so`）、AIE2P 阵列 tile 映射、Ping-Pong DMA 锁与缓冲、Q4NX 反量化与 rounding mode、NPU→GPU 异构 KV Handoff |
| 模型结构 | 本次涉及的层：MLA / sparse attention / SWA / Linear(GDN)、混合 KV 共享、MoE（router、shared expert、grouped GEMM）、量化格式（FP8、MXFP4、AWQ、Q4NX）、draft 模型结构 |
| 硬件原理 | RDNA 3.5（`gfx1150`/`gfx1151`）：WGP、CU、Wave32、LDS、UMA LPDDR5X 统一内存与 MALL 缓存、WMMA；CDNA（MI300X/MI355X）：Wave64、MFMA、HBM；XDNA 2（AIE2P）：6×8 空间阵列、MemTile/ShimTile DMA；roofline 与 ridge point；kernel launch 开销 |
| 性能方法论 | Prefill vs Decode 的瓶颈差异、TTFT / TPOT / ITL / p90 interactivity、throughput vs latency 的取舍、Amdahl 定律、如何读 torch profiler / rocprofv3 trace |

Explain each concept from first principles in a few paragraphs, with one diagram or one numeric
example, then state how it connects to this session's work. If the user already has a standalone
feature or model tutorial doc in their notes, summarize the essentials and link to it rather than
repeating it at length.

## 4. Making it teachable

The reader did the work with an agent and wants to understand it, not just see it listed.

- **Start from the problem, not the code.** Every chapter opens with the question it answers.
- **One concrete example threaded through.** Pick a real shape from the session (e.g. batch=256,
  hidden=4096, 8 GPUs) and reuse it everywhere, so numbers are comparable across chapters.
- **Back-of-envelope math.** Show FLOPs, bytes moved, arithmetic intensity, time =
  bytes / bandwidth, launch overhead x kernel count. Use LaTeX for formulas.
- **Analogies** for abstract ideas (e.g. CUDA graph = 录好的宏，一次回放；multi-stream = 两条流水线并行).
  Keep them short and follow each with the precise statement.
- **配图（严禁 Mermaid）** — 原则是每处关键优化至少配一张清晰 SVG，加开篇总览图：
  - 系统总览、数据流、Before/After 结构对比、stream/kernel 时间线与内存/张量布局，一律联动 `sketch-svg` 绘制可编辑手绘 SVG（按图型选用内置原型，如 `layered-system-arch.svg`、`before-after-comparison.svg`、`pipeline-lock-timeline.svg`、`matrix-tiling-math.svg`）。
  - 实测性能柱状对比图统一用 `scripts/plot_perf.py` 生成独立 SVG，并在 `data/` 保留 JSON spec。
- **Tables** for before/after metrics, kernel lists, config differences, code locations.
- **Callouts**: `> **关键洞察**:`, `> **注意**:`, `> **常见误区**:`.
- **Self-check**: end the tutorial with 3-5 思考题 (with brief answers in a collapsed
  `<details>` block) so the reader can verify their understanding.

## 5. Performance data rules

- Every number must come from this session's measured results (benchmark output, logs, profile
  traces, result files) or from the user. Cite where it came from (file path or command).
- Always show the baseline next to the optimized value, under the same config; state the config.
- Prefer the user's headline metrics when known (e.g. overall throughput and p90 interactivity);
  include TTFT / TPOT / ITL when relevant.
- Theoretical estimates and simulations are allowed for teaching, but label them `（估算）`
  and keep them visually separate from measured results.
- If an optimization was never benchmarked in isolation, say so and give the cumulative number
  instead; if not measured at all, write `本次会话未测量` — never invent a number.
- Mention noise: run-to-run variance, warmup, and whether the difference is within noise.
