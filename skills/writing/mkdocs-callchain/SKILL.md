---
name: mkdocs-callchain
description: >
  维护笔记站的交互式调用链、框架计算流与单算子计算流页面（vLLM、vLLM-Omni、Kernels/AITER、FastFlowLM）：新增或替换场景、更新固定提交、改写节点文字（interactive call chain / framework and kernel compute flow page）。
  适用场景：用户说“给调用链加一个某某模型”“把某场景换成某某”“把这个算子怎么计算画出来”“看 shape 在框架里怎样变”。
  不适用场景：能点的模型整网结构图用 mkdocs-model-structure；普通 Markdown 笔记用 mkdocs-tech-note；静态 SVG 图用 sketch-svg。
---

# 交互式调用链页面

页面让读者跟着一个请求，从入口走到 GPU 或 NPU 内核，点开任何一步都能看到真实源码。用户当前任务的明确要求优先。

本技能针对已有这套页面的笔记仓库，以下路径都相对仓库根目录：

| 文件 | 作用 |
| --- | --- |
| `scripts/callchain/build.py` | 固定提交、场景列表、源码抽取与检查 |
| `scripts/callchain/<站点>/<场景>.yml` | 场景内容。站点为 `vllm`、`omni`、`kernels`、`flm` |
| `scripts/callchain/kernels/flows/<算子>.yml` | 单个算子的计算流，格式见同目录上一级的 `FLOW.md` |
| `scripts/callchain/vllm/flows/<名>.yml` | 框架计算流：张量在各阶段的形状、开关特性前后的差别。格式见 `scripts/callchain/MODELFLOW.md` |
| `docs/javascripts/modelflow.js`、`docs/stylesheets/modelflow.css` | 框架计算流的界面 |
| `docs/javascripts/kernelflow.js`、`docs/stylesheets/kernelflow.css` | 计算流的界面 |
| `scripts/callchain/<站点>/lanes.yml` | 泳道名称 |
| `docs/javascripts/callchain.js`、`docs/stylesheets/callchain.css` | 三个站点共用的界面 |
| `docs/vllm/callchain/index.md`、`docs/javascripts/callmap.js`、`docs/stylesheets/callmap.css` | 总览：一张思维导图，列出全部调用链和计算流，每项都是链接 |
| `docs/vllm/callchain/{vllm,kernels,omni}/`、`docs/fastflowlm/callchain/` | 四个站点的页面。前三个共用一个栏目 |
| 各站点目录下的 `data.js`、`flows.js`，以及 `docs/vllm/callchain/catalog.js` | 生成物，不手工编辑 |

## 先选形式

| 读者想知道 | 形式 | 样板 | 写法 |
| --- | --- | --- | --- |
| 请求走到哪个函数，为什么选它 | 调用链 | `vllm/generic.yml` | [调用链](references/call-chain.md) |
| 一批请求从调度到采样，张量怎样变，开特性后哪里不同 | 框架计算流 | `vllm/flows/pipeline.yml` | [计算流](references/compute-flow.md) |
| 一个算子怎样算，寄存器和 LDS 里有什么 | 单算子计算流 | `kernels/flows/gdn.yml` | [计算流](references/compute-flow.md) |
| 一个模型由哪些层组成，参数和计算花在哪里 | 不在这里 | — | [mkdocs-model-structure](../mkdocs-model-structure/SKILL.md) |

调用链和框架计算流是同一个场景的两面，在页面顶部切换，新算法两份一起交付。新增算子笔记时，配一份单算子计算流。

## 标准流程

1. **定范围。** 写下这一页要回答的一个问题，列出它和已有场景的不同。公共步骤引用已有节点，篇幅留给不同的地方。
2. **读源码。** 以固定提交为准，不凭函数名或旧笔记推断。
3. **做样板。** 新的形式或大改版先只做一份，在真实页面里截图给用户看。用户认可后再推广，不要一次铺开十几份再返工。
4. **推广。** 份数多时按主题分给子代理。每个子代理拿到：格式说明、样板、固定提交、文件边界、要看的截图、报告要求。总览、版本号、导航和全站构建由主代理统一做，避免互相覆盖。
5. **验收。** 见文末清单。检查脚本通过不等于画得好，每一份都要打开看。

## 加一个场景

1. **先查归属。** 在固定提交里找模型由哪个仓库直接运行。Qwen3-ASR 由 vLLM 主仓库运行，就放 vLLM 页；它在 vLLM-Omni 里只是组合模型的一个 Stage，不单独放一份。
2. **走一遍源码。** 从入口开始，记下每一步的文件、符号和关键行。弄清这个模型特别在哪里，把篇幅给这些步骤，通用步骤用 `ref` 引用已有节点。
3. **写 YAML**，加进 `build.py` 的场景列表，运行检查：

    ```bash
    python scripts/callchain/build.py --check omni/<场景>
    python scripts/callchain/build.py omni
    ```

4. **更新入口。** 改 `subsites.yml` 里的简介；界面或数据有变化时，递增各 `index.md` 里的版本号。
5. **看页面。** 严格构建后，用浏览器在 1440、1024、768 和 390 宽度各看一遍：标签不重叠、连线不压面板、没有横向溢出、每个节点都能点开。再照着图走一遍，确认没有哪条线看起来像是从别的卡片出发。

替换场景时删掉旧的 YAML，并搜索简介和笔记里是否还提到它。

## 总览

思维导图由 `build.py` 从 YAML 生成，不另外维护清单：新场景按 `group` 自动出现，数量也自动更新。

- 一份计算流里有几个模型或几种算法时，写 `entries`，每个都单独列出来。否则读者在总览里看不到它们。
- 链接能带选项，例如 `#qwen35/flow?model=2`。读者改了选项，地址栏会跟着变，复制出去打开的是同一张图。
- 移动页面时保留旧地址：总览会把旧的 `#场景` 链接转到新页面。

## 切换场景

场景列在站点自带的左侧栏里，和笔记的章节栏是同一个组件：电脑上平时收起，手机上在抽屉里。页面顶行只显示当前场景的名字，点它也能打开侧栏。

- 每个场景和计算流都写 `group`，它是侧栏里的分组标题；先用已有的分组，同组的在 `build.py` 里排在一起。
- 页面的 `index.md` 不要写 `hide: navigation`，否则侧栏不出现。
- 不再往顶行加场景按钮。顶行只放版本切换、筛选和搜索。

## 不要这样做

这些做法都被用户否定过，或者返工过：

- 把一个阶段压成一个节点，例如只写“调度”。读者想看的正是里面怎样决定。
- 只画一个请求。连续批处理、抢占、前缀缓存要有几个请求同时在场才看得出来。
- 公式没有先总览，直接从第一步讲起。
- 用文字框代替形状。节点里要有矩阵、槽位和位置，不是一段话。
- 场景按钮排在页面顶行。数量一多就放不下，所以放在左侧栏。
- 几种算法挤在一个场景里靠开关切换。每种算法单独一个场景，再加一份总览对照。
- 总览只列场景。一份计算流里有三个模型，就要列出三个入口。

## 验收

- [ ] `build.py --check` 是 0 个错误，全站 `mkdocs build --strict` 通过
- [ ] 重新生成了 `data.js`、`flows.js` 和总览的 `catalog.js`，新场景在总览里点得到
- [ ] 改过的脚本、样式和数据都递增了 `?v=` 版本号，几个页面共用的文件全部改到
- [ ] 每个节点都点开过，控制台没有报错；带选项的链接复制出去能打开同一张图
- [ ] 每个选项至少切过一次，图上确实有变化
- [ ] 1440、1024、768、390 宽度没有横向溢出，深色模式能看清
- [ ] 数字和笔记一致；不一致时查明哪边错，一起改
- [ ] 没核实的内容、只读过源码没有实测的内容，交付时写明

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 个别字粗细或字形不同 | 字体子集没收进新字。检查 `scripts/font_subset.py` 的收集范围；`mkdocs serve` 会缓存 hook，改脚本后要重启 |
| 小字发灰 | 字号改成整数像素 |
| 中文显示成等宽字体 | 只有代码标识符用等宽字体，中文走正文字体 |
| 一句话后半截不见了 | YAML 把 ` #` 后面当成注释，例如“PR #8654”。整句加引号，检查脚本会提示 |
| 检查报 `matches of ...` | `at` 的文字在函数里出现了多次或没有出现，换一段唯一的 |
| 更新提交后大量报错 | 函数改名或挪了位置。逐个重新核对含义，不要只改到不报错 |

核对源码时若发现已有笔记写错，一并改正并告诉用户。
