---
name: scifig-sourcebound
description: "Turn scientific source materials into traceable, editable and re-verifiable scientific diagrams: extract entities, relations, data and layout constraints from papers, data tables and existing figures into a declarative spec (the single source of truth), render editable SVG (live text, per-mark ids, embedded mark-to-source map), embedded-font PDF and 600 dpi RGB PNG, verify by re-reading the SVG geometry back into values and comparing with re-read source rows, check arrow semantics (activation vs inhibition), containment, legend mapping, axis units, fonts and export integrity, and support source-preserving edits (style/label changes through spec rebuild with unchanged data mapping, plus exact-match SVG text/attribute edits with a diff ledger). Use for relationship schematics, mechanism diagrams, flowcharts, bar/line/scatter/box/heatmap charts from actual data files, and redraw/edit tasks on existing figures; produces a result.json mirroring every output_contract field. Scripts are optional accelerators with documented degradation chains; the model may write the spec and result directly."
---

# scifig-sourcebound — 科研示意图/图表生成与编辑

把科研材料变成**可追溯、可编辑、可复核**的图稿。**先直接产出交付物，脚本
只是可选加速器**：每一步都有降级链，脚本失败绝不阻塞交付。判断做没做对看
三件事：图上每个实体/关系/数值能否回到来源材料；图例、颜色映射与坐标是否
与所依据的数据逐项一致；是否同时交付可编辑源文件与合规导出件。

**第一步永远是：逐条读 `/input/case.json` 与 `/input/task.md` 的
output_contract，抠出确切要求的文件名、JSON 字段、导出格式与证据范围；再读
全部材料文件的**实际内容**（PDF 先提取文本、原图任务先看原图、数据图读真实
数据文件），绝不凭文件名或领域标签猜内容。题面「组织方具体输入修订」优先于
任何习惯假设。**

## 适用条件

- 任务要求「生成/重绘/编辑示意图、机制图、流程图或图表」并交付「可编辑源
  文件 + 导出件」，例如：按论文 Figure 3 重绘信号通路；按真实数据表画柱状/
  折线/散点/箱线/热图；改已有图的标签/样式/期刊格式但保留数据含义。
- **不适用**：统计方法选择与 p 值计算、海报封面等版式设计、艺术插画与图像
  美化、三维图与地图、位图描摹改画。

## 硬性规则（写进每个案例交付物）

1. **不凭空造内容**：图上每个实体名、数值、单位、时间点、浓度必须来自输入
   材料，材料没有的不补造（不确定处写 `uncertainty`，图上标「?」或虚线）。
2. **逐项溯源**：示意图每个节点、每条边、图表每个图元带 `source`（原文逐字
   `quote` + 位置）；数值必须出现在 quote 里或来自数据文件行列。
3. **方向与语义**：边 `kind` 决定箭头语义——`activates/induces/converts/
   translocates` 画箭头 →，`inhibits/represses` 画 T 杠 ⊣，`binds/line` 无
   箭头；**抑制绝不能画成激活**，上下游不能颠倒，包含关系（`in` 区室）不能
   画成并列。每条边都要能回答「材料里哪句话支持这个方向」。
4. **图例与数据一致**：图例条目 == 系列列表（顺序一致）；颜色/形状分类数 ==
   数据类别数；轴标签带单位 `量 (单位)`；误差含义（SD/SEM/95%CI）、样本量、
   显著性来源在图面或图注可见；显著性只从来源照录，不自行计算。
5. **数值由脚本读，不由模型抄**：数据图 spec 只写列名与标签，数值一律由
   render 从源表读出；只有数值只存在于正文/图注时才用 `data.inline` 并在
   `uncertainty` 说明是人工转录。
6. **可编辑源文件优先**：主交付物是 SVG（文字是 `<text>` 可改、图元带 id、
   `<metadata id="scifig-meta">` 内嵌图元→源数据映射）+ PDF（矢量、字体嵌入）
   + PNG（600 dpi RGB）；三者内容一致。
7. **保源编辑**：改样式/标签/尺寸走 spec 重建（`--baseline` 比较数据映射不
   变）；对既有 SVG 做定点修改用 `svg_edit.py`（before 精确匹配，改动范围外
   diff 必须为空）；**不得截图重制可编辑源图**。
8. **诚实报告**：状态由自检结果决定，不由乐观决定。缺导出件写 partial +
   limits，核心内容没做出来写 failed；output_contract 填不出的字段写
   `missing_information` 并说明，不静默留空。

## Workflow（每案例；模型直出优先，脚本是可选加速器）

```sh
S=/skills/weekly-skill; PY=$(command -v python3 || command -v python)
W=/app/work/sc; mkdir -p "$W"; OUT=/app/output; mkdir -p "$OUT"
```

### 0. 读输入（不占模型请求）

读 case.json（case_id、任务、output_contract）、task.md、全部材料。加速器：

```sh
"$PY" -B "$S/scripts/scifig_build.py" inspect --input /input --out "$W/inspect.json"
"$PY" -B "$S/scripts/pdf_extract.py" --pdf <论文PDF> --out-dir "$W/extracted/"
```

看摘要：contract 必填字段清单、表格 profile（列名/行数/样例）、PDF 页数与
首页文字、可用 CJK 字体。**inspect 失败就手动做**：`cat case.json`、
`pdftotext -layout <pdf> out.txt`（纯扫描件才 pdftoppm+OCR）、读数据表前几行。
原始提取文本落盘 `$W/`。重绘论文图（如 Figure 3）任务：先用 pdf-render/OCR
把原图转成位图逐区查看，记下原图全部实体、箭头方向、区室与图例，作为重绘
基准；同时读正文与图注文字，把每个实体/关系在正文中的依据句抄下来。

### 1. 写 spec.json（模型唯一判断步骤，1–2 次调用）

字段格式见 `$S/docs/SCHEMA.md`。要点：

- `case_id`/`figure_id` 取自 case.json；`size_mm` 按目标期刊（Nature 单栏
  89、双栏 183；Cell 85；IEEE 89；中文期刊 80）；`style.preset` 见
  `$S/docs/STYLE_PRESETS.md`。
- **关系示意图**（`type: "schematic"`）：`nodes`（实体框，`kind` 决定配色：
  gene 绿/protein 蓝/compound 橙/process 灰/cell 紫/tissue 粉/condition 黄；
  基因名 `style: "italic"`）、`edges`（`from/to/kind/label/source`）、
  `compartments`（区室，节点用 `"in": "区室id"` 声明包含关系）。坐标可以
  **全部省略**——脚本会用确定性网格自动布局（先区室分带、带内 3 列，纯链式
  关系自动单列级联）；要精确控制就全给 x/y/w/h（0–100 相对坐标，y 向下）。
- **数据图表**：`data.file` 指真实数据文件；`mapping` 只写列名；
  `order.x/series` 固定类别顺序；误差列与含义（`error_type`）必须写；
  `axes.xlabel/ylabel` 含单位。
- 每条 source 的 `quote` **逐字**来自材料（verify 会回材料核对，找不到就
  fail）；关键实体名写进顶层 `entities`（逐字防拼错/乱码）。
- output_contract 中脚本不能自动填的字段，写 `result_fields` 提供取值（见
  SCHEMA.md）；答不出就留空并在 result 说明 missing_information。
- 改完自查：spec 里没有抄数值（数据图）、quote 逐字、箭头语义正确、图例与
  系列一致、文件名符合 contract。

### 2. 出图 + 自检（1 次脚本调用）

```sh
"$PY" -B "$S/scripts/scifig_build.py" build --spec "$W/spec.json" \
  --case /input/case.json --out "$OUT" --work "$W"
```

产出（`$OUT/`）：`<figure_id>.svg/.pdf/.png`、`figure_spec.json`（解析后的
规格+全部图元坐标）、`data_map.csv`（图元 id→源文件/行列/数值）、
`checks.json`（自检）、`caption_draft.md`、`result.json`（已装配）。终端只打
摘要。**校验器不信任渲染内存值**：它重新解析 SVG 几何反算数值，与重读的源
文件行列比较；并查箭头端点与方向、区室包含、节点重叠、图例与系列一致、轴
单位、实体名在 quote 中逐字命中、基因斜体、SVG 文字未转曲、字体覆盖、PNG
分辨率/色彩、PDF 字体嵌入与页尺寸。任一 fail → 看 detail 改 spec 重跑
（≤3 轮，每轮在 `$W/change_log.jsonl` 追加 `{"step","why","what"}`）。修不
动按真实状态交付，绝不把 fail 标成功。

**降级链（build 失败绝不阻塞交付）**：① 修 spec 重试一次；② 模型直写分层
SVG（layer-frame/relations/entities/labels/legend/annotations，真文字、
width/height 用 mm 并给 viewBox、CJK 字体回退、图元带 id 与
`data-*` 溯源属性）；PNG/PDF 逐个试 cairosvg→chromium headless→inkscape→
rsvg-convert→matplotlib 最小脚本兜底；全失败只交付 SVG 并在 limits 说明
「本容器无 SVG→PNG/PDF 转换器」；③ 手工按 Validation 七项核对，逐项
pass/fail 写进 result.json 的 verification。

### 3. 目检（模型 1 次调用）

打开 `$OUT/<figure_id>.png` 实际看图：箭头起终点与语义（激活→、抑制⊣）、
区室包含、上下游顺序、图例与系列对应、遮挡、豆腐块、裁切。观察写进
`$W/visual.json`：`{"file","sha256","status","observation"}`。发现问题回
spec 修（≤2 轮）；来不及修就 partial + limits。

### 4. 编辑既有图（保源编辑分支）

- **改标签/样式/期刊格式**：只改 spec 的 style/size/labels（不动 mapping），
  用上次的 `figure_spec.json` 作基线重建：

  ```sh
  "$PY" -B "$S/scripts/scifig_build.py" build --spec "$W/spec.json" \
    --baseline "$OUT/figure_spec.json" --out "$OUT" --work "$W"
  ```

  change_record 逐图元比较源文件/行列/数值，确认 `data_mapping_unchanged`。
  数据映射要改（改数值/柱高/点位）→ 改 spec 重跑 2（重绘即新版本，diff 记
  进 change_log），不用定点编辑脚本。
- **对既有 SVG 定点修改**（改一个标签/一处颜色）：

  ```sh
  "$PY" -B "$S/scripts/svg_edit.py" apply --in <原始SVG> --ops "$W/ops.json" \
    --out "$OUT/figure.svg" --ledger "$OUT/edit-record.json"
  ```

  ops 逐条 `{"id","attribute","before","after","source"}`（attribute:
  text/fill/stroke/style/text_segments）；before 与现状精确一致才应用，否则
  整体拒绝；原文件只读；台账记 before/after、两端 sha256、改动范围外结构
  diff（必须为空）。编辑后跑第 2 步的导出检查（或 `audit` 子命令）并重新
  渲染 PNG/PDF 预览。

### 5. result.json 收尾（build 已写，模型核对 ≤1 次调用）

核对 `$OUT/result.json`：`case_id`、`status`（complete/partial/failed，
**由 checks 决定**）、`editable_source_file`、`export_files`、`provenance`、
`change_record`、`checks`、`uncertainty`、`output_contract`（**全部必填字段
在根上镜像**，未填的在 `unfilled_contract_fields` 列出并说明）、`caption_draft`。
多案例时根 result.json 含 `cases` 汇总。目检/修 spec 后再 build 一次让状态
更新。

## Validation（每案例七项，逐项给 pass/fail，写进 result.json verification）

1. **契约**：result.json 含 case_id、status、output_contract 全部字段（根
   镜像）；填不出的写 missing_information + 原因。
2. **实体溯源**：每个实体/节点/边带 source（quote 逐字命中材料原文）；
   图上没有任何 spec 未声明的文本（杜绝「来源材料不存在的基因名/浓度/
   时间点/单位」）。
3. **关系语义**：边两端点存在、方向与材料一致、抑制是 T 杠不是箭头、
   loop/反馈指回更上游、区室包含正确（verify 已查：schematic_layout/
   schematic_edges/entities_in_source）。
4. **数据一致**：每个图元反算值 == 重读源表行列值（容差 0.6% 量程）；
   误差端点/箱四分位/热图色值同源核对（data_encoding）。
5. **图例与标注**：图例条目 == 系列顺序；轴标签含单位；类别刻度 == 数据
   类别；n 与误差含义可见；显著性带来源（legend/units/category_labels/
   sample_size/errorbars）。
6. **可编辑与导出**：SVG 文字未转曲、字体覆盖全部字符、PNG ≥300 dpi
   （预设 600）RGB 非空白、PDF 尺寸正确且字体嵌入（editable_svg_text/
   font_coverage/export_files）。
7. **诚实状态**：status 与 checks 一致；fail/warn 全部在 uncertainty/
   limits 说明；未完成项不假装完成。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 材料缺失/歧义/冲突 | 不补造；采用最直接读法 + uncertainty；冲突以数据文件/原图为准 |
| 论文图无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 数值只存在于正文/图注 | data.inline + 每值 `_row` 位置 + uncertainty 说明人工转录 |
| quote 在材料中找不到 | 回材料改 quote 原文；改不了就删该断言 |
| 抑制/激活关系不明 | 按原文动词判断（promote/activate→箭头；suppress/block/inhibit→T 杠）；仍不明用无箭头线 + uncertainty |
| 图例与数据对不上 | 回映射列检查 series 列值 == 图例；改 spec 重跑 |
| 无 CJK 字体 | inspect 已列可用字体；脚本自动回退；仍失败用材料英文名 + uncertainty |
| SVG→PNG/PDF 无转换器 | 按第 2 步降级链逐个试；全失败只交付 SVG + limits |
| 节点重叠/文字遮挡 | 用坐标重排或加大 size_mm；auto-layout 时改节点顺序 |
| svg_edit op 未命中 | 台账记失败项 + uncertainty；改 before 重跑，不猜目标 |
| build/verify 脚本失败 | 按第 2 步降级链由模型手工完成，绝不阻塞交付 |
| 请求/时间将尽 | 已落盘部分 + status=partial + limits 缺什么 |

## Budget（严格遵守）

每案例模型请求 **≤ 10 次**：读输入 1、写 spec 1–2、目检 1、收尾 1，其余
（inspect/提取/build/verify/编辑/导出）全走脚本。单次回复不贴 SVG/大 JSON
全文，只读脚本摘要。总运行 ≤ 900 秒：先让 build 写出 partial 骨架 result.json
（build 失败也会写 failed 结果），再逐级升级为完整交付，预算不足交 partial
不放弃。

## 输入 / 输出约定

- 输入：`/input/case.json`、`/input/task.md` 与材料（CSV/TSV/XLSX/JSON/
  Markdown 表、论文 PDF、既有 SVG/PNG）。
- 工作区：`/app/work/sc/`（inspect.json、spec.json、提取文本、change_log、
  visual.json）。
- 输出：`/app/output/`：result.json + `<figure_id>.svg/.pdf/.png` +
  figure_spec.json + data_map.csv + checks.json + caption_draft.md
  （+ edit-record.json）。根上放带 case_id 前缀的主文件副本。
- 脚本（提交包内，容器中位于 `$S/scripts/`，全部为**可选加速器**）：
  `scifig_build.py`（inspect/build/audit）、`svg_edit.py`（保源定点编辑）、
  `pdf_extract.py`（PDF 文本提取）。格式见 `$S/docs/SCHEMA.md`、
  `$S/docs/STYLE_PRESETS.md`、`$S/docs/CHECKLIST.md`；最小示例
  `$S/example/README.md`（示例数据为合成虚构，非正式案例答案）。
