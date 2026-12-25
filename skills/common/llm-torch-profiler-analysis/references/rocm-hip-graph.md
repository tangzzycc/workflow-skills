# ROCm 上采集 HIP Graph trace 的坑

以下在 gfx1151、ROCm 10.1、PyTorch 2.13 上遇到过。版本不同时先确认是否仍然存在。

## 先检查 trace 是否完整

```bash
python3 <skill-dir>/scripts/check_graph_trace.py rank0.pt.trace.json.gz
```

开图时，trace 可能丢掉图内的大部分内核，页面却照样能打开，看上去只是“GPU 很闲”。脚本按每次图回放的内核数检查，不完整的 trace 不能用来分析。

| 现象 | 原因与处理 |
| --- | --- |
| 图回放里只有几个内核或没有内核 | 关闭了调用栈采集（`with_stack` / `torch_profiler_with_stack`）。保持默认开启，重新采集 |
| 整份 trace 没有任何 GPU 内核 | 环境里设了 `ROCPROFILER_REGISTER_FORCE_LOAD=1`。vLLM 默认把它设为 0，不要覆盖 |
| 开始采集后服务卡住 | Profiler 与 HIP Graph 多队列回放死锁。设 `DEBUG_HIP_FORCE_GRAPH_QUEUES=1` 再启动服务。对照组也设，保证两边条件一致 |
| 内核比发射它的 CPU 调用还早 | CPU 与 GPU 时钟有固定偏移。按“内核不能早于发射”求出偏移后整体平移 |
| 关图时一步比不开 Profiler 慢很多 | 每次发射都要付采集开销，带调用栈时更大。trace 只看构成，耗时来自不开 Profiler 的运行 |
| Prefill 的内核时间与 TTFT 对不上 | 原因没有查清。Prefill 不用 trace 里的时间，改用 TTFT 和单独的内核计时 |

## 对比两份 trace

- 只差一个开关，其余参数、输入和环境变量都相同。
- 按步的类型取中位数：Decode × 1、Decode × 2、混合步分开统计。首尾残缺的步去掉。
- 分开报告：一步时长、GPU 忙的时间、间隙、内核数量、CPU 发射次数。间隙才是图能省掉的部分。
- 展开一层时，确认两边从同一个内核开始切。间隙为负，或两边内核数差得离谱，说明切层没对齐，不能放进笔记。
- 截图用 [tracedash_shot.py](../../../rocm-rdna/rdna-kernel-analysis/scripts/tracedash_shot.py) 的 `step` 模式。

## 启动时间

torch.compile 首次启动与命中缓存可以相差数倍。报告启动时间时写明缓存状态，冷启动要用全新的缓存目录。
