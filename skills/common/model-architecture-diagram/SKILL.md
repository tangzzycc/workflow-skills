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

### 第 3 步：用 `sketch-svg` 绘制

读 [sketch-svg](../../writing/sketch-svg/SKILL.md)，按它的字数限额、颜色语义和构建脚本画图。先选一个视角：

- **整网图**：层带加一层展开，画法和接线核对见 [整网架构图画法](references/whole-network-figure.md)。
- **单个机制**：GQA 分组、MoE 路由、状态更新、掩码等，用格子、梯形和网格画真实数量，每张只讲一件事。
- **变体对比**：两者共用坐标轴或同一把尺，只画不同之处。只有参数不同时改用 Markdown 表格。

图里写出模块名，不写解释、账单和规格胶囊。构建通过后逐张查看预览，核对接线、数量和名称。

## 索引来源与常见消歧提示

索引真值文件为 [diagram-index.json](references/diagram-index.json)，来源核查记录见 [source-notes.md](references/source-notes.md)。检索以下高频模型系列时，尽量写清规格或变体名称：

- **Gemma 4**：写清尺寸（如 `Gemma 4 E2B`、`Gemma 4 E4B`、`Gemma 4 26B-A4B`、`Gemma 4 12B`）；只查 `Gemma 4` 返回四规格注意力机制对比图。
- **Qwen 系列**：区分 `Qwen3`、`Qwen3-VL`、`Qwen3.5`、`Qwen3-Omni`、`Qwen4-35B-A3B`、`Qwen3.8-Flash-Next`、`Qwen2.5-VL`。
- **LFM / MiniCPM**：区分 `LFM2` / `LFM2-VL` / `LFM3-Audio-2B` / `LFM3-Omni-2B`，以及 `MiniCPM-V 4.5` 与 `MiniCPM-o 4.5`。
- **DeepSeek / GLM / Kimi / Nemotron**：区分 `DeepSeek-V2` / `V3` / `V3.2` / `V4` / `VL2` / `OCR` / `OCR 2`，`GLM-5` / `GLM-OCR`，`Kimi K2` / `K3`，`Nemotron 3 Nano Omni`。

## 交付清单

1. 最终的可编辑 `.svg` 路径和对应的绘图模块。字体包和预览图留在临时目录。
2. 若第 1 步命中了公开原版架构图，一并附上原图参考链接与来源归属。
3. 简短注明本次绘制所依据的 `config.json` / 源码版本，以及视觉复核方式（浏览器实测或静态核查）。

