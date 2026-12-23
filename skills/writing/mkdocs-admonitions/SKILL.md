---
name: mkdocs-admonitions
description: >
  为 MkDocs Material 笔记添加、优化和规范原生提示框（MkDocs Material admonition：`!!! note / tip / warning / example / question / info / abstract`）与折叠块（`???`），以清晰的信息层级美化排版。
  适用场景：新建笔记润色、重构长文视觉层次，或把密集成段的约定、推导、排错与踩坑提炼为可扫读的提示框。
  不适用场景：忠实翻译笔记默认保留原文结构；非 MkDocs Material 普通 Markdown 文档（如 GitHub README / PR 描述）不要使用 `!!!` 语法。
---

# MkDocs Material 提示框与排版美化

面向启用了原生扩展（`admonition`、`pymdownx.details`、`pymdownx.tabbed`、`pymdownx.arithmatex`）的 MkDocs Material 笔记站点，把笔记中不同性质的信息放进语义匹配的提示框，让正文保持主线，通俗解释和长推导按需展开。

用户当前任务的明确要求优先；忠实翻译笔记默认保留原文结构，仅在原文自带注记或用户要求美化时引入提示框。

## 默认用法：正文讲原理，折叠框放补充

正文要独立完整，读者跳过所有框仍能读懂。框只放三类内容，优先用默认收起的 `???`：

| 写法 | 放什么 | 数量 |
| --- | --- | --- |
| `??? tip "直观理解：……"` | 难点的通俗解释、类比、小数字例子及其示意图，紧跟在对应的正式内容之后 | 原理型笔记 4–8 个，工程型 1–4 个 |
| `??? note "推导：……"` | 有价值但较长的推导，正文只留结论和条件 | 每篇最多 2 个 |
| `??? example "展开：……"` | 逐项核算、少见分支、完整 IR 等查阅内容 | 按需 |

展开的 `!!!` 框只留给读者必须看到的内容：`!!! warning` 用于会静默算错或崩溃的陷阱，`!!! note` 用于贯穿全文的硬约定。全篇 0–3 个。

- 开头不放源码依据框和摘要框，直接写要解决的问题。源码版本用一句话写进导语。
- 主线上的定义、结论、真实尺寸的核算不放进框里。
- 标题写清解决什么困惑，例如 `"直观理解：为什么共享 K、V 后各头仍然不同"`，不留默认英文标题。
- 不连续堆放两个以上的框；并列清单用列表。
- 类型名是单数 `tip`，写成 `tips` 会丢失样式。
- 调整排版不改写技术事实，不删推导前提。

## 语法与嵌套铁律

Python-Markdown 对提示框的缩进与空行非常敏感，编写时必须遵守以下四条规则：

1. **前后留空行**：`!!! <type> "<标题>"` 之前和整个提示框结束之后，必须各有一个空行；切忌把 `!!!` 直接接在上一段句号后面。
2. **严格 4 空格缩进**：框内全部内容（段落、列表、公式、表格、代码块）统一缩进 4 个空格，标题行后留一个空行再写正文。
3. **框内块级元素前后留空行**：在提示框里嵌套表格（`| --- |`）、围栏代码块（`` ``` ``）或行间公式（`$$...$$`）时，元素前后都要保留空行并保持 4 空格缩进，否则 Markdown 解析器会退化为普通文本。
4. **反引号与代码注释**：标题中可以使用行内代码反引号（如 `` `retile` ``），代码块保持正确的语言标签（`python`、`mlir`、`asm`、`bash`）。

具体模板与示范写法见 [提示框示范样例](references/examples.md)。

## 渲染与交付检查

编辑完成后，用目标站点现有的严格模式构建站点，并检查生成的 HTML 中没有裸露语法或未解析的嵌套元素：

```bash
NO_MKDOCS_2_WARNING=1 .venv/bin/mkdocs build --strict
```

检查目标页面 HTML（将路径替换为本次修改的笔记生成路径）：

```bash
python3 - <<'EOF'
import pathlib, re

html = pathlib.Path("site/<目标笔记路径>/index.html").read_text(encoding="utf-8")
raw = re.findall(r"(?:!!!|\?\?\?)\s*\w+", html)
admons = re.findall(r'<div class="admonition ([^"]+)">\s*<p class="admonition-title">(.*?)</p>', html, re.S)
blocks = re.findall(r'<div class="admonition [^"]+">.*?</div>', html, re.S)
bad_pipes = [b for b in blocks if "| --- |" in b]
bad_fences = [b for b in blocks if "```" in b]

print("Rendered admonitions:", len(admons))
print("Raw syntax leaked:", len(raw), "| Unparsed tables:", len(bad_pipes), "| Unparsed fences:", len(bad_fences))
assert not raw and not bad_pipes and not bad_fences
EOF
```

如果本地正在运行 `mkdocs serve`，也刷新对应页面确认深浅色模式下的视觉留白、公式换行与窄屏排版。
