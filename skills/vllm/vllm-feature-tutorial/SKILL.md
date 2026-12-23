---
name: vllm-feature-tutorial
description: >
  为 vLLM 的核心特性或子系统生成系统化中文代码走读教程文档（vLLM feature / module deep-dive tutorial），包含原理公式、架构图、核心接口、真实本地源码走读、方案对比与配置调优。
  适用场景：用户明确要求为 vLLM 某个特性/模块写一份完整技术教程或系统文档（如 Chunked Prefill、Prefix Caching、Speculative Decoding、LoRA、MRV2、EPD、KV Connector）。
  不适用场景：简单对话问答或局部源码速查不必生成长篇教程；研究特定模型家族实现时使用 vllm-model-tutorial。
---

# vLLM 特性深度教程生成

为指定的 vLLM 特性或子系统编写一份**基于真实源码、自顶向下、图文并茂**的中文技术教程文档。

## 工作流

### 1. 明确目标特性与输出位置
- 从用户请求中确定特性/模块名称与重点关注视角（如调度、KV 管理、Model Runner、编译/图捕获或 ROCm 路径）。
- 确认文档输出路径：默认写入用户指定的目录或文件；未指定时在当前工作区合理位置落盘（如 `./docs/<feature_name>.md`），不要写进本技能目录。

### 2. 以本地源码为核心调研取证
1. **优先读取本地已检出的 `vllm` 仓库**（检查当前工作目录或相邻 `vllm` 仓库），记录确切分支与提交号（`git rev-parse --short HEAD`），确保所有文件路径、类名与方法签名均来自同一版本。
2. 仅当本地无对应源码时，再回退使用 `gh` CLI 或 GitHub / 官方文档（`https://docs.vllm.ai/en/latest/`）核对，并在文首注明依据来源。
3. 沿着真实调用链梳理：核心抽象基类与注册工厂 → 配置项与开关 → 控制流/数据流与状态所有权 → 关键数据结构 → 边界条件与不同后端差异（不假定所有 Attention / 硬件后端走同一条路径）。

### 3. 编写教程文档
写法遵循 [工程型写法](../../writing/mkdocs-tech-note/references/engineering-notes.md)，内容主线见 [style-guide.md](references/style-guide.md)，按特性复杂度裁剪：

- **开头**：讲清问题和模块位置，用一句话写明 vLLM commit，源码链接固定到该 commit。
- **简体中文正文 + 英文技术术语与代码标识符**：先讲要解决的问题和限制，再用一个请求串起代码走读，最后给出配置要点、排错表和修改入口。
- **真实源码片段**：标注确切文件路径（及关键行号/函数名），解释“为何这样设计”而不是逐行翻译代码。
- **配图策略（禁用 Mermaid）**：
  - 全部架构图、数据流图、时序与状态转换图一律联动 [sketch-svg](../../writing/sketch-svg/SKILL.md) 绘制可编辑手绘 SVG，确保视觉风格统一、可读性强。
  - 只在正文难以一眼讲清的结构/状态关系处配图，不强凑图数。
- **附录**：提供关键源码路径索引表（如有生僻缩写再补简短术语说明）。

## 交付前核对

- [ ] 已写明核实过的 vLLM commit，链接与行号对应同一版本
- [ ] 有一条完整执行路径和“排错与修改入口”
- [ ] 全文**零 Mermaid**，所有配图均通过 `sketch-svg` 生成可编辑 SVG
- [ ] 核心调用链、类名、参数名与源码逐一核对，无凭记忆编造
- [ ] 区分调度决策、逻辑元数据、Model Runner 输入准备与底层 kernel 执行边界
