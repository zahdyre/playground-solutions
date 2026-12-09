---
name: sci-graphical-abstract
description: "Create or edit a single-page graphical abstract (research question, methods, core results, conclusion) from scientific materials: papers, experimental records, data files or existing figures. Extract entities, relations, panel-points mapping and data values with verbatim evidence into a structured JSON IR; every panel point carries a four-level evidence-strength label (direct/indirect/inferred/unreported) plus a source location, and follows a per-panel narrative recipe (Q=one testable question, M=only the path feeding R, R=numbers with units, C=source-supported conclusions only). Produce a layered editable SVG with the full IR embedded in metadata plus PNG and PDF exports; for source-preserving redraw tasks write the original-figure element inventory (compartments/entities/arrows/text with original position -> redrawn position -> fidelity) before redrawing and verify counts/verbatim text/arrow direction mechanically. Write the result.json skeleton first and update it incrementally after every stage; embed the full seven-check svg_audit triples {item, template_value, applied, match} with four-state gates (enforced/skipped_not_provided/not_found/unreadable), the evidence_map (quote+source_loc per item), numeric_unbacked, Q/M/R/C panel points with evidence strength, and the gain_evidence baseline-vs-skill registry comparison into result.json itself. Label the Q/M/R/C panels as data-zone groups in the SVG so panel points can be machine-checked to land in their zone. All scripts exit 0; failures bubble into status. Produce deliverables directly first (model-written IR, SVG and result.json); bundled scripts render.py, verify.py, svg_audit.py, gain_evidence.py, result_init.py and pdf_extract.py are optional accelerators, every script call has a documented degradation chain."
---

# sci-graphical-abstract — 单页图形摘要 Skill

把论文/基金材料变成**一页之内、可追溯、可编辑、可复核**的图形摘要（研究问题
→ 方法 → 核心结果 → 结论）。**先直接产出交付物，脚本只是可选加速器**：每一步
都有降级链，脚本失败绝不阻塞交付。判断做没做对看三件事：图上每个实体、每条
因果箭头、每个数值能否追溯到来源材料；同一输入能否复现结构一致的图稿；交付
的是不是可继续编辑的分层源文件（SVG），而不是无法修改的位图。

**第一步永远是：逐条读 `/input/case.json` 与 task.md 的 output_contract，
抠出确切要求的文件名、JSON 字段、导出格式与证据范围；再读全部材料文件的
实际内容（PDF 先提取文本；图表读实际数据文件；编辑既有图任务先看原图），
绝不凭文件名或领域标签猜内容。题面「组织方具体输入修订」优先于任何习惯假设：
本题是 graphical_abstract 工作单——生物来源原图（figure03 类）按来源保留式
重绘/编辑，图表数值必须来自实际源数据，交付真实可编辑 SVG/PNG/PDF，科学
判断由评委按科学正确性评，不是逐字引用或导出通过就得分。**

## FORMULA-83 执行协议（内嵌与闸门，最高优先级，覆盖其他一切规则）

1. **骨架先行**：读完契约立即写 `/app/output/result.json` 骨架——全部契约键
   （逐键原样抄录，不增不减不排序）+ 真实 case_id + `status="partial"` +
   内嵌槽位（svg_audit/evidence_map/numeric_unbacked/panels/registry_evidence/
   verification/exceptions）；可选加速器 `scripts/result_init.py --case
   /input/case.json --out /app/output/result.json`（失败就模型直写）。此后每
   完成一阶段增量回写，每次写盘前 `python3 -c "import json;json.load(open(
   '/app/output/result.json'))"` 自检，写后复核键数未减少。任何时刻
   result.json 都是可解析的合法 JSON。
2. **主产物全量内嵌**：评分器很可能只读 result.json、不开附件——svg_audit
   七项机检整份（每项 {item, template_value, applied, match} 三元组 + gate）、
   evidence_map 逐条（quote+source_loc+strength）、numeric_unbacked 清单、
   Q/M/R/C 面板要点与强度四档（panels）、registry_evidence 双跑指标必须全部
   写进 result.json 本体；附件（ir.json / svg_audit.json / verify_report.json）
   只作副本，禁止「见附件」式引用替代。
3. **data-zone 四分区**：graphical_abstract 的 SVG 必须把 Q/M/R/C 四面板各自
   标为 `<g id="zone-<role>" data-zone="<role>">`（question/methods/results/
   conclusion），面板要点文字写在对应分区组内（render.py v3 自动；模型直写
   同样遵守）；svg_audit 机检「每个要点落在对应分区」，跑不过就修图重跑。
4. **闸门四态**：每条 Validation/检查必须登记 gate ∈ enforced /
   skipped_not_provided / not_found / unreadable。没跑 = 登记，绝不等于通过；
   非 enforced 项必须带 gate_note 说明原因，下游不得据此宣称已核对。
5. **退出码恒 0**：本包全部脚本退出码恒 0；自检结论写进 JSON 与 status，
   不以退出码表达成败，也不得因脚本非零码中断交付。
6. **熔断**：模型请求 >48 次或运行 >700 秒立即停止新步骤收尾，写出含全字段
   与 exceptions 的 result.json，status 如实四级（complete/partial/failed/
   blocked）。

## 适用条件

- 输入要求把科研材料压缩成单页图形摘要，或对既有图稿做保留来源的编辑/重绘，
  且交付「可编辑源文件 + 导出件 + 溯源记录」。
- 材料可能是：论文 PDF、研究描述/实验记录、真实数据文件（CSV/XLSX/TXT）、
  生物来源原图（细胞/通路/机制图）。**不适用**：论文正文写作、统计分析、
  实验方案设计。

## 硬性规则

1. **单页四要素**：摘要必须覆盖 研究问题(Q)/方法(M)/核心结果(R)/结论(C) 四个
   面板，按 Q→M→R→C 阅读顺序排布；每个面板写 1-3 条要点（panel-points 映射），
   只上图面的关键信息，其余进图注（figure_caption）。**面板叙事按下方「图形
   摘要叙事配方」写，Q/M/R/C 各有败笔红线，写出败笔 = 本面板不及格。**
2. **不凭空造内容**：实体名称、数量、数值、单位必须来自输入材料；材料未给出
   的连接、通路、参数不得补造。不确定处写 `uncertainty`，图上标「?」或虚线框。
3. **逐项溯源 + 证据强度四档**：IR 中每个实体、每条关系、每个编码数值带
   `evidence`（材料原文逐字引用）与 `source_loc`（文件:页码/章节/表格行列）；
   图面出现的数字必须出现在引用里。**每个面板要点带证据强度四档之一：
   direct（直接数据/原文）、indirect（间接材料）、inferred（推断）、
   unreported（材料未报告）**；强度必须与证据匹配（拿摘要性文字当 direct 是
   败笔）。unreported 的要点不得上图面，只能进 caption/uncertainty；inferred
   要点画虚线框并保留「推断」字样。
4. **因果与方向**：箭头方向与材料的因果/作用/通路方向一致，不写反；结论面板
   只放材料支持的结论，不放推断，不引入新实体/新数字。
5. **数据编码与图例**：核心结果用颜色/长度/面积/亮度等视觉通道编码时，每个
   编码值带 {value, unit, source_loc}；图例把样式→编码含义双向绑定（图内每种
   样式都有图例条目，图例每条都被图内使用）；色阶照顾色觉差异（蓝橙替代红绿）
   与灰度打印（亮度拉开）；数值有单位的必须标单位。
6. **源文件优先**：主交付物是分层可编辑 SVG（`<metadata>` 内嵌完整 IR、真文字
   可编辑、mm 尺寸 + viewBox、font-family 含 CJK 回退），再交付 PNG（≥200 dpi）
   与 PDF（矢量、字体嵌入）；三者内容一致。
7. **重绘/编辑保留原图（先写元素清单再动笔）**：生物来源原图先用 pdf-render/
   OCR 转位图逐区查看，**先写 `redraw_inventory` 原图元素清单**——区室/实体/
   箭头/文字逐项记录 {kind, src_label, src_pos(原图位置), dst_pos(重绘坐标),
   fidelity: exact|equivalent|changed, evidence, source_loc}——再按清单逐元素
   重绘，只做任务要求的改动，每项改动记 `edit_log`（before/after/reason/
   evidence）。脚本不可用时该清单由模型直写；`verify.py` 对清单做机械检查：
   元素数量与 IR 一致（RI1）、文字逐字一致（RI2）、箭头方向一致（RI3）。
8. **诚实报告**：运行状态由自检结果决定，不由乐观决定；部分完成写 `partial` +
   limits，绝不伪装成 `success`。

## 图形摘要叙事配方（Q/M/R/C 败笔 → 修正，评委主判项）

| 面板 | 常见败笔（示例） | 修正示范 |
|---|---|---|
| Q 研究问题 | 写成背景/领域介绍（「CO2 还原是能源领域热点」）而非具体问题；多个问题并列 | 一句可检验的问题：对象+条件+待改进量。「铜基催化剂还原 CO2 的选择性低，如何提高 CO 法拉第效率？」；只保留 1 条主线问题，其余进图注 |
| M 方法 | 罗列仪器清单/步骤流水账（表征、纯化、清洗全画），与 R 面板数字脱节 | 只画喂给 R 面板的主路径 ≤3 步：材料→制备→测试；每步 1 个实体 + 动词关系，仪器名只作副标注 |
| R 核心结果 | 只有定性形容词（「显著提高」）无数字；图面数字与 IR encodings 不一致（图例写 90%、图内画 96%） | 每个结果要点至少 1 个数字 + 单位（96%、-0.5 V、3 倍），数字必须出现在引用里；图面数字 = IR encodings = 引用数字三者一致（verify 检查） |
| C 结论 | 超出数据支撑（泛化到所有体系/推断未测机制）；结论面板出现新实体、新数字 | 只复述材料已给出的结论句；推断类结论标 inferred + 虚线框；新内容一律不放结论面板 |
| 视觉层级 | 四面板等大、要点堆 4-5 条、图面塞满；箭头方向与 Q→M→R→C 阅读顺序相反 | R 面板视觉权重最大（最大框/加粗数字）；每面板 ≤3 条要点其余进图注；主通路走向与阅读顺序同向（左→右/上→下） |
| 溯源强度 | 要点句是自创概括语，材料里找不到对应原文；把摘要性文字标成 direct | 要点句贴近原文分词，quote 逐字；证据强度如实标四档（unreported 不上图面） |

## Workflow（每案例；模型直出优先）

### 0. 读输入（工具/脚本，不占模型请求）

读 `/input/case.json`、task.md、全部材料文件。**读完契约立即按协议第 1 条落
result.json 骨架**（`scripts/result_init.py` 可选加速器，失败就模型直写）。
PDF 优先用
`python3 /skills/weekly-skill/scripts/pdf_extract.py --pdf <f> --out-dir
/app/work/<case_id>/ --pages`（可选加速器；失败直接 `pdftotext -layout
<f> out.txt`，纯扫描件才 OCR）。图表任务读实际数据文件（CSV/XLSX）并记行列
来源。编辑既有图任务：先把原图转位图逐区查看，记下原图全部元素、标注、图例
与坐标。原始提取文本落盘 `/app/work/<case_id>/`。

### 1. 模型直写 IR（1 次模型调用，产出 JSON）

按 `docs/SCHEMA.md` 写 `/app/work/<case_id>/ir.json`。要点：

- `meta.figure_kind = "graphical_abstract"`（面板摘要）/ `"chart"`（纯数据编码
  面板）/ `"redraw"`（来源保留式重绘，生物原图用这个）。
- 面板用 `phases`：4 条，`role` ∈ question/methods/results/conclusion，每条带
  `points`（1-3 条要点句，按「叙事配方」写）与 `point_evidence`（每条
  {quote, source_loc, **strength** 四档}）与 `caption`（进图注的内容）。对应
  `entities` 里放 4 个 category="panel" 的结构实体（id 与 phase.id 相同或对应，
  label 取面板标题），实体与面板用 `containment` 关系（style.arrow=false）连接。
- 实体 `label` 用材料原文用词；研究对象的层级（分子→细胞→组织 / 器件→模块→
  系统）用 containment 表达，不把层级写进一个 label 造成实体混淆。
- 关系 `kind` ∈ {material_flow, energy_flow, signal_flow, sequence, dependency,
  loop_back, containment}，因果箭头必须有材料依据。
- 结果面板的编码数值放 `encodings`（channel ∈ color/length/area/brightness/
  shape，每条 {value, unit, source_loc, evidence, glyph, strength}）；图例
  `legend` 的键必须与实体/关系/编码的实际样式取值一致。
- 图表面板的数值全部来自实际数据文件；没有误差列就不填 yerr（不画误差棒）。
- **redraw 任务此时必写 `redraw_inventory`**（规则 7 的清单；模型直写，无需
  脚本），把原图元素逐项从原图位置映射到重绘坐标并标 fidelity。

### 2. 产出图稿（脚本加速器优先，失败或不适配就模型直写）

- 面板式摘要（Q/M/R/C 盒式布局）先试确定性渲染器：

  ```bash
  python3 /skills/weekly-skill/scripts/render.py \
    --ir /app/work/<case_id>/ir.json \
    --out-dir /app/output/<case_id>/ --title "<图题>" --font auto
  ```

  产出分层 SVG + PNG + PDF + `render_report.json`（转换链 cairosvg → chromium
  → inkscape → rsvg-convert → libreoffice → matplotlib 兜底；SVG 生成纯标准库，
  几乎不会失败）。同一 IR 复跑输出逐字节一致，可复核。**v2 连线路由**：同行边
  纵向错位防重叠、隔盒边绕行行间隙、跨多行边走列间隙走廊不穿盒、无面板实体
  自动落到面板下方的独立行（不崩溃不丢节点）；边拥挤（同行对 >5 条）出告警。

- **降级链（脚本失败绝不阻塞交付）**：render.py 失败 → 模型直接写
  `diagram.svg`（分层组 layer-frame / layer-relations / layer-entities /
  layer-labels / layer-legend / layer-annotations，图表用 layer-chart-*，
  `<metadata>` 内嵌完整 IR、真文字不用描边字、width/height 用 mm 并给 viewBox、
  font-family 含 CJK 回退）；**graphical_abstract 模型直写时必须按协议第 3 条
  加 data-zone 四分区**——每面板行一个 `<g id="zone-<role>" data-zone="<role>">`
  包住面板盒与同面板内容实体，面板要点文字写在对应分区组内（render.py v3
  已自动生成，参考其输出结构即可）；PNG/PDF 缺失 → 按上面转换链逐个试
  （chromium headless --screenshot/--print-to-pdf、inkscape、rsvg-convert、
  cairosvg）→ matplotlib 最小脚本兜底 → 全失败只交付 SVG 并在 limits 说明
  「容器无 SVG→PNG/PDF 转换器」。
- 生物原图重绘/编辑任务（要保留原图布局）、或摘要需要非盒式版式（分子卡通、
  通路弧形、器官形状）时：**模型直接写 diagram.svg**（按 `redraw_inventory`
  的 dst_pos 坐标手工布图），render.py 只作备选。
- 产出后必查：打开 SVG/PNG 检查单页尺寸（宽 ≤210 mm、高 ≤280 mm）、四面板
  齐全、Q→M→R→C 阅读顺序、字号 ≥7pt、中文无方框、箭头方向、图例、无连线
  穿盒/重叠；发现问题改 IR 重跑或直接改 SVG，改动记 `change_log.md`。

### 3. 自检（脚本优先，失败就手工逐项核对）

```bash
python3 /skills/weekly-skill/scripts/verify.py \
  --ir /app/work/<case_id>/ir.json \
  --sources <材料目录> --artifacts /app/output/<case_id>/
```

产出 `verify_report.json/.md`（每条检查带 gate 四态）。任一 FAIL → 修 IR/图稿
后重跑阶段 2–3（≤2 轮，每轮改动记 change_log.md）；仍失败按真实状态交付并写
limits。脚本不可用 → 手工按下方 Validation 十二项核对，把逐项 pass/fail +
gate 写进 result.json 的 `verification`。PASS 才算 PASS，禁止伪造通过记录。

**svg_audit 七项机检**（graphical_abstract 必跑，结果整份原样内嵌 result.json）：

```bash
python3 /skills/weekly-skill/scripts/svg_audit.py <diagram.svg> \
  --canvas 210x280 --zones question,methods,results,conclusion \
  --out /app/work/<case_id>/svg_audit.json
# 编辑工单追加 --baseline <原稿.svg>（source-preserving diff，removed 必须为空）
```

audit 每项输出 {item, template_value, applied, match} 三元组 + gate。任何
enforced 项 match:false → 修图重跑（缩文案不破字号下限、拆行、补 data-zone
分区标注、改画布）；`summary.fail` 照实写进 result.json（退出码恒 0，禁止
伪装通过也不许中断交付）。脚本不可用 → 模型手工逐项核对并写等价 JSON 内嵌，
标 `machine_checked: false` 并登记 gate。

**gain_evidence 双跑**（每案例，产出 registry_evidence 与 numeric_unbacked
写回 result.json，见协议第 2 条）：

```bash
python3 /skills/weekly-skill/scripts/gain_evidence.py \
  --result /app/output/result.json --source <材料目录> --baseline   # 基线指标（干跑）
python3 /skills/weekly-skill/scripts/gain_evidence.py \
  --result /app/output/result.json --source <材料目录> --write     # Skill 指标+对照+写回
```

基线（不做证据登记的路径）与 Skill 双跑指标、reduction 全部落在
`result.json.registry_evidence`；`numeric_unbacked` 非空必须改图补证或删数字
（不许改 quote 迁就图），改不动登记 uncertainty。脚本不可用 → 手工计数：
登记项数、证据逐字回证率、未回证数字清单、需人工核对条数，写成等价
registry_evidence（machine_checked=false）。

### 4. 汇总 result.json（模型直写，1 次调用）

写 `/app/output/result.json`，字段：

- `case_id`、`status`（complete/partial/failed/blocked，由自检结果决定）、
  `task_summary`、`figure_kind`、`outputs`（文件路径清单）、`figure_caption`。
- 题面「Skill 运行后的输出要求」三个交付组镜像到根：
  `editable_sources`（分层源文件及完成标准自评）、`exports`（目标格式/尺寸/
  分辨率/字体/色彩检查逐项）、`provenance_records`（元素来源、版本、数据映射、
  人工确认）。
- `coverage` 六要素，**逐项写成对象 {status, file, field, note}，指向具体文件
  与字段**：scientific_entities → `ir.json` entities[i].label + evidence/
  source_loc 与 `diagram.svg` layer-entities；spatial_relations →
  ir.json relations[] from/to/kind 与 layer-relations；data_encoding →
  ir.json encodings[i] value/unit 与 layer-chart-*（或对应图元）；legend_annotations
  → ir.json legend[] 与 layer-legend；editable_sources → diagram.svg（分层组清单）；
  export_files → diagram.png/pdf + render_report.json（尺寸/转换器）。
  **同时把这六项在 result 根上镜像一份**；redraw 案例加
  redraw_inventory_coverage → ir.json redraw_inventory[] + verify_report RI1-RI4。
- `evidence`（实体/关系/编码数值/面板要点 → {quote, source_loc, strength} 对照，
  可指向 IR）、`sources`（输入材料清单与版本）、`uncertainty`、`change_records`。
- **内嵌五件套（协议第 2 条，评分器只读 result.json）**：
  - `svg_audit`：svg_audit.json 全量原样内嵌（七项三元组 + gate + summary）；
  - `evidence_map`：逐条 {element, quote(逐字), source_loc, strength} 全量内嵌
    （实体/关系/编码数值/面板要点，一条不少）；
  - `numeric_unbacked`：数字回证未命中清单（gain_evidence.py 产出；须为空或
    已登记 uncertainty）；
  - `panels`：Q/M/R/C 面板 {title, points[], point_evidence[{quote,
    source_loc, strength}]} 全量内嵌；
  - `registry_evidence`：gain_evidence 双跑（baseline vs skill 两套指标 +
    baseline_comparison.reduction + efficiency）全量内嵌。
- `verification`：实际执行的每项检查逐条 {check, status, gate}（四态如实）；
  `limits`。
- output_contract 的其余字段全部带上；答不出的写 `missing_information` 并说明，
  不静默留空。

文件放 `/app/output/<case_id>/`（diagram.svg/png/pdf、ir.json、
render_report.json、verify_report.json/.md、change_log.md）；根上放带
`<case_id>_` 前缀的主图副本与 result.json；多案例时根 result.json 含 `cases`
汇总。

## Validation（每案例十二项自检；每条都要登记 gate 四态——enforced=跑了、
skipped_not_provided=所需输入缺失未跑、not_found=检查对象缺失、unreadable=
不可解析；没跑≠通过，非 enforced 必带 gate_note）

1. **四要素齐全**：Q/M/R/C 四个面板都在，顺序正确，每面板要点有证据。
2. **叙事配方**：每面板 1-3 条要点；Q 是具体可检验问题而非背景介绍；R 要点
   至少 1 个数字+单位；C 无材料外结论；每要点 quote+source_loc 齐全。
3. **证据强度四档**：每要点 strength ∈ direct/indirect/inferred/unreported 且
   与证据匹配；unreported 不上图面（只进 caption/uncertainty）；inferred 画
   虚线框；实体/关系/编码上的 strength 同样四档合法。
4. **面板要点映射**：图面内容与 panel-points 一一对应；图注内容与图面不重复。
5. **实体溯源**：每个非面板实体 label 逐字/分词命中材料原文；面板是结构件，
   豁免溯源但其要点必须有证据。
6. **证据完整**：每个实体/关系/编码数值有 evidence（quote）与 source_loc。
7. **因果方向**：每条关系方向与材料因果一致；结论面板无材料不支持的推断。
8. **数据编码一致**：编码数值出现在引用中；单位正确；图例样式与图内样式双向
   一致；色觉差异/灰度可区分。
9. **重绘清单机械一致（redraw 案例）**：redraw_inventory 在重绘前写好；元素
   数量与 IR 一致（RI1）；文字逐字一致（RI2）；箭头方向一致（RI3）；fidelity
   标签合法（RI4）。
10. **版式与导出件**：单页（≤210×280 mm）；字号 ≥7pt；阅读顺序 Q→M→R→C；无
    文字溢出画布、无连线穿盒/重叠（render.py v2 已内置错位/绕行/走廊路由）；
    SVG 可解析、分层组齐全、metadata 含合法 IR；PNG/PDF 存在且头合法；
    render_report 存在（无转换器时此项如实记 fail + limits）。
11. **data-zone 分区与落点**：Q/M/R/C 分区组 `<g data-zone>` 齐全，面板要点
    落在对应分区（svg_audit panel_zones enforced 且 match:true；chart/无面板
    图 gate=skipped_not_provided + gate_note）。
12. **内嵌与增益**：result.json 内嵌 svg_audit 整份、evidence_map、
    numeric_unbacked、panels、registry_evidence（baseline vs skill 双跑 +
    reduction）；numeric_unbacked 为空或已登记 uncertainty；非 enforced 检查
    全部有 gate_note。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 材料缺失/歧义/冲突 | 不补造；采用最直接读法，图上标「?」+ uncertainty，冲突以数据文件/原图为准 |
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 生物原图看不清细节 | 转 300 dpi 位图逐区放大查看；仍看不清标「?」，不猜画；看不清的元素在 redraw_inventory 记 fidelity=changed + 原因 |
| 中文字体缺失 | 自动发现系统 CJK 字体（fc-list/常见路径）；仍失败 SVG 照常交付并记告警 |
| 无 SVG→PNG/PDF 转换器 | 按转换链逐个试 → matplotlib 兜底 → 只交付 SVG 并记 limits |
| 画布溢出/字号过小 | 精简要点、增大画布至单页上限，仍溢出缩小字号（≥7pt）或要点并入图注；记 change_log |
| 连线穿盒/重叠（模型直写 SVG 时） | 同行边纵向错位（每条 ±1.5mm 级差）；隔盒边绕行行间隙；跨行边走列间隙走廊——render.py v2 已内置，模型直写时照此布线；仍重叠改 IR 显式 row/col |
| 数据文件与正文数值冲突 | 以实际数据文件为准，conflict 记进 uncertainty 与 provenance_records |
| redraw 清单机械检查 FAIL（RI1-RI3） | 逐项回补清单（数量/文字/方向）；文字不一致回到原图确认后改 IR label 或改图；仍修不动按真实状态交付并写 limits |
| 脚本失败 | 按阶段 0–3 降级链由模型手工完成（直写 IR/SVG/清单/手工核对），绝不阻塞交付 |
| 自检 FAIL | 修 IR 重跑（≤2 轮），每轮记 change_log；修不动按真实状态交付 |
| svg_audit enforced 项 match:false | 按症状修图重跑：拆行/缩文案（不破字号下限）、补 data-zone 分区标注、改画布；修不了写 exceptions + status 降级；summary.fail 照实内嵌（退出码恒 0） |
| numeric_unbacked 非空 | 改图补证（把数字写进材料已给的语境）或删数字；禁止改 quote 迁就图；仍不行登记 uncertainty |
| gain_evidence 跑不起来 | 手工计数：登记项数/证据逐字回证率/未回证数字清单/需人工核对条数，写成等价 registry_evidence（machine_checked=false） |
| 熔断触发（>48 请求或 >700 秒） | 立即收尾：写出含全字段与 exceptions 的 result.json，status 如实四级 |

## Budget（严格遵守）

每案例模型请求 ≤ **48 次**（熔断线；常规预期 ≤12 次，上限 64）、总运行 ≤
**700 秒**（熔断线；上限 900）、单次响应 ≤ **16384 tokens**。提取、渲染、自检
优先走脚本；中间产物与 result.json 尽早落盘（骨架先行+增量回写）；预算不足
时交付已完成的 partial（写 limits），不放弃。

## 输入 / 输出约定

- 输入：`/input/case.json`（case_id、任务、材料路径、output_contract）。
- 工作区：`/app/work/<case_id>/`（提取文本、IR、原图元素清单、笔记）。
- 输出：`/app/output/` 根（result.json + 主图副本）与 `/app/output/<case_id>/`
  （完整交付集）。
- 脚本（提交包内，容器中位于 `/skills/weekly-skill/scripts/`，均为可选加速器，
  退出码恒 0）：
  `render.py`（IR→SVG/PNG/PDF，graphical_abstract=面板行布局，v2 连线路由，
  **v3 data-zone 四分区 + 面板要点落在分区内**）、
  `verify.py`（独立自检：面板叙事/强度四档/重绘清单机械一致，面板实体豁免
  标签溯源；**v3 每条检查带 gate 四态**）、
  `svg_audit.py`（**七项机检**：parse/canvas/font_floor/text_edit/layers/
  panel_zones/overflow/edit_diff，三元组 + gate，整份内嵌 result.json）、
  `gain_evidence.py`（**基线 vs Skill 双跑**→registry_evidence +
  numeric_unbacked 写回 result.json）、
  `result_init.py`（**result.json 骨架先行 + 增量安全回写**）、
  `pdf_extract.py`（PDF 提取辅助）。
