# common — L1 跨项目通用个人工作流

本层存放与具体代码仓库解耦、在多个项目（vLLM、ROCm RDNA、FastFlowLM、技术文档）中都能复用的 AI-Infra 分析与通用工程技能，默认纳入 `profiles/default.toml` 全局挂载。

## 已收录

| 技能 | 用途 | 挂载范围 |
| --- | --- | --- |
| [model-architecture-diagram](model-architecture-diagram/SKILL.md) | 检索公开原版架构图参考、核对模型配置/源码，并联动 `sketch-svg` 绘制统一手绘风格的可编辑中文 SVG 架构图 | 全局（`profiles/default.toml`） |
| [model-compute-simulation](model-compute-simulation/SKILL.md) | 估算算子级张量形状、FLOPs、MFU（内置 RDNA `gfx1151`/`gfx1150`/`gfx1103`、MI355X 与 NVIDIA 规格）与 Trace 反向校验 | 全局（`profiles/default.toml`） |
| [llm-torch-profiler-analysis](llm-torch-profiler-analysis/SKILL.md) | 分析 Torch Profiler Chrome trace，输出 Kernel 归因 / Overlap 机会 / Fusion 候选三表，并检查 HIP Graph trace 是否丢内核 | 全局（`profiles/default.toml`） |
| [torch-profiler-layer-track](torch-profiler-layer-track/SKILL.md) | 为 Perfetto trace 添加已核验 L0/L1 层号引导与 ≤10 条紧凑 GPU 显示轨道（无损可逆） | 全局（`profiles/default.toml`） |
| [inference-perf-tuning](inference-perf-tuning/SKILL.md) | 推理框架与算子库的通用调优流程：基线、下限与 Roofline、逐层采集、查配置、排候选、优化、消融，并找出 vLLM / vLLM-Omni / SGLang / llama.cpp / AITER 自带的技能来配合 | 全局（`profiles/default.toml`） |
| [perf-optimize-report](perf-optimize-report/SKILL.md) | 把性能优化写成中文复盘教程：计算流、Roofline 与 MFU/MBU、展开的泳道图、每项改动的原因与逐项累计收益（带零依赖 SVG 柱状图脚本） | 全局（`profiles/default.toml`） |
| [llm-serving-capacity-planner](llm-serving-capacity-planner/SKILL.md) | 解析 vLLM / SGLang 启动日志，拆解权重/KV/Graph 显存占比并估算并发上限（支持 ROCm UMA） | 全局（`profiles/default.toml`） |

