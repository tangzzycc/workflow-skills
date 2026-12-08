# XDNA 2 NPU / FastFlowLM 通用排障决策树

面向任意模型与自定义算子的端到端运行期故障快速定位表（不绑定单一模型）。

## 1. Hang / Timeout / ERT 状态码异常

XRT 底层 ERT 状态：`1=NEW, 2=QUEUED, 3=RUNNING, 4=COMPLETED, 5=ERROR, 6=ABORT, 7=SUBMITTED, 8=TIMEOUT, 9=NORESPONSE, 10=SKERROR, 11=SKCRASHED`；任何非 `4` 状态均为异常。

| 症状特征 | 高概率根因 | 验证与修复动作 |
| :--- | :--- | :--- |
| 首次发射即 Timeout（状态 8） | 1) RTP 偏移与 `.xclbin` 不匹配，核读到 `L=0` 或错误分支；<br>2) 漏写 Compute Tile 锁值寄存器（`0x1F000 + 0x10*lock_id`，MemTile 为 `0xC0000`、ShimTile 为 `0x14000`；写 `1` 为直接覆写值而非原子 `+1`）；<br>3) S2MM BD 未开启 `issue_token` 或未先于发送端挂起 | 1) diff `rtp_addresses.txt` 与引擎 `*_sequence.{hpp,cpp}`；<br>2) 检查 `gen_*_seq` 末尾是否对所有等待锁写 1；<br>3) 核对接收 BD 与 `npu_dma_wait` 参数 |
| 运行若干步后随机挂死 | 1) 流生产/消费字节数不守恒，多出或少发 1 个 word 触发背压；<br>2) 15/16 Shim BD 滚动队列监听了错误的完成令牌；<br>3) 并发请求未经过单设备协调队列互斥 | 1) 核算每条流的 32-bit word 总量；<br>2) 确保监听最晚完成输出通道；<br>3) 核对取消请求是否在引擎彻底返回后才释放锁 |
| 配置期或首次配置即报错（状态 5/10） | MemTile BD 越界（偶通道绑 `24..47` 或奇通道绑 `0..23`）、跨列使用 `ch >= 4`、或超过 16 个 `.xclbin` 注册上限 | 对照 `AIETargetModel` 约束检查 BD 号、通道号与已注册 `.xclbin` 总数 |

## 2. 乱码 / 数值偏差 / 崩溃

| 症状特征 | 高概率根因 | 验证与修复动作 |
| :--- | :--- | :--- |
| Prefill 正常、第一步 Decode 段错误 | 修改 `causal_lm.hpp` 虚函数后未全量重编某引擎 `.so` | `readelf -sW <lib>.so \| grep _ZTV` 校验全部 `.so` 虚表大小一致 |
| 特定模型正常、另一模型乱码或崩溃 | 缺失 `-Wl,-Bsymbolic-functions` 导致 Linux ELF 符号劫持 | 检查所有 `FLM_DLL/detail/*/Makefile` 均携带该链接选项 |
| 输出局部全零或残留上一轮数据 | 1) 缺 `sync_to_device` / `sync_from_device` 或缺内存栅栏；<br>2) XRT 下依赖 `buffer.resize()` 清零；<br>3) XRT 下值拷贝 `buffer<T>` 导致原对象析构后悬垂 | 关键切片使用 `sync_*_exact()`；改用 `std::move`；显式清零新缓冲 |
| 高精度层误差大、换工具链后精度回退 | 1) BFP16 8 元素块内存在强离群值串扰；<br>2) 使用了未锁定版本的 Peano 编译 `.xclbin` | 核对 `FLM_Xclbin/README.md` 锁定版本；敏感层关闭 BFP16 仿真宏或做通道缩放 |
| 多模态图文多轮问答错位 | 前缀缓存跳过边界横切图像/音频 soft-token 区间或未校验媒体内容哈希 | 核对前缀复用逻辑：跳过点严禁横切媒体段，且必须校验媒体哈希 |

## 3. 性能掉速与异构切分自查清单

1. **先查硬件频点与电源模式**：用 `xrt-smi examine -r all` + `scripts/xrt_smi_profile.py` 核对 `Power Mode`、`Topology` 与列数（Linux XRT `xrt-smi examine` 不直接打印实时 HCLK；若停在 `default`/`powersaver` 或低 DPM 档，先用 `xrt-smi configure --pmode performance` 或 `turbo` 验证是否被能效墙限频）。
2. **再查物理带宽上限**：
   - Decode 逐 token 理论吞吐上限约受 $\text{TPS}_{\max} \approx \frac{\text{有效 DDR 带宽}}{\text{单步实际活跃权重 + KV 字节数}}$ 约束（MoE / Skip-KV 模型须按活跃读取量而非磁盘总权重估算）；
   - 若实测已达有效带宽的 75%–85% 以上，属于物理访存墙，应优先优化量化位宽、KV 共享/滑窗或投机解码。
3. **再查 Host–NPU 调度开销**：
   - 严禁在多层热循环中调用每步全量同步的 `safe_run()`；
   - 将多层打包进单一 `runlist` 串行提交，减少 ioctl 抖动；
   - 利用异步重叠隐藏 CPU 重建下轮 TXN（与重算子如 LM Head 并行）以及跨 `.xclbin` 切换（采样期间异步发射空序列预加载）。
4. **最后查片上执行效率**：确认 L1 使用 `bank-aware` 消除隐性 Bank Stall，确认 ShimTile 抓长连续段 `k_mt` 喂饱 LPDDR5X 突发长度。
