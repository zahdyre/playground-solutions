# 最小调用示例（合成虚构，非正式案例答案）

本目录全部数据与文字均为**合成虚构**，仅用于说明 Skill 的接口与完整使用
流程，**不是任何正式测试案例的答案**。示例输出均带「示例 EXAMPLE」水印。

## 1. bar_line — 数据图表（分组柱状图 + 误差带折线图）

```bash
cd example/bar_line
python3 ../../scripts/scifig_build.py build --spec spec.json --out output --work work
```

- 输入：`spec.json`（声明数据文件与列映射）+ `data/example_source_data.csv`
- 输出：`output/example_fig1.svg/.pdf/.png`、`figure_spec.json`、
  `data_map.csv`（图元→源行列）、`checks.json`、`caption_draft.md`、
  `result.json`

## 2. schematic — 关系示意图（含区室、抑制反馈，坐标显式手摆）

```bash
cd example/schematic
python3 ../../scripts/scifig_build.py inspect --input . --out work/inspect.json
python3 ../../scripts/scifig_build.py build --spec spec.json --case case.json --out output --work work
```

- 输入：`source_notes.md`（合成来源材料，节点/边的 quote 来自其中）、
  `spec.json`、`case.json`（含 output_contract 字段）
- 覆盖：区室包含（细胞膜/细胞质）、激活 → 与抑制 ⊣ 两种箭头语义、反馈环、
  基因斜体、实体 quote 溯源
- 想体验自动布局：删除 spec 里所有节点的 x/y/w/h 再 build，脚本会用确定性
  网格布局并写回 figure_spec.json
- 保源编辑：spec 里 `keep_previous_spec: true`，改动 style/size_mm 后重跑
  build，`result.json.change_record` 报 `data_mapping_unchanged`

## 3. edit — 既有 SVG 定点编辑（保源 diff）

```bash
cd example/edit
python3 ../../scripts/svg_edit.py apply --in original.svg --ops ops.json \
    --out output/edited.svg --ledger output/edit-record.json
python3 ../../scripts/scifig_build.py audit --svg output/edited.svg \
    --out output/audit.json
```

- `ops.json` 每条带 `before`（必须与现状精确一致，否则整体拒绝）与 `source`
- 台账记录 before/after、两端 sha256、改动范围外结构 diff（本示例为空）

## 通用说明

- 所有路径相对规格文件所在目录解析，也可写绝对路径（评测环境如
  `/input/data/x.csv`）。
- 出图后必读 `checks.json`：`fail` 必须处理，`warn` 判断后在
  `result.json.uncertainty` 说明。
- 正式案例流程见 SKILL.md（Workflow 0–5）与 docs/USAGE.md。
