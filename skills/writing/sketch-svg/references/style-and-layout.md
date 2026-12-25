# 视觉与布局约定

## 样例

六张样例用来参考构图、留白和文字密度。除矩阵分块外，源码都在 [figures.cjs](../assets/examples/figures.cjs)，可以直接改成自己的图。

| 图型 | 样例 | 可见字符 | 看什么 |
| --- | --- | --- | --- |
| 整网架构 | [whole-network.svg](../assets/examples/whole-network.svg) | 196 | 左侧 64 层真实层带，虚线放大一层；两条残差、KV Cache、掩码的接法 |
| 系统分层 | [system-architecture.svg](../assets/examples/system-architecture.svg) | 190 | 进程边界用虚线框，文件、队列、缓冲、阵列各有形状 |
| 时序与前后对照 | [lock-order-timeline.svg](../assets/examples/lock-order-timeline.svg) | 80 | 正确与错误两种次序上下对齐，错误结果用红色 |
| 内存与位布局 | [memory-layout.svg](../assets/examples/memory-layout.svg) | 181 | 上半按同一比例比大小，下半放大字段并标偏移 |
| 一次内核调用 | [kernel-flow.svg](../assets/examples/kernel-flow.svg) | 147 | 左边画任务怎样切，右边画一个 Program 从读到写；红读、蓝算、绿写 |
| 矩阵分块 | [matrix-tiling-math.svg](../assets/examples/matrix-tiling-math.svg) | 128 | 逻辑范围用虚线，紧凑上下标 |

## 用什么画什么

| 要表达 | 画法 | 组件 |
| --- | --- | --- |
| 层、头、token、帧、码本的数量 | 真实数量的等宽格子 | `cells`、`grid` |
| 参数、字节、时长的大小 | 按比例的长条，同一把尺 | `box`、`dim` |
| 升维与降维 | 梯形，上下边对应维度 | `trapV`、`trapH` |
| 填充、跳过、未写入 | 斜线格或空格 | `hatch`、`cell(..., null)` |
| 掩码与窗口 | 下三角、带状、块状网格 | `grid` |
| 并行、等待、延迟 | 对齐的时间泳道和空隙 | `box`、`line` |
| 整体与局部 | 层带旁用虚线放大一层 | `zoom`、`frame` |
| 二选一 | 菱形开关 | `sw` |
| 相加、逐元素乘、加权 | ⊕、⊙、⊗ | `op` 的 `+`、`.`、`x` |
| 音频与图像 | 波形、带 patch 的小图 | `wave`、`image` |
| 多份同样的东西 | 错开叠放 | `stack` |

几列文字的横向对比不适合画图。能找到可画的量就画量，否则用 Markdown 表格。

## 颜色语义

同一项目里一种颜色只表示一类对象。`kit.cjs` 的键和含义：

| 键 | 颜色 | 含义 | 深色填充 / 边框 | 浅底 / 文字 |
| --- | --- | --- | --- | --- |
| `full` | 蓝 | 全注意力、Q、主输入 | `#6584b0` / `#5878a3` | `#e3ecf7` / `#26466d` |
| `swa` | 青 | 滑窗注意力 | `#65a7b4` / `#4d8b94` | `#dff1f2` / `#1d565e` |
| `lin` | 绿 | 线性注意力、卷积、循环状态、K、缓存 | `#83a86c` / `#6a9156` | `#e5f2df` / `#2b5420` |
| `ffn` | 橙 | FFN、MoE、V、权重 | `#d99b6b` / `#c9824c` | `#fae8d7` / `#804114` |
| `pos` | 紫 | 位置、门控、路由、控制 | `#8872aa` / `#7b669c` | `#ede6f7` / `#4a356e` |
| `out` | 红 | 输出、当前选中、冲突或错误 | `#c95d65` / `#b7555d` | `#fbe6e7` / `#8d343b` |
| `norm` | 细黄条 | 归一化 | `#e9cf8a` / `#c9a957` | `#fff6df` / `#7a5c14` |
| `gray` | 灰 | 中性、冻结、填充 | `#aab3bb` / `#929da7` | `#f2f4f6` / `#4d565e` |

系统图没有注意力一类的对象时，可以重新分配含义，但同一篇里保持一致，并加图例。不要只靠颜色区分，标签也要能认出对象。正文色 `#343a40`，辅助文字 `#737b83`。

## 布局

- 主流向只选一个：从上到下或从左到右。对照的两部分共用坐标轴。
- 留白均匀，内容不挤在一侧。图例放底部一行。
- 箭头止于对象边缘，不穿框、不压字。线上的标签用 `tag`，它会先铺一块底色。
- 框内文字左右各留至少 4 px；两行标签的行距 18 px。
- 图放在解释它的段落旁边。一张图讲两件事、正文又分成两节时，拆成两张。

## 字号

显示字号 = SVG 内字号 × 实际显示宽度 / `viewBox` 宽度。宽 1000 的图在约 825 px 的正文栏里，14 显示为约 11.5 px，所以不要低于 12。窄屏允许点开原图，但页面不能横向溢出。

不用浏览器合成的粗体。层次靠位置、留白、颜色和有限的字号差。

## 手绘轮廓

Rough.js 推荐起点：`roughness: 0.60`、`bowing: 0.5`、`strokeWidth: 1.15`、`fillStyle: 'solid'`。外层大框线可降至 `1.0`；精细尺寸线、网格单元与短箭头可用 `roughness: 0.25–0.35`、`strokeWidth: 0.6–0.9`、`disableMultiStroke: true`。

很短的尺寸线和箭头端点要比大对象轮廓更稳定，留足内边距避免轻微抖动压到文字。

使用 `generator.toPaths()` 序列化 Rough.js 对象时，虚线属性不会自动进入 SVG，必须把 `drawable.options.strokeLineDash` 显式写成轮廓的 `stroke-dasharray`（填色路径不加虚线）；`sketch_svg.cjs` 已自动处理。

## 上下标排版

默认主字与上下标的实际 ink 间隔为 **0.35 native px**，上下标大小为主字 **0.66**；下标 baseline 为 `y + size × 0.20`，上标 baseline 为 `y − size × 0.35`。

上下标分别减去自身 glyph 左边界，使其左侧 ink 都对齐到 `baseInkRight + gap`。组合的居中/右对齐使用整个组合的 ink bounds，不能只对齐主字或按等宽 advance 估算。普通后缀与数学组合另外留约 `3.5` native px；不要靠前导空格，SVG 默认可能将其折叠。

这些参数适用于工具内的 Comic Shanns 版本。替换字体文件后必须重新生成字形度量。工具处理单个主字或短英文串与上下标，不解析任意 LaTeX；复杂公式按需要拆成明确对象，仍核查数学语义。
