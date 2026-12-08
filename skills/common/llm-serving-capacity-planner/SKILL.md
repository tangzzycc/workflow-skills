---
name: llm-serving-capacity-planner
description: >
  解析 vLLM / SGLang 服务启动日志，拆解权重、KV Cache 池、CUDA/HIP Graph 与框架显存占用并估算最大并发请求数（KV cache budget / mem-fraction / OOM triage / max concurrency），支持 NVIDIA、AMD MI300/MI355X 与 RDNA UMA（gfx1151 / gfx1150 / gfx1103）。
  适用场景：启动服务后核对显存去向、对比 `--gpu-memory-utilization` / `--mem-fraction-static`、排查 OOM 或评估 LoRA/长上下文并发余量。
  不适用场景：算子级 FLOPs/MFU 计算使用 model-compute-simulation；trace 耗时归因使用 llm-torch-profiler-analysis。
---

# LLM 推理显存拆解与并发容量规划

解析 vLLM 与 SGLang 的启动日志，定量拆解模型权重、KV Cache 池、CUDA/HIP Graph 池与框架额外开销，结合模型 `config.json` 与实测显存快照估算不同请求长度下的最大并发数。脚本仅依赖 Python 3 标准库。

以下命令中的 `<skill-dir>` 指本技能所在目录（例如 `~/.agents/skills/llm-serving-capacity-planner`）。

## 1. 输入准备

| 输入项 | 说明 | 缺省策略 |
| --- | --- | --- |
| 启动日志 (`--log-file`) | vLLM V1 或 SGLang 完整启动日志（含权重加载、KV Cache 与 Graph 捕获行） | 必填 |
| GPU 型号 (`--gpu`) | 匹配 [gpu-specs.json](references/gpu-specs.json)，支持 `gfx1151`/`8060s`、`gfx1150`/`890m`、`gfx1103`/`760m`、`mi300x`/`mi325x`/`mi350x`/`mi355x` 及 NVIDIA 系列 | 优先从日志自动识别 |
| 模型 `config.json` (`--config-json`) | 用于核算理论每 token KV 字节数、KV head 复制因子与混合层比例 | 可选（不传则仅用日志口径） |
| 显存快照 (`--nvidia-smi-file`) | NVIDIA 用 `nvidia-smi --query-gpu=index,memory.used,memory.free --format=csv,noheader`；AMD ROCm 改用 `amd-smi` / `rocm-smi` 人工交叉核对 | 可选 |
| 请求总长度 (`--request-tokens`) | prompt + output 总 token 数，用于折算最大并发 | 默认 4096 / 6144 / 8192 |

## 2. 运行分析脚本

```bash
# 分析 vLLM 启动日志（示例：RDNA 3.5 gfx1150）
python3 <skill-dir>/scripts/capacity_analyzer.py \
  --log-file /path/to/vllm_startup.log \
  --gpu gfx1150 \
  --config-json /path/to/config.json

# 多卡复用日志可精确锁定单个 worker / rank
python3 <skill-dir>/scripts/capacity_analyzer.py \
  --log-file /path/to/vllm_startup.log \
  --target-rank 0 --format json
```

- vLLM 多 worker 共享日志：用 `--target-rank <N>` 或完整前缀 `--vllm-worker Worker_DP1_TP0`。
- SGLang 交错日志：用 `--sglang-worker 'PP1 TP0'`（或完整坐标 `'DP1 PP0 TP2 EP2'`），配合 `--gpu-index` 对齐物理卡号。
- 日志关键行格式与解析规则见 [log-patterns.md](references/log-patterns.md)。

## 3. ROCm / RDNA UMA 统一内存专项要点

在消费级/APU 平台（`gfx1151` Radeon 8060S、`gfx1150` Radeon 890M、`gfx1103` Radeon 760M）上分析容量时，必须注意与独显 HBM 的本质差异：

1. **总可用显存不是固定硬件常量**：UMA 设备由宿主机 LPDDR5X 统一内存划分 VRAM + GTT（受 BIOS 预留与内核 `amdttm` 参数影响），`gpu-specs.json` 中 `hbm_gb` 记为 `0` 避免误匹配独显容量——**一律以 vLLM 日志打印的 `Free memory on device (F/T GiB)` 或 `amd-smi` / `rocm-smi` 实测总量为准**。
2. **宿主机进程与多 LoRA 余量**：UMA 下 CPU 侧进程（模型加载缓冲、图像处理、FastFlowLM NPU 进程等）与 GPU 共享同一物理内存池。规划 `--gpu-memory-utilization` 与 `--max-loras` / `--max-lora-rank` 时，务必留出宿主机系统与 LoRA adapter 缓冲余量，避免触发系统 swap 或 OOM killer。
3. **验证口径**：用 `rocm-smi --showmeminfo vram gtt` 或 `amd-smi monitor -m` 对照 vLLM 日志中的 `Model loading took ... GiB`、`Available KV cache memory: ... GiB` 和 `Graph capturing finished ... took ... GiB`。

## 4. 关键容量口径与防误读规则

- **KV 容量上限 ≠ 调度器并发上限**：vLLM 日志中的 `Maximum concurrency for X tokens per request: Nx` 仅表示 KV 槽位能装下的倍数；实际同时运行请求数仍受 `--max-num-seqs`（及 `max_num_active_seqs`）约束。单请求总长超过模型上下文上限时并发为 0。
- **混合注意力与 KV 共享模型**：
  - **Gemma 4（E2B / E4B）**：仅前部分层独立分配 KV，后段 Skip 层零分配复用；且 SWA 与 Global 层 block size 不同，不可按“全部层 × 全上下文”粗暴估算。
  - **Qwen3-Next / Qwen3.5 / Qwen4**：仅全注意力层按 token 存 K/V，Gated DeltaNet 递归状态与稀疏索引器池必须分开统计。
  - **DeepSeek V4.1 / SWA 压缩模型**：每 token 字节数优先以日志中 `bytes_per_full_token` 与分页后 `full_token` 为准，详见 [paged-kv-storage-contract](../llm-torch-profiler-analysis/references/fuse-overlap-catalog.md#paged-kv-storage-contract)。
- **KV Head 复制（GQA/MHA + TP）**：每张卡存 `max(1, num_key_value_heads // tp_size)` 个 KV head；当 `TP > num_key_value_heads` 时，单个 KV head 在子组内复制而非全卡复制全部 head。
- **页对齐开销**：冷请求实际占用整页 KV（如 64-token page 上 65 tokens 会占 128 槽位）；前缀复用收益取决于真实 workload，不可默认计入最坏容量。

## 5. 交付清单

输出中给清：服务与硬件配置（含 UMA/HBM 口径）、显存拆解表（权重 / KV 池 / Graph / 框架开销及数据来源）、KV 池明细（dtype、每 token 字节与混合池拆项）、不同请求长度的并发上限表（同时列出 KV 上限与 `max_num_seqs` 上限），以及可落地的调优建议。
