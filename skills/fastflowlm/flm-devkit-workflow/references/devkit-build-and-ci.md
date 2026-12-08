# FastFlowLM (`flm-dev-kit`) 通用构建与静默防踩坑手册

本参考汇总 `FastFlowLM` 开源仓中跨所有模型家族通用的架构约束与工程护栏（不绑定单一模型）。

## 1. 仓库分层与构建顺序

| 目录 / 产物 | 职责 | 典型构建命令 |
| :--- | :--- | :--- |
| `flm-dev-kit/FLM_DLL/detail/{q4nx,mha,gemm,dequant,lm_head}/` | 共享基础单元（优先级最高） | 必须先于任何模型引擎编译完成 |
| `flm-dev-kit/FLM_DLL/detail/<family>_npu/` | 模型家族 C++20 引擎库（`.so` / `.dll`） | `bash FLM_DLL/build_<model>.sh` 或 `make clean && make -j4` |
| `flm-dev-kit/FLM_Xclbin/<unit>/` | IRON 拓扑 + AIE2P C++ 内核 → `.xclbin` + `rtp_addresses.txt` | `source FLM_Xclbin/setup.sh && make bitstream [MODEL_TYPE=...]` |
| `flm-dev-kit/FLM_Q4NX_Converter/` | GGUF / safetensors → `model.q4nx` | `python convert.py -i <model> -o <out>` |
| `src/` | 产品主程序（CLI、HTTP Server、队列、缓存、AutoModel） | CMake 链接 `src/lib/{xrt,hrx}/` 并打包 `src/xclbins/` |

## 2. 六条最易“静默失效”的工程红线

1. **所有引擎 Makefile 必须携带 `-Wl,-Bsymbolic-functions`**
   - `flm` 会同时链接全部模型引擎 `.so`，而每个 `.so` 内部各编译了一份共享运行时（`npu_sequence`、`buffer`、`weight_desc_t` 等）。
   - 缺此标志会导致 Linux ELF 默认全局符号介入，把调用劫持到 `DT_NEEDED` 首个库的同名函数；只绑函数（而非全局 `-Bsymbolic`）则保留 `vtable` 与 `typeinfo` 全局唯一性，确保跨 `.so` `dynamic_cast` 正常。
2. **`causal_lm.hpp` 虚表必须全引擎锁步重编**
   - 主程序与各预编译 `.so` 通过 `causal_lm` 虚表作为 ABI；新增或修改虚函数会改变虚表长度，旧 `.so` 往往在链接与 Prefill 阶段无任何告警，直到 Decode 才段错误。
   - 校验方式：`readelf -sW <lib>.so | grep _ZTV` 核对所有引擎库虚表尺寸一致。
3. **XRT vs HRX 分支的 `buffer.hpp` 所有权分叉**
   - HRX 分支与 `FLM_Xclbin/host_common/buffer.hpp` 使用 `shared_ptr` 拷贝共享所有权且 `resize()` 自动清零。
   - 默认 XRT 分支（`FLM_DLL/include/buffer.hpp`）使用 `unique_ptr`，拷贝构造/赋值会将新对象置为 `is_owner_ = false`，原宿主析构后拷贝即成悬垂指针（Heap-UAF），且 `resize()` 不清零。
   - 铁律：转移拥有所有权的 `buffer<T>` 必须使用 `std::move()`，严禁依赖 XRT 下 `resize()` 后内容为零。
4. **RTP 地址锁契约（`rtp_addresses.txt` vs `rtp_addresses.lock.txt` vs `*_sequence.hpp`）**
   - 链接 `.xclbin` 后必须把生成的 `rtp_addresses.txt` 与 `FLM_Xclbin/rtp_addresses.lock.txt` 以及引擎源码硬编码偏移逐项比对。
   - 地址偏移哪怕 4 字节，引擎就会把运行参数写到错误位置，无错误码直接乱码或永久挂死。
5. **Peano vs Chess 与 BFP16 仿真宏**
   - 内核默认用 Peano（`ENABLE_CHESSCC ?= 0`）；切换 `ENABLE_CHESSCC=1`（Vitis Chess）前务必 `make clean_all`。
   - 确认目标内核 `common.mk` 是否定义 `-DAIE_API_EMULATE_BFLOAT16_MMUL_WITH_BFP16`，它直接影响数值精度。
   - 内核标量倒数平方根统一调用单元内 `flm_rsqrt()`，禁止手写位技巧近似。
6. **AVX-512 编译标志与可移植性**
   - 发行构建遵循 `FLM_DLL/flags.mk` 的标准 `FLM_MARCH`（含 AVX-512 集合），不要把 `-march=native` 编出的库提交或分发到低指令集机器。

## 3. 上游 CI 与 Swap Commit 交付流程

- **`devkit-static`**：秒级校验元数据（`engines.json`、`build_units.json`、`kernel_assignment.json`、`kernel_assignment.md`、`model_list.json`）、每个构建单元 `Makefile TARGET` 与 `CMakeLists.txt add_library` 同名对齐、全部 `FLM_DLL/detail/*/Makefile` 非注释行含 `-Wl,-Bsymbolic-functions`、新增 `flm-dev-kit/` 文件前 15 行版权声明与 RTP 锁联动。本地可直接运行 `python3 .github/script/ci/devkit_check.py --base origin/main --pending-ok`。
- **`devkit-engines` / `devkit-xclbins`**：跨 Linux/Windows、XRT/HRX 构建受影响引擎，并用 Peano 构建受影响 `.xclbin` 同时比对 `rtp_addresses.lock.txt`。
- **`devkit-stage` + NPU 实测**：在临时工作区覆盖产品包并实机跑冒烟与精度硬门禁。
- **Swap Commit**：严禁人工修改 `src/lib/` 或 `src/xclbins/`；确认 CI 通过且仅剩 `Dev-kit swap pending` 后，使用仓库 `devkit_swap.py fetch` 校验 SHA-256 拉取实测产物形成独立提交并推送。
