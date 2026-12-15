---
name: mkdocs-tech-note
description: >
  按统一技术笔记站点风格撰写与审校 MkDocs Material 深度技术笔记（模型架构解析、vLLM/ROCm/CUDA 特性剖析、AI Infra 原理文档），内置开篇整网架构海报、数学推导、提示框排版与全自动避坑审计。
  适用场景：新建或重构中文技术站点笔记（含 MathJax 公式、sketch-svg 可编辑矢量图与多子站导航接入）。
  不适用场景：纯单张绘图请直接用 `sketch-svg`；纯提示框局部润色请用 `mkdocs-admonitions`；上游英文 PR 描述或纯忠实翻译不要套用本模板。
---

# MkDocs Material 深度技术笔记写作与避坑规范

将 AI Infra、模型架构、推理引擎（vLLM / FastFlowLM）与 GPU/NPU 算子原理整理为结构统一、源码可追溯、零渲染瑕疵的中文 MkDocs Material 深度技术笔记。联动同层 [sketch-svg](../sketch-svg/SKILL.md) 与 [mkdocs-admonitions](../mkdocs-admonitions/SKILL.md)，彻底规避 MathJax、TOC、嵌套列表、SVG 字压线与本地路径泄漏等高频踩坑。

用户当前任务的明确要求优先于本技能默认模板；若为“忠实原文翻译”，仅使用本技能的渲染核查与链接校验，不擅自增删原文结构。

## 1. 笔记骨架与分类型写法

先按笔记类型选对主线，**不要把同一套模板生硬套到所有栏目**：

- **YAML Front Matter（全站通用）**：
  - `title` 简洁直白，写清核心模型/机制名，**不要**把具体 PR 编号或单款硬件使能尾巴塞进主标题，也**绝不在标题里写 `$...$` 公式**。
  - `description` 一句讲清核心架构亮点或机制主线（≤ 65 字，适配索引卡片摘要）。
  - `date` 用 `YYYY-MM-DD`（新笔记取实际日期或模型发布日；改旧文不擅自刷新）。
  - **`tags` 一律使用英文并去重**，保留技术名称惯用大小写（如 `vLLM`、`ROCm`、`KV Cache`、`Flow Matching`、`Profiling`、`Optimization`）。
- **两类笔记的差异化主线**：
  1. **Models 模型架构笔记（`docs/models/`）**：
     - 开篇依次放 `??? info "源码与配置依据"` → 短导入与 `!!! abstract` → **必配开篇竖版整网架构速查海报**（`1040 × 1260–1540` SVG，点击可看原图；审计时启用 `--require-poster`）→ 第 1 节给出核自官方 `config.json` 的规格对照表与参数闭合账本，再按模块拆解。
  2. **vLLM / ROCm / CUDA 系统与算子笔记（非 Models）**：
     - **不强求、也不推荐在开头放全篇大海报**（只有 `Models` 笔记才有开篇整网海报的硬要求）。
     - **以真实核心源码剖析为主线**：直接展示精简后的核心 C++ / HIP / Triton / Python 内核片段，逐层讲清数据结构、内存/LDS 排布、指令与位级变换、状态更新和设计取舍；**绝不写成“PR 收益汇总帖”**，实测收益仅作为机制剖析后的简短印证。
     - **克制使用表格**：优先用连贯段落与清晰的代码注释展开，去掉一切非必要的汇总表、参数清单表和指标对比表，仅在真正多维并行对照且段落难以表达时保留少量精炼表格。
     - **配图坚持“少字、重对象”**：用真实的矩阵切片、位域条、LDS Bank、Wave32 Lane 映射、归约树与箭头画清机制，不要把大段文字塞进方框充当图；详见 [海报与配图视觉规范](references/poster-and-svg-guide.md)。
- **通用严谨性要求**：
  - **专业术语保留英文**：GPU/NPU 架构与算子高频英文术语（如 `Tile`、`Compute Tile`、`MemTile`、`Shim Tile`、`Wave32`、`Warp`、`Lane`、`Workgroup`、`Sub-tile`、`Block`、`Slot`、`Stride`、`Ping-Pong`）直接保留英文，不要生硬直译成“瓦片”“波前”等拗口中文。
  - **公式与算例**：先交代符号、张量形状、轴与单位，再展开推导；关键参数量、显存占用、Bank 索引或压缩比算到闭合，不用“同理可得”略过。
  - **区分边界**：严格区分云端/端侧、Any-to-Text 理解与 Any-to-Any 双向语音生成、逻辑视图与物理存储、理论算力与硬件实测数据。
  - **参考来源**：只放已核实的公开 GitHub / Hugging Face 链接，不出现任何本地磁盘路径。

## 2. 写作与渲染铁律（高频踩坑红线）

写作前务必先记牢以下 8 条最容易静默翻车的铁律；完整原理与反例见 [高频踩坑与排错清单](references/pitfalls-and-checklists.md)：

1. **严禁出现本地路径**：正文与图注禁止出现 `~/`、个人主目录绝对路径、`本地 vLLM`、`本地源码` 或私有提交哈希；一律改用已核实的公开 GitHub / Hugging Face 链接，无法公开链接时省略路径。
2. **标题绝不写 `$...$` 公式**：MkDocs Material 提取右侧 TOC 目录时会剥离 `<span class="arithmatex">`，导致目录栏原样暴露 `\(...\)` 源码；标题统一改用清晰纯文本/Unicode（如 `1 + w`、`√H`、`O(1)`、`s = 12.0`）。
3. **MathJax v3 中 `\text{}` 内禁止写 `\_`**：MathJax v3 默认不加载 `textmacros`，`\text{LUT\_ONE}` 会原样画成带反斜杠的 `LUT\_ONE`；含下划线的正体标识符一律改用 **`\mathrm{LUT\_ONE}`**（全平台兼容）。
4. **嵌套子列表必须严格 4 空格缩进**：在 `1. / 2.` 有序列表下写 `-` 子项时，写 3 空格会被 Python-Markdown 压平成连续同级编号（3 条变 8 条），必须严格 4 空格。
5. **块级公式 `$$` 严禁缩进 2–3 格**：顶层段落用 0 缩进，提示框内用 4 缩进且前后留空行；不要用 `$$` 把单条列表项从中拦腰截断。
6. **提示框语法与节制**：用单数 `tip`（绝不写 `tips`）；框内表格、代码块、公式前后必须留空行并保持 4 空格缩进；全篇按语义混用 `??? info`、`!!! abstract / question / example / tip / warning / ??? note`，避免连续堆砌。
7. **SVG 禁用 Mermaid、禁用组合音标符、禁用裸 LaTeX**：
   - 全部机制图用 `sketch-svg` 生成可编辑矢量图，数学上下标用真实定位 `<g data-role="math-label">` 渲染（保留 `snake_case` API 原样），绝不在 SVG 里放 `U+0302` 等组合音标符（如 `x̂` 改为 `x'`）。
   - 大图必须建立**三层无溢出半粗体层级**（用 `paint-order="stroke fill"` 细描边而非浏览器合成粗体），且阶段副标题必须加不透明底色胶囊、阶段间箭头回缩至标题栏之外，做到 **0 字压线、0 箭头穿框**。
8. **同步导航与资源清理**：新增或移动笔记时同步更新站点配置文件（如 `subsites.yml` 与 `mkdocs.yml`）；临时绘图脚本与中间 JSON 留在临时目录，交付前清理干净，不留孤立 SVG。

## 3. 交付前必跑的自动化验收流

每次新建或修订笔记后，依次执行严格构建与本技能内置的一键全量审计脚本：

```bash
# 1. 严格模式构建（若目标站使用虚拟环境，请替换为对应 mkdocs 路径）
NO_MKDOCS_2_WARNING=1 mkdocs build --strict

# 2. 运行本技能的 Markdown + 构建后 HTML + SVG 几何零压线一站式审计
#    （仅 Models 模型架构笔记额外追加 --require-poster；vLLM/ROCm/CUDA 等源码剖析笔记不加该标志）
python3 <skill-dir>/scripts/audit_note.py \
  --md docs/<领域>/<笔记名>.md \
  --html site/<领域>/<笔记名>/index.html
```

`scripts/audit_note.py` 自动检查：英文 tag、标题无 `$`、无 3 格嵌套子列表、无 `\text{...\_...}`、无本地路径泄漏、HTML 中无未解析 `!!!`/`???`/`$$`/TOC 裸公式、无断链断图，以及全部引用 SVG 的 XML 合法性、组合音标符、裸 LaTeX、半粗体层级与绘制层序感知的**字压线几何相交检测**（若运行环境安装了 `fontTools`，同时启用精确字形覆盖校验）。

对于视觉与布局改动，有无头浏览器时在真实页面核对桌面与窄屏观感；无浏览器环境时在交付说明中如实注明“未做浏览器像素复核”。
