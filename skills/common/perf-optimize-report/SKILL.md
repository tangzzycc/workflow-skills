---
name: perf-optimize-report
description: >
  把当前会话中完成的一处或一系列性能优化反刍成图文并茂的中文复盘教程（performance optimization report / teaching tutorial），逐项讲清 Motivation、代码实现、实测收益与必要底层原理，并附零依赖 SVG 性能对比柱状图脚本。
  适用场景：刚完成 vLLM、ROCm RDNA、FastFlowLM / XDNA2 等性能优化，需要整理成自己可深度消化或团队分享的复盘教程。
  不适用场景：写提交给上游仓库的精简英文 PR 描述使用 vllm-pr-desc-generator；纯在线分析单份 trace 使用 llm-torch-profiler-analysis。
---

# 性能优化复盘教程生成

把当次会话中合作完成的性能优化，沉淀成一份**真正讲透“为什么慢、怎么改、快了多少、背后原理是什么”**的中文复盘教程。适用于 **vLLM、ROCm RDNA、FastFlowLM / XDNA2** 及通用 AI-Infra 优化。

以下命令中的 `<skill-dir>` 指本技能所在目录（例如 `~/.agents/skills/perf-optimize-report`）。

## 工作流

### 1. 解析范围与输出位置
- 明确要复盘的优化条目（如“优化 A/B/C”或“本次会话全部优化”）、目标模型/硬件/workload 及输出目录（若包含图片与数据脚本，建议单独建目录 `<out_dir>/<subject>_perf_optimization_<YYYYMMDD>/`，内含 `README.md`、`images/`、`data/`）。

### 2. 从磁盘二次核实全部事实（不凭对话记忆编造）
对每一项优化，回到代码与产物核实 4 类证据：
1. **瓶颈证据**：profiler trace、roofline / `rocprofv3` / NPU 监控输出、kernel 耗时占比与现象。
2. **代码实现**：分支与提交（`git log` / `git diff <base>..<head>`）、改动文件与关键函数、开关/环境变量、适用边界。
3. **实测收益**：基线 vs 优化后的真实 benchmark 日志/JSON、完整测试配置（硬件、软件版本、输入输出长度、batch/并发、warmup 与重复次数）及数据来源路径。
4. **死胡同记录**：尝试后放弃的方案、失败原因与教训。

任何查不到来源的数字，宁可标注“本次会话未测量”也绝不估算冒充实测。

### 3. 编写复盘教程
完整章节骨架、每项优化的“Motivation → 怎么做的 → 效果如何”模板及数据规范见 [tutorial-template.md](references/tutorial-template.md)：

- **开篇 TL;DR**：一张总览图（标出各优化在系统/模型中的位置）+ 一张汇总表 + 一张累计收益图。
- **按需补课的基础知识**：只写读懂后文必需的底层原理（如 RDNA3.5 Wave32/UMA、XDNA2 空间阵列/DMA、vLLM Graph/KV/Spec Decode 等），每小节结尾点明“这与本次优化的关系”。
- **逐项优化三段式（不可省略）**：
  1. **Motivation**：现象 + 根因（尽量给数量级/Roofline 估算并标明“估算”）+ 理论收益空间。
  2. **怎么做的**：一句话思路 + Before/After 结构或时间线对比图 + 关键代码片段与逐行“为何这样写”解释 + 正确性验证与适用条件。
  3. **效果如何**：同口径基线对比表 + 柱状图 + 实测与理论估算的差异解读。
- **配图工具**：
  - **实测性能对比柱状图**：编写 JSON spec 并用内置零依赖脚本生成带相对基线百分比标注的 SVG：
    ```bash
    python3 <skill-dir>/scripts/plot_perf.py <spec.json> <out_dir>/images/<name>.svg
    ```
    保留 `<spec.json>` 在 `data/` 中方便复现重绘。
  - **机制 / 总览 / Before-After / 时间线示意图（禁用 Mermaid）**：一律联动 [sketch-svg](../../writing/sketch-svg/SKILL.md) 绘制可编辑手绘 SVG（参考其内置的 `layered-system-arch.svg`、`before-after-comparison.svg`、`pipeline-lock-timeline.svg` 原型）。
- **结尾自测**：附 3–5 道思考题（答案放 `<details>` 折叠块），帮助复盘内化。

## 交付前核对

- [ ] 每个实测数字均附配置条件与来源，理论估算明确标注`（估算）`
- [ ] 每项优化都具备 Motivation、实现、对比收益三部分
- [ ] `plot_perf.py` 生成的 SVG 相对路径正确且无多余空白/报错
- [ ] 所有文件路径与复现命令在当前工作区真实有效
