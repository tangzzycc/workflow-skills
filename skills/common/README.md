# common — L1 跨项目通用个人工作流

本层存放与具体代码仓库解耦、在多个项目（vLLM、ROCm RDNA、FastFlowLM、技术文档）中都能复用的 AI-Infra 分析与通用工程技能，默认纳入 `profiles/default.toml` 全局挂载。

## 已收录

| 技能 | 用途 | 挂载范围 |
| --- | --- | --- |
| [model-architecture-diagram](model-architecture-diagram/SKILL.md) | 检索公开原版架构图参考、核对模型配置/源码，并联动 `sketch-svg` 绘制统一手绘风格的可编辑中文 SVG 架构图 | 全局（`profiles/default.toml`） |
| [model-compute-simulation](model-compute-simulation/SKILL.md) | 估算算子级张量形状、FLOPs、MFU（内置 RDNA `gfx1151`/`gfx1150`/`gfx1103`、MI355X 与 NVIDIA 规格）与 Trace 反向校验 | 全局（`profiles/default.toml`） |
| [llm-torch-profiler-analysis](llm-torch-profiler-analysis/SKILL.md) | 分析 Torch Profiler Chrome trace，输出 Kernel 归因 / Overlap 机会 / Fusion 候选三表 | 全局（`profiles/default.toml`） |
| [torch-profiler-layer-track](torch-profiler-layer-track/SKILL.md) | 为 Perfetto trace 添加已核验 L0/L1 层号引导与 ≤10 条紧凑 GPU 显示轨道（无损可逆） | 全局（`profiles/default.toml`） |
| [perf-optimize-report](perf-optimize-report/SKILL.md) | 将本轮会话的性能优化整理为“Motivation → 实现 → 实测收益 + 原理补课”中文复盘教程（带零依赖 SVG 性能对比图脚本） | 全局（`profiles/default.toml`） |
| [llm-serving-capacity-planner](llm-serving-capacity-planner/SKILL.md) | 解析 vLLM / SGLang 启动日志，拆解权重/KV/Graph 显存占比并估算并发上限（支持 ROCm UMA） | 全局（`profiles/default.toml`） |

