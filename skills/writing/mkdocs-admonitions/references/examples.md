# MkDocs Material 提示框示范样例

以下样例均已在 MkDocs Material 原生扩展下验证通过，可作为各类提示框的标准参考模板。

## 1. 直观理解（`??? tip`，默认折叠）

放在正式定义或推导之后，补一个能手算的小例子。

```markdown
??? tip "直观理解：为什么共享 K、V 后，各个头仍然不同"

    两个头拿着同一份 K，但各自的 Q 不同。Q 为 `[1, 0]` 的头只看 K 的第一维，Q 为 `[0, 1]` 的头只看第二维，因此两者选中的 token 可以不同。
```

## 2. 长推导（`??? note`，默认折叠）

正文写结论和成立条件，推导过程放进框里。

```markdown
??? note "推导：补偿量从哪里来"

    先写目标函数，再写约束，逐步推到正文使用的式子。
```

## 3. 核心约定与公式（`note` + MathJax）

用于贯穿后文的硬规则或硬件 ABI。框内公式 `$$...$$` 前后均保留空行并缩进 4 空格。

```markdown
!!! note "核心约定：一维坐标始终按列主序（colexicographic）展开"

    当把一个一维整数 $i \in [0, \text{size}(S))$ 直接喂给多维 Layout $L = ((S_0, S_1), (D_0, D_1))$ 时，FlyDSL / CuTe **始终按 Shape 的列主序**把 $i$ 拆成坐标 $(i \bmod S_0,\; \lfloor i / S_0 \rfloor)$，再与 Stride 做点积：

    $$
    L(i) = (i \bmod S_0)\cdot D_0 + \lfloor i / S_0 \rfloor \cdot D_1.
    $$

    后文的 `Composition`、`Right Inverse` 和 `slice(..., (None, bid))` 的全部结果都直接由这条规则决定。
```

## 4. 闭合手算验算或真实 IR/ISA 对照（`example` + 代码块）

把手算过程或实测 IR/ISA 放进 `example` 框，读者既可以顺着主线速读，也可以停下来核对每一个数字。

````markdown
!!! example "手算闭合：验证 `(t=2, v=5, i=1, j=2)` 的全局偏移 = `741`"

    设 Block 0 内线程 `t = 2`，逻辑值 `v = 5`（第 2 次向量 `rest_v = 1` 的第 `atom_v = 1` 个元素），重复坐标 `i = 1, j = 2`：

    - **按全局矩阵算**：`m = 2 + 4 = 6`，`n = 5 + 16 = 21`，偏移为 $6 \times 120 + 21 = 741$。
    - **按 `src` 的 Layout 算**：基址 $2 \times 120 = 240$，相对偏移 $1 + 4 + 480 + 16 = 501$，合计 `741`。
````

## 5. 带着表格的默认行为警告（`warning` + 表格）

用于高亮静默算错、越界检查默认关闭、单位混淆等高危点。框内表格前后保留空行并缩进 4 空格。

```markdown
!!! warning "RDNA 上 `make_buffer_tensor` 默认不开启越界检查"

    **v0.5.0 在 RDNA 上默认关闭资源范围越界检查**，须按需显式指定：

    | 写法 | Descriptor 范围 | RDNA 越界检查 |
    | --- | --- | --- |
    | `make_buffer_tensor(A)` | `0xFFFFFFFF` | 关闭，`OOB_SELECT=2` |
    | `make_buffer_tensor(A, max_size=False)` | `cosize(A.layout) × 元素字节数` | 开启，`OOB_SELECT=3` |
```

## 6. 实战写法或排错工作流（`tip` + 代码块）

用于给出可复制的习惯写法、调试命令与排查步骤。

````markdown
!!! tip "用 `FLYDSL_DUMP_IR=1` 按三步顺藤摸瓜"

    1. **Shape/Stride 或分片不对 → 看 `00_origin.mlir` 与 `04_fly_layout_lowering.mlir`**。
    2. **寄存器未消除 → 看 `08_fly_promote_regmem_to_vectorssa.mlir`**。
    3. **目标指令不对 → 看 `09_convert_fly_to_rocdl.mlir` 与 `22_final_isa.s`**。
````

## 7. 高频疑问直答（`question`）

用于把初学者最容易卡壳的“为什么要多写这一行？”直接拎成问答框。

```markdown
!!! question "明明传入的 `torch.Tensor` 已经是 `64×32`，为什么还要用 `make_view` 重包一层？"

    JIT 从普通 `torch.Tensor` 接收到的视图默认带动态维度 `?`；用 `make_view` 换上编译期常量组成的静态 Layout，既不复制数据，又让后续分片与寄存器数组大小在编译期确定。
```

## 8. 折叠块（`???` / `???+`）

适合篇幅较长但不必打断主线的完整 IR dump 或扩展推导：

```markdown
??? example "展开查看完整中间 IR（`04_fly_layout_lowering.mlir`）"

    这里放较长的辅助片段，默认折叠；若希望默认展开可改为 `???+ example`。
```

## 常见错误对照

| 错误写法 | 问题 | 正确写法 |
| --- | --- | --- |
| `!!! tips "小技巧"` | `tips` 不是内置类型名，丢失 `tip` 样式 | `!!! tip "小技巧"` |
| `上一段句号。!!! note "标题"` | 缺少前置空行，整段退化为裸文本 | 前置空行后再起 `!!! note "标题"` |
| 框内表格只缩进 2 空格或无空行 | 表格不会被解析为 `<table>` | 统一 4 空格缩进，表格上下各留空行 |
| 每段正文都包一层 `!!! note` | 失去重点区分，视觉疲劳 | 只把高信号约定、推导、技巧与陷阱装框 |
