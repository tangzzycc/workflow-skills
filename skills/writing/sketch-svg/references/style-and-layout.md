# 视觉与布局约定

## 内置精选样例（按图型选用）

本技能自带 5 张从实战笔记中精选的代表性 SVG（均由 `sketch_svg.cjs` 生成、内嵌完整 WOFF2 字体、无边界溢出）。绘图前按目标图型挑最接近的 1 张参考配色、留白与密度，无需每次通读全部样例：

| 图型原型 | 内置样例 | 尺寸与字号范围 | 重点借鉴内容 |
| --- | --- | --- | --- |
| 矩阵分块与数学公式 | [matrix-tiling-math.svg](../assets/examples/matrix-tiling-math.svg) | `1000×620`，正文 14–20 px | 深色实底对象色系、`svg.math()` 紧凑上下标（`B_r`、`K_j^T`）、逻辑范围虚线 |
| 内存→寄存器多视图映射 | [memory-to-register-view.svg](../assets/examples/memory-to-register-view.svg) | `1000×450`，正文 14–20 px | 浅灰网格背景 + 深色局部高亮，用具体单 lane 例子展现“一份数据、两种视图” |
| 多层软件/系统架构 | [layered-system-arch.svg](../assets/examples/layered-system-arch.svg) | `1000×500`，正文 12.6–19 px | 浅底深字四色卡片体系，清晰表达模块层次、源码目录与跨层边界 |
| 前后/问题与优化双栏对比 | [before-after-comparison.svg](../assets/examples/before-after-comparison.svg) | `1000×435`，正文 12.5–18 px | 左右对照构图、红（冲突/瓶颈）与绿（化解/收益）语义色、网格槽位映射 |
| 复杂流水线 / 状态表 / 队列组合 | [pipeline-lock-timeline.svg](../assets/examples/pipeline-lock-timeline.svg) | `1000×510`，正文 13–18 px | 表格 + 双缓冲时间线 + 环形队列多分区协同，高信息密度仍保持清爽留白 |

## 字号以页面实际显示为准

换算：`显示字号 = SVG 内字号 × 实际显示宽度 / viewBox 宽度`。

以 `1000` 宽的画布显示为 `800 px` 为例：

- 标题：`18–20` native px（显示约 14.4–16 px，最多不超过 22 px）
- 常规正文与节点标签：`14–17` native px（显示约 11.2–13.6 px）
- 辅助标注与图注：`12.5–14` native px（显示约 10–11.2 px；尽量不低于 12 px）
- 单字母矩阵标识：可用 `20` native px

不要每个矩形都放一个大标题。图中所有字默认常规字重（Comic Shanns 内嵌版本为 Regular，不用浏览器合成粗体撑满小框）；层次主要靠位置、留白、颜色和有限字号差异。多行说明手动断行并留足行距，不依赖 SVG 自动换行。

缩到窄屏时允许读者点击原图查看细节，但须避免页面横向溢出。若在正常桌面栏宽字已过小，应删冗余文字、拆图或改通栏，不要只在 100% 原图缩放下验收。

## 手绘轮廓

Rough.js 推荐起点：`roughness: 0.60`、`bowing: 0.5`、`strokeWidth: 1.15`、`fillStyle: 'solid'`。外层大框线可降至 `1.0`；精细尺寸线、网格单元与短箭头可用 `roughness: 0.25–0.35`、`strokeWidth: 0.6–0.9`、`disableMultiStroke: true`。

很短的尺寸线和箭头端点要比大对象轮廓更稳定，留足内边距避免轻微抖动压到文字。

使用 `generator.toPaths()` 序列化 Rough.js 对象时，虚线属性不会自动进入 SVG，必须把 `drawable.options.strokeLineDash` 显式写成轮廓的 `stroke-dasharray`（填色路径不加虚线）；`sketch_svg.cjs` 已自动处理。

## 配色承担对象身份

不要给所有图机械套同一套颜色；根据信息密度和对象类型，在以下三套已验证配色中选择并保持整图语义一致：

### 1. 深色实底白字色系（适合矩阵块、Tensor 操作数与少量高亮节点）

参考样例：[matrix-tiling-math.svg](../assets/examples/matrix-tiling-math.svg)、[memory-to-register-view.svg](../assets/examples/memory-to-register-view.svg)。

| 对象语义 | 填充 | 边框 | 文字 |
| --- | --- | --- | --- |
| Q / 主输入（蓝） | `#6584b0` | `#5878a3` | `#ffffff` |
| K / 辅助输入（绿） | `#83a86c` | `#769c5f` | `#ffffff` |
| V / 权重或值（橙） | `#d99b6b` | `#c98b5c` | `#ffffff` |
| O / 输出结果（青） | `#65a7b4` | `#5899a5` | `#ffffff` |
| 当前高亮块 / 得分（红） | `#c95d65` | `#b7555d` | `#ffffff` |
| 当前输出 / 衍生视图（紫） | `#8872aa` | `#7b669c` | `#ffffff` |
| 逻辑范围虚线框 | 无填充 | `#d1b275` | `#737b83` |

### 2. 浅底深字卡片色系（适合系统架构分层、硬件模块、流水线泳道与高密度图）

参考样例：[layered-system-arch.svg](../assets/examples/layered-system-arch.svg)、[pipeline-lock-timeline.svg](../assets/examples/pipeline-lock-timeline.svg)。

| 层次 / 模块色 | 浅底填充 | 边框 | 标题/强调文字 |
| --- | --- | --- | --- |
| 蓝色（入口 / 计算 / 路径 A） | `#e3ecf7` | `#5878a3` | `#26466d` |
| 绿色（调度 / 缓存 / 路径 B） | `#e5f2df` | `#6a9156` | `#2b5420` |
| 橙色（执行 / 传输 / 阶段 C） | `#fae8d7` | `#c9824c` | `#804114` |
| 紫色（硬件 / 控制 / 状态 D） | `#ede6f7` | `#7b669c` | `#4a356e` |
| 青色（异构协同 / 辅助总线） | `#dff1f2` | `#4d8b94` | `#1d565e` |

### 3. 对比语义色与中性色（适合 Before/After、冲突 vs 化解、背景网格）

参考样例：[before-after-comparison.svg](../assets/examples/before-after-comparison.svg)。

| 语义角色 | 浅底填充 | 边框 | 文字 |
| --- | --- | --- | --- |
| 问题 / 冲突 / 瓶颈（红） | `#f5cfd2`（外框 `#fbeaea`） | `#c46c72` | `#9e444a` |
| 化解 / 正常 / 收益（绿） | `#d8ecd9`（外框 `#edf4ee`） | `#5f8a6b` | `#3a6349` |
| 中性网格 / 背景槽位 | `#f4f5f6`（或 `#f2f4f6`） | `#bcc3c9` | `#737b83` |
| 正文与辅助文字 | — | — | 主文 `#343a40` / 辅文 `#737b83` |

标签应能独立标识对象身份，避免只靠颜色区分。排线、网格只在需要表示数据结构、选中切片或未知值时加入。

## 上下标排版

默认主字与上下标的实际 ink 间隔为 **0.35 native px**，上下标大小为主字 **0.66**；下标 baseline 为 `y + size × 0.20`，上标 baseline 为 `y − size × 0.35`。

上下标分别减去自身 glyph 左边界，使其左侧 ink 都对齐到 `baseInkRight + gap`。组合的居中/右对齐使用整个组合的 ink bounds，不能只对齐主字或按等宽 advance 估算。普通后缀与数学组合另外留约 `3.5` native px；不要靠前导空格，SVG 默认可能将其折叠。

这些参数适用于工具内的 Comic Shanns 版本。替换字体文件后必须重新生成字形度量。工具处理单个主字或短英文串与上下标，不解析任意 LaTeX；复杂公式按需要拆成明确对象，仍核查数学语义。

