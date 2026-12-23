---
name: xdna2-kernel-design
description: >
  设计、评审与优化 AMD XDNA 2 (AIE2P) NPU 空间数据流算子（mlir-aie / IRON / FLM_Xclbin），涵盖三级 Roofline 瓶颈预判、6×8 空间映射、63 KiB L1 与 512 KiB MemTile 资源预算、3D/4D DMA 重排、6-bit 硬件锁与 BFP16/Q4 微核调优。
  适用场景：编写、修改或重构 NPU 算子（GEMM、Attention、Conv、RMSNorm、RoPE、SSM、融合核等）及进行片上内存/带宽建模。
  不适用场景：纯构建/CI/PR 门禁走 flm-devkit-workflow；运行期挂死/乱码/限频排障走 flm-npu-debugging-and-profiling；GPU 算子不适用。
---

# XDNA 2 (AIE2P) 空间数据流算子设计与建模

面向 AMD XDNA 2（AIE2P）无硬件缓存的显式数据流架构，为任意新算子或已有 `mlir-aie` / IRON / `FLM_Xclbin` 内核提供**先算账、再映射、后编码**的系统化设计与评审工作流。

## 适用边界

- **适用**：在 `mlir-aie` / IRON / `FLM_Xclbin` 中设计新算子、切分 Tile 空间阵列、核算 L1/L2 内存与 Bank 分布、编写 3D/4D DMA 数据流、分析三级 Roofline 瓶颈或优化 AIE2P C++ 向量/矩阵微核。
- **不适用**：
  - 仅需编译 `FLM_DLL` / `FLM_Xclbin`、排查 RTP 锁漂移或提交上游 PR → 改用 `flm-devkit-workflow`。
  - 推理运行期出现 Hang / ERT 错误 / 输出乱码 / DPM 限频掉速 → 改用 `flm-npu-debugging-and-profiling`。
  - 针对 GPU（CUDA / HIP / Triton）的算子设计或宏观模型 FLOPs 估算 → 改用 `model-compute-simulation` 或对应 GPU 技能。

## 核心工作流

按以下 5 步自顶向下完成算子设计或性能改造，禁止跳过算账直接盲写 C++ 循环：

### 1. 先画三级 Roofline，确定融合与落盘边界

**切忌把不同算子的 Roofline 拐点混为一谈**（XDNA 2 拐点取决于有效算力屋顶与 DMA 带宽之比）：

- **纯矩阵乘（GEMM）硬件峰值拐点**（频率无关，因算力与片上 DMA 均随 HCLK 线性缩放）：
  - `INT8` / `BFP16`（`512 MAC/clk = 1024 Ops/clk/核`）：**`CompTile L1 = 64.0`**、**`MemTile L2 = 85.3`**、**`Shim = 256.0 Ops/B`**（若对标 1.8 GHz 58.98 TOPS 与实测 ~50 GB/s LPDDR5X，主存拐点高达 **~1,180 Ops/B**）。
  - `INT8 × INT4`（`1024 MAC/clk`）：L1 / L2 / Shim 拐点翻倍至 **`128.0 / 170.7 / 512.0 Ops/B`**。
- **FlashAttention 融合核有效拐点**（Wang et al., arXiv:2609.21264 §5.2）：因 Softmax 占约 57% 指令，有效屋顶降至 **`202 FLOP/clk/核`**（8.4 TFLOP/s @ 1.3 GHz），按每通道 8 B/拍换算，拐点为 **`L1 = 12.6`、`L2 = 16.8`、`Shim = 50.5 FLOP/B`**。论文按 4 B/拍计算，原文写的是 `25.2 / 33.7 / 101.0`，引用时要换算。

XDNA 2 每条 DMA 通道按 8 B/拍计算，XDNA 1 为 4 B/拍，依据见[架构规则](references/aie2p-architecture-rules.md)第 3 节。8 列各用一条 Shim 读通道在 1.8 GHz 下合计 115 GB/s，已超过约 50 GB/s 的 DDR 有效带宽，所以大矩阵的瓶颈通常在 DDR，多开 Shim 通道没有用。

先按具体工作负载调用确定性脚本核算三级算术强度（OI）：

```bash
# 纯 BFP16/INT8 GEMM 算子（默认 workload=gemm-bfp16，L1/L2/Shim 拐点 64/85.3/256）
python3 <skill-dir>/scripts/xdna2_budget_calc.py roofline \
  --workload gemm-bfp16 --flops 134217728 --bytes-l1 524288 --bytes-l2 1048576 --bytes-ddr 262144 \
  --hclk 1800 --ddr-bw-gbs 50

# FlashAttention 等含大量非线性指令的融合算子（按 202 FLOP/clk/核 有效屋顶评估）
python3 <skill-dir>/scripts/xdna2_budget_calc.py roofline \
  --workload flashattention --flops 134217728 --bytes-l1 2097152 --bytes-l2 4194304 --bytes-ddr 1048576
```

- 若中间张量回写 MemTile 导致 $\text{OI}_{\text{L2}}$ 低于该工作负载的 L2 拐点，必须考虑在 Compute Tile L1 内融合，或通过 **512-bit Cascade 专线** 跨核传递累加器，避免中间结果落回 L2。
- 面向整芯 GEMM 类算子，不要把“单核最高效率小分块”直接铺满 32 核；应放大 $(m_{\text{ct}}, n_{\text{ct}})$ 提高数据复用率，使整芯计算时间与访存时间逼近平衡点（$T_{\text{comp}} \approx T_{\text{mem}}$）。

### 2. 确定 6×8 空间映射与片上互联方案

按算子数据复用特征选择最合适的片上互联，避免硬塞过多逻辑到单一通道（详见 [references/aie2p-architecture-rules.md](references/aie2p-architecture-rules.md)）：

- **1→N 广播（Circuit-Switched）**：高复用张量（如 GEMM 的 $A$ 行广播 1→8、$B$ 列广播 1→4）优先走无包头电路交换广播。
- **多阶段复用（Packet-Switched）**：单颗 `.xclbin` 需串行复用同一组计算核（如 Decode 整层中 QKV/O/MLP 复用投影核）时，通过 5-bit `pkt_id` 包头动态路由；注意 **MemTile 没有东西向 Stream Switch**，跨列数据流只能在 Compute Tile 或 ShimTile 走 4 进 4 出东西通道，连线声明遵循**长跨列连接优先**。
- **零 DMA 邻核直访**：AIE2/AIE2P **没有 AIE1 的奇偶行棋盘翻转**；每颗 Compute Tile `(col, row)` 固定可直访 **自身 East(`0x70000`) + 西邻(`0x50000`) + 北邻(`0x60000`) + 南邻(`0x40000`, Row 2 除外)** 共最高 256 KiB（不能直访东邻 `(col+1, row)`）。相邻 MemTile 可通过前 4 路 DMA 通道跨列借容（偶数列溢流借奇数列 L2）。
- **512-bit Cascade 级联**：跨核大 $K$ 归约或在线 Softmax 统计量合并优先走 Cascade，不占 L1 与 DMA。

### 3. 精确核算 L1（≤ 63 KiB）与 MemTile（≤ 512 KiB）硬预算

调用预算脚本验证每一个缓冲区尺寸（支持 `bfp16ebs8=1.125`、`q4_1=0.625`、`int4=0.5` 等分数位宽类型，严禁心算拍脑袋）：

```bash
# 核验 GEMM 单核 L1 预算（支持 int8/bfp16ebs8/bf16/q4_1/int4 或任意浮点字节数）
python3 <skill-dir>/scripts/xdna2_budget_calc.py l1-gemm \
  --m 144 --k 72 --n 144 --ty-a int8 --ty-b int8 --ty-c int8 --buf-a 2 --buf-b 2 --buf-c 1

# 核验 MemTile K/V 分块双缓冲是否超出 512 KiB L2
python3 <skill-dir>/scripts/xdna2_budget_calc.py l2-kv \
  --lk-mt 64 --head-dim 512 --kv-heads 1 --dtype-bytes bf16 --pingpong
```

核验必须同时满足以下硬件红线：

- **L1 空间与 4-Bank 防冲突**：扣去栈与 RTP 后单核可用约 **63 KiB**，逻辑分 4 个 16 KiB Bank（物理 8×8 KiB 交织支撑 **双 512-bit Load + 单 512-bit Store**）；同拍并发的 `Load 0 / Load 1 / Store / DMA` 须分配在不同 Bank（优先启用 `bank-aware` 分配，消除 15%–30% 隐性 Stall）。
- **MemTile BD 奇偶分区**：偶数通道（`0, 2, 4`）仅可用 `BD 0..23`，奇数通道（`1, 3, 5`）仅可用 `BD 24..47`；邻接跨列访问仅限前 4 通道。
- **16 KiB 指令空间（PM）**：禁止对大循环盲目 `#pragma unroll` 撑爆单核 16 KiB `.text`。

### 4. 设计 3D/4D DMA 在途重排与 6-bit 硬件锁流水

- **零 CPU 预处理重排**：利用 **Shim (3D) → MemTile S2MM (3D) → MemTile MM2S (4D) → Core S2MM (3D)** 在搬运途中将主存行/列主序直接变换为 `aie::mmul` 所需的连续微块；Shim 侧抓长连续突发段（`k_mt` 为 `k_ct` 的整数倍）喂饱 LPDDR5X，细粒度竖切留给 MemTile 4D。
- **超大维度防 BD 枯竭**：ShimTile 每列仅 16 个 BD；大矩阵采用 **15/16 BD 滚动复用**，监听输出完成令牌即原地重配回收。
- **6-bit 锁不变量**：Ping-Pong 双缓冲严格守住 `prod_lock + cons_lock + 占用槽数 ≡ 2`，接收端 S2MM 必须先于发送端挂起并开启 `issue_token`。

### 5. AIE2P 微核计算与数值精度核查

- **7-Way VLIW 软件流水（目标 `II = 1`）**：热循环内禁止不可预测标量分支（改用 `aie::select` / `aie::max` 向量掩码），显式加 `AIE_PREPARE_FOR_PIPELINING` 与循环下界提示。
- **原生矩阵形状与 BFP16 离群值**：核对 [references/aie2p-architecture-rules.md](references/aie2p-architecture-rules.md) 中的 `aie::mmul` 形状（`INT8` / `BFP16` 为 `8×8×8 = 512 MAC/clk`，`INT8×INT4` 为 `4×16×16 = 1024 MAC/clk`；注意纯 `BF16` 未启用 BFP16 仿真宏时最高仅 `64 MAC/clk`（`8×1×8`）或 `32 MAC/clk`（`8×8×4` 8 拍模拟），比 `bfp16ebs8` 慢 8×–16×；`INT16×INT8` 为 `256 MAC/clk` 而反过来 `INT8×INT16` 减半为 `128 MAC/clk`）；启用 BFP16 仿真宏前须评估 8 元素共享指数块的离群值串扰风险。
- **W4 在途反量化范式**：避免走昂贵的 `int → float` 累加器转换链，优先采用权重双平面列主序打包 + BF16 高字节 `0x43` 位拼装（`0x4300 | q ≡ 128 + q`）+ 组循环外一次性 `aie::msc` 扣除 `128·d` 偏置。

## 交付前核对

- [ ] 已给出三级 Roofline 算术强度判断与融合决策依据
- [ ] 已用 `scripts/xdna2_budget_calc.py` 校验 L1（≤ 63 KiB）与 MemTile（≤ 512 KiB）预算
- [ ] 已明确 6×8 空间分配、DMA 3D/4D 维度与硬件锁初始值/不变量
- [ ] 已核查 4-Bank 冲突风险、16 KiB PM 上限与数值精度边界（BFP16 离群值 / FP32 累加）
- [ ] 与用户沟通使用简体中文；写入开源内核源码的注释与标识符使用规范英文

> **基线校准原则（具体问题具体分析）**：本技能中的硬件规格、Roofline 拐点与预算脚本均以 XDNA 2（`aie2p` / `npu2`）典型配置作为分析基线，**仅供设计起点参考，禁止机械套用**。面对不同芯片变体（如 4 列 Krackan Point、8 列 Strix Point/Halo 或后续新代 NPU）、不同 `mlir-aie` / Peano 工具链版本或具体算子形态时，须以当前环境的 `AIETargetModel`、`aie_api` 头文件、实际编译汇编与实机测量数据为最终依据，具体问题具体分析。

