# 校验清单（六类检查点 + FORMULA-83 机检结构 + 出版级图面规范）

每次渲染都会对导出件运行以下检查，结果写入 `checks.json` 并汇总到
`result.json`。`fail` 必须修正；`warn` 需判断并在 `uncertainty` 中说明。

## 出版级图面规范（写 spec 时逐条执行；SKILL.md「规范卡」的落点）

1. 轴标签与单位：数值轴标签 `量 (单位)`，无量纲声明 `dimensionless`。
2. 图例位置：数据区内、优先右上（面板 `legend.loc: "upper right"`，样式
   预设默认已是）；遮挡数据改左上/右下，不放图外。
3. 字号梯度：标题 > 轴标签 > 刻度 > 图例（预设默认 8/7/6/5.5 pt，nature
   7/6/5/4.5 pt）；spec 覆盖样式时保持层级。
4. 色盲友好配色顺序：多系列按 Okabe-Ito 顺序（#0072B2、#D55E00、#009E73、
   #CC79A7、#E69F00、#56B4E9、#F0E442、#000000），并辅以形状/线型双编码。
5. 标签简短：示意图节点/边标签 ≤ 12 词（中文 ≤ 20 字）。

## 图表三步自查（数据图交付前；机器检查之外的最终人工确认）

1. 坐标轴有没有单位（或已声明无量纲）？——对应自动检查 `units:<面板>`。
2. 图例是否双向一致（条目 ↔ 系列一一对应且顺序一致；颜色/形状数 ↔ 类别数
   一致）？——对应自动检查 `legend:<面板>`。
3. 每个数据点/节点/边能否回源（数据文件行列或逐字 quote）？——对应
   `data_map.csv` 与 `entities_in_source` / `numeric_unbacked`。

| # | 检查点 | 校验项（checks.json 中的 id） | 做法 |
|-|-|-|-|
| 1 | 科学实体 | `entities_drawn`、`entities_in_source`、`gene_italics` | 规格中声明的实体必须出现在图中；实体名必须能在引用的来源文本（PDF 文本或 `source.quote`）中逐字找到（忽略大小写、空格、连字符，希腊字母按名称匹配）；声明为基因的名称须以斜体绘制 |
| 2 | 空间关系 | `schematic_layout`、`schematic_edges`、`figure_size` | 示意图节点的实际位置与声明坐标一致（误差 ≤ 2 pt）；节点不互相重叠；声明了所在区室的节点必须位于该区室内部；每条边的起点在源节点边界、终点指向目标节点且方向正确；图幅毫米尺寸与规格一致 |
| 3 | 数据编码 | `data_encoding:<面板>`、`errorbars:<面板>`、`band:<面板>`、`heatmap_values:<面板>` | 从 SVG 读取每个图元的几何坐标，按坐标轴范围反算数值，再重新打开源文件取对应行列的数值比较。柱高、点的位置、误差线两端、误差带上下沿、箱体上下沿、中位线、热图色块颜色逐一核对 |
| 4 | 图例标注 | `axis_labels:<面板>`、`units:<面板>`、`category_labels:<面板>`、`legend:<面板>`、`sample_size:<面板>`、`text_overlap`、`text_not_clipped` | 轴标签以可编辑文本存在；数值轴标签带单位（或声明为无量纲）；刻度标签与类别列表一致；图例条目与系列列表一一对应且顺序一致；n 值出现在图上；误差线含义写入图注草稿；文字之间无重叠、无裁切 |
| 5 | 可编辑源文件 | `editable_svg_text`、`glyph_render` | SVG 中所有文字都是 `<text>` 元素而非轮廓路径；绘制过程中没有缺字警告 |
| 6 | 导出格式 | `font_coverage`、导出件信息 | 所有绘制的字符都有可用字体覆盖；PDF 字体已嵌入、尺寸正确；PNG/TIFF 分辨率与色彩模式写入 `export_files` |

另有两项来源检查：`source_available`（源文件可重新读取）和 `source_version`（源文件 sha256 与渲染时一致）。它们保证校验对照的是同一版本的数据。

## FORMULA-83 机检结构（写入 result.json）

- **三组机检三元组**（`machine_checks`，每条 `{item, template_value, applied, match}`）：
  - `svg_geometry_checks`：边方向与箭头/T 杠语义、区室包含、图元反算值 vs 重读源行；
  - `svg_text_checks`：每个实体名/标签在 SVG 中逐字命中且实体名在其 source.quote 中逐字命中；
  - `legend_checks`：图例条目 == 系列列表（顺序一致）。
- **gate 四态**：每组带 `gate` ∈ `enforced / skipped_not_provided / not_found / unreadable`；非 `enforced` 必带 `warn:true` + `gate_note:"下游不得宣称已核对"`。**没跑 ≠ 通过。**
- **render_evidence**：导出件逐字回读——`PNG OK ...` / `CHECK OK ...` / `PDF OK ...` 逐行嵌入，每个导出件带尺寸/bytes/sha256。
- **numeric_unbacked**：每个渲染数字必须在数据单元格或证据 quote 里逐字命中，未命中逐条登记（含 gate_note）。
- **registry_evidence**：本跑实测指标（覆盖率、错误数、人工核对削减量、基线对照）内嵌 gain_evidence；同目录重跑时附 `double_run` 双跑对比（关键指标 identical_metrics）。
- **verification**：七项（契约/实体溯源/关系语义/数据一致/图例标注/可编辑与导出/诚实状态），每项 `status ∈ pass/fail/skipped`（gate 非 enforced 时该项为 `skipped`，**绝不 pass**——没跑 ≠ 通过）+ gate 四态。

## 容差说明

- 数值反算的误差来自 SVG 坐标的小数精度，容差设为坐标轴量程的 0.6%；超出即判定不一致。
- 位置检查（柱子中心、点的横坐标）容差为 1.5 pt。
- 示意图节点位置容差为 2 pt，边的端点到节点边界的距离容差为 4 pt。

## 人工复核建议

自动检查不能替代科学判断。交付前请确认：

1. 图型与来源表达的含义一致（例如来源给的是均值 ± 标准差，图中不应画成标准误）。
2. 显著性标记、样本量、处理组名称与来源一致。
3. 图注中的描述与图面一致。
4. 目标期刊的最新格式要求。
