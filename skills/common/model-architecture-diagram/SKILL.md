---
name: model-architecture-diagram
description: >
  检索主流 LLM、VLM、MoE、OCR 与 Diffusion 模型的公开原版架构图（public original model architecture diagram），结合真实配置/源码核对结构后，联动 sketch-svg 绘制统一手绘风格的可编辑中文 SVG 模型架构图。
  适用场景：学习模型结构、写技术笔记/教程或做架构对比时，需要查官方架构参考并输出可编辑 SVG 模型架构图（如 Gemma 4、Qwen3/3.5/3-VL、LFM2/LFM3、MiniCPM-V、DeepSeek V3/V4、GLM、Kimi、Llama 4）。
  不适用场景：非模型架构的一般系统/算法/时序 SVG 绘图直接使用 sketch-svg；若用户明确声明“只要原图链接不要重画”，则在检索阶段结束即可。
---

# 模型架构图检索与 SVG 绘制

把“权威模型结构取证”与“统一风格 SVG 绘图”串成闭环：先从索引检索官方/社区原版架构图并核对模型真实配置与源码，再联动 [sketch-svg](../../writing/sketch-svg/SKILL.md) 输出中文为主、可编辑、内嵌字体的手绘风格 SVG 模型架构图。

以下命令中的 `<skill-dir>` 指本技能所在目录（例如 `~/.agents/skills/model-architecture-diagram`）。

## 端到端工作流

### 第 1 步：检索原版架构图参考

先运行内置脚本查询是否已有公开原版架构图（支持模型简称、Hugging Face ID 或模型链接）：

```bash
python3 <skill-dir>/scripts/model_architecture_diagram.py "<model name>"
```

- **命中（`kind: existing`）**：记录原图 URL 与来源归属（Source attribution），将其作为模块拆分与数据流参考；**不要把远端图片二进制下载提交进仓库**。
- **未命中（`kind: no_match`）**：如实告知索引未收录该模型原图，不要编造链接，直接进入第 2 步以官方配置与源码为唯一真值整理架构。
- 若用户明确表示“只需要原版图片链接，不需要重画 SVG”，到此步直接返回原图 Markdown 与来源即可结束。

### 第 2 步：核对真实架构规格（不盲抄参考图）

参考图可能存在版本滞后、省略关键模块或参数与目标 checkpoint 不一致的问题。动笔前必须用以下真值核对（按优先级）：

1. 目标模型的真实 `config.json`（本地模型目录或 Hugging Face），或查阅 [model-config-index.json](../model-compute-simulation/references/model-config-index.json)。
2. 实际推理框架实现源码（如 vLLM `vllm/models/` / `vllm/model_executor/models/`、FastFlowLM `flm-dev-kit/`、Transformers `modeling_*.py`）。

至少核清并固定以下结构要素：
- **宏观拓扑**：总层数、混合层排布（如 SWA vs Global Attention、Linear/GDN vs Full Attention、Dense 层 vs MoE 层、KV 共享/Skip 复用关系）。
- **核心模块与维度**：`hidden_size`、Q/KV 头数与 `head_dim`、Attention 机制（MHA / GQA / MLA / 稀疏索引器）、FFN/MoE（总专家数、激活数 `top-k`、共享专家）、Norm/RoPE/门控/残差连接位置。
- **多模态与扩展路径**（如适用）：Vision/Audio Encoder、Patch/Token 压缩投影器、Connector、MTP/Draft Head。

### 第 3 步：联动 `sketch-svg` 绘制可编辑模型架构 SVG

读取并严格遵循 [sketch-svg](../../writing/sketch-svg/SKILL.md) 的视觉规范、字体打包与生成器流程：

1. **选型与配色**：
   - **宏观架构 / 混合层栈 / 多模态全链路**：优先采用 `sketch-svg` 的**浅底深字卡片色系**（参考 `layered-system-arch.svg`），为不同功能子系统固定稳定语义色（如输入/Embedding、Attention、MoE/FFN、KV Cache、多模态 Encoder）。
   - **单层内部张量变换 / 矩阵维度展开**（如 MLA 低秩投影、GQA 共享 KV、Router→Experts）：可配合**深色实底白字色系**（参考 `matrix-tiling-math.svg`）并用 `svg.math()` 排版紧凑上下标与张量形状。
   - **架构演进或变体对比**（如 Dense vs MoE、Gemma 4 四规格对比、KV 共享前后）：采用**左右/上下对照布局**（参考 `before-after-comparison.svg`）。
2. **避免信息过载**：单张架构图聚焦一个清晰视角（例如“整网混合层拓扑 + KV 共享”或“单层 Decoder 内部数据流”）；若整网和多模态细节都很多，优先拆分为两张清爽的 SVG，不要把 40 层全硬塞进拥挤的小框里。
3. **生成与复核**：
   - 收集全部标签 → 用 `sketch-svg/scripts/prepare_fonts.py` 生成临时 `fonts.json`（内嵌 Comic Shanns + 霞鹜文楷 WOFF2）。
   - 编写临时生成器脚本调用 `sketch-svg/scripts/sketch_svg.cjs`（固定随机种子 `seed`），输出最终 `.svg` 到用户指定路径（默认当前工作目录或目标笔记 `assets/` 目录）。
   - 逐项核对模块连接方向、共享输入分叉、维度标注与源码/配置一致，再完成浏览器渲染检查或 `sketch-svg` 规定的静态 XML/边距核查。

## 索引来源与常见消歧提示

索引真值文件为 [diagram-index.json](references/diagram-index.json)，来源核查记录见 [source-notes.md](references/source-notes.md)。检索以下高频模型系列时，尽量写清规格或变体名称：

- **Gemma 4**：写清尺寸（如 `Gemma 4 E2B`、`Gemma 4 E4B`、`Gemma 4 26B-A4B`、`Gemma 4 12B`）；只查 `Gemma 4` 返回四规格注意力机制对比图。
- **Qwen 系列**：区分 `Qwen3`、`Qwen3-VL`、`Qwen3.5`、`Qwen3-Omni`、`Qwen4-35B-A3B`、`Qwen3.8-Flash-Next`、`Qwen2.5-VL`。
- **LFM / MiniCPM**：区分 `LFM2` / `LFM2-VL` / `LFM3-Audio-2B` / `LFM3-Omni-2B`，以及 `MiniCPM-V 4.5` 与 `MiniCPM-o 4.5`。
- **DeepSeek / GLM / Kimi / Nemotron**：区分 `DeepSeek-V2` / `V3` / `V3.2` / `V4` / `VL2` / `OCR` / `OCR 2`，`GLM-5` / `GLM-OCR`，`Kimi K2` / `K3`，`Nemotron 3 Nano Omni`。

## 交付清单

1. 最终生成的可编辑 `.svg` 文件路径（临时生成器脚本与 `fonts.json` 留在临时目录，不污染目标发布目录）。
2. 若第 1 步命中了公开原版架构图，一并附上原图参考链接与来源归属。
3. 简短注明本次绘制所依据的 `config.json` / 源码版本，以及视觉复核方式（浏览器实测或静态核查）。

