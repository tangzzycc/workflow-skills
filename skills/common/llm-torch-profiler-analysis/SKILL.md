---
name: llm-torch-profiler-analysis
description: >
  分析或在线采集 vLLM、SGLang、TensorRT-LLM、TokenSpeed 的 Torch Profiler Chrome trace（.json / .json.gz），输出 kernel 源码归因表、overlap 机会表与 fusion 候选表（kernel attribution / CUDA or HIP Graph gaps / stream contention）。
  适用场景：定位推理 forward 瓶颈、算子碎片、图外退回或流竞争；检查 HIP Graph trace 是否丢内核。
  不适用场景：只给 Perfetto 加层号与紧凑泳道用 torch-profiler-layer-track；理论 FLOPs/MFU 用 model-compute-simulation；单个 RDNA 内核用 rdna-kernel-analysis。
---

# LLM Torch Profiler Trace 分析

从已有 Chrome trace 或运行中的推理服务生成三张核心分析表：**Kernel / 源码归因表**、**Overlap 机会表**、**Fusion 候选表**。分析离线 trace 无需 GPU 或推理框架环境，脚本仅依赖 Python 3 标准库。

以下命令中的 `<skill-dir>` 指本技能所在目录（例如 `~/.agents/skills/llm-torch-profiler-analysis`）。

## 1. 选择证据模式

| 模式 | 适用场景与限制 |
| --- | --- |
| 离线已有 trace（最常用） | 支持 vLLM、SGLang、TensorRT-LLM、TokenSpeed 的 Chrome `.json` / `.json.gz`。通用 trace 建议显式传 `--framework`。 |
| Mapping + Formal 双 trace 对照 | Eager（关闭 CUDA/HIP Graph）trace 提供 Python 调用栈与算子映射；预热后的 Graph trace 提供真实耗时。必须先核对签名、形状和阶段一致再迁移归因，**严禁把 eager 耗时当正式耗时**。 |
| 在线采集（Live Capture） | 需要服务端与分析端共享目录或拷回产物，必须同步保存实际启动参数与框架版本；避免覆盖或混读历史目录。 |

## 2. 离线分析 Trace

```bash
# 单份 vLLM trace（含 ROCm / CUDA）
python3 <skill-dir>/scripts/analyze_llm_torch_profile.py \
  --framework vllm --input /path/to/rank0.pt.trace.json.gz

# Eager mapping + Formal graph 配对分析
python3 <skill-dir>/scripts/analyze_llm_torch_profile.py \
  --framework vllm \
  --mapping-input /path/to/eager-mapping \
  --formal-input /path/to/warmed-graph
```

- 传入目录时，脚本按阶段自动筛选含计时 GPU kernel 的文件（优先 TP0 / replica 0）；合并型 trace 可用 `--pid-substring '[TP01-EP00]'` 锁定单个 worker 的 GPU 进程（同时作用于 kernel、overlap、fusion 三表）。
- 若 trace 仅有 CPU 事件（如 vLLM frontend 进程），脚本会明确提示无 GPU kernel，需改选 worker rank trace。
- 保留原始 trace 文件，压缩视图只用于浏览共享；需要给 Perfetto 加 L0/L1 层号引导和紧凑泳道时配合 [torch-profiler-layer-track](../torch-profiler-layer-track/SKILL.md)。

## 3. 采集 Trace 要点（重点：vLLM / ROCm）

### vLLM（含 ROCm RDNA）
- 本地跑 benchmark 采集 eager mapping trace 时，建议开启 `--no-cudagraphs --profile --profile-export-trace --profile-record-shapes`，确保逐个算子与形状可见；正式性能测量另跑开启 Graph 的 trace。
- 通过 `vllm serve` 在线采集时配置：
  `--profiler-config '{"profiler":"torch","torch_profiler_dir":"/path/to/run","max_iterations":5,"ignore_frontend":true}'`
- `torch_profiler_activities` 不设时采集 `CPU` + `CUDA`（ROCm 同名），保持默认即可（仅 `CUDA` 会丢失 Python 调用栈与 step 标注）；受限窗口优先用 `max_iterations`。多 API 进程共享引擎时会关闭原生 frontend profiling，直接取 worker rank 文件即可。
- **ROCm 开图采集后先查完整性**：运行 `python3 <skill-dir>/scripts/check_graph_trace.py <trace>`。关闭调用栈采集会丢掉图内内核，多队列回放可能与 Profiler 死锁，处理方法见 [rocm-hip-graph.md](references/rocm-hip-graph.md)。
- 在 AMD ROCm 环境下若工具链需要显式启用 HSA profiler 回调，确认 `HSA_TOOLS_DISABLE_REGISTER=0` 并核对对应 ROCm 版本。

### 其他框架（SGLang / TensorRT-LLM / TokenSpeed）
- **SGLang**：新版需配置 `--admin-api-key` 并在 `/start_profile` 请求头携带 `Authorization: Bearer ${SGLANG_ADMIN_API_KEY}`；v2 需传 `profile_by_stage:true` 与 `num_steps`。
- **TensorRT-LLM / TokenSpeed**：在线采集调用 `<skill-dir>/scripts/analyze_llm_torch_profile.py --framework <fw> --url ... --output-dir ... --no-profile-by-stage`，具体接口与版本差异先核对已部署源码及 [source-map.md](references/source-map.md)。

## 4. 解读与优化前的 7 条硬纪律

1. **先验数据完整性**：确认非零 GPU 事件、已完成预热且处于完整 forward；投机解码区分 verify 与 draft（vLLM step 标注带 context/generation 请求数，混批不可当纯 decode）；`BS=1` 在投机解码下不等于 `M=1`。
2. **读全 GPU 流与真实流号**：CPU 的 `cudaGraphLaunch` / `hipGraphLaunch` 属于 host 耗时；开启 PyTorch `graph_lanes="all"` 时，`tid` 与 `args.stream` 是显示泳道，判断跨流重叠必须看 `args.original_stream`。
3. **严格区分三种时间口径**：**Kernel 耗时之和**（多流重叠时可大于墙钟）≠ **GPU 忙碌区间并集** ≠ **端到端 Wall-Clock**。切勿把表中某算子占比直接当成可线性扣减的端到端加速比。
4. **识别汇合点与暴露尾长**：关注 producer/consumer 同步点和暴露在关键路径上的尾部；含 PDL（Programmatic Dependent Launch）的 consumer 可能把等待计入自身耗时，需做对照验证。
5. **先查源码分发再提 Fusion**：三张表给出的是观察与候选，不是“安全可融合”的证明。提方案前核实目标框架/后端的实际分发路径、舍入/裁剪、scale 排布、padding 与 Graph 复用约束。
6. **追踪跨融合边界的状态所有权**：残差改写或行选择可能使缓存的归一化行、量化值或系数失效；kernel 发射次数变少不代表数值等价。
7. **脱离 Profiler 复测**：任何优化收益必须在不开启 Profiler 的纯净运行中复测，并在真实模型路径上跑 kernel 单测与精度验证。

## 5. 按需查阅参考资料

仅在当前任务需要时读取对应文档，避免一次性加载大文件占满上下文：

- [heuristics.md](references/heuristics.md)：归因、重叠标签、数值契约与验证纪律（**必读原则**）。
- [rocm-hip-graph.md](references/rocm-hip-graph.md)：ROCm 上采集与对比 HIP Graph trace 的坑，开图与关图对比时先读。
- [source-map.md](references/source-map.md)：各框架 profiler 入口与 worker 源码路径索引。
- [vllm-torch-compile-fusions.md](references/vllm-torch-compile-fusions.md)：vLLM `torch.compile` 融合 pass 注册、平台门控与源码模式。
- [fuse-overlap-catalog.md](references/fuse-overlap-catalog.md) 与 [overlap-catalog.md](references/overlap-catalog.md)：历史融合与重叠先例速查表（体积较大，建议先 `grep` 关键词再局部阅读，引用前核实目标分支当前状态）。

## 6. 交付内容

给出 trace 路径、框架与已知运行配置，展示 Kernel 归因 / Overlap 机会 / Fusion 候选三表，指出主要暴露瓶颈、归因置信度及是否采用了 Mapping+Formal 配对；未做实测前不宣称具体加速比或精度等价。
