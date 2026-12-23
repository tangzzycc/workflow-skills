# AMD XDNA 2 (AIE2P / npu2) 硬件硬约束速查

以下规格核对自 `mlir-aie` `AIETargetModel`（`AIEDevice.npu2`）、`aie_api/detail/aie2p/`、Peano `clang++ --target=aie2p` 汇编、`amdxdna` 内核驱动（`npu4_regs.c`）与公开论文（Taka et al., 2025; Wang et al., 2026），面向通用 XDNA 2 算子设计。

## 1. 阵列拓扑与逐 Tile 硬资源

典型 8 列 Strix Point / Strix Halo（`6×8` 拓扑，全列对称含 ShimTile；4 列 Krackan Point 等变体按列数等比缩放）：

| Tile 类型 | 位置 | 本地 SRAM | Bank 划分 | DMA 通道 | BD 数量与分区 | 6-bit 锁 | 寻址维数 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Compute Tile** | Rows 2–5（4/列） | 64 KiB L1（~63 KiB 可用）+ 16 KiB PM | 4×16 KiB 逻辑（物理 8×8 KiB） | 2 S2MM + 2 MM2S | 16 BD | 16（`0..63`） | **3D** |
| **MemTile** | Row 1（1/列） | 512 KiB L2（8 列共 4 MiB） | 8×64 KiB | 6 S2MM + 6 MM2S | **48 BD**（偶通道 `0..23`，奇通道 `24..47`） | 64（`0..63`） | **4D** |
| **ShimTile** | Row 0（1/列） | 无数据 SRAM（直连系统 UMA） | — | 2 S2MM + 2 MM2S | 16 BD | 16（`0..63`） | **3D** |

### 关键微架构与互联硬约束

- **Compute Tile 访存位宽（较 AIE2 翻倍）**：单拍支持 **2 × 512-bit Load（`vlda` / `vldb`）+ 1 × 512-bit Store（`vst`）**，配 512-bit 向量寄存器（可拼 1024-bit）与 **2048-bit 累加器**（64×FP32）。
- **Compute Tile 邻核直访窗口（零 DMA，最高 256 KiB）**：
  - AIE2 / AIE2P **已取消 AIE1 的奇偶行棋盘镜像翻转**（核对自 `AIETargetModel.h:446` 与 `AIETargetModel.cpp:356–415`）。
  - 任意 Compute Tile `(col, row)` 的 4 个 64 KiB 映射基址固定为：
    - **`East = 0x70000`**：**自身（Self）**本地 64 KiB L1（核心的本地存储体固定位于其东侧）
    - **`West = 0x50000`**：西邻 `(col - 1, row)`（`col > 0`）
    - **`North = 0x60000`**：北邻 `(col, row + 1)`（`row < 5`）
    - **`South = 0x40000`**：南邻 `(col, row - 1)`（仅 `row > 2`；Row 2 不可直访 Row 1 MemTile）
  - 注意：**`(col, row)` 不能指针直访东邻 `(col + 1, row)`**；需反过来由 `(col + 1, row)` 通过自身 `West (0x50000)` 读取 `(col, row)`。
- **MemTile 邻接借容与流开关限制**：
  - 跨列访问相邻 MemTile（西/自/东，逻辑视图最高 1.5 MiB）仅开放前 **4 路 DMA 通道**（`getMaxChannelNumForAdjacentMemTile = 4`）。
  - **MemTile 没有东西向 Stream Switch 端口**（仅 `North 4in/6out`、`South 6in/4out`、`DMA 6in/6out`）；跨列流路由必须在 Compute Tile 或 ShimTile 侧走东西通道。
- **Stream Switch 端口（32-bit 位宽，`AIETargetModel.cpp` 实核）**：
  - **Compute Tile**：`DMA 2in/2out`、`Core 1in/1out`、`FIFO 1in/1out`、`North 4in/6out`、`South 6in/4out`、`East/West 4in/4out`。
  - **ShimTile**：`FIFO 1in/1out`、`North 4in/6out`、`South(NoC/ShimMux) 8in/6out`、`East/West 4in/4out`。
- **Cascade 级联总线**：**512-bit/clk**（16×FP32/拍），直连累加器，绕开 L1、DMA 与 Stream Switch。

## 2. AIE2P 单核计算原语（`aie::mmul`）与峰值公式

- **峰值 TOPS 公式**（`amdxdna` `npu4_regs.c` 宏 `NPU4_DPM_TOPS`，驱动使用整除截断）：
  $$\text{TOPS} = \frac{4096 \times N_{\text{col}} \times f_{\text{HCLK}}\;(\text{MHz})}{10^6}$$
  其中 $4096 = 4\;\text{核/列} \times 512\;\text{MAC/clk} \times 2\;\text{Ops/MAC}$。
- **8 列 Strix `npu4_dpm_clk_table` 全 8 档（`DPM 0..7`）**：
  - `DPM 0`: `npuclk=396 / hclk=792 MHz` → 25.95（驱动报 `25`）TOPS
  - `DPM 1`: `npuclk=600 / hclk=1056 MHz` → 34.60（驱动报 `34`）TOPS
  - `DPM 2`: `npuclk=792 / hclk=1152 MHz` → 37.75（驱动报 `37`）TOPS
  - `DPM 3 / DPM 4`: `npuclk=975 / hclk=1267 MHz` → 41.52（驱动报 `41`）TOPS
  - `DPM 5`: `npuclk=1056 / hclk=1408 MHz` → 46.14（驱动报 `46`）TOPS
  - `DPM 6`: `npuclk=1152 / hclk=1584 MHz` → 51.90（驱动报 `51`）TOPS
  - `DPM 7`: `npuclk=1267 / hclk=1800 MHz` → 58.98（驱动报 `58`）TOPS

| 操作数精度（$A \times B$） | 累加器 | 指令形状 $M \times K \times N$ | 实际单拍 MAC | 备注（核对自 `aie_api/detail/aie2p/`） |
| :--- | :--- | :---: | :---: | :--- |
| `INT8 × INT8` | `acc32` | `8 × 8 × 8` | **512** | 主力整数矩阵乘（`mac_8x8_8x8_conf`） |
| `INT8 × INT4` | `acc32` | `4 × 16 × 16` | **1,024** | W4A8 推理主力（`mac_4x16_16x16_conf`） |
| `BFP16 × BFP16`（`bfp16ebs8`） | `accfloat` | `8 × 8 × 8` | **512** | 8 元素共享 1B 指数（`1.125 B/elem`）；注意离群值串扰 |
| `BF16 × BF16`（开 BFP16 仿真宏） | `accfloat` | `8 × 8 × 8` / `4 × 8 × 8` | **512**（含转码开销） | 需 `-DAIE_API_EMULATE_BFLOAT16_MMUL_WITH_BFP16`，在途转 `v64bfp16ebs8` |
| `BF16 × BF16`（纯原生无宏） | `accfloat` | `8 × 1 × 8` / `8 × 8 × 4` | **64** / **32** | AIE2P 无原生矩阵 BF16 MAC：`8×1×8` 走 `mac_elem_64`（64 MAC/拍），`8×8×4` 拆 8 条 `mac_elem_32`（32 MAC/拍） |
| `INT8 × INT8`（2:4 稀疏） | `acc32` | `8 × 16 × 8` | **1,024** | 需 50% 结构化稀疏（`mac_8x16_16x8T_conf`） |
| `INT16 × INT8` | `acc64` / `acc32` | `4 × 8 × 8` / `8 × 4 × 8` | **256** | **16-bit 须放左操作数 A** |
| `INT8 × INT16` | `acc32` | `8 × 2 × 8` / `4 × 4 × 8` | **128** | A 会解包 `int8→int16`，吞吐仅为 `INT16×INT8` 的一半！ |
| `INT16 × INT16` | `acc32` / `acc64` | `4 × 4 × 8` / `8 × 2 × 8` | **128** | 2:4 稀疏 `4 × 8 × 8` 可达 256 MAC/拍 |

- **非线性硬件指令（NLF）**：
  - **16-lane 向量 NLF**（`aie2p_nlf_vector.h`）：原生硬件 **`exp2(v16accfloat → v16bfloat16)`** 与 **`tanh(v16accfloat → v16bfloat16)`**，Softmax / GELU 可大幅削减指令数（64×64 Attention 分块指令数相比 XDNA 1 降约 68%）。
  - **标量 FP32 NLF**（`aie2p_nlf.h`）：原生 `_sqrtf`、`invsqrt`、`inv`。

## 3. 三级 Roofline 拐点：务必区分“纯 GEMM 硬件峰值”与“融合核有效屋顶”

XDNA 2 每条 DMA 通道单方向按 **8 B/拍**计算，XDNA 1 为 4 B/拍。依据：

- mlir-aie 编程指南在 npu2 上追踪到 [2 KiB 约用 256 拍传完](https://github.com/Xilinx/mlir-aie/blob/a6271fef6c0d848b4dac4a1055ededcf7fbd1f88/programming_guide/section-4/section-4c/README.md?plain=1#L376-L380)。
- HRX 的[硬件参考](https://github.com/ROCm/hrx-system/blob/ca2bea57ff07ab64cc8ec3b6ce21e08dd39e349b/docs/reference/amd/xdna/interconnects.md?plain=1#L13-L18)引用 AM027：AIE-ML v2 流交换每拍 64 位，上一代为 32 位。
- MemTile 与 ShimTile 的 8 B/拍由同一套流交换推断，没有找到单独的测量。

8 列满配每拍带宽为 `CompTile L1 = 32×2×8 = 512 B`、`MemTile L2 = 8×6×8 = 384 B`、`Shim = 8×2×8 = 128 B`，@1.8 GHz 对应 `922 / 691 / 230 GB/s`。DDR 有效带宽约 `45–55 GB/s`，远低于 Shim 上限。检查单核分块时，一块输入的传输拍数是“字节数 / 8”，不应超过计算拍数。

| 工作负载 / 屋顶模型 | 单核有效算力 | CompTile L1 拐点 | MemTile L2 拐点 | Shim 理论拐点 | 实测 DDR(~50 GB/s) 拐点 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **纯 GEMM（INT8 / BFP16 峰值）** | `1,024 Ops/clk` | **64.0 Ops/B** | **85.3 Ops/B** | **256.0 Ops/B** | **~1,180 Ops/B**（@1.8 GHz） |
| **纯 GEMM（INT8 × INT4 峰值）** | `2,048 Ops/clk` | **128.0 Ops/B** | **170.7 Ops/B** | **512.0 Ops/B** | **~2,359 Ops/B**（@1.8 GHz） |
| **FlashAttention 融合核（XDNA 2）** | `202 FLOP/clk` | **12.6 FLOP/B** | **16.8 FLOP/B** | **50.5 FLOP/B** | ~168 FLOP/B（@1.3 GHz, 8.4 TF/s） |
| **FlashAttention 融合核（XDNA 1 对比）** | `64.2 FLOP/clk` | 8.0 FLOP/B | 10.7 FLOP/B | 32.1 FLOP/B | ~21 FLOP/B（@1.0 GHz, 1.03 TF/s） |

> 关键说明：表中 FlashAttention 的 XDNA 2 拐点已换算为 8 B/拍，原文按 4 B/拍写作 `25.2 / 33.7 / 101.0 FLOP/B`，出自 Wang et al.（arXiv:2609.21264 §5.2）对融合 FlashAttention 核的指令计数屋顶（5304 条指令中约 3000 条为 Softmax，有效屋顶 202 FLOP/clk/核），**绝不能直接拿来判定纯 GEMM 是否已进入算力受限区**！

## 4. 高效编码范式与硬件锁寄存器

1. **VLIW 7 槽无乱序**：热循环保持无标量分支，配合 `AIE_PREPARE_FOR_PIPELINING` 实现 `II = 1`；避免 `basic-sequential` 将并发张量挤进同一 16 KiB 逻辑 L1 Bank（`0x0000 / 0x4000 / 0x8000 / 0xC000`）。
2. **输出单缓冲策略**：大 $K$ 归约下采用 `2·A + 2·B + 1·C ≤ 63 KiB`，牺牲 ~3% 末尾写回停顿换取更大 $(m_{\text{ct}}, n_{\text{ct}})$ 分块与更高 DDR 复用率。
3. **W4 位拼装在途反量化**：BF16 在 `[128, 256)` 区间 ULP 严格等于 1，用 `interleave_zip(nibble, 0x43, 1)` 将 4-bit 整数直接拼成 `bf16(128 + q)`，再在组循环外用一条 `aie::msc(min, scale, 128)` 零误差扣回偏置。
4. **本地锁值寄存器基址与 RTP 唤醒语义**（`AIETargetModel.cpp:765–780`）：
   - **Compute Tile**：`0x0001F000 + 0x10 * lock_id`（`lock_id ∈ 0..15`）
   - **MemTile**：`0x000C0000 + 0x10 * lock_id`（`lock_id ∈ 0..63`）
   - **ShimTile**：`0x00014000 + 0x10 * lock_id`（`lock_id ∈ 0..15`）
   - 注意：向该地址执行 `XAIE_IO_WRITE(1)` 是**直接将锁值覆写为 `1`**（而非原子 `release(+1)`），仅适用于主机确认消费核处于 `acquire(lock >= 1)` 阻塞等待（锁值为 `0`）时的 RTP 同步唤醒模式；务必在写完全部 L1 RTP 偏移后再写锁唤醒。
