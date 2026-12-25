# 框架速查

命令和技能名在 2026 年 12 月的提交上核对过：vLLM `82b5942db8`、vLLM-Omni `30fd6e654`、SGLang `7ac1024e91`、llama.cpp `38eff1303a`、AITER `5aeefc753`。框架变动很快，用之前先在自己的版本里运行 `find_framework_skills.py`，并用 `--help` 确认参数。

表里的“自带技能”在各框架仓库里，不在本仓库。

## 每个框架都要弄清的五件事

新框架不在下面时，按这五项自己查，查到的结果就是它的速查表：

1. **怎样测端到端**，以及怎样只测模型的一步或一个算子。
2. **怎样采集**，能不能只采中间几步。
3. **有效配置在哪里看**，默认值会被谁改写。
4. **怎样选内核或后端**，不支持时退回哪里、有没有日志。
5. **怎样验证输出没有变**。

## vLLM

| 要做什么 | 入口 | 自带技能 |
| --- | --- | --- |
| 端到端 | `vllm bench serve`、`latency`、`throughput` | |
| 只测模型的一步 | `vllm bench forward --model M --case decode=32*1@8192`。不含 CPU 开销，默认用随机权重；文档注明目前只支持 CUDA | `model-microbenchmark` |
| 单个内核 | HIP Graph 或 CUDA Graph 回放计时 | `kernel-microbenchmark`、`triton-kernel-writing` |
| 多组服务参数 | `vllm bench sweep serve --serve-params … --bench-params …`，默认每组 3 次，按组顺序跑，不交替 | |
| 采集 | `--profiler-config '{"profiler":"torch","torch_profiler_dir":"/abs/dir"}'`，再请求 `/start_profile` 与 `/stop_profile`，或用 `vllm bench serve --profile` | |
| 内核与后端选择 | `--kernel-config`、`--attention-backend`、`--compilation-config`；ROCm 另有 `VLLM_ROCM_USE_AITER` 等环境变量 | `add-config-field`（新增开关时） |
| 提 PR 前 | | `pr-checklist` |

源码位置见 [vLLM 源码入口](../../../vllm/vllm-feature-tutorial/references/source-map.md)。ROCm 上开图采集前先读 [HIP Graph trace 的坑](../../llm-torch-profiler-analysis/references/rocm-hip-graph.md)。

## vLLM-Omni

先分清慢的是哪个 Stage，再按类型选技能。

| 要做什么 | 入口 | 自带技能 |
| --- | --- | --- |
| 端到端 | `vllm bench serve --omni … --print-stage`；语音看 `audio_ttfp`、`audio_rtf`，并检查 `audio_continuity_ok_rate` | `vllm-omni` |
| 估算还有多少空间 | | `omni-perf-ceiling` |
| 语音与全模态的优化 | `--log-stats` 看各 Stage 与传输时间；GPU 空闲但延迟高时用 `--enable-orch-monitor` | `omni-perf-opt` |
| 图像与视频的优化 | `benchmarks/diffusion/`；`profiler_config` 可输出算子表 | `diffusion-perf-opt` |
| 选候选、判断去留 | | `inference-perf-optimization` |
| 按 Stage 采集 | `/start_profile`，请求体 `{"stages": [0, 1]}` | |
| 量化与画质 | | `quantization`、`diffusion-accuracy-test` |

## SGLang

| 要做什么 | 入口 | 自带技能 |
| --- | --- | --- |
| 端到端 | `python3 -m sglang.benchmark.server_traffic`，请求数至少是并发的 5 倍 | |
| 只测模型的一步 | `python3 -m sglang.benchmark.model_batch`，不经过调度器 | |
| 采集 | `server_traffic --profile`，服务端和客户端都要设 `SGLANG_ADMIN_API_KEY` | `generate-profile`、`llm-torch-profiler-analysis` |
| 开关 | `--attention-backend`、`--moe-runner-backend`、`--linear-attn-backend`、`--enable-torch-compile`、`--disable-decode-cuda-graph`、`--disable-overlap-schedule` | |
| 混合模型的缓存比例 | | `compute-mamba-ratio` |
| 新增或优化内核 | | `kernel-organization`、`add-jit-kernel` |
| 图的正确性、Prefill 与 Decode 一致性 | | `sglang-multi-graph-check`、`kl-consistency-test` |
| 扩散模型 | | `sglang-diffusion-performance`、`sglang-diffusion-benchmark-profile` |

SGLang 自带的 `llm-torch-profiler-analysis` 与本仓库的同名，在那个仓库里工作时先确认读的是哪一份。

SGLang 1.0 移除了一批旧参数，例如 `--disable-cuda-graph`，启动时会提示替代写法。

## llama.cpp

| 要做什么 | 入口 | 自带技能 |
| --- | --- | --- |
| 单路速度 | `llama-bench -m M -p 512 -n 128 -r 5 -o jsonl`；`-d` 设已有上下文长度 | |
| 并发 | `llama-batched-bench -npl 1,2,4,8 …`；加 `-pps` 时共享提示词 | |
| 单个算子 | `test-backend-ops perf -b <后端> -o MUL_MAT`；去掉 `perf` 就是与 CPU 对比正确性 | `test-backend-ops` |
| 算子分到了哪个后端 | `GGML_SCHED_DEBUG=2`，配合 `-v` 看切分 | |
| Vulkan 每个算子的耗时 | `GGML_VK_PERF_LOGGER=1` | |
| HIP / CUDA 内核耗时 | 用 `rocprofv3 --kernel-trace` 或 Nsight Systems 运行 `llama-bench` | |
| 关掉图做对照 | `GGML_CUDA_DISABLE_GRAPHS=1`，HIP 后端与 CUDA 共用这份代码 | |
| 融合规则 | | `update-fusion-table` |

常见的浪费：部分层留在了 CPU，线程数超过物理核数，`-ub` 太小使 Prefill 切得过碎。

## AITER 等算子库

| 要做什么 | 入口 | 自带技能 |
| --- | --- | --- |
| 正确性与单算子测速 | `op_tests/test_*.py` | `aiter-op-test` |
| 新增调优参数 | `aiter/configs/` 下的 CSV | `aiter-config-shape` |
| 改动前后对比 | 在隔离的工作树里对同一组目标跑基线和补丁 | `validate-kernel-pr` |
| 写 FlyDSL 内核 | | `flydsl-kernel-authoring` |
| 泳道、ISA、硬件上限 | 本仓库的 [rdna-kernel-analysis](../../../rocm-rdna/rdna-kernel-analysis/SKILL.md) | |

库里改快了，还要确认框架会选到它：查框架调用它的条件、开关和退回路径。
