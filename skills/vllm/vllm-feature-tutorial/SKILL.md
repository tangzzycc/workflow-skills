---
name: vllm-feature-tutorial
description: >
  为 vLLM 整体、核心特性或子系统写中文源码教程（vLLM overview / feature / module deep-dive tutorial）：跟着一个真实请求，讲清数据结构、源码、取舍、配置与排错。
  适用场景：写 vLLM 总览，或某个特性/模块的完整教程（如 Chunked Prefill、Prefix Caching、Speculative Decoding、LoRA、MRV2、torch.compile 与 CUDA/HIP Graph、KV Connector）。
  不适用场景：对话问答或局部源码速查；以模型结构为主用 vllm-model-tutorial；复盘一轮调优用 perf-optimize-report。
---

# vLLM 特性与总览教程

写出能当教材读的 vLLM 源码教程：读者跟着一个请求走，知道每一步由谁负责、状态怎样变化、代码在哪里、什么时候该开这个特性。用户当前任务的明确要求优先。

## 流程

### 1. 定题

先分清写哪一种，三种的主线不同，见[写作指南](references/style-guide.md)：

| 类型 | 主线 | 例子 |
| --- | --- | --- |
| 单个特性或模块 | 一个设计问题怎样解决 | Prefix Caching、LoRA、KV Connector |
| 开关对比 | 开与不开时，一步各发生什么 | torch.compile、HIP Graph、MTP |
| 总览 | 一个真实请求从启动走到返回 | 某个模型在某台机器上的端到端链路 |

再定一个贯穿全文的例子：模型、硬件、请求长度和并发。未指定输出位置时，写到当前工作区的文档目录。

### 2. 固定版本

- 全文只用一个提交，先记下完整提交号。需要实测时，选有对应 wheel 的提交。
- 用户要求“最新”时取上游主线。本地仓库的 `origin` 可能是停在旧版本的 fork，先看提交日期。
- 不切换用户工作区的分支。用 `git show <commit>:<path>` 读，或用 `git archive` 另取一份。

### 3. 读源码

vLLM 目录变动很快，凭记忆写的路径常常已经不存在。从[源码入口](references/source-map.md)找起，沿真实调用链读：配置与默认值 → 入口 → 调度与 KV 管理 → 输入准备 → 模型与内核 → 采样与返回。

边读边记三件事，它们最容易写错：

- **默认值由谁决定。** 平台、模型架构和并发数都会改写开关，命令行看不出来。
- **条件不满足时怎样。** 是报错，还是悄悄退回旧路径。
- **不同后端是否同路。** ROCm、CUDA 和 CPU 常常走不同的实现。

### 4. 实测

写性能结论时才需要，机制讲解只读源码也可以。先跑通服务，再测能支撑结论的几组，通常是开与关、单路与并发。

- 端到端耗时来自不开 Profiler 的运行，trace 用来解释原因。
- ROCm 上开图采集前，先读 [HIP Graph trace 的坑](../../common/llm-torch-profiler-analysis/references/rocm-hip-graph.md)。
- 没有实测条件时，写明结论只来自源码。

### 5. 写作与配图

- 行文、源码讲解和排错表遵循[工程型写法](../../writing/mkdocs-tech-note/references/engineering-notes.md)。每个核心机制至少配一段真实源码并讲解，只给链接不算讲过。
- 机制图用 [sketch-svg](../../writing/sketch-svg/SKILL.md)，禁用 Mermaid。泳道图用真实截图。
- 写入笔记站时，按 [mkdocs-tech-note](../../writing/mkdocs-tech-note/SKILL.md) 构建和检查。

## 交付前核对

- [ ] 写明 vLLM 提交；用 `mkdocs-tech-note` 的 `check_sources.py` 核对链接、行号和节选
- [ ] 有一条完整执行路径，读者能说出每一步在哪个进程、由哪个类负责
- [ ] 每个核心机制都有源码节选和讲解
- [ ] 分清调度决策、KV 元数据、输入准备和内核执行
- [ ] 写明默认是否启用、由哪里决定、不支持时怎样退回
- [ ] 有配置建议、排错表和修改入口
- [ ] 实测数字附机器、版本、配置和轮数；没跑过的写明只核对了源码
