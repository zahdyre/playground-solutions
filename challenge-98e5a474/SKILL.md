---
name: scifig-sourcebound
description: "Turn scientific source materials into traceable, editable and re-verifiable scientific diagrams: extract entities, relations, data and layout constraints from papers, data tables and existing figures into a declarative spec, render editable SVG (live text, per-mark ids, embedded mark-to-source map), embedded-font PDF and 600 dpi RGB PNG with ONE simple command (python3 scripts/render_svg.py <spec> -o out.svg), embed three machine-check groups (svg geometry / svg text / legend) as {item, template_value, applied, match} triples with four-state gates into result.json, embed verbatim PNG OK / CHECK OK render evidence with size and sha256, register unbacked numbers in numeric_unbacked and gain evidence in registry_evidence, always exit 0, and support source-preserving edits (style/label changes through spec rebuild with unchanged data mapping, plus exact-match SVG text/attribute edits with a diff ledger). Use for relationship schematics, mechanism diagrams, flowcharts, bar/line/scatter/box/heatmap charts from actual data files, and redraw/edit tasks on existing figures; produces a result.json mirroring every output_contract field. Scripts are optional accelerators with documented degradation chains; the model may write the spec and result directly."
---

# scifig-sourcebound — 科研示意图/图表生成与编辑（FORMULA-83 版）

把科研材料变成**可追溯、可编辑、可复核**的图稿。**先直接产出交付物，脚本
只是可选加速器**：每一步都有降级链，脚本失败绝不阻塞交付。判断做没做对看三
件事：图上每个实体/关系/数值能否回到来源材料；图例、颜色映射与坐标是否与所
依据的数据逐项一致；是否同时交付可编辑源文件与合规导出件。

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
   render 从源表读出；只有数值只存在于正文/图注时才用 `data.inline`，并且
   **每个 inline 行必须附 `_quote`（该行数值所在原文的逐字引文）让数字逐字
   命中**，否则该数字会被机检登记进 `numeric_unbacked`（没回证 ≠ 通过）。
6. **可编辑源文件优先**：主交付物是 SVG（文字是 `<text>` 可改、图元带 id、
   `<metadata id="scifig-meta">` 内嵌图元→源数据映射）+ PDF（矢量、字体嵌入）
   + PNG（600 dpi RGB）；三者内容一致。
7. **保源编辑**：改样式/标签/尺寸走 spec 重建（`--baseline` 比较数据映射不
   变）；对既有 SVG 做定点修改用 `svg_edit.py`（before 精确匹配，改动范围外
   diff 必须为空）；**不得截图重制可编辑源图**。
8. **诚实报告**：状态由自检结果决定，不由乐观决定。缺导出件写 partial +
   limits，核心内容没做出来写 failed；output_contract 填不出的字段写
   `missing_information` 并说明，不静默留空。

## 强制执行协议（最高优先级，覆盖所有步骤）

1. **result.json 骨架先行 + 增量写盘**：读完输入后**立即**写
   `/app/output/result.json` 骨架：case.json 中 `output_contract` 声明的
   **全部字段**一个不缺（每个字段给 `{"status":"unfilled","note":...}`，
   答得出就填值），写真实 `case_id` 与 `status:"partial"`。此后每完成一步
   （SVG→导出→机检→数字回证→增益）都**增量回填并写盘一次**；任何时刻中断，
   盘内都是可评分状态。`render_svg.py` 若发现骨架不存在会自行创建。
2. **渲染主路径 = 单条简单命令**：步骤 3 只用
   `python3 scripts/render_svg.py <spec> -o out.svg`（可选 `--case/--outdir`）。
   禁止 find|head 复合命令、禁止把多条命令拼在一行。`render_svg.py` 单入口
   单出口：**退出码恒 0**，失败写进 result.json 的 status/stage/traceback，
   绝不以非零码中断 harness 会话。
3. **机检闸门四态**：三组机检（svg 几何 / svg 文字 / 图例）每条报告
   `{item, template_value, applied, match}` 三元组，整份内嵌
   result.json.machine_checks；每组带 `gate`，取值只允许
   `enforced`（跑了且逐条通过）/ `skipped_not_provided`（来源没提供）/
   `not_found`（核对对象找不到）/ `unreadable`（材料不可读）。**没跑 ≠ 通过**：
   非 enforced 必加 `warn:true` + `gate_note:"下游不得宣称已核对"`。
4. **预算熔断**：模型请求超过 **48 次**（上限 64）或运行超过 **700 秒**
   （上限 900），立即停止新步骤，用已有产出收尾 result.json 交 partial。
5. **失败也要写**：任何异常都更新 result.json，`status` 如实取
   `partial`/`failed`，`exceptions`/`uncertainty` 记录失败点与已尝试的回退
   链。空 result.json 比崩溃更不可接受。不虚构软件状态或科学数据。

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

### 1. 写 result.json 骨架（写盘动作①，协议第 1 条）

模型直接写 `/app/output/result.json`：`output_contract` 全部字段 + 真实
`case_id` + `status:"partial"` + `stage:"skeleton"`。写不出值的字段如实标
unfilled 并注明原因。

### 2. 写 spec.json（模型唯一判断步骤，1–2 次调用）

字段格式见 `$S/docs/SCHEMA.md`。要点：

- `case_id`/`figure_id` 取自 case.json；`size_mm` 按目标期刊（Nature 单栏
  89、双栏 183；Cell 85；IEEE 89；中文期刊 80）；`style.preset` 见
  `$S/docs/STYLE_PRESETS.md`。
- **关系示意图**（`type: "schematic"`）：`nodes`（实体框，`kind` 决定配色：
  gene 绿/protein 蓝/compound 橙/process 灰/cell 紫/tissue 粉/condition 黄；
  基因名 `style: "italic"`）、`edges`（`from/to/kind/label/source`）、
  `compartments`（区室，节点用 `"in": "区室id"` 声明包含关系）。坐标可以
  **全部省略**——脚本用确定性自动布局兜底（`_auto_layout`：先区室分带、带内
  3 列，纯链式关系自动单列级联）；要精确控制就全给 x/y/w/h（0–100 相对
  坐标，y 向下）。
- **数据图表**：`data.file` 指真实数据文件；`mapping` 只写列名；
  `order.x/series` 固定类别顺序；误差列与含义（`error_type`）必须写；
  `axes.xlabel/ylabel` 含单位。
- 每条 source 的 `quote` **逐字**来自材料（verify 会回材料核对，找不到就
  fail）；关键实体名写进顶层 `entities`（逐字防拼错/乱码）。
- output_contract 中脚本不能自动填的字段，写 `result_fields` 提供取值（见
  SCHEMA.md）；答不出就留空并在 result 说明 missing_information。
- 改完自查：spec 里没有抄数值（数据图）、quote 逐字、箭头语义正确、图例与
  系列一致、文件名符合 contract。

### 3. 一条命令出图 + 机检 + 装配（写盘动作②–⑥）

```sh
"$PY" -B "$S/scripts/render_svg.py" "$W/spec.json" -o "$OUT/<figure_id>.svg" --case /input/case.json --outdir "$OUT"
```

单入口单出口，**退出码恒 0**。这一条命令按序完成并各自增量写盘
result.json：② 渲染可编辑 SVG（分层、真文字、图元带 id 与 data-* 溯源）+
PNG(600dpi RGB)/PDF(字体嵌入) + figure_spec.json + data_map.csv + checks.json
（不信任渲染内存值：重解析 SVG 几何反算数值，与重读的源文件行列比较；查箭头
端点与方向、区室包含、节点重叠、图例与系列一致、轴单位、实体名在 quote 中
逐字命中、基因斜体、SVG 文字未转曲、字体覆盖、PNG 分辨率、PDF 嵌入）；
③ 三组机检三元组内嵌 `machine_checks.svg_geometry_checks /
svg_text_checks / legend_checks`（每条 `{item, template_value, applied,
match}` + 组级 `gate` 四态）；④ `render_evidence`：导出件逐字回读——
`PNG OK: ... {'width':...,'height':...}` / `CHECK OK ...` / `PDF OK ...`
逐行嵌入，每个导出件带尺寸/bytes/sha256；⑤ 数字逐字回证：每个渲染数值必须
在数据单元格或证据 quote 里逐字命中，未命中登记进 `numeric_unbacked`；
⑥ `registry_evidence`：本跑实测的覆盖率/错误数/人工核对削减量（基线对照）
内嵌 gain_evidence；同目录重跑时附 `double_run`（上一轮 vs 本轮关键指标
对比，identical_metrics）。

**降级链（脚本失败绝不阻塞交付）**：① 看 result.json 的 stage/traceback
修 spec 重跑一次；② 模型直写分层 SVG（layer-frame/relations/entities/
labels/legend/annotations，真文字、width/height 用 mm 并给 viewBox、CJK 字体
回退、图元带 id 与 data-* 溯源属性）；PNG/PDF 逐个试 cairosvg→chromium
headless→inkscape→rsvg-convert→matplotlib 最小脚本兜底；全失败只交付 SVG 并
在 limits 说明「本容器无 SVG→PNG/PDF 转换器」；③ 手工按 Validation 七项核对，
逐项 pass/fail + gate 写进 result.json 的 verification 与 machine_checks。

### 4. 目检（模型 1 次调用）

打开 `$OUT/<figure_id>.png` 实际看图：箭头起终点与语义（激活→、抑制⊣）、
区室包含、上下游顺序、图例与系列对应、遮挡、豆腐块、裁切。观察写进
`$W/visual.json`：`{"file","sha256","status","observation"}`，并把结论回填
result.json（`verification` 补一条 visual 检查，gate=enforced）。发现问题回
spec 修（≤2 轮）；来不及修就 partial + limits。

### 5. 编辑既有图（保源编辑分支）

- **改标签/样式/期刊格式**：只改 spec 的 style/size/labels（不动 mapping），
  用上次的 `figure_spec.json` 作基线重建：

  ```sh
  "$PY" -B "$S/scripts/scifig_build.py" build --spec "$W/spec.json" \
    --baseline "$OUT/figure_spec.json" --out "$OUT" --work "$W"
  ```

  change_record 逐图元比较源文件/行列/数值，确认 `data_mapping_unchanged`。
  数据映射要改（改数值/柱高/点位）→ 改 spec 重跑 3（重绘即新版本，diff 记
  进 change_log），不用定点编辑脚本。
- **对既有 SVG 定点修改**（改一个标签/一处颜色）：

  ```sh
  "$PY" -B "$S/scripts/svg_edit.py" apply --in <原始SVG> --ops "$W/ops.json" \
    --out "$OUT/figure.svg" --ledger "$OUT/edit-record.json"
  ```

  ops 逐条 `{"id","attribute","before","after","source"}`（attribute:
  text/fill/stroke/style/text_segments）；before 与现状精确一致才应用，否则
  整体拒绝；原文件只读；台账记 before/after、两端 sha256、改动范围外结构
  diff（必须为空）。编辑后跑 `scifig_build.py audit` 并重新渲染 PNG/PDF
  预览，导出证据同样逐字写入 render_evidence。

### 6. result.json 收尾（模型核对 ≤1 次调用）

核对 `$OUT/result.json` 具备：`case_id`、`status`（complete/partial/failed，
**由 checks 决定**）、`editable_source_file`、`export_files`、`provenance`、
`change_record`、`checks`、`machine_checks`（三组三元组 + gate 四态）、
`render_evidence`（PNG/CHECK OK 逐字）、`numeric_unbacked`、
`registry_evidence`（含 gain_evidence）、`verification`（七项，每项四态）、
`uncertainty`、`output_contract`（**全部必填字段在根上镜像**，未填的在
`unfilled_contract_fields` 列出并说明）、`caption_draft`。多案例时根
result.json 含 `cases` 汇总。目检/修 spec 后再渲染一次让状态更新。

## Validation（每案例七项，逐项 pass/fail，每条带 gate 四态，写进 result.json verification）

1. **契约**：result.json 含 case_id、status、output_contract 全部字段（根
   镜像）；填不出的写 missing_information + 原因。（gate：跑了=enforced）
2. **实体溯源**：每个实体/节点/边带 source（quote 逐字命中材料原文）；
   图上没有任何 spec 未声明的文本。机检组 `svg_text_checks` 逐条三元组。
3. **关系语义**：边两端点存在、方向与材料一致、抑制是 T 杠不是箭头、
   loop/反馈指回更上游、区室包含正确。机检组 `svg_geometry_checks` 逐条
   三元组（schematic_layout/schematic_edges/entities_in_source）。
4. **数据一致**：每个图元反算值 == 重读源表行列值（容差 0.6% 量程）；
   误差端点/箱四分位/热图色值同源核对（data_encoding），同属
   `svg_geometry_checks`。
5. **图例与标注**：图例条目 == 系列顺序；轴标签含单位；类别刻度 == 数据
   类别；n 与误差含义可见；显著性带来源。机检组 `legend_checks` 逐条三元组
   （legend/units/category_labels/sample_size/errorbars）。
6. **可编辑与导出**：SVG 文字未转曲、字体覆盖全部字符、PNG ≥300 dpi
   （预设 600）RGB 非空白、PDF 尺寸正确且字体嵌入；`render_evidence` 内
   PNG OK/CHECK OK 逐字 + 尺寸/sha256（editable_svg_text/font_coverage/
   export_files）。
7. **诚实状态**：status 与 checks 一致；fail/warn 全部在 uncertainty/
   limits 说明；`numeric_unbacked` 非空时逐条说明未回证原因与处置；未完成
   项不假装完成。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 材料缺失/歧义/冲突 | 不补造；采用最直接读法 + uncertainty；冲突以数据文件/原图为准 |
| 论文图无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 数值只存在于正文/图注 | data.inline + 每行附 _quote（该行数值的逐字原文引文）回证；回证不上的值会进 numeric_unbacked，处置写 uncertainty |
| quote 在材料中找不到 | 回材料改 quote 原文；改不了就删该断言 |
| 抑制/激活关系不明 | 按原文动词判断（promote/activate→箭头；suppress/block/inhibit→T 杠）；仍不明用无箭头线 + uncertainty |
| 图例与数据对不上 | 回映射列检查 series 列值 == 图例；改 spec 重跑 |
| 无 CJK 字体 | inspect 已列可用字体；脚本自动回退；仍失败用材料英文名 + uncertainty |
| SVG→PNG/PDF 无转换器 | 按第 3 步降级链逐个试；全失败只交付 SVG + limits |
| 节点重叠/文字遮挡 | 用坐标重排或加大 size_mm；auto-layout 时改节点顺序 |
| svg_edit op 未命中 | 台账记失败项 + uncertainty；改 before 重跑，不猜目标 |
| render_svg/build 脚本失败 | 退出码恒 0、result.json 已写 failed+stage+traceback；按第 3 步降级链由模型手工完成，绝不阻塞交付 |
| 请求/时间将尽 | 已落盘部分 + status=partial + limits 缺什么 |

## Budget（严格遵守）

每案例模型请求 **≤ 10 次**：读输入 1、写骨架 1、写 spec 1–2、目检 1、收尾
1，其余（inspect/提取/渲染/机检/回证/增益/编辑/导出）全走脚本。**熔断线：
48 次请求 / 700 秒**（题面上限 64/900），触线即用现有落盘收尾。单次回复不贴
SVG/大 JSON 全文，只读脚本摘要。脚本退出码恒 0，状态只通过 result.json 传递。

## 输入 / 输出约定

- 输入：`/input/case.json`、`/input/task.md` 与材料（CSV/TSV/XLSX/JSON/
  Markdown 表、论文 PDF、既有 SVG/PNG）。
- 工作区：`/app/work/sc/`（inspect.json、spec.json、提取文本、change_log、
  visual.json）。
- 输出：`/app/output/`：result.json + `<figure_id>.svg/.pdf/.png` +
  figure_spec.json + data_map.csv + checks.json + caption_draft.md
  （+ edit-record.json）。根上放带 case_id 前缀的主文件副本。
- 脚本（提交包内，容器中位于 `$S/scripts/`，全部为**可选加速器**）：
  `render_svg.py`（**渲染主路径**：单命令渲染+三组机检+render_evidence+
  numeric_unbacked+registry_evidence+result 装配，退出码恒 0）、
  `scifig_build.py`（inspect/build/audit，保源编辑基线重建）、
  `svg_edit.py`（保源定点编辑）、`pdf_extract.py`（PDF 文本提取）。
  格式见 `$S/docs/SCHEMA.md`、`$S/docs/STYLE_PRESETS.md`、
  `$S/docs/CHECKLIST.md`；最小示例 `$S/example/README.md`（示例数据为合成
  虚构，非正式案例答案）。
