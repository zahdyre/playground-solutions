---
name: paper2slides
description: Turn research papers and study materials into an evidence-mapped, template-compliant academic slide deck: extract the narrative thread (question, methods, key evidence, limits, conclusions), plan slides with one claim per page bound to the paper's figures/tables/sections, write speaker notes that do not repeat slide text, build an editable PPTX on an actual master/layout template or adapt a starting deck in place with python-pptx, export real PDF/PNG previews, and independently verify quote traceability, figure binding, template compliance, overflow honesty and export integrity. Use when the task asks for an editable presentation file plus rendered previews and per-page evidence mapping from scientific source material.
---

# paper2slides — 论文转学术汇报 Skill

把固定论文/科研材料变成**可讲、可核验、可编辑**的学术 PPT：材料 → 内容 IR
（主张+逐字证据+图表定位）→ 听众/时长/页数驱动的页级规划（一页一主张）→
按实际模板母版/版式生成或原位改写既有演示文稿 → PDF/PNG 预览导出 → 独立自检
→ result.json。判断做没做对，不看页数，看三件事：每页论断能否回溯到论文的
图、表、章节原文；主线是否与论文自身贡献一致（不是按段落顺序搬运）；成品能否
在指定模板/软件里打开、播放、编辑，并由他人按记录复跑出同一版式。

**第一步永远是逐条读 `/input/case.json` 与 task.md 的 output_contract，抠出
确切要求的文件名、JSON 字段、导出格式与证据范围，再读「组织方具体输入修订」
段；然后读全部材料文件，从实际内容提取，绝不凭文件名或领域标签猜内容。**

## 适用条件

- 输入任务要求把论文/研究材料组织成**学术汇报**（组会/答辩/评审），交付可编辑
  演示文件 + 讲解备注 + 页级证据映射 + 导出件；案例可能给出**模板 .pptx**
  （母版/版式）或**需改写的起始演示文稿 .pptx**，并固定听众/时长/页数。
- 输入材料：论文 PDF（正文+图表）、数据表、模板、起始 deck。**不适用**：论文
  精读结论生产、科研绘图美化、学术写作润色——本 Skill 只负责「材料 → 可讲页面」。

## 硬性规则

1. **不补造内容**。页面上每个论断、每个数字、每个图表引用必须来自输入材料；
   材料未给出的结论/对照/参数一律不写。无法确定的写 `uncertainty`。
2. **逐页溯源**。IR 中每个主张/方法/结果/局限/结论带 `evidence`
   （材料原文逐字引用，数字必须出现在 quote 里）与 `source_loc`
   （文件:页码/章节/行列）；页级映射表（evidence_map.json）把每页内容回指
   材料位置。
3. **一页一主张**。每页只有一个可讲的一句话结论（claim），其余都是支撑它的
   证据、数字或图表；结论强度与证据匹配，用 direct/indirect/inferred/
   unreported 四档标注，不夸大。
4. **图表绑定，防张冠李戴**。页面引用的图必须存在于材料且有逐字题注；图题注、
   编号、单位、图注与正文引用必须对得上；示意图（schematic）页面上标注
   「示意图，非实验数据」，不当作实验证据。
5. **听众与时长优先**。页数与节比重由听众类型与时长预算决定，max_slides 是
   硬上限；被砍内容进入取舍记录（tradeoffs）与备用页，取舍可复核。
6. **模板合规**。给定模板就用它的母版与版式：不新建母版、不改主题/配色/页脚，
   内容写进占位符；给定起始演示文稿就原位改写（保留版式与非文本形状），不
   重做整份。
7. **备注是讲法，不是复读**。讲解备注写 takeaway/讲法/指哪里/过渡/可能追问/
   备用证据，不与页面文字重复。
8. **诚实报告**。运行状态由自检结果决定：verify 全过且 PDF/PNG 预览齐全才写
   `success`；有 FAIL 或缺预览写 `partial` 并写明 limits；核心内容无法完成写
   `failed`。绝不伪装完成、绝不伪造预览。

## Workflow

### 阶段 0 — 读取输入（全部用工具/脚本，不占模型请求）

1. 读 `/input/case.json` 与 `/input/task.md`：确认 case_id、任务、材料清单、
   听众/时长/页数约束、模板或起始 deck、output_contract 字段（确切文件名与
   JSON key）。
2. 材料提取（PDF 直接用实际文件，无预解析层）：

```bash
python3 /skills/weekly-skill/scripts/pdf_extract.py <论文.pdf> \
    --out /app/work/<case_id>/sources
```

   读输出的 `<stem>.txt`（文本）、`captions.json`（图/表题注与页码、
   正文引用位置）、`figures/figures_report.json`（图区域裁切）、`meta.json`。
   纯扫描件（has_text_layer=false）才走 OCR，不确定处标 uncertainty。
3. 模板/起始 deck 检查（记录生成前的模板基线）：

```bash
python3 /skills/weekly-skill/scripts/template_inspect.py <模板或起始deck.pptx> \
    --out /app/work/<case_id>/template_report.json
```

### 阶段 1 — 构建内容 IR（第 1 次模型调用，产出 JSON）

按 `docs/SCHEMA.md` 把材料整理成 IR，写 `/app/work/<case_id>/ir.json`：

- `objective`/`methods`/`results`/`limits`/`conclusions`：每条带 evidence
  {quote, source_loc}；quote 逐字来自提取文本，数字必须出现在 quote 里。
- `figures`/`tables`：从 captions.json 取逐字题注 + 页码；`kind` 必填
  （data/schematic/photo/unknown——含 "schematic/diagram/flow" 的标 schematic）。
- `uncertainty`：图区域无法定位、数值歧义、材料冲突等，逐条写处置。

### 阶段 2 — 页级规划（脚本，确定性）

写 `/app/work/<case_id>/config.json`（audience_type/audience_prior/
audience_concerns/goal/time_minutes/max_slides，全部来自 case.json 约束）：

```bash
python3 /skills/weekly-skill/scripts/plan_deck.py \
    --ir /app/work/<case_id>/ir.json --config /app/work/<case_id>/config.json \
    --out /app/work/<case_id>/plan.json --md /app/work/<case_id>/plan.md
```

读 plan.md 复核（第 2 次模型调用）：主线与论文贡献一致、页序可讲、图绑定对、
取舍合理；不合理就改 config/IR 重跑，改动记 `/app/work/<case_id>/change_log.md`。

### 阶段 3 — 生成/改写演示文稿（脚本）

```bash
# 案例给模板：按模板版式新建（模板文件本身绝不修改）
python3 /skills/weekly-skill/scripts/build_pptx.py --plan plan.json \
    --template <模板路径> --images /app/work/<case_id>/sources --font auto \
    --out /app/output/<case_id>/deck.pptx \
    --report /app/work/<case_id>/build_report.json
# 案例给起始 deck：原位改写（保留版式与非文本形状）
python3 /skills/weekly-skill/scripts/build_pptx.py --plan plan.json \
    --start-deck <起始deck路径> --images /app/work/<case_id>/sources --font auto \
    --out /app/output/<case_id>/deck.pptx \
    --report /app/work/<case_id>/build_report.json
```

- 图文件：figures_report.json 的裁切文件映射到论文图号后放
  `sources/figures/figure_manifest.json`（figid → 相对路径），或直接命名
  `figid.png`；裁不出就保留「讲时指材料原文」占位，不假装有图。
- 溢出：build_report.json 记录每次截断；禁止静默缩字号（正文 ≥14pt）。
- CJK 字体 `--font auto` 自动发现（fc-list / Windows Fonts）；失败记告警。
- 若 python-pptx 缺失：`python3 -m pip install python-pptx`。

### 阶段 4 — 导出预览

```bash
python3 /skills/weekly-skill/scripts/render_preview.py \
    /app/output/<case_id>/deck.pptx --out-dir /app/output/<case_id>/preview
```

转换链 soffice → libreoffice → unoconv → PowerPoint COM；全缺失时只交付
deck.pptx 并在 result.json limits 如实说明。**必须检查 PDF 有内容、PNG 非空。**

### 阶段 5 — 自检与交付

```bash
python3 /skills/weekly-skill/scripts/verify.py \
    --ir /app/work/<case_id>/ir.json --plan /app/work/<case_id>/plan.json \
    --deck /app/output/<case_id>/deck.pptx --sources /app/work/<case_id>/sources \
    --artifacts /app/output/<case_id>/preview \
    --template-report /app/work/<case_id>/template_report.json \
    --build-report /app/work/<case_id>/build_report.json \
    --contract /input/case.json \
    --report /app/work/<case_id>/verify_report.json
```

任一 FAIL → 修 IR/plan/config 重跑阶段 2–5（≤2 轮，每轮记 change_log）；仍失败
按真实状态交付并写明限制。然后：

```bash
python3 /skills/weekly-skill/scripts/compose_result.py \
    --case /input/case.json --ir /app/work/<case_id>/ir.json \
    --plan /app/work/<case_id>/plan.json \
    --verify /app/work/<case_id>/verify_report.json \
    --render-report /app/output/<case_id>/preview/render_report.json \
    --deck /app/output/<case_id>/deck.pptx \
    --build-report /app/work/<case_id>/build_report.json \
    --template-report /app/work/<case_id>/template_report.json \
    --change-log /app/work/<case_id>/change_log.md \
    --sources-dir /app/work/<case_id>/sources \
    --evidence-map-out /app/output/<case_id>/evidence_map.json \
    --out /app/output/result.json
```

写 `/app/output/result.json`，字段必须含：`case_id`、`status`（由 verify 结果
决定）、`goal`、`audience`、`narrative`、`slides`（逐页 title/claim/strength/
figure_refs/notes_file）、`coverage` 六要素（thread/page_structure/
figure_binding/narrative_logic/template_compliance/export_rendering，逐项给
文件并在结果根镜像）、`evidence_map`、`sources`、`uncertainty`、
`change_records`、`verification`（对应 verify_report 逐项 pass/warn/fail）、
`limits`、`outputs`；**case.json 的 output_contract 字段必须全部出现在结果
根**。第 3 次模型调用复核 result.json：contract_unresolved 字段按实际结果填写
或写明 missing_information 原因，禁止静默留空。交付目录
`/app/output/<case_id>/` 放 deck.pptx、preview/（pdf+png）、evidence_map.json、
plan.json、ir.json、verify_report、change_log.md；`/app/output/` 根放带
`<case_id>_` 前缀的主文件副本。多案例时根 result.json 按题面 contract 汇总。

## Validation（每案例自检清单）

1. **IR 完整**：objective/methods/results/limits/conclusions 齐全；results/
   conclusions 每条有 evidence{quote, source_loc}。
2. **引用逐字溯源**：每条 quote 与图/表题注在提取文本中逐字或高相似命中；
   数字出现在 quote 里；不命中即 FAIL。
3. **页数与时长**：总页数 ≤ max_slides（硬上限）；时间分配 ≤ 时限；叙事顺序
   title→intro→method→results→conclusion→qa→backup 不回跳。
4. **一页一主张 + 备注分离**：每页唯一 claim、≤5 要点、强度四档合法；备注
   含 takeaway 与讲法/过渡，且与页面文字不重复。
5. **图绑定**：页面引用的图存在于材料且有逐字题注（防张冠李戴）；未用图在
   取舍记录中说明；示意图标 schematic。
6. **模板合规**：母版数量不变、所用版式全部来自模板、主题 XML 哈希不变；
   edit 模式保留非文本形状并记录改写基线；文本截断全部记录在案。
7. **导出件与结果**：deck.pptx 可被 python-pptx 打开、页数匹配、≥80% 内容页
   有备注；PDF 头合法；PNG 预览存在（或如实告警）；result.json 契约字段齐全、
   status 与自检结果一致、contract 字段全部镜像。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 图区域无法定位 | 用整页截图或保留图引用占位注明「讲时指材料原文」；入 uncertainty，不造假 |
| 公式为图片/符号丢失 | 用材料原文表述或截图保留，注明格式限制 |
| 模板占位符不足/版式装不下 | 减要点、按占位符写入；截断必须记录；不新建母版 |
| 中文字体缺失 | --font auto 自动发现；仍失败记告警，勿硬编码失效字体名 |
| 无 soffice 等转换器 | 只交付 pptx + limits 说明（render_report 如实记录） |
| 材料歧义/冲突 | 采用最直接读法，写入 uncertainty 与 change_log |
| 页数超限 | 重跑规划（降 content_budget），取舍进 tradeoffs |
| 自检 FAIL | 修 IR/plan 重跑（≤2 轮），每轮记 change_log；修不动按真实状态交付 |
| 材料缺失/无法读取 | result.json 的 sources/limits 说明，status 按实际给 |

## Budget（严格遵守）

- 每案例模型请求 ≤ **10 次**（官方上限 64 次）；总运行 ≤ **900 秒**；单次
  响应 ≤ **16384 tokens**（含 reasoning）。提取、模板检查、规划、生成、导出、
  自检、结果汇总全部走脚本。
- 中间产物尽早落盘（ir/plan/report/change_log）；预算不足交付已完成的
  partial（例如只有 plan.json + 可编辑 pptx 而无 PDF 预览，如实写 limits）。

## 输入 / 输出约定

- 输入：`/input/case.json`（case_id、任务、材料路径、听众/时长/页数、模板或
  起始 deck、output_contract）与 `/input/task.md`；材料按 case.json 路径读取。
- 工作区：`/app/work/<case_id>/`（提取文本、IR、config、plan、报告、
  change_log）。
- 输出：`/app/output/` 根（result.json + 前缀副本）与
  `/app/output/<case_id>/`（完整交付集）。
- 关键脚本（提交包内）：`scripts/pdf_extract.py`、`scripts/template_inspect.py`、
  `scripts/plan_deck.py`、`scripts/build_pptx.py`、`scripts/render_preview.py`、
  `scripts/verify.py`、`scripts/compose_result.py`。案例容器中位于
  `/skills/weekly-skill/scripts/`。
