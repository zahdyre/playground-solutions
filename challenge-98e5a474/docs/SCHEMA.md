# spec.json 字段说明（scifig-spec/1）

规格是整张图的唯一事实来源：声明每个图元来自哪个文件、哪一行、哪一列（或
哪句原文），以及图面如何呈现。脚本只按规格绘制，校验器从导出的 SVG 反算
数值并与重读的源文件比对。路径可为绝对路径（如 `/input/data/x.csv`）或相对
规格文件所在目录；找不到时依次在规格目录、`/input` 中按文件名查找。

## 顶层字段

| 字段 | 必需 | 说明 |
|-|-|-|
| `schema` | 是 | 固定 `scifig-spec/1` |
| `case_id` | 是 | 取自 case.json，写入 result.json |
| `figure_id` | 是 | 输出文件名主干（字母/数字/下划线） |
| `figure_number` | 否 | 图号（如 `"3"`），用于图注草稿 |
| `title` | 否 | 图题（正式期刊图通常写入图注而不显示） |
| `watermark` | 否 | 水印；示例图必须写 `示例 EXAMPLE` |
| `language` | 否 | `zh`/`en`，决定图注草稿语言 |
| `size_mm` | 是 | `[宽,高]` mm，与目标期刊版面一致 |
| `grid` | 否 | `[行,列]`；缺省按面板数自动排布 |
| `style` | 否 | `{"preset":"nature","overrides":{...}}`，见 STYLE_PRESETS.md |
| `legend` | 否 | `{"shared":true,"title":"..."}` |
| `panels` | 是 | 面板数组 |
| `entities` | 否 | 科学实体声明（见下） |
| `result_fields` | 否 | output_contract 手动补充字段（见下） |
| `export` | 否 | `{"formats":["svg","pdf","png"]}` |
| `keep_previous_spec` | 否 | `true` 时把本次 figure_spec.json 另存为 `figure_spec.previous.json`，下次 build 自动作为基线比较（保源编辑） |

## 面板（panels[]）

| 字段 | 说明 |
|-|-|
| `id` | 面板标识（图元 id 前缀） |
| `label` | 面板字母（如 `"a"`） |
| `type` | `bar`/`barh`/`line`/`dot`/`scatter`/`box`/`heatmap`/`schematic` |
| `data` | 图表类必需：数据来源 |
| `mapping` | 图表类必需：列到图元映射 |
| `order` | `{"x":[...],"series":[...]}` 固定显示顺序 |
| `x_labels`/`series_labels` | `{原始值:显示值}`，只改显示不改映射 |
| `axes` | 坐标轴设置（xlabel/ylabel 必须带单位、ylim、rot、dimensionless 等） |
| `legend` | 面板图例 `{"hide":false,"loc":"upper right","ncol":1,"title":"..."}`；`loc` 默认数据区内右上（出版级规范卡），遮挡数据时改左上/右下 |
| `stats` | 显著性标记（只照录来源，不重算） |
| `annotations` | 自由标注 `{"x","y","text","source"}` |
| `compartments`/`nodes`/`edges` | 示意图（见下） |

## 数据来源（data）

- `file`：CSV/TSV/TXT/XLSX/JSON/Markdown 表；`sheet`、`header_row`（0 起）
- `format`：`long`（一列取值+一列分组）或 `wide`（首列类别、余列为系列）
- `filter`/`row_range`：选行；`inline`：数值只存在于正文/图注时逐值抄入，
  每行用 `_row` 写明来源位置（如 `"p.5 Table 1 row 2"`），并**必须**附
  `_quote`（该行数值所在原文的逐字引文，让每个抄入数字在 quote 中逐字命中，
  否则机检会把这些数字登记进 `result.json.numeric_unbacked`），并在
  `uncertainty` 说明是人工转录

## 图表映射（mapping）

- bar/barh：`x`（类别）、`y`（数值列）、`series`、`stack`、`error`/
  `error_low`/`error_high`（误差列）、`error_type`（sd/se/ci95/range）、
  `n`（样本量列）、`value_labels`
- line/dot：同上 + `error_style`（bar/band）
- scatter：`x`、`y`、`series`、`size`、`color`、`trendline`（脚本计算并
  标注）
- box：`x`（分组）、`y`（单个观测值，每重复一行）、`series`、`whis`
- heatmap：`row`（行标签列）、`columns`、`cmap`、`vmin/vmax`、`symmetric`、
  `annotate`

## 实体声明（entities[]）

```json
{"name": "TP53", "kind": "gene", "style": "italic",
 "source": {"file": "/input/paper.pdf", "page": 3, "quote": "TP53 encodes p53"},
 "confirmed_by_agent": false}
```

校验器在 `source.file` 提取文本或 `source.quote` 中逐字查找实体名（忽略大小
写/空格/连字符）；找不到给警告，核对无误后设 `confirmed_by_agent: true`。
`style: italic` 用于基因名（校验器检查图中斜体）。

## 示意图（type: schematic）

```json
"compartments": [{"id":"nuc","label":"细胞核","color":"#f6f6f6"}],
"nodes": [{"id":"tp53","label":"TP53","kind":"gene","style":"italic",
           "in":"nuc","source":{"quote":"..."}}],
"edges": [{"from":"tp53","to":"p53","kind":"converts","label":"翻译",
           "rad":0,"label_dx":0,"label_dy":-1.5,"source":{"quote":"..."}}]
```

- 坐标（x/y/w/h，0–100 相对坐标，y 向下）**可全部省略**：缺任一节点或区室
  几何时，脚本用确定性网格自动布局（按区室分带、带内 3 列；无区室的纯链式
  关系自动单列级联），计算后的几何写回 figure_spec.json，校验器与之比对。
  需要精确控制就全部给坐标。
- 节点 `kind` 决定配色：gene 绿 / protein 蓝 / compound 橙 / process 灰 /
  cell 紫 / tissue 粉 / condition 黄；`color` 可覆盖。
- 边 `kind` **决定箭头语义**：`activates`/`induces`/`converts`/
  `translocates`/`secreted` → 箭头；`inhibits`/`represses` → T 杠 ⊣；
  `binds`/`associates`/`line` → 无箭头线。方向必须与材料一致。
- `rad` 弯曲度；`label_dx/label_dy` 微调边标签。

## result_fields（output_contract 补充）

build 会把 output_contract 字段与产出自动匹配（可编辑源文件/导出件/来源与
修改记录/校验/不确定性/图注等）；匹配不上的字段：

```json
"result_fields": {"字段名": {"value": "…", "source": "依据的文件/页码"}}
```

重新 build 后该字段写入 result.json 的 output_contract。`unfilled_contract_fields`
必须为空才算完成；确实答不出的字段如实说明（missing_information），不编造。

## 图元 id 约定（导出 SVG 中同名 id 分组即该图元）

| 图元 | id |
|-|-|
| 柱 / 误差线 / 数值标签 | `mk-` / `eb-` / `vl-<面板>-<系列>-<类别>` |
| 折线 / 误差带 / 点 | `ln-` / `bd-` / `pt-<面板>-<j>-<i>` |
| 箱体 / 中位线 / 须 / 离群点 | `bx-` / `md-` / `wh-` / `fl-` |
| 热图色块 / 格值 | `hv-` / `ht-` |
| 显著性 / 样本量 | `st-` / `nl-` |
| 示意图区室 / 节点 / 边 | `cp-` / `nd-` / `ed-<面板>-<序号>` |

`<metadata id="scifig-meta">` 内嵌完整图元→源数据映射；`data_map.csv` 一图元
一行（mark_gid/panel/series/x_label/value/err_lo/err_hi/n/source_file/
source_row/各来源列）。

## result.json 结构

`schema`、`case_id`、`figure_id`、`status`（complete/partial/failed，由校验
决定）、`stage`、`editable_source_file`（SVG+spec+映射表+sha256）、
`export_files`（每件格式/尺寸/分辨率/字体/色彩/sha256）、`provenance`（源
文件清单+sha256、样式、字体、软件版本、重跑命令）、`change_record`（首次
构建或保源编辑比较）、`checks`（全部校验项与汇总）、`issues`、`uncertainty`、
`output_contract`（按案例字段名逐项填写）、`unfilled_contract_fields`、
`caption_draft`。此外 verify 报告**全量内嵌**：`machine_checks`（三组三元组
+ gate 四态）、`render_evidence`（PNG OK/CHECK OK 逐字 + 尺寸/sha256）、
`numeric_checks`/`numeric_unbacked`、`registry_evidence`（含 gain_evidence
与 double_run）、`verification`（七项逐项 pass/fail/skipped）；结构细节见
docs/CHECKLIST.md。`scifig_verify.py --embed-result` 可对既有产物重跑自检并
把报告写回 result.json（不重新渲染）。
