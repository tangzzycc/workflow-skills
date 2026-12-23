# 整网架构图画法

整网图回答两个问题：这个模型由哪些层按什么顺序组成，一层里面数据怎样走。样板是 [whole-network.svg](../../../writing/sketch-svg/assets/examples/whole-network.svg)，源码在 [figures.cjs](../../../writing/sketch-svg/assets/examples/figures.cjs)。

## 构图

- 宽 1000，高 620–860，不超过 900。可见字符不超过 400，多数 180–300。
- **一侧画层带**：真实层数，每层一条。混合层按配置里的真实排布上色，旁边写类型和层数，例如 `GDN × 48`、`全注意力 × 16`。排布不确定时先查 `layer_types`，不要编造顺序。
- **虚线放大一层**：虚线框标题写 `Decoder Layer × 64`，里面画单层数据流。
- **混合模型**分别展开两类层中真正不同的部分，相同的 FFN 或 MoE 只画一次。
- **多模态模型**在入口画图像、波形和文本，在出口画文本或波形。编码器和生成头各画一个展开，不逐层展开所有塔。
- 内容放不下时，把整网拓扑和单层细节拆成两张。

不画顶部横幅、规格胶囊、参数账单和底部速查表。这些内容放进正文的规格表。

## 必须标出的模块

每个有独立名字的模块都写出名字，归一化和 RoPE 的细条也不留空：

- 注意力或混合器：GQA、MLA、SWA、GDN、ShortConv、稀疏注意力等，按该模型实际所用。
- FFN：SwiGLU 或 GeGLU、MoE、Router、Top-k、共享专家、专家总数。
- 归一化：写位置和类型，例如 Input RMSNorm、Post-Attention RMSNorm、Q-Norm、K-Norm。
- 其他：RoPE 或 MRoPE、KV Cache、Causal Mask、W_O、残差、循环状态、PatchMerger、MTP、声码器等。
- 维度只写关键的几处，例如 `H = 5120`、`I = 25600`、头数、窗口长度。

名称以官方配置和实现为准，与正文一致。

## 接线核对

先读公式和 `forward`，确认下面几处再动笔。旧图常错在这里：

1. 归一化是 2 处还是 4 处（夹心），在残差之前还是之后。
2. 第二条残差从第一个 ⊕ 的输出引出。
3. V 进入加权，再过 W_O；K、V 引出 KV Cache。
4. 门控乘在哪一步：注意力输出、FFN 内部，还是残差支路。
5. 不同类型的层是二选一，不汇入同一个 ⊕。
6. Embedding 不产生 RoPE 频率；位置编号单独进入。
7. 跨层共享（KV 共享、Per-Layer Embedding、AttnRes 等）从真实的来源层连到使用层。
