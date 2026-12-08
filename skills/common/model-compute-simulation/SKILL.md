---
name: model-compute-simulation
description: >
  构建 LLM 算子级计算模板并估算张量形状、每层/每算子 FLOPs 与 MFU（operator FLOPs / MFU / parallelism what-if / kernel-to-op MFU），内置 NVIDIA、AMD MI355X 与 RDNA 3/3.5（gfx1151 8060S、gfx1150 890M、gfx1103）硬件规格，并支持用 Torch Profiler trace 反核对。
  适用场景：需要算子顺序、张量维度、理论 FLOPs、实测 MFU 或 TP/DP/EP 并行对比分析。
  不适用场景：纯 trace 级 kernel 归因与 overlap/fusion 排查使用 llm-torch-profiler-analysis。
---

# 模型算子 FLOPs 与 MFU 估算

基于模型配置构建代表性算子序列，输出每层张量维度（`shape_in → shape_out`）、算子 FLOPs 占比、整网理论计算量以及结合实测延迟的 MFU；并支持从真实 Torch Profiler trace 抽取算子流反向校验静态模板。全部脚本仅依赖 Python 3 标准库。

以下命令中的 `<skill-dir>` 指本技能所在目录（例如 `~/.agents/skills/model-compute-simulation`）。

## 1. 先核齐输入参数

| 输入项 | 作用 | 缺省策略 |
| --- | --- | --- |
| 模型名或 `--config` | 匹配 [model-config-index.json](references/model-config-index.json) 或解析本地 Hugging Face `config.json` | 必填 |
| GPU 型号 (`--gpu`) | 从 [gpu-specs.json](references/gpu-specs.json) 取峰值算力作 MFU 分母；支持 `gfx1151`/`8060s`、`gfx1150`/`890m`、`gfx1103`/`760m`、`mi355x`、`h100`/`h200`/`b200`/`b300`/`gb300` | 算 MFU 时必填 |
| 精度 (`--dtype`) | `bf16` / `fp8` / `mxfp8` / `fp4` / `mxfp4` / `nvfp4`（注意 RDNA 3/3.5 无原生 FP8 WMMA，`fp8` 峰值为 `null`） | 默认 `bf16` |
| Batch & 序列长度 | Decode 用 `--seq-len 1 --context-len <KV长度>`；Prefill 用 `--seq-len <prompt长度>`；Extend 同时传两者 | 默认 `B=1, S=1` |
| 并行配置 (`--tp/--dp/--ep`) | TP 均分非路由 GEMM，EP 均分路由专家（属于近似 what-if，需在报告中注明假设）；**脚本默认 `TP=8, EP=8`，单卡务必显式传 `--tp 1 --dp 1 --ep 1`** | 优先读实际运行配置 |
| 实测延迟 (`--measured-ms`) | 单次 forward 端到端 wall-clock（毫秒），用于计算整体与逐层 MFU | 不算 MFU 时可省 |

## 2. 核心命令工作流

### 列出已索引模型与 GPU

```bash
python3 <skill-dir>/scripts/model_compute_simulator.py --list-models
python3 <skill-dir>/scripts/model_compute_simulator.py --list-gpus
```

### 生成算子流与 FLOPs（含混合层模型）

```bash
# Decode 示例（单卡 RDNA 3.5 gfx1150 上评估 Gemma 4 E4B，注意显式 --tp 1 --dp 1 --ep 1）
python3 <skill-dir>/scripts/model_compute_simulator.py "google/gemma-4-E4B-it" \
  --batch-size 1 --seq-len 1 --context-len 2048 \
  --tp 1 --dp 1 --ep 1 \
  --gpu gfx1150 --dtype bf16 --measured-ms 25.0

# 混合解码器指定单层（0-based）查看详细算子模板
python3 <skill-dir>/scripts/model_compute_simulator.py "google/gemma-4-E2B-it" \
  --layer 15 --context-len 8192 --format json
```

- 未入库的新模型直接传 `--config /path/to/config.json`，本地规范化器会自动展开嵌套 `text_config` 和常见专家/层别名。
- 默认 LM Head 仅计最后一个 token 的 logits，若需全部 token 加 `--all-token-logits`。

### 结合实测 Kernel 耗时算逐算子 MFU

以下三个参数互斥，且都必须搭配整次 forward 的 wall-clock `--measured-ms`：

1. **`--kernel-flow @layer_detail.json`（推荐，逐 kernel 粒度）**：保留 trace 中的全部 kernel 行，附加 `Mapped Op`、`FLOPs`、`Theo(us)`、`MFU%`、`shape_in→shape_out`；通信/重排等开销 kernel 保留行并标 `N/A`。
2. **`--kernel-detail @layer_detail.json`（按算子聚合）**：同一输入格式，输出压缩后的逐算子汇总表。
3. **`--kernel-ms '{"mla": 4.9, "moe": 1.6, ...}'`（类别粗估）**：仅有按类别汇总的毫秒数时使用，通用 GEMM 按 FLOPs 比例分摊。

> **FP8 混合精度标注**：即使指定 `--dtype bf16`，`moe` 与 `gemm_fp8` 类 kernel 若内部走 FP8 计算，在具备 FP8 峰值的 GPU 上会改用 FP8 峰值作分母并在结果右上角标 `⁸`（如 `63.7%⁸`）。

### 用真实 Trace 反向校验静态模板

```bash
# 从含 record_shapes=True 的 trace 提取真实算子流
python3 <skill-dir>/scripts/extract_compute_flow_from_trace.py \
  --input /path/to/trace.json.gz --format text

# 与静态模板按语义族（matmul / attention / norm / router）对照
python3 <skill-dir>/scripts/extract_compute_flow_from_trace.py \
  --input /path/to/trace.json.gz \
  --compare qwen3-235b-a22b --batch-size 1 --seq-len 1 --tp 8 --ep 8
```

当静态模板与 trace 仍有分歧（如 CUDA/HIP Graph 回放缺少 `Input Dims`、新架构融合路径不明）时，按“**静态模板 → Trace 提取 → 阅读框架实际 `forward()` 源码**”（如 vLLM `vllm/models/` 或 `vllm/model_executor/models/`）逐级核实。

## 3. 关键口径与防踩坑规则

- **投机解码与混合 Batch**：`BS=1` 不等于 `M=1`（例如块大小 5 时 verify 可能一次算 6 行）；不要用平均接受长度替代实际计算行数。
- **Wall-Clock vs Kernel 耗时之和**：多流并发重叠会导致 kernel 耗时之和大于实际 wall-clock，整体 MFU 分母必须使用端到端 wall-clock；kernel 归因原则遵循 [heuristics.md](../llm-torch-profiler-analysis/references/heuristics.md#establish-dispatch-and-numerical-contracts)。
- **典型混合架构细节**：
  - **Gemma 4（E2B / E4B / 26B-A4B / 12B）**：滑动窗口层 K/V 独立投影，部分全局注意力层共享 K/V；E2B 后 20 层、E4B 后 18 层复用已有 KV 且 E2B 复用段 MLP 宽度翻倍。实际框架若把 QKV 打包执行（如复制 K 到 V 分片），需先核对真实 GEMM 形状再算算子 MFU。
  - **Qwen3.5 / 3.6 / 3.8 / 4**：区分线性注意力层（门控已并入 `linear_in_proj_qkvz`）与全注意力层（含输出门控）；MoE 共享专家只计一次；Qwen4 含 PLE、HC reader/writer 与 QSA 稀疏索引器。
  - **DeepSeek V4.1 CSA2 / MiniCPM5**：稀疏索引器与 top-k 计数为逻辑上界；路由器多为 FP32，需与主精度 MFU 区分。
- **RDNA UMA 平台提示**：`gfx1150` / `gfx1151` / `gfx1103` 的 `bf16_tflops` 为 WMMA FP16/BF16 理论峰值，内存为统一 LPDDR5X；Decode 阶段往往受显存带宽而非算力受限，评估时同时给出带宽估算与算力 MFU。

## 4. 交付清单

输出中明确包含：模型与配置来源、服务与并行假设、代表层算子表与 Attention/FFN 占比、整网 FLOPs、实测 MFU（整体/逐层/逐算子，若提供延迟），以及一句话瓶颈总结。
