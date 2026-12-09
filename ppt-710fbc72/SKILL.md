---
name: slide-adapt
description: Adapt academic presentation content onto a real master/layout template with verifiable inheritance and batch consistency: read the case contract and the actual materials, inspect the target template's masters/layouts/placeholders and the starting deck baseline (including distorted pictures), extract the paper's narrative thread with verbatim evidence, plan pages under the fixed audience/time/slide-count constraints, rebuild the deck ON the template so every slide really inherits its layout/theme (aspect-fit figures, font ladder, footer/page numbers), audit EVERY page for layout/overflow/font/figure consistency, export real PDF/PNG previews, and deliver result.json with per-page evidence mapping and deviation records. Use when the task asks to migrate or adapt existing research materials or an existing deck into a specified PPT template with editable output and rendered previews.
---

# slide-adapt — 学术 PPT 模板与格式适配 Skill

把现有科研材料/起始演示稿**迁移并适配**到指定模板：适配的不是配色，而是
**母版与版式的真实继承**（每页版式来自模板、主题不被覆盖）、**版心内的
可解释字号阶梯**（溢出记录截断，绝不静默缩字号）、**图表等比适配**
（按真实像素纵横比 contain/cover，不放拉伸变形）、**逐页批量一致性**
（每一页都审计，不只封面和前三页）与**导出渲染核对**（PDF/PNG 与 pptx
一致，字体替换/图片丢失如实记录）。成品可打开、可编辑、可放映，并能由
他人按记录复跑逐页核对。

**第一步永远是逐条读 `/input/case.json` 与 `/input/task.md` 的
output_contract，抠出确切要求的文件名、JSON 字段、导出格式与证据范围；
再读题末「组织方具体输入修订」段（本任务为 "Concrete editable presentation
task"：案例含真实母版/版式模板、需适配的起始 deck、固定听众/时长/页数与
full-source/uncertainty 规则）；然后读全部材料文件，从实际内容提取，绝不
凭文件名或领域标签猜内容。**

## 适用条件

- 输入任务要求把论文/研究材料或既有演示稿**适配进指定模板**：交付可编辑
  演示文件 + 讲稿/备注 + 页级证据映射 + 导出件；案例会给出**目标模板
  .pptx**（母版/版式/占位符）与（需要时）**起始 deck .pptx**，并固定
  听众/时长/页数。
- 输入材料：论文 PDF（正文+图表）、数据表、目标模板、起始 deck。
- **不适用**：论文精读结论生产、科研绘图美化、学术写作润色——本 Skill 只
  负责「现有内容 → 模板内的可讲、可核验、可编辑页面」。

## 硬性规则

1. **不补造内容**。页面上每个论断、每个数字、每个图表引用必须来自输入
   材料；材料未给出的结论/对照/参数一律不写。无法确定的写 `uncertainty`。
2. **逐页溯源**。IR 中每个主张/方法/结果/局限/结论带 `evidence`
   （材料原文逐字引用，数字必须出现在 quote 里）与 `source_loc`
   （文件:页码/章节/行列）；页级证据映射（evidence_map.json）把每页内容
   回指材料位置。
3. **一页一主张**。每页只有一个可讲的一句话结论（claim），其余是支撑它的
   证据、数字或图表；结论强度 direct/indirect/inferred/unreported 四档
   标注，不夸大。
4. **继承真实发生**。输出 PPTX 从**模板文件**打开生成（不新建母版、不新建
   版式、不改主题/配色/页脚）；每页使用模板已有版式，文本写入版式占位符；
   构建后用 audit_deck.py 逐页验证：版式名 ∈ 模板版式集合、母版数不变、
   主题 clrScheme/fontScheme 语义一致。起始 deck 的内容（含图片）作为
   迁移来源写入模板版式，不把旧版式原样带进来。
5. **图表等比适配，防张冠李戴**。图片按真实像素纵横比 contain（letterbox
   居中）入容器；确需铺满才用 center-cover 裁剪并记录裁剪比例；占位符框
   与图纵横比不符时改用占位符区域内的等比放置（记录 used_placeholder=
   false）。图号与页内引用、题注逐字一致；示意图标注「示意图，非实验数据」。
6. **字号阶梯，禁静默缩放**。title 24pt / body 16pt / caption 10pt，硬下限
   18/14/10pt；装不下就截断并逐条记录（含 at_pt），绝不把字号压到不可读。
7. **批量一致性覆盖每一页**。页脚文本写入版式 FOOTER 占位符、页码继承版式
   SLIDE_NUMBER 占位符；audit_deck.py 对**每一页**（不只前三页）审计标题
   位置/字号/溢出/图纵横比/页脚/备注，all_pages_audited=true 才算通过。
8. **备注是讲法，不是复读**。讲解备注写 takeaway/讲法/指哪里/过渡/可能
   追问/备用证据，不与页面文字重复。
9. **诚实报告**。运行状态由自检结果决定：verify 全过且 PDF/PNG 预览齐全才
   写 `success`；有 FAIL 或缺预览写 `partial` 并写明 limits；核心内容无法
   完成写 `failed`。绝不伪装完成、绝不伪造预览。

## Workflow

### 阶段 0 — 读取输入（全部用工具/脚本，不占模型请求）

1. 读 `/input/case.json` 与 `/input/task.md`：确认 case_id、任务、材料清单、
   听众/时长/页数约束、**目标模板路径**、**起始 deck 路径（如有）**、
   output_contract 字段（确切文件名与 JSON key），以及「组织方具体输入修订」
   段对输入的具体规定。
2. 材料提取（PDF 直接用实际文件，无预解析层）：

```bash
python3 /skills/weekly-skill/scripts/pdf_extract.py <论文.pdf> \
    --out /app/work/<case_id>/sources
```

   读输出的 `<stem>.txt`（文本）、`captions.json`（图/表题注与页码、正文
   引用位置）、`figures/figures_report.json`（图区域裁切）、`meta.json`。
   纯扫描件（has_text_layer=false）才走 OCR，不确定处标 uncertainty。

### 阶段 1 — 模板与起始 deck 基线（脚本，构建前记录）

```bash
python3 /skills/weekly-skill/scripts/template_inspect.py <目标模板.pptx> \
    --out /app/work/<case_id>/template_report.json
python3 /skills/weekly-skill/scripts/template_inspect.py <起始deck.pptx> \
    --out /app/work/<case_id>/startdeck_report.json   # 仅当案例给了起始 deck
```

   读两份报告：母版数/版式名/占位符 idx 与几何/页脚占位符/主题 sha256/
   默认字体；起始 deck 逐页标题、文本、备注、**图片真实像素纵横比与旧放置
   框**（distorted=true 表示旧稿把图拉变形，适配时纠正）。

### 阶段 2 — 构建内容 IR（第 1 次模型调用，产出 JSON）

按 `docs/SCHEMA.md` 写 `/app/work/<case_id>/ir.json`：

- `objective`/`methods`/`results`/`limits`/`conclusions`：每条带 evidence
  {quote, source_loc}；quote 逐字来自提取文本，数字必须出现在 quote 里。
- `figures`/`tables`：从 captions.json 取逐字题注 + 页码；`kind` 必填
  （data/schematic/photo/unknown——含 "schematic/diagram/flow" 的标
  schematic）。
- 起始 deck 需要保留/迁移的内容（如某页的讲法、某张旧图）在 `migration`
  中列出：起始 deck 页号 → 保留项（title/body/notes/picture 序号）。
- `uncertainty`：图区域无法定位、数值歧义、材料冲突等，逐条写处置。

### 阶段 3 — 页级规划（脚本，确定性）

写 `/app/work/<case_id>/config.json`（audience_type/audience_prior/
audience_concerns/goal/time_minutes/max_slides，全部来自 case.json 约束；
`footer_text` 来自模板或案例指定）：

```bash
python3 /skills/weekly-skill/scripts/plan_deck.py \
    --ir /app/work/<case_id>/ir.json --config /app/work/<case_id>/config.json \
    --out /app/work/<case_id>/plan.json --md /app/work/<case_id>/plan.md
```

   读 plan.md 复核（第 2 次模型调用）：主线与材料贡献一致、页序可讲、图
   绑定对、取舍合理；起始 deck 里要迁移的图片在 plan 中以 `deckfig-<起始
   页>-<序号>` 引用。不合理就改 config/IR 重跑，改动记
   `/app/work/<case_id>/change_log.md`。

### 阶段 4 — 适配生成（脚本，输出从模板打开 → 继承真实发生）

```bash
python3 /skills/weekly-skill/scripts/adapt_deck.py --plan plan.json \
    --template <目标模板路径> --start-deck <起始deck路径(如有)> \
    --images /app/work/<case_id>/sources --font auto \
    --footer-text "<页脚文本(来自案例/模板)>" \
    --out /app/output/<case_id>/deck.pptx \
    --report /app/work/<case_id>/adapt_report.json
```

- 图文件：pdf_extract 的裁切文件经 figures_report.json 映射到论文图号后放
  `sources/figures/figure_manifest.json`（figid → 相对路径），或直接命名
  `figid.png`；裁不出就保留「讲时指材料原文」占位，不假装有图。起始 deck
  图片由脚本自动导出为 `deckfig-<页>-<序号>.*`（deform 的旧图以真实纵横比
  重放）。
- 溢出：adapt_report.json 记录每次截断（含 at_pt）；禁止静默缩字号
  （正文 ≥14pt、标题 ≥18pt 硬下限）。
- CJK 字体 `--font auto` 自动发现（fc-list / Windows Fonts），latin+ea 双写
  ；失败记告警。若 python-pptx 缺失：`python3 -m pip install python-pptx`。

### 阶段 5 — 逐页批量一致性审计（脚本，覆盖每一页）

```bash
python3 /skills/weekly-skill/scripts/audit_deck.py \
    --deck /app/output/<case_id>/deck.pptx --template <目标模板路径> \
    --template-report /app/work/<case_id>/template_report.json \
    --adapt-report /app/work/<case_id>/adapt_report.json \
    --plan /app/work/<case_id>/plan.json --out /app/work/<case_id>/audit_report.json
```

   审计项：母版数不变；**每一页**版式 ∈ 模板版式集合；主题 clrScheme/
   fontScheme 语义一致；标题/正文占位符实际使用；字号阶梯；标题溢出估计；
   图片放置框纵横比与真实像素纵横比偏差 ≤2%；图号与 plan 的 figure_notes
   一致；版式定义页脚占位符的页面均已继承；备注覆盖 ≥80%。任一 FAIL → 修
   plan/IR 重跑阶段 3–5（≤2 轮，每轮记 change_log）。

### 阶段 6 — 导出预览

```bash
python3 /skills/weekly-skill/scripts/render_preview.py \
    /app/output/<case_id>/deck.pptx --out-dir /app/output/<case_id>/preview
```

   转换链 soffice → libreoffice → unoconv → PowerPoint COM；全缺失时只交付
   deck.pptx 并在 result.json limits 如实说明。**必须检查 PDF 有内容、PNG
   非空；字体替换/图片丢失类告警写进 limits。**

### 阶段 7 — 自检与交付

```bash
python3 /skills/weekly-skill/scripts/verify.py \
    --ir /app/work/<case_id>/ir.json --plan /app/work/<case_id>/plan.json \
    --deck /app/output/<case_id>/deck.pptx --sources /app/work/<case_id>/sources \
    --artifacts /app/output/<case_id>/preview \
    --template-report /app/work/<case_id>/template_report.json \
    --adapt-report /app/work/<case_id>/adapt_report.json \
    --audit-report /app/work/<case_id>/audit_report.json \
    --contract /input/case.json \
    --report /app/work/<case_id>/verify_report.json
python3 /skills/weekly-skill/scripts/compose_result.py \
    --case /input/case.json --ir /app/work/<case_id>/ir.json \
    --plan /app/work/<case_id>/plan.json \
    --verify /app/work/<case_id>/verify_report.json \
    --render-report /app/output/<case_id>/preview/render_report.json \
    --deck /app/output/<case_id>/deck.pptx \
    --adapt-report /app/work/<case_id>/adapt_report.json \
    --audit-report /app/work/<case_id>/audit_report.json \
    --template-report /app/work/<case_id>/template_report.json \
    --change-log /app/work/<case_id>/change_log.md \
    --sources-dir /app/work/<case_id>/sources \
    --evidence-map-out /app/output/<case_id>/evidence_map.json \
    --out /app/output/result.json
```

   写 `/app/output/result.json`：`case_id`、`status`（由 verify 结果决定）、
   `goal`、`audience`、`narrative`、`slides`（逐页 title/claim/strength/
   figure_refs/notes_file）、`coverage` 六要素（thread/page_structure/
   figure_binding/narrative_logic/template_compliance/export_rendering，逐项
   给文件并在结果根镜像）、`adaptation` 与 `per_page_deviation`（逐页：版式
   /占位符使用/字号/图纵横比/裁剪/截断——他人复跑逐页核对的依据）、
   `evidence_map`、`sources`、`uncertainty`、`change_records`、
   `verification`（verify_report 逐项 pass/warn/fail）、`limits`、`outputs`；
   **case.json 的 output_contract 字段必须全部出现在结果根**。第 3 次模型
   调用复核 result.json：contract_unresolved 字段按实际结果填写或写明
   missing_information 原因，禁止静默留空。交付目录 `/app/output/<case_id>/`
   放 deck.pptx、preview/（pdf+png）、evidence_map.json、plan.json、ir.json、
   verify_report、audit_report、adapt_report、change_log.md；`/app/output/`
   根放带 `<case_id>_` 前缀的主文件副本。多案例时根 result.json 按题面
   contract 汇总。

## Validation（每案例自检清单）

1. **契约镜像**：case.json output_contract 的每个字段出现在 result.json 根，
   值非空或显式 missing_information（列入 contract_unresolved）。
2. **引用逐字溯源**：每条 quote 与图/表题注在提取文本中逐字或高相似命中；
   数字出现在 quote 里；不命中即 FAIL。
3. **继承真实**：母版数量不变；每一页版式名 ∈ 模板版式集合；主题
   clrScheme/fontScheme 语义一致；标题/正文写入占位符（adapt_report 逐页
   记录）。
4. **逐页批量审计**：audit_report 的 all_pages_audited=true，且页数 == deck
   页数；每页审计标题/正文占位符、字号阶梯、溢出、图纵横比（≤2% 偏差）、
   页脚占位符继承、备注。
5. **页数与时长**：总页数 ≤ max_slides（硬上限）；时间分配 ≤ 时限；叙事
   顺序 title→intro→method→results→conclusion→qa→backup 不回跳。
6. **图绑定与一页一主张**：页面引用的图存在于材料且有逐字题注；示意图标
   schematic；每页唯一 claim、≤5 要点、强度四档合法；备注与页面文字不
   重复。
7. **导出件与状态诚实**：deck.pptx 可被 python-pptx 打开、页数匹配；PDF 头
   合法；PNG 预览存在（或如实告警）；result.json status 与自检结果一致。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 图区域无法定位 | 用整页截图或保留图引用占位注明「讲时指材料原文」；入 uncertainty，不造假 |
| 模板缺目标版式（如无图片版式） | 选最接近版式（有标题占位符），图放正文占位符下方区域；adapt_report 记录替代选择 |
| 占位符缺失/几何不匹配 | 图改放占位符区域内的等比位置并记录 used_placeholder=false；不新建母版/版式 |
| 文本框溢出 | 按占位符几何预算截断（记录 kept_chars+at_pt）；不缩小字号 |
| 起始 deck 图片被拉伸（distorted） | 迁移时按真实像素纵横比重放，adapt_report 记录纠正 |
| 中文字体缺失 | --font auto 自动发现；仍失败记告警，勿硬编码失效字体名 |
| 图表源文件失效 | 「无可用图片文件——讲时指材料原文」占位；入 uncertainty |
| 无 soffice 等转换器 | 只交付 pptx + limits 说明（render_report 如实记录） |
| 材料歧义/冲突 | 采用最直接读法，写入 uncertainty 与 change_log |
| 页数超限 | 重跑规划（降 content_budget），取舍进 tradeoffs |
| 自检/审计 FAIL | 修 IR/plan 重跑（≤2 轮），每轮记 change_log；修不动按真实状态交付 |
| 材料缺失/无法读取 | result.json 的 sources/limits 说明，status 按实际给 |

## Budget（严格遵守）

- 每案例模型请求 ≤ **10 次**（官方上限 64 次）；总运行 ≤ **900 秒**；单次
  响应 ≤ **16384 tokens**（含 reasoning）。提取、模板检查、规划、适配、
  审计、导出、自检、结果汇总全部走脚本。
- 中间产物尽早落盘（ir/plan/adapt_report/audit_report/change_log）；预算
  不足交付已完成的 partial（例如只有 plan.json + 可编辑 pptx 而无 PDF
  预览，如实写 limits）。

## 输入 / 输出约定

- 输入：`/input/case.json`（case_id、任务、材料路径、听众/时长/页数、目标
  模板、起始 deck（如有）、output_contract）与 `/input/task.md`；材料按
  case.json 路径读取。
- 工作区：`/app/work/<case_id>/`（提取文本、IR、config、plan、报告、
  change_log）。
- 输出：`/app/output/` 根（result.json + 前缀副本）与
  `/app/output/<case_id>/`（完整交付集）。
- 关键脚本（提交包内）：`scripts/pdf_extract.py`、`scripts/template_inspect.py`、
  `scripts/plan_deck.py`、`scripts/adapt_deck.py`、`scripts/audit_deck.py`、
  `scripts/render_preview.py`、`scripts/verify.py`、`scripts/compose_result.py`。
  案例容器中位于 `/skills/weekly-skill/scripts/`。
