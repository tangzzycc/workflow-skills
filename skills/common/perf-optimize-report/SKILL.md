---
name: perf-optimize-report
description: >
  把一处或一系列性能优化写成中文复盘教程（performance optimization report / tuning walkthrough）：计算流、Roofline 与 MFU/MBU、泳道图、每项改动的原因与逐项累计收益，附 SVG 柱状图脚本。
  适用场景：vLLM、ROCm RDNA、FastFlowLM / XDNA2 调优完成后，或已有优化分支与旧报告，需要整理成教程。
  不适用场景：还在找瓶颈或动手优化用 inference-perf-tuning；上游英文 PR 描述用 vllm-pr-desc-generator。
---

# 性能优化复盘教程

写清为什么慢、怎么改、每项改动快了多少、离上限还有多远。读者看完要能把同样的方法用到下一个问题上。用户当前任务的明确要求优先。

`<skill-dir>` 指本技能所在目录。

## 流程

### 1. 定范围

- 列出要复盘的优化项、目标硬件、模型、负载和输出位置。
- 来源是旧报告，或为另一颗 GPU 写的分支时，先查清每一项在目标硬件上会不会执行，列成表给用户。

### 2. 核实证据

不凭对话记忆写，逐项回到代码和产物：

| 证据 | 要找到什么 |
| --- | --- |
| 瓶颈 | trace、泳道图、计数器，一步的字节数和 FLOP |
| 代码 | 提交、改动文件、开关、生效条件 |
| 收益 | 基线与改动后的原始日志或 JSON，测试配置和轮数 |
| 没成功的尝试 | 试了什么，为什么没用 |

用 [inference-perf-tuning](../inference-perf-tuning/SKILL.md) 做过调优的，直接取它的实验记录、预算表和消融数据。缺数据时再补测，只补支撑结论的几组。内核级用 [rdna-kernel-analysis](../../rocm-rdna/rdna-kernel-analysis/SKILL.md)，整步 trace 用 [llm-torch-profiler-analysis](../llm-torch-profiler-analysis/SKILL.md)，NPU 用 [flm-npu-debugging-and-profiling](../../fastflowlm/flm-npu-debugging-and-profiling/SKILL.md)。原始数据保留到用户确认为止。

### 3. 先列收益表，再动笔

把每项优化的内核耗时、单步、端到端和利用率填进一张表。填不出的格子就是缺的证据，此时决定补测还是写“未测量”。各级数字对不上时先查原因，再写正文。

### 4. 写正文

结构、每项优化的写法和数据要求见[写法细则](references/report-guide.md)。行文、源码讲解和折叠框遵循[工程型写法](../../writing/mkdocs-tech-note/references/engineering-notes.md)。

### 5. 配图

- **机制图**用 [sketch-svg](../../writing/sketch-svg/SKILL.md)，禁用 Mermaid。
- **泳道图**用真实截图，不重画。
- **柱状图**用自带脚本，JSON 随报告保存，方便重画：

    ```bash
    python3 <skill-dir>/scripts/plot_perf.py spec.json out.svg
    ```

## 交付前核对

- [ ] 每项优化都有现象、原因、改法、收益；没有收益的也如实写出
- [ ] 有逐项累计的收益表，附 MFU 或 MBU，并说明剩余差距在哪里
- [ ] 每项改动都在 trace 里确认已经执行
- [ ] 正文、表格、配图和原始 JSON 的数字一致
- [ ] 实测、估算、引用三类数字分得清
- [ ] 改了数值路径的优化，写明输出是否一致和付出的代价
- [ ] 写入笔记站时，按 [mkdocs-tech-note](../../writing/mkdocs-tech-note/SKILL.md) 构建和检查
