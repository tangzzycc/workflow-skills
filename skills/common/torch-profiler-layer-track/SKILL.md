---
name: torch-profiler-layer-track
description: >
  为已有 Torch Profiler Chrome JSON trace 添加经过核验的 L0/L1/... 层号引导轨，并将数百条 CUDA/HIP Graph 显示轨道压缩为每卡最多 10 条紧凑 GPU 活动泳道（Perfetto layer guide / compact GPU display lanes）。
  适用场景：在 Perfetto 中快速定位具体 Transformer 层，或解决 Graph trace 泳道过多难以浏览的问题。
  不适用场景：只改变可视化排布，不代表运行时流优化；需要做 kernel 归因与 overlap/fusion 诊断时使用 llm-torch-profiler-analysis。
---

# Perfetto 层号泳道与 GPU 轨道压缩

在不修改原始 trace、不改动任何 kernel 名称、时间戳、持续时间与原始流字段的前提下，生成一份新的 Chrome JSON trace：在 GPU 轨道旁添加 0-based `L0, L1, ...` 层号引导轨，并将活动压缩到每设备最多 10 条合成显示泳道。交付时必须明确标为 **紧凑视图（compact view）**，而非运行时流优化。

开始前先对齐 [归因与计时原则](../llm-torch-profiler-analysis/references/heuristics.md#establish-dispatch-and-numerical-contracts)：融合算子可能改变每层锚点次数；合成泳道数不等于真实硬件流数，host 侧 launch 间隙也不直接等价于 GPU 空闲。

以下命令中的 `<skill-dir>` 指本技能所在目录（例如 `~/.agents/skills/torch-profiler-layer-track`），全部脚本仅依赖 Python 3.10+ 标准库。

## 1. 先核实锚点含义（切忌盲猜）

1. **确认层数、阶段与单次完整 forward**：从匹配模型的 `config.json` 或源码获取真实层数；确定目标 rank/GPU、执行阶段（prefill / decode / target verify / draft）并圈出一次完整前向。投机解码中必须把 target verify 与 draft 分开计数。
2. **挑选每层次数确定的 GPU kernel 作锚点**：
   - 正常每层出现 1 次：默认 `--anchor-stride 1`。
   - 每层 2 个子层边界（如 attention norm + FFN norm）：用 `--anchor-stride 2`（LongCat 等多子层结构可能需 stride 4）。
   - 末层之后若多出 1 次尾部聚合 kernel：用 `--extra-anchors-per-pass 1`（并按需加 `--end-at-extra-anchor`）。
   - 跨全 GPU 流检查，因为不同层可能落在不同流；CPU scope 仅表示 host 发射区间，不能直接当作 GPU 执行边界。
3. **核验 `--anchor-offset`**：脚本不会仅靠总数整除就猜测 L0，必须确认按时间排序后的起始锚点确实对应 `L0`（排除截断的残缺首轮或混入 draft 锚点）。证据不足时如实说明歧义，不要输出看似确定的假标签。

## 2. 添加层号引导轨与紧凑泳道

```bash
python3 <skill-dir>/scripts/add_layer_track.py \
  --trace /path/to/rank0.trace.json.gz \
  --output /path/to/rank0.layers.trace.json \
  --anchor-regex '^YOUR_ONCE_PER_LAYER_KERNEL$' \
  --num-layers 40 --anchor-offset 0 --passes 1 \
  --max-gpu-lanes 10 \
  --phase decode \
  --evidence 'Config/源码版本 ...；已核实首锚点为 L0；每轮 40 次匹配。'
```

常用参数说明：
- 多进程/多卡 trace：用 `--pid GPU_PID`（SGLang 合并 trace 传完整标签如 `--pid "[TP01-EP00] 1"`）或 `--device DEVICE` 精确限定。
- `--first-layer`：支持流水线并行（PP）的非 0 起始层号。
- `--end-anchor-regex`：指定每层尾部 kernel，用于给每轮最后一层（如 `L39`）闭合区间；未提供时末层为 0 耗时标记，绝不跨过轮间空隙或 draft 轮延长。
- `--max-gpu-lanes 10`：默认压缩为最多 10 条互不重叠的合成 GPU 显示泳道并同步重映射 flow 端点；若真实并发超过 10 路会直接报错拒绝隐藏并发。如需保留原始流布局则省略此参数。
- 产物：支持 `.json` / `.json.gz`，输出必须为新文件，同时生成同前缀映射报告 `<output>.layers.json`；原始 `pid`/`tid` 与事件下标完整保存在 `args._compact_gpu_track` 中以便可逆还原。

### 若已有经过核验的层号引导轨，仅需压缩 GPU 轨道

```bash
python3 <skill-dir>/scripts/compact_gpu_tracks.py \
  --trace /path/to/rank0.layers.trace.json \
  --output /path/to/rank0.compact-layers.trace.json \
  --max-gpu-lanes 10
```

同步写出 `<output>.compact.json` 报告并保留原有引导轨。

## 3. 在 Perfetto 中打开与查看

1. 用 Perfetto 的 **Open trace file** 打开输出文件，展开对应 GPU 进程，将 `Layer guide (...) — anchor intervals` 置顶钉在 `GPU lane N (synthetic; ...)` 旁。
2. 利用报告中的相对时间偏移快速跳转 L0、中间层与末层。注意层号为 **0-based**（`L2` 是第 3 层），且每个区间只是从本层锚点到下一层锚点的**导航引导**，并非排他性的逐层耗时切分。
3. 若浏览器受安全策略限制无法直接读取本地 trace，可启动仅监听本机回环的临时预览服务（通过 Perfetto PING/PONG 握手本地传输，不会上传云端）：

```bash
python3 <skill-dir>/scripts/serve_local_trace.py --trace /path/to/rank0.layers.trace.json
```

更多 Perfetto SQL 核查命令、时间单位与完整案例见 [navigation.md](references/navigation.md)。

## 4. 核验与交付

1. 核对映射报告中的 PID、层数、偏移、阶段与源文件 SHA-256 哈希；声称跨轮重复时至少验证 2 个完整 pass。
2. 确认可逆性（未压缩时原事件数组作为前缀保持不变；压缩时依据记录可逐条还原），且 Perfetto 中每条合成泳道与层号轨深度为 0、无意外溢出轨。
3. 交付压缩 trace 与映射报告路径，并在说明中写清：原始流数量、合成泳道数量、0-based 编号规则及锚点引导区间局限；不要把大体积 trace 提交进代码仓库。
