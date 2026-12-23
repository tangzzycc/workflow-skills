---
name: vllm-model-tutorial
description: >
  为 vLLM 中支持的特定模型编写聚焦模型结构、适合人类连续阅读的中文深度教程（vLLM model architecture & implementation tutorial），重点讲透架构设计动机、层排布、核心模块（GQA/MLA/SWA/MoE/Linear Attention/KV 共享/ViT）与张量数据流，并精炼落点到 vLLM 本地源码实现；配图统一使用 model-architecture-diagram 与 sketch-svg 生成可编辑 SVG，禁用 Mermaid。
  适用场景：用户想系统理解某个模型家族的架构设计与 vLLM 关键落点（如 Gemma 4、Qwen3/3.5/3-VL、DeepSeek-V3/V4、Llama 4、LFM、MiniCPM-V）。
  不适用场景：只要模型架构图直接用 model-architecture-diagram；研究 vLLM 引擎通用子系统（非特定模型）使用 vllm-feature-tutorial。
---

# vLLM 模型结构深度教程

为指定模型撰写一份**以模型结构为核心、行文自然顺滑、适合人从头读到尾**的中文技术教程：大约 80% 篇幅讲透“模型为什么这样设计、各层结构怎么衔接、张量怎么变”，20% 精准交代“vLLM 里如何落地这套结构”，避免机械套模板与代码搬运。

## 核心原则

1. **聚焦模型结构，不写八股文**：按该模型真正独特的架构创新组织章节（没有 MoE 就不提 MoE，非多模态就不写 ViT），不硬塞“文档概述 / 适用人群 / 推荐阅读顺序 / 编年史 / 能力打分搬运 / 下一篇预告”。
2. **适合人类阅读**：以连贯的因果段落为主，避免每两句话就切一层小标题或堆砌加粗列表；用一个具体小例子（真实 `hidden_size`、头数、输入长度）把张量形状、KV 缓存与计算量算到闭合。
3. **配图严禁使用 Mermaid**：所有架构总图、层排布、注意力/MoE/多模态数据流与变体对比图，一律使用可编辑手绘 SVG：
   - **整网架构 / 宏观拓扑**：联动 [model-architecture-diagram](../../common/model-architecture-diagram/SKILL.md) 检索原版参考 + 核对配置与源码 + 通过 [sketch-svg](../../writing/sketch-svg/SKILL.md) 输出统一风格的可编辑中文 SVG。
   - **局部机制与张量变换**（如 MLA 低秩投影、SWA + Global 混合层与 KV 共享、MoE 路由、ViT Patch 压缩）：直接调用 [sketch-svg](../../writing/sketch-svg/SKILL.md) 绘制具体矩阵、槽位或数据流 SVG。
   - **按需配图**：难懂的步骤配图，正文两句话能说清的不画；字数与画法以 `sketch-svg` 为准。

## 工作流

### 1. 明确模型规格与落盘路径
- 确认具体模型变体（如 `Gemma 4 E4B` vs `26B-A4B`、`Qwen3.5-35B-A3B` vs `Qwen3.5-4B`），有歧义时先确认。
- 确认输出路径：写入用户指定的文件或目录（含配图时把 `.svg` 放到对应 `assets/` 或相邻 `images/` 目录）；未指定时默认 `./docs/<model_name>/`，不要写进本技能目录。

### 2. 以真实配置与本地源码取证
详细核查方法见 [model-research-guide.md](references/model-research-guide.md)：

1. **模型真值（第一优先）**：核对目标模型的 `config.json`（本地权重目录、Hugging Face 或 [model-config-index.json](../../common/model-compute-simulation/references/model-config-index.json)）与官方技术报告，确认层数、混合层排布、Attention 类型、KV 共享/压缩、MoE 路由与共享专家、Norm/RoPE/门控、多模态编码与投影。
2. **本地 `vllm` 源码取证**：在本地检出的 `vllm` 仓库查找对应实现（`vllm/models/<family>/`、`vllm/model_executor/models/`、`vllm/multimodal/`），记录 branch 与 short SHA（本地无源码时再回退 `gh` 查询并注明版本）。聚焦与模型结构直接相关的落点：权重打包/切分（`load_weights`）、异构 KV 缓存组、多模态拼接、关键融合算子与后端差异（CUDA/ROCm）。
3. **按需量化算力/显存直觉**：若需要展示各模块 FLOPs 或 KV 占比，可调用 [model-compute-simulation](../../common/model-compute-simulation/SKILL.md) 获取精准代表层数据。

### 3. 编写教程与配图
写法遵循 [原理型写法](../../writing/mkdocs-tech-note/references/theory-notes.md)，与 vLLM 相关的取舍见 [style-guide.md](references/style-guide.md)：

- **开篇直击设计动机**：1–2 段说清该模型要解决的核心痛点、相对标准 Decoder/前代的 2–4 个关键改动，配 1 张整网架构 SVG 与精简核心超参表。
- **围绕架构亮点展开**：按“问题 → 结构设计 → 贯穿小例子与形状/公式闭合 → SVG 机制图”逐个讲透核心模块（如混合层排布、特殊 Attention、MoE、多模态编码器）。
- **精炼交代 vLLM 落点**：只保留帮助理解结构如何映射到引擎的关键逻辑与短代码片段（标注真实文件路径与版本），不逐行复述脚手架代码；文末附紧凑的源码位置索引表。

## 交付前核对

- [ ] 全文**零 Mermaid**，所有架构/机制图均由 `model-architecture-diagram` / `sketch-svg` 生成可编辑 SVG 且链接可用
- [ ] 全文重心在**模型结构与数据流直觉**，章节因模型而异、段落连贯自然，无机械套模板废话
- [ ] 超参、层排布、张量形状与公式全部经 `config.json` / 本地源码核实并闭合
- [ ] 导语或参考中写明模型版本与 vLLM commit，源码链接固定到该 commit
- [ ] 正文跳过折叠框仍完整，难点有 `??? tip "直观理解：……"`

