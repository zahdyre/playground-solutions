# 最小调用示例（合成虚构，非正式案例答案）

本目录全部数据与文字均为**合成虚构**，仅用于说明 Skill 的接口与完整使用
流程，**不是任何正式测试案例的答案**。示例输出均带「示例 EXAMPLE」水印。
二进制输出（PNG/PDF）由命令现场生成，不入包；SVG 与 JSON 报告为文本，
随包保留供核对。

## 1. bar_line — 数据图表（分组柱状图 + 误差带折线图）

```bash
cd example/bar_line
python3 ../../scripts/render_svg.py spec.json -o output/example_fig1.svg
# 可选：对既有产物一行复核（不重新渲染）
python3 ../../scripts/scifig_verify.py --embed-result --outdir output
```

- 输入：`spec.json`（声明数据文件与列映射）+ `data/example_source_data.csv`
- 一条命令产出：`output/example_fig1.svg/.pdf/.png`、`figure_spec.json`、
  `data_map.csv`（图元→源行列）、`checks.json`、`caption_draft.md`、
  `result.json`（verify 报告内嵌：machine_checks 三组三元组、render_evidence、
  numeric_unbacked、registry_evidence、verification）。退出码恒 0。
- 出版级规范落点：轴标签带单位（`相对表达量 (倍)`、`时间 (h)`）、nature
  预设字号梯度（标题 7 > 轴 6 > 刻度 5 > 图例 4.5 pt）、Okabe-Ito 色盲安全
  配色、示例共享图例（多面板共用；单面板时默认图例放数据区内右上）。
- 预期摘要：checks 17 pass/2 warn（axes_window 为 Windows 渲染差异的已知
  warn）、svg_geometry 12/12、svg_text 4/4、legend 4/4、数字回证 16/16 全
  match（面板 b 的 `data.inline` 每行带 `_quote` 逐字原文引文 →
  numeric_unbacked=0）；PNG OK/CHECK OK 逐字写入 render_evidence；
  verification 中 `relation_semantics` 如实登记 `skipped_not_provided`
  （纯图表无关系边，status=skipped，绝不 pass）。

## 2. schematic — 关系示意图（含区室、抑制反馈，坐标显式手摆）

```bash
cd example/schematic
python3 ../../scripts/scifig_build.py inspect --input . --out work/inspect.json
python3 ../../scripts/render_svg.py spec.json -o output/example_schematic.svg --case case.json
```

- 输入：`source_notes.md`（合成来源材料，节点/边的 quote 来自其中）、
  `spec.json`、`case.json`（含 output_contract 字段）
- 覆盖：区室包含（细胞膜/细胞质）、激活 → 与抑制 ⊣ 两种箭头语义、反馈环、
  基因斜体、实体 quote 溯源、标签 ≤ 12 词；机检 svg_geometry 13/13（6 条
  区室包含 + 7 条边方向）、svg_text 7/7；legend 组与
  verification.data_consistency 如实 skipped_not_provided + gate_note
  （无图例/无数据图元，没跑≠通过）
- 想体验自动布局：删除 spec 里所有节点的 x/y/w/h 再跑，脚本会用确定性
  网格布局（_auto_layout 兜底）并写回 figure_spec.json
- 保源编辑：spec 里 `keep_previous_spec: true`，改动 style/size_mm 后重跑，
  `result.json.change_record` 报 `data_mapping_unchanged`

## 3. edit — 既有 SVG 定点编辑（保源 diff）

```bash
cd example/edit
python3 ../../scripts/svg_edit.py apply --in original.svg --ops ops.json \
    --out output/edited.svg --ledger output/edit-record.json --preview
python3 ../../scripts/scifig_build.py audit --svg output/edited.svg \
    --out output/audit.json
```

- `ops.json` 每条带 `before`（必须与现状精确一致，否则整体拒绝）与 `source`
- 台账记录 before/after、两端 sha256、改动范围外结构 diff（本示例为空）

## 通用说明

- 所有路径相对规格文件所在目录解析，也可写绝对路径（评测环境如
  `/input/data/x.csv`）。
- 出图后必读 `result.json`：`checks` 的 fail 必须处理，warn 判断后在
  `uncertainty` 说明；`machine_checks` 未匹配三元组与 `numeric_unbacked`
  逐条处置；`render_evidence` 逐字核对导出状态与尺寸/sha256。
- 数据图交付前过「图表三步自查」：轴有没有单位、图例是否双向一致、每个
  数据点能否回源。
- 正式案例流程见 SKILL.md（Workflow 0–5）与 docs/USAGE.md。
