---
name: flm-npu-debugging-and-profiling
description: >
  系统排查 AMD XDNA 2 NPU 与 FastFlowLM 推理中的运行期故障与性能瓶颈，涵盖 NPU 挂死/超时（Hang / ERT != 4）、输出乱码/精度异常、DPM 频率限频（如 34 vs 50/58 TOPS）掉速以及 CPU-NPU 异构切分与 UMA 内存剖析。
  适用场景：NPU 算子或大模型端到端执行卡死、吐乱码、吞吐远低于预期、需要解析 xrt-smi 频点或规划异构切分。
  不适用场景：纯单算子从零建模走 xdna2-kernel-design；构建与 PR 门禁走 flm-devkit-workflow；GPU PyTorch Chrome trace 分析走 llm-torch-profiler-analysis。
---

# XDNA 2 NPU 与 FastFlowLM 运行期排障与性能剖析

面向任意运行在 AMD XDNA 2（`amdxdna` / XRT / HRX）上的 `FastFlowLM` 模型或自定义 NPU 工作负载，提供**先定性症状、再按层次二分定位、最后量化验证**的通用排障与性能分析流程。

## 适用边界

- **适用**：
  - 推理或测试 host 发生 NPU Hang、Timeout、`runtime_wait` 报错（`ERT_CMD_STATE != 4`）。
  - 模型输出乱码、NaN、全零、Prefill 正常但 Decode 崩溃，或换精度/换工具链后精度回退。
  - 实测 TTFT / TPOT 显著低于硬件预期，需区分“DPM 限频 / 驱动往返开销 / 带宽受限 / 异构切分失衡”。
- **不适用**：
  - 从零设计新算子的 L1/L2 分块与三级 Roofline → 改用 `xdna2-kernel-design`。
  - 编译脚本、RTP 锁文件同步与上游 Swap Commit 提交流程 → 改用 `flm-devkit-workflow`。
  - GPU PyTorch Profiler trace 分析 → 改用 `llm-torch-profiler-analysis`。

## 排查总原则：禁止盲猜，先分流四大症状

拿到问题后，先收集最小可观测证据（报错状态码、`xrt-smi examine -r all` 完整输出、触发阶段 Prefill vs Decode、复现最小序列长度），再对照 [references/npu-triage-playbook.md](references/npu-triage-playbook.md) 进入对应分支：

### 分支 A：NPU Hang / Timeout / ERT 非 Completed 状态

`FastFlowLM` 的 `runtime_wait` 仅放行 `ERT_CMD_STATE_COMPLETED (4)`。遇到挂死或超时，按**从外到内**顺序二分排查：

1. **查完成令牌与接收端顺序**：确认 TXN 中所有回写主机的 S2MM BD 均在发送端放水前就位并开启 `issue_token = true`，且 `npu_dma_wait` 监听了正确的 BD 与通道。
2. **查 RTP 与硬件锁握手**：确认 TXN 先执行全部 `XAIE_IO_WRITE` 写入 L1 RTP 偏移，最后才向 **Compute Tile** 锁值寄存器 `0x0001F000 + 0x10 * lock_id` 写 `1` 唤醒核心（注意写该寄存器是直接覆写锁值为 `1`，且 MemTile 锁基址是 `0xC0000`、ShimTile 是 `0x14000`）；若任意 RTP 地址与 `.xclbin` 偏离 4 字节，核函数可能读到错误维度/循环次数导致流收发失配死锁。
3. **查 BD 奇偶与流计数守恒**：确认 MemTile 偶通道未越界使用 `BD 24..47`、奇通道未使用 `BD 0..23`；确认每个 `acquire` / `release` 对与上游发送字数严格相等。
4. **单步隔离**：临时开启单层同步或使用内核独立 `host` 测试程序，定位具体卡在哪一颗 Tile 或哪一阶段。

### 分支 B：输出乱码 / 数值错误 / Prefill 正常但 Decode 崩

1. **查三件套版本对齐**：核对 `model.q4nx`、`*.xclbin` 与引擎 `.so`/`.dll` 是否来自同一套契约（尤其核对 `causal_lm` vtable 大小：`readelf -sW <lib>.so | grep _ZTV`）。
2. **查缓存同步与 BO 所有权**：
   - 核查主机修改激活/RTP/Embedding 后是否调用了对应字节范围的 `sync_to_device`（及必要的 `seq_cst` 栅栏）；读取结果前是否调用 `sync_from_device`。
   - 核查 XRT 分支是否误对拥有所有权的 `buffer<T>` 做了值拷贝（导致 `is_owner_ = false` 悬垂）或依赖 `resize()` 自动清零。
3. **查多引擎符号与量化数值**：确认引擎 `.so` 编译含 `-Wl,-Bsymbolic-functions`；若涉及 BFP16 仿真宏或离群值敏感层，尝试关闭仿真宏或回退 CPU 参考实现做逐层对比。

### 分支 C：吞吐掉速 / 性能不及预期

先采集 `xrt-smi examine -r all`（注意不带 `-r all` 不会显示 `Power Mode` 与 `Total Columns`；Linux XRT `xrt-smi examine` 通常不直接打印实时 `HCLK`，需结合电源模式或内核/推理实测频点），并运行自带剖析脚本核验限频与 LPDDR5X 物理带宽上限：

```bash
# 解析 xrt-smi examine -r all 输出并结合单步活跃权重体积与实测 TPS 诊断
/opt/xilinx/xrt/bin/xrt-smi examine -r all > /tmp/xrt_smi.txt
python3 <skill-dir>/scripts/xrt_smi_profile.py \
  --xrt-smi-file /tmp/xrt_smi.txt --weights-gb 4.5 --measured-tps 11.2 --ddr-bw-gbs 50

# 或直接指定列数与实测 HCLK（MHz）
python3 <skill-dir>/scripts/xrt_smi_profile.py \
  --cols 8 --hclk 1056 --weights-gb 4.5 --measured-tps 11.2 --ddr-bw-gbs 50
```

按脚本输出逐层收窄瓶颈：

1. **硬件频率限流**：检查 `Power Mode` 是否停留在 `default` / `powersaver` 或低 DPM 档（如 8 列 DPM 1 `1056 MHz → 34 TOPS` 而非 DPM 5–7 `1408–1800 MHz → 46–58 TOPS`）；Linux 下可通过 `xrt-smi configure --pmode performance` 或 `turbo` 切换电源模式验证。
2. **调度与同步开销**：
   - 排查热路径是否误用了每步整块来回刷缓存的 `safe_run()`。
   - 排查 Decode 多层是否通过 `runlist` 批量背靠背提交（开启硬件抢占会退化为逐层同步）。
   - 排查跨 `.xclbin`（如 `layer.xclbin` ↔ `lm_head.xclbin`）切换与下一轮 TXN 重建是否做了异步重叠隐藏（如在等待 LM Head 期间重建下轮指令序列、采样期间用空序列提前预切回主层镜像）。
3. **访存与带宽墙**：若 Decode 有效活跃权重+KV 读带宽已接近平台实测 LPDDR5X 有效带宽（典型 ~45–55 GB/s），优化重点应转向权重/KV 压缩（量化、SWA/Skip-KV 共享）或投机解码，而非继续压榨单核计算指令（注意 MoE / Skip-KV 模型需按**单步实际激活读取量**而非磁盘总权重估算 `--weights-gb`）。

### 分支 D：CPU–NPU 异构分工与 UMA 内存预算

- **Prefill（大批量计算密集）**：重型投影、注意力与多模态编码放 NPU；轻量逐元素操作（Embedding、批量 RoPE/RMS、采样）可留 AVX-512 CPU 降低 NPU 镜像复杂度。
- **Decode（单 token 同步敏感）**：尽量把整层所有非线性与旁路操作闭环放入单颗 `.xclbin`，避免层内回传 CPU；单步只对实际改动的极小激活/嵌入切片做局部 `sync`。
- **多轮与长上下文**：优先结合前缀缓存（注意保护多模态媒体边界与共享头 Boundary 槽）和混合窗口/共享 KV 降低 UMA 占用。

## 交付前核对

- [ ] 明确区分“已实测/源码核实证据”与“待验证假设”，不凭直觉下定论
- [ ] 对掉速问题先用 `scripts/xrt_smi_profile.py` 排除 DPM 限频与主存带宽物理上限
- [ ] 给出的修复建议附带最小可复现验证命令（单核 host / 逐层对比 / 端到端 bench）
- [ ] 对外中文分析清晰精炼，涉及上游代码/Issue 的内容使用英文

> **基线校准原则（具体问题具体分析）**：本技能中的排查分支、DPM 频点表与 50 GB/s 等带宽默认阈值均属于 XDNA 2 常见平台的参考基线，**仅供定性分流参考，禁止机械套用**。不同机型内存带宽、固件/驱动版本（`amdxdna` / XRT / HRX）及模型稀疏度（如 MoE、Skip-KV）差异显著，排障与调优必须结合当前实机 `xrt-smi`、报错日志、最小复现实验与源码现场具体问题具体分析。

