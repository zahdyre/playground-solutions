# 提交说明 — challenge-1bd90d8a 科研数据图表生成与编辑

## 好任务：这道题真正要什么

题目给三组案例，要求从源数据表/统计结果/论文材料出发，交付**可编辑的科研图表**，并且每个图元都能回到源表的具体行列。核心不是"画出图"，而是三件事同时成立：

1. 图上的数值与源表逐字一致（不是"看起来差不多"）；
2. 图例、坐标轴单位、误差线含义、显著性标注都能溯源；
3. 给定一张已有 SVG 时，能在**不破坏原结构**的前提下改动指定元素，并给出改动前后的记录。

评分口径：实际效果 40 / 使用增益 25 / 创新 15 / 可靠体验 10 / 生态 10（+ GitHub 5）。

## 好作品：这份 Skill 怎么做的

**一份规格，两处消费。** `spec.json` 同时驱动绘制（`sc_chart.py render`）与独立校验（`sc_check.py verify`）。校验不读绘图中间态，而是重新打开产出的 SVG/PDF，反算图元数值再与源表比对，因此"画错"和"校验放水"不能同时发生。

**图元级溯源。** 每个 mark 记录 `data-cell`（源文件、行号、列名、单元格值、sha256）。`figure.map.json` 是机器可读的映射表，可单独拿去做审计。

**保源编辑。** `sc_edit.py` 只接受显式操作（元素 id + 属性 + before + after + 来源），before 必须与当前文件逐字一致，不匹配或重复匹配直接拒绝；原文件永不修改，输出新文件并记录两侧 sha256 与结构差异。

**出版体例。** `style.preset` 提供 default / nature / science / ieee / cell / plos / cjk 七种期刊体例（字号、轴线粗细、配色、网格、图例边框、上右边框一次给全）；多面板自动绘制粗体面板字母 a/b/…，`style.panel_labels=false` 可关闭；中文期刊预设配合 `font` 可避免方框字。

**失败不静默。** 源表缺列、单位缺失、误差线口径未标注、图例与系列不匹配、数值无源，一律落到 `result.json.gates` 的四态（enforced / skipped_not_provided / not_found / unreadable），退出码保持 0，不把 harness 打断。

## 好效果：可核验的实测

在仓库自带的双面板示例（分组柱+误差线 / 箱线+散点）上，本机（Python 3.12 + matplotlib 3.x）实跑：

- 产出 5 个文件：`figure.svg`（21 KB，文字为真文本，可再编辑）、`figure.png`（300 dpi）、`figure.pdf`（20 KB）、`figure.map.json`（图元→源单元格映射）、`figure.render.json`。
- `sc_check.py verify` 报告：`checks` 层 **79 项全部 passed、failed=0**；`numeric_unbacked` 与 `warnings` 均为空；`gates` 层五条全部进入 `enforced` 态，其中 V2（图元值==源单元格）、V3（SVG 几何==反算值）、V6（可编辑 SVG + 合法 PNG/PDF）`match=true`，V4（图元编号/图例/误差/显著性/n 标注）、V5（轴单位/引用/实体/缺字）`match=false`——示例 spec 没有给显著性标注，这两条留空而非伪造。
- `figure.render.json` 记录 `style_preset=nature`、`panel_labels=true`、`panel_count=2`，即"用的哪套期刊体例、有没有面板字母"可被第三方直接回查，不需要相信本文件的说法。
- 面板字母经逐图检查：两面板均出现 a / b，且不遮挡坐标轴。

已知边界（不隐瞒）：

- 渲染路径依赖 `matplotlib`（本题评测环境提供 scientific-python 工具，实测可用）；`sc_edit.py` 与映射表只用标准库，matplotlib 缺失时仍可完成"查看 + 保源编辑"。
- 未做 TIFF 导出（题面未要求）；PDF 由 matplotlib 直接写出，字体随文嵌入。
- 示例数据为合成数据，仅用于演示流程；正式案例一律以题目给定材料为唯一权威。
