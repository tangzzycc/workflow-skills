---
name: rdna-kernel-analysis
description: >
  在 AMD RDNA（gfx1151 / gfx1150 / gfx1153）上分析与调优 GPU 内核：实测上限、Roofline、rocprofv3 ATT 泳道、ISA 比较、单变量实验（ROCm / Triton / HIP / AITER kernel profiling, MFU, MBU, thread trace）。
  适用场景：找出某个内核慢的原因并验证改法；给 AITER 新增 gfx115x 配置。
  不适用场景：整步推理 trace 用 llm-torch-profiler-analysis；理论 FLOPs/MFU 用 model-compute-simulation；NPU 用 xdna2-kernel-design。
---

# RDNA 内核分析与调优

目标是说清三件事：这个内核受什么限制，时间花在哪里，每项改动为什么有效。用户当前任务的明确要求优先。

`<skill-dir>` 指本技能所在目录。整套框架的调优流程见 [inference-perf-tuning](../../common/inference-perf-tuning/SKILL.md)，本技能负责其中单个内核的部分。写成笔记时，正文结构按[算子笔记](../../writing/mkdocs-tech-note/references/kernel-notes.md)。

## 流程

### 1. 看懂计算流

读源码，列出输入输出的形状和精度、Program 总数、每个 Program 负责哪一块，跟着一个具体编号从读走到写。没弄清这一步，不要开始测。

### 2. 数字节和 FLOP

算出一次调用读写的字节数 $B$ 和运算次数 $F$，算术强度为 $F/B$。区分工作集大小与总读写量：前者决定数据能不能留在缓存里，后者决定要花多少带宽。

### 3. 取得硬件上限

```bash
<skill-dir>/scripts/gpu_lock.sh python3 <skill-dir>/scripts/measure_ceilings.py --out ceilings.json
```

不用规格表的峰值，也不用别的架构的数字。gfx1151 的实测参考值在[测量注意事项](references/measurement-notes.md#gfx1151-上限)。

理论最短耗时取 $\max(B/\text{带宽},\ F/\text{算力})$。两个利用率各看各的：

- **MBU** = 实际带宽 ÷ 带宽上限。受带宽限制的内核看它，MFU 低是正常的。
- **MFU** = 实际算力 ÷ 算力上限。受算力限制的内核看它。

MBU 已经到 95% 的内核，再调启动参数没有意义，只能减少要读的字节。

### 4. 计时

用 [kernel_probe.py](scripts/kernel_probe.py) 的 `graph_time`，它把多次调用录进一个 HIP Graph，排除 CPU 发射开销。改动前后各测两轮，两轮之差大于收益时不下结论。

### 5. 看时间花在哪里

```bash
<skill-dir>/scripts/capture_att.sh att/before my_kernel 20 python3 bench.py --variant before
<skill-dir>/scripts/capture_att.sh att/after  my_kernel 20 python3 bench.py --variant after
python3 <skill-dir>/scripts/tracedash_shot.py wave ab.png att/before 改动前 att/after 改动后
```

泳道图里先分清三种等待，它们对应的改法不同：

| 等待 | 含义 | 常见改法 |
| --- | --- | --- |
| 发射受阻 | 指令发不出去，访存队列或执行单元被占满 | 减少在途 Wave，合并访存，减少重复读取 |
| 等数据（`s_waitcnt`） | 请求已发出，数据还没回来 | 一次读更多，提前读，减少总字节数 |
| 等 barrier | 同一 Workgroup 的 Wave 互相等 | 减少 Wave 数，减少同步次数 |

没有 TraceDash 时，用其他能读 ATT 输出的工具，结论的依据不变。

### 6. 每次只改一个变量

1. 先用 `capture_kernels` 和 `isa_stats` 比较指令流哈希。哈希相同，说明这个参数没有改变机器码，不必计时，也不要为它编解释。
2. 哈希不同，再计时，并看 VGPR、spill、LDS 和访存指令数的变化。
3. 用计数器或泳道图验证“为什么快”。做不到就写明是推测。

### 7. 落到代码

- 参数写进配置文件或查表函数，不写死在调用处。目标架构没有配置时走到哪里，要明确。
- 换形状、batch 和相邻架构（gfx1150、gfx1153）检查有没有变慢。相邻架构没有机器可测时，如实说明。
- 改动后检查数值正确性，再测端到端收益。内核快了 2 倍，不等于请求快 2 倍。

## 交付内容

一张表：每项改动的耗时、MFU 或 MBU、相对改动前的变化、离上限的距离。附测试条件（GPU、ROCm、torch、Triton 版本，形状，精度，轮数）和原始数据位置。没测的写没测。
