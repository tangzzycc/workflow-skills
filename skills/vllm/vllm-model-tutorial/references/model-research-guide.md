# 模型架构与 vLLM 源码核查指南

写作前用“配置真值 + 本地源码 + 论文/报告”三方交叉核实，确保文中每一个维度、层号、公式和路径都有据可查。

## 1. 先拿模型结构真值（`config.json` 与技术报告）

优先核对目标 checkpoint 的 `config.json`（本地模型目录、Hugging Face 或 `model-compute-simulation/references/model-config-index.json`），逐项确认：

| 核查维度 | 必查字段与关注点 |
| --- | --- |
| 主干尺度 | `num_hidden_layers`、`hidden_size`、`intermediate_size`、`vocab_size`、`max_position_embeddings`、`tie_word_embeddings` |
| 混合层与 KV | `layer_types` / 滑动窗口周期、`sliding_window`、KV 共享/Skip 层范围、Linear Attention / GDN / Mamba 混合比例 |
| Attention | `num_attention_heads`、`num_key_value_heads`、`head_dim`（不同层是否不同）、MLA ranks（`kv_lora_rank`/`q_lora_rank`/`qk_rope_head_dim`）、QK-Norm、注意力输出门控、RoPE `rope_theta` / scaling |
| FFN / MoE | Dense 层分布、`num_experts`、`num_experts_per_tok`、`moe_intermediate_size`、共享专家数与宽度、router 精度与激活/归一化方式 |
| 多模态分支 | Vision/Audio `hidden_size`、`patch_size`、spatial merge / token 压缩倍率、最大图像/音频 soft tokens、投影器结构与占位 token |
| 特殊组件 | Pre-Norm vs Post-Norm、Per-Layer Embedding（PLE）、Logits softcap、MTP / Draft Head |

## 2. 核查本地 `vllm` 源码实现

**优先读取本地已检出的 `vllm` 仓库**，先记下分支和提交号：

```bash
git -C /path/to/vllm rev-parse --abbrev-ref HEAD
git -C /path/to/vllm rev-parse --short HEAD
```

按以下路径定位模型文件（注意新版 vLLM 已将部分新架构迁入 `vllm/models/`）：

1. 模型主体：`vllm/models/<family>/{common,nvidia,amd}/` 或 `vllm/model_executor/models/<model>.py`
2. 模型注册表：`vllm/model_executor/models/registry.py`
3. 多模态处理与视觉编码器：`vllm/multimodal/processing/`、`vllm/model_executor/models/<model>_vision.py`
4. 自定义 Config / 适配层：`vllm/transformers_utils/configs/`

读源码时**只抓与模型结构直接相关的 5 个关键点**，不要陷入无关 boilerplate：
1. **权重映射与打包（`load_weights`）**：哪些权重被拼成了 `qkv_proj` / `gate_up_proj`？有没有共享 K/V、跳过层权重或特殊缩放因子？
2. **前向主路径（`forward`）**：一层 Decoder 里的真实算子顺序（Norm → QKV → RoPE → Attention → Gate/Out → Residual → FFN/MoE）是否与论文一致？
3. **KV Cache 与 Attention Backend**：是否触发异构 KV Cache 组（不同 `head_dim` / `block_size` / SWA / Global）、MLA 吸收路径或特殊 backend？
4. **多模态融合（如适用）**：图像/音频经过 Encoder 与 Projector 后，怎样按 placeholder token 填回 `inputs_embeds`？
5. **后端与硬件差异**：是否存在 CUDA / ROCm / 量化专属分支（如 `forward_hip`、`rocm_*` 或特定 fused op）？

> 若当前机器没有本地 `vllm` 仓库，再回退用 `gh search code "repo:vllm-project/vllm <keyword>"` 与 `gh api` 读取对应文件，并在文首明确标注所查远端版本。

## 3. 核查清单（动笔前确认）

- [ ] 目标 checkpoint 的核心超参、混合层排布与 KV 规则已核对 `config.json`
- [ ] 找到并阅读了对应的 vLLM 模型实现文件，记录了 branch 与 short SHA
- [ ] 已确定 1 个具体的贯穿输入例子（batch、序列长度、图像尺寸）用于追踪张量形状
- [ ] 已想清哪些难点真正需要画 SVG（通过 `model-architecture-diagram` / `sketch-svg`），其余直接用流畅正文讲清
