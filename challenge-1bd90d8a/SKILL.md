---
name: scichart-sourcebound
description: 科研数据图表生成与编辑。从实际源数据表/论文材料生成或保源编辑可投稿科研图：脚本读数据（模型只写列名，绝不抄数字）、图元级溯源（data-cell 属性+双向映射）、可编辑 SVG（文字可改）+300dpi PNG+矢量 PDF、六类标注检查（轴与单位/量级/图例/误差/显著性/样本量）、期刊样式预设、CJK 字体回退、独立重算校验（柱高/点位/箱统计/误差端点回源核对）与 result.json 装配。适用于柱/折线/散点/箱线/热图/多面板组合图、机制示意图、既有 SVG 的保留式编辑。
---

# 科研数据图表生成与编辑（scichart-sourcebound）

**第一步永远是逐条读 `/input/case.json` 与 `/input/task.md` 的 output_contract，
抠出确切要求的文件名、JSON 字段、导出格式与证据范围；再读全部材料文件
（含 PDF 正文、表格、既有图），从实际内容提取，绝不凭文件名或领域标签猜内容。**
判卷标准不看图好不好看，而看三件事：图上每个图元能否回到源数据字段、
标注与图例是否与数据一致、交付物是否可编辑可复核。本 Skill 的核心承诺：
**图上每个数值都由脚本从源表读出（spec 里只写列名，抄写即错）**，
每个图元带 `data-cell`（文件!表!列字母行号）可回溯，状态由独立自检决定。

## 0. 路径与预算

```sh
S=/skills/weekly-skill; PY=$(command -v python3 || command -v python)
W=/app/work/sc; mkdir -p "$W"; OUT=/app/output; mkdir -p "$OUT"
```

输入 `/input/case.json`（case_id、output_contract、材料路径）与 `/input/task.md`。
预算 **64 次模型请求 / 900 秒 / 单响应 16384 tokens**：重活全部走脚本；
不要把 SVG/大 JSON 贴进回复，只读脚本输出的摘要。中间产物尽早落盘。

## 1. ingest（1 次脚本调用，不占模型请求）

```sh
"$PY" -B "$S/scripts/sc_ingest.py" --case /input/case.json --task /input/task.md \
  --work "$W" --result-out "$OUT/result.json" --auto-spec "$W/auto_spec.json"
```

看输出摘要：材料清单、表格 profile（列名/类型/样例，供写 spec 用）、PDF 提取
（`$W/extracted/` 文本 + `$W/pages/` 页图，需要看图时打开页图）、工具探测、
output_contract 必填字段、auto_spec 是否生成。同时已落盘一份 `partial` 骨架
result.json——预算不足时它保证不空手。材料缺失/读不出→如实说明，不编造。

## 2. 写 spec.json（模型唯一的判断步骤，1–2 次调用）

从 auto_spec 出发（或 `"$PY" -B "$S/scripts/sc_render.py" skeleton --out "$W/spec.json"`），
只填**列名**与**标签**，格式见 `$S/docs/SCHEMA.md`。硬规则：

1. **数值一律不进 spec**——render 从表里读数字；spec 里出现具体数值就是错的。
2. 每个面板写：`kind`(bar/line/scatter/box/heatmap/diagram)、`x`、`y`、
   `series`(分组列名+顺序)、`error`(误差列名或 `{"type":"sd|sem|ci95"}`)、
   `error_meaning`(SD/SEM/95% CI，必须与任务口径一致)、`n`、`aggregation`、
   `x_order`、`filters`、`xlabel`/`ylabel`（**含单位与量级**）、`note`
   （写误差含义、样本口径、合并口径）、`ylim`。任务给制图规范时全部照抄进
   `style`（字号/线宽/配色/尺寸/留白），可加 `"preset":"nature|science|ieee"`。
3. 每个标签/口径的**逐字 quote** 写进 `error_quote`/`axis_quote`/
   significance 的 `quote`/diagram 节点的 `source.quote`——verify 会在提取的
   材料文本里逐字核对这些引用，找不到就 fail（改回材料原文，不凭记忆）。
4. 显著性只在任务给出结论时画，且必须带 quote 与恰好两个目标；没给就留空。
5. 实体名（基因/蛋白/物种/化合物）拼写原样照抄材料；把关键实体名写进
   `entity_checks`，verify 会校验成品文本里逐字出现（防拼错/乱码）。
6. 编辑既有图的案例：不动 spec，走第 5 步 sc_edit。
7. 改完先自查：`"$PY" -B "$S/scripts/sc_render.py"` 不接收 spec 里的数字、
   quote 逐字来自材料、六类标注齐备、文件名符合 contract。

## 3. render（脚本出图：可编辑 SVG + PNG + PDF + 双向映射）

```sh
"$PY" -B "$S/scripts/sc_render.py" render --spec "$W/spec.json" --out "$OUT"
```

产出 `figure.svg`（文字全部为可编辑 `<text>`；图元带 `data-panel/data-series/
data-value/data-cell`）、`figure.png`（spec 指定 dpi，不透明白底 sRGB）、
`figure.pdf`（矢量、嵌字体）、`figure.map.json`（图元↔源单元格双向映射，
含源文件 sha256、工作表、列字母、物理行号）、`figure.render.json`（各面板
数据范围与 data→device 变换矩阵，供独立几何校验）。CJK 标签自动选可用中文字体
（Noto Sans CJK SC / 微软雅黑等），选不到会记录告警。改 spec 后重跑本条即重绘。

## 4. verify（独立自检：出图后必跑，exit≠0 就修）

```sh
"$PY" -B "$S/scripts/sc_verify.py" --spec "$W/spec.json" --out "$OUT" \
  --materials "$W/extracted" --plan "$W/plan.json" --report "$OUT/checks.json"
```

verify 用自己的读取器**重读源表**，重算每个图元的期望值/误差/箱统计/热图色值，
再解析 SVG 实际几何（柱顶与零基线、误差端点、箱体 Q1/中位/Q3 与 Tukey 1.5 IQR
须端、折线/散点坐标、图例条目、热图单元格颜色），与「重算值+记录的坐标变换」
对比（容差 1.5pt）；并检查：SVG 可解析/id 唯一/文字可编辑/无豆腐块、CJK 字体、
轴标签与单位、量级与裁切、图例与系列一一对应、误差含义可见、显著性来源、
样本量、entity_checks、quote 逐字命中、PNG 尺寸=宽×dpi 且非空白、PDF 页尺寸
与文本层（pdftotext 复核字体未转曲）。`plan.json` 里可写你在材料里亲读的
**抽查探针**：`{"probes":[{"glyph":"bar-a-s0-c1","value":6.4,
"error_extent":[5.9,6.9]},{"glyph":"box-b-c0","n":10}]}`——这是模型侧独立预期，
verify 逐条核对。任一 fail：读 detail 定位→改 spec/quote→重跑 3–4（≤3 轮，
每轮在 `$W/change_log.jsonl` 追加 `{"step","why","what"}`）。修不动就按真实
状态交付，绝不把 fail 标成功。

## 5. 编辑既有图（保源编辑分支）

```sh
"$PY" -B "$S/scripts/sc_edit.py" apply --in <原始SVG> --ops "$W/ops.json" \
  --out "$OUT/figure.svg" --ledger "$OUT/edit-record.json"
```

ops 逐条 `{"id","attribute","before","after","source"}`：attribute 支持任意
XML 属性、`text`（文本替换，按规范化空白匹配）、`text_segments`、
`fill`（改该元素所有后代的填充色）。**before 必须与现状精确一致**，未命中即
整体拒绝并报错（不静默）；原文件只读不动；输出记录 before/after、两端 sha256、
允许改动范围之外的结构 diff（必须为空）。编辑后先渲染预览：

```sh
"$PY" -B "$S/scripts/sc_render.py" export-svg "$OUT/figure.svg" --out "$OUT" --dpi 300
```

（自动探测 inkscape/rsvg-convert/LibreOffice/cairosvg，用哪个、缺哪个都如实
记进 figure.export.json）。再对编辑件跑第 4 步 verify 的导出类检查；数据几何
要改（柱高/点位/数值）时不用 sc_edit，而是改 spec 重跑 3–4（重绘即新版本，
diff 记录在 change_log）。**不得截图重制可编辑源图。**

## 6. 目检 + result.json（模型最后 1–2 次调用）

打开 `$OUT/figure.png` 实际看图：单位与量级、图例对应、遮挡、豆腐块、箭头
起终点；把观察写进 `$W/visual.json`：`{"case_id":...,"observations":
[{"file":"figure.png","sha256":"<sha256sum>","status":"pass|fail",
"observation":"一句话"}]}`。然后装配（**勿手抄**）：

```sh
"$PY" -B "$S/scripts/sc_result.py" --case /input/case.json --work "$W" --output "$OUT"
```

result.json 由脚本生成：`case_id`、`status`（**由 checks 决定**：0 fail 且
图齐→complete；有图有 fail→partial；无图→failed）、`artifacts`（相对
`/app/output` 的真实文件清单）、`sources`（材料+sha256）、`checks`、
`uncertainty`、`data_map`、`change_records`、`verification`；**output_contract
的全部必填字段在根上镜像**，填不出的写 `missing_information` 并在 limits
说明。目检发现的问题必须回 spec 修（≤2 轮），来不及修就 partial+limits。

## Validation（每案例自检清单，verify 已实现其中 1–8）

1. result.json 含 case_id、status、output_contract 全部字段（根镜像）。
2. 每个图元 value==重读源表的该单元格值；聚合值==重算 mean/median，n==行数。
3. SVG 几何==重算值经记录的 data→device 变换（柱顶/误差端点/箱四分位/点位）。
4. 每个图元 glyph id 在 SVG 中存在且唯一（多部件误差线除外），带 data-cell。
5. 轴标签含单位、无数据点被裁切、图例条目与系列一一对应、误差含义在图面可见。
6. 显著性/quote/实体名逐字可回材料；CJK 用中文字体、无 U+FFFD/□。
7. PNG 尺寸==宽×dpi 且非空白；PDF 页尺寸正确、文本层含轴标签（未转曲）。
8. plan.json 探针（模型亲读的期望值）逐条通过。
9. status 与 checks 一致；未完成项全部写进 limits，无虚构。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 材料/表缺失或读不出 | status=failed/partial + limits 指明缺什么；不画无源图 |
| 列名对不上 | 看 ingest 的表 profile 改 spec 列名；禁止猜列 |
| 缺值/非数值 | 图元跳过并记 uncertainty；不补 0 |
| quote 在材料中找不到 | 回材料改正 quote 原文，改不了就删该断言 |
| 无 CJK 字体 | render 已带回退链；仍失败记告警，不提交豆腐块 PNG |
| SVG→PNG/PDF 无转换器 | 如实记 figure.export.json，limits 说明；数据图直接用 matplotlib 导出件 |
| sc_edit op 未命中 | 台账记录失败项 + uncertainty；改 before 重跑，不猜目标 |
| verify fail | 读 detail 修 spec/quote 重跑（≤3 轮），每轮记 change_log |
| 目检发现错位/遮挡 | 改 ylim/布局/字号重绘；不动数据映射 |
| 请求/时间将尽 | 已落盘部分 + status=partial + limits 缺什么 |

## Budget（严格遵守）

- 每案例模型请求 **≤ 10 次**：读输入 1、写 spec 1–2、目检 1、装配/收尾 1，
  其余（ingest/render/verify/编辑/导出）全脚本。单次回复不贴 SVG 全文。
- 900 秒内先落骨架 result.json（ingest 已自动写），再逐级升级为完整交付。

## 输入 / 输出约定

- 输入：`/input/case.json`、`/input/task.md` 与材料（CSV/TSV/XLSX/PDF/SVG）。
- 工作区：`/app/work/sc/`（ingest.json、spec.json、plan.json、change_log、
  提取文本与页图）。
- 输出：`/app/output/`：result.json + figure.svg/png/pdf + figure.map.json +
  figure.render.json + checks.json（+ edit-record.json / figure.export.json）。
- 脚本在 `$S/scripts/`：sc_ingest.py / sc_render.py / sc_verify.py /
  sc_edit.py / sc_result.py。格式与用法见 `$S/docs/SCHEMA.md`、`$S/docs/USAGE.md`；
  最小示例 `$S/example/README.md`（示例数据为合成，非正式案例答案）。
