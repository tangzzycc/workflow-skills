# vLLM 源码入口

以下路径在主线提交 `82b5942db8`（2026-12-24）核对过。换版本后先确认文件还在：

```bash
git cat-file -e <commit>:<path> && echo ok
git grep -n "def schedule(" <commit> -- vllm/v1/core/sched
```

| 想弄清 | 从这里开始 |
| --- | --- |
| 命令行参数怎样变成配置 | `vllm/engine/arg_utils.py`、`vllm/config/` |
| 默认值被谁改写 | `vllm/config/vllm.py`、`vllm/platforms/` 下各平台的 `check_and_update_config`、`vllm/envs.py` |
| HTTP 请求怎样进入 | `vllm/entrypoints/openai/api_server.py`、`vllm/v1/engine/async_llm.py`、`vllm/v1/engine/input_processor.py` |
| 进程之间怎样通信 | `vllm/v1/engine/core_client.py`、`vllm/v1/engine/core.py` |
| 引擎的一步 | `vllm/v1/engine/core.py` 的 `step` 与 `step_with_batch_queue` |
| 调度 | `vllm/v1/core/sched/scheduler.py` 的 `schedule`、`update_from_output`；异步调度见同目录 `async_scheduler.py` |
| KV 块分配与前缀命中 | `vllm/v1/core/kv_cache_manager.py`、`kv_cache_coordinator.py`、`single_type_kv_cache_manager.py`、`block_pool.py` |
| 每层缓存的形状与预算 | `vllm/v1/core/kv_cache_utils.py` |
| 输入准备与模型执行 | `vllm/v1/worker/gpu/model_runner.py` 的 `execute_model`、`sample_tokens` |
| 图的捕获与分派 | `vllm/v1/worker/gpu/cudagraph_utils.py`、`vllm/compilation/` |
| 编译模式与切分 | `vllm/config/compilation.py`、`vllm/compilation/backends.py` |
| Attention backend 怎样选 | `vllm/v1/attention/selector.py`、各平台的 `get_attn_backend_cls`、`vllm/v1/attention/backends/` |
| 模型实现 | `vllm/model_executor/models/registry.py`，再到 `vllm/model_executor/models/` 或 `vllm/models/<模型>/` |
| 采样 | `vllm/v1/worker/gpu/sample/` |
| 投机解码 | `vllm/v1/worker/gpu/spec_decode/` |
| LoRA | `vllm/lora/model_manager.py` |
| KV 传输与卸载 | `vllm/distributed/kv_transfer/`、`vllm/v1/kv_offload/` |
| 结果怎样变回文字 | `vllm/v1/engine/output_processor.py` |

旧文章常引用 `vllm/v1/worker/gpu_model_runner.py`、`vllm/v1/spec_decode/`、`vllm/v1/sample/sampler.py`，这些路径在上述提交里已经不存在。
