# fastflowlm — L3c FastFlowLM / XDNA2 NPU 专项

本层面向开源 `FastFlowLM`（含 `flm-dev-kit/`：C++20 `FLM_DLL` 引擎、`FLM_Xclbin` AIE/IRON kernel、`FLM_Q4NX_Converter` 权重转换器）及 AMD XDNA 2（AIE2P）NPU 的通用研发、算子建模、交付预检与运行期排障工作流。

## 已收录技能

| 技能 | 简介 | 默认挂载 |
| --- | --- | --- |
| [xdna2-kernel-design](xdna2-kernel-design/SKILL.md) | 通用 XDNA 2 (AIE2P) 空间数据流算子设计与建模：三级 Roofline 预判、6×8 映射、63 KiB L1 / 512 KiB MemTile 预算计算脚本与 3D/4D DMA / VLIW 调优 | 全局 |
| [flm-devkit-workflow](flm-devkit-workflow/SKILL.md) | 通用 `FastFlowLM` / `flm-dev-kit` 开发构建、静默契约静态预检脚本（符号标志、RTP 锁、ABI、XRT BO）与上游 CI Swap Commit PR 交付流程 | 全局 |
| [flm-npu-debugging-and-profiling](flm-npu-debugging-and-profiling/SKILL.md) | 通用 XDNA 2 NPU 与 FastFlowLM 推理排障与性能剖析：Hang/ERT 异常、乱码/精度偏差、`xrt-smi` DPM 限频与 Decode 带宽利用率分析脚本 | 全局 |
