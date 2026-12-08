---
name: flm-devkit-workflow
description: >
  指导开源 FastFlowLM（含 flm-dev-kit：FLM_DLL、FLM_Xclbin、FLM_Q4NX_Converter 与 src/）的通用开发、增量构建、静默契约预检与上游 PR 交付工作流，涵盖 RTP 地址锁校验、-Wl,-Bsymbolic-functions、causal_lm ABI、XRT/HRX 差异与 CI Swap Commit 流程。
  适用场景：在 FastFlowLM 中新增模型/特性、重编引擎或 .xclbin、排查静默链接/ABI 风险或准备上游 PR。
  不适用场景：纯单算子 Roofline/L1 数学建模走 xdna2-kernel-design；运行期挂死/掉速/乱码排障走 flm-npu-debugging-and-profiling。
---

# FastFlowLM (`flm-dev-kit`) 开发、预检与上游交付工作流

面向开源 `FastFlowLM` 仓库中跨 `FLM_DLL`（C++20 引擎库）、`FLM_Xclbin`（IRON/AIE2P 算子）、`FLM_Q4NX_Converter`（权重转换）与 `src/`（产品服务层）的**通用研发与防踩坑交付流程**。

## 适用边界

- **适用**：
  - 在 `FastFlowLM` 中新增模型家族、修改已有引擎或 `.xclbin`、更新共享算子模块（`q4nx`/`mha`/`gemm`/`dequant`/`lm_head`）或改动 `causal_lm.hpp`。
  - 提交上游 PR 前做静态契约审计、同步元数据注册表与执行 CI 二进制交换（Swap Commit）。
- **不适用**：
  - 从零设计通用 XDNA 2 算子分块与三级 Roofline 建模 → 改用 `xdna2-kernel-design`。
  - 运行时推理挂死（Hang）、输出乱码或 DPM 限频性能排障 → 改用 `flm-npu-debugging-and-profiling`。

## 核心心智模型：三件套静默契约

`FastFlowLM` 运行一个模型必须同时满足三个独立产物的**静态契约对齐**：

1. **`model.q4nx`**（`FLM_Q4NX_Converter` 产出）：张量命名、量化类型、分组与块转置布局。
2. **`*.xclbin`**（`FLM_Xclbin` 产出）：48 颗 Tile 的内核二进制、流路由与每个命名 RTP 的 L1 字节偏移。
3. **`lib<family>_npu.so` / `<family>_npu.dll`**（`FLM_DLL` 产出）：`causal_lm` 虚表布局、动态 TXN 序列及硬编码的 RTP 偏移。

三者之间在运行期没有版本校验——任意一方失配都会表现为静默乱码、段错误或永久挂死。

## 标准工作流

### 1. 定位改动面与必同步元数据

先读取目标仓库根目录的 `CONTRIBUTING.md` 与 `flm-dev-kit/AGENTS.md`（若存在）核对最新约束，再按改动面同步全部声明文件（详见 [references/devkit-build-and-ci.md](references/devkit-build-and-ci.md)）：

- 改引擎（`FLM_DLL/detail/<engine>/`）：同步 `FLM_DLL/engines.json`、产品 `src/CMakeLists.txt`（如新增引擎）与 CI 变更映射表。
- 改算子（`FLM_Xclbin/<unit>/`）：同步 `FLM_Xclbin/build_units.json`、`kernel_assignment.json` / `.md` 与 `rtp_addresses.lock.txt`。
- 改模型目录：同步 `src/model_list.json`（及对应 `model_info.json`）。
- **严禁手改预编译二进制**：不要手工提交 `src/lib/{xrt,hrx}/` 或 `src/xclbins/` 下的产物，须通过上游 CI 实测后的 Swap Commit 合入。

### 2. 遵循正确构建顺序与工具链锁定

- **优先级依赖顺序**：`FLM_DLL` 中 `q4nx`、`mha`、`gemm`、`dequant`、`lm_head` 为优先单元，必须在任何模型引擎之前编译完成。
- **编译器版本锁定**：编译 `.xclbin` 前必须显式配置与 `FLM_Xclbin/README.md` / `toolchain.lock` 严格一致的 `MLIR_AIE_DIR` 与 `PEANO_INSTALL_DIR`（避免误用不匹配版本的 Peano 导致“编译通过但数值算错”）。
- **快速失败**：修改 AIE C++ 内核后先跑 `make kernel` 确认 16 KiB PM 与指令合法，再跑耗时的 `make bitstream`。

### 3. 提交前必跑静态契约预检脚本

在推送或发起 PR 前，优先运行目标 `FastFlowLM` 仓库自带的官方静态门禁（若存在），再运行本技能的补强预检脚本（覆盖 XRT `buffer<T>` 值拷贝、手搓 `rsqrt` 魔数与未提交工作区改动）：

```bash
# 1) 若目标仓库存在官方 CI 静态检查，优先运行
python3 /path/to/FastFlowLM/.github/script/ci/devkit_check.py --base origin/main --pending-ok

# 2) 运行本技能静态契约与代码反模式预检
python3 <skill-dir>/scripts/flm_devkit_precheck.py --repo /path/to/FastFlowLM --diff-base origin/main
```

本技能预检脚本会自动核查以下最易静默破坏的 6 类红线：

1. **符号防劫持标志**：检查全部 `FLM_DLL/detail/*/Makefile` 是否在**非注释行**包含 `-Wl,-Bsymbolic-functions`（防止多引擎 `.so` 共存时发生 Linux ELF 符号劫持，同时保留 `vtable` / `dynamic_cast` 全局唯一）。
2. **禁止手改预编译产物**：检测 `git diff` 是否直接改动了 `src/lib/` 或 `src/xclbins/`。
3. **`causal_lm.hpp` 虚表锁步告警**：若 diff 触及 `causal_lm.hpp`，提示必须全量重编全部引擎库并用 `readelf -sW <lib>.so | grep _ZTV` 校验所有引擎虚表大小一致；新增引擎时同时确认 `Makefile` 的 `TARGET` 与 `CMakeLists.txt` 的 `add_library` 同名。
4. **RTP 地址锁联动提示**：若 diff 触及 `FLM_Xclbin/` 或 `rtp_addresses.lock.txt`，核查是否同步检查对应引擎 `*_sequence.{hpp,cpp}` 中的硬编码 RTP 偏移。
5. **新增文件版权头核查**：检测 `flm-dev-kit/` 下新增源码/脚本/文档前 15 行是否包含版权或 SPDX 声明（对齐上游 `devkit-static` 门禁）。
6. **代码静默反模式与 JSON 语法**：扫描改动 C++ 文件中的 XRT `buffer<T>` 值拷贝可疑写法（XRT 分支拷贝构造会置 `is_owner_ = false`，原对象析构即悬垂），并校验 `engines.json` / `build_units.json` / `kernel_assignment.json` / `model_list.json` JSON 完整性。

### 4. 上游 CI 与二进制 Swap 闭环

1. 推送纯源码变更 PR，等待 `devkit-static`、`devkit-engines`、`devkit-xclbins`、`devkit-stage` 与实机 NPU 测试通过。
2. 当 CI 仅在 `Dev-kit swap pending` 处等待合入时，在干净检出且 `HEAD` 与已测提交完全一致的工作区执行仓库提供的 `devkit_swap.py fetch --run <id>`，逐文件核验 SHA-256 生成 Swap Commit 后推送。
3. 若合入前又改动了任何 dev-kit 源码，必须重新走完 CI 构建与新一轮 Swap。

## 输出与语言约定

- 与用户交流、风险分析与中文排雷说明使用**简体中文**，保留英文文件名、命令与符号名。
- 面向开源 `FastFlowLM` 上游仓库的代码注释、Commit Message、PR 描述与 Review 评论统一使用**英文**，并遵循仓库版权头要求。

> **基线校准原则（具体问题具体分析）**：本技能沉淀的目录契约、构建顺序与预检规则基于 `FastFlowLM` 主线通用结构整理，**仅供研发与防踩坑起点参考，禁止机械套用**。上游仓库持续演进，具体执行前务必优先核对目标分支实时的 `CONTRIBUTING.md`、`flm-dev-kit/AGENTS.md`、`.github/script/ci/devkit_check.py` 与 `FLM_Xclbin/README.md`，遇到差异一律以目标仓库当前源码与 CI 定义为准。

