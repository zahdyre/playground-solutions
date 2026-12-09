---
name: paper2slides
description: Turn research papers and study materials into an evidence-mapped, template-compliant academic slide deck: extract the narrative thread (question, methods, key evidence, limits, conclusions), plan pages with one claim per page bound to the paper's figures/tables/sections via verbatim quotes, write speaker notes that do not repeat slide text, build an editable PPTX on an actual master/layout template or adapt a starting deck in place, export real PDF/PNG previews, and verify with a pre-build PLAN gate (quote verbatim + numeric back-check + evidence coverage, four-state gates) plus a post-build audit with template-fit triplets; the main artifact (per-page title/claim/bullets/figures/notes/evidence) is fully embedded in result.json. Includes a 4-level zero-dependency delivery chain (scripts -> embedded minimal pptx code -> HTML -> text outline) so result.json is always delivered. Use when the task asks for an editable presentation file plus rendered previews and per-page evidence mapping from scientific source material (学术汇报/答辩/组会PPT).
---

# paper2slides — 论文转学术汇报 Skill（FORMULA-83 零依赖版）

**第一步永远是逐条读 `/input/case.json` 与 task.md 的 output_contract，抠出
确切要求的文件名、JSON 字段、导出格式与证据范围，再读「组织方具体输入修订」
段；然后读全部材料文件（PDF 用实际提取文本，无预解析层），从实际内容提取，
绝不凭文件名或领域标签猜内容。** 可评主体是 result.json 里**全量内嵌的
slides**（每页 title/claim/bullets/figures/notes/evidence），评审不开附件即可
逐页核对；pptx + PDF/PNG 渲染件 + 证据映射是配套实物。

## 0. 执行协议（最高优先级，先于一切工作）

1. **第 1 步（首个响应内）**：读 `/input/case.json`，把 `output_contract` 全部
   字段名原样抄下 + `case_id`。
2. **第 2 步（同响应内）**：立即写 `/app/output/result.json` **骨架**（case_id
   + 契约全字段，值 null，`status:"in_progress"`）。此后每完成一步回填；
   即使熔断/崩溃，result.json 必须存在、字段完整、JSON 合法（失败也交付）。
3. **每步一次写盘动作**：脚本输出或 result.json 回填，不许只打印不落盘；
   写盘后 `python3 -c "import json;print(len(json.load(open('/app/output/result.json'))))"`
   自检，字段只增不减。
4. **广度优先**：先跑通全链拿到可评产物，再回头逐页精修；禁止单页打磨。
5. **预算熔断**：48 次模型请求 / 700 秒即停止新工作，保存已有产物，status
   如实降级 partial（≥64 请求/900 秒是官方上限，熔断留裕量）。
6. **退出码恒 0**：所有脚本（含闸门/校验/构建）退出码一律 0，失败只经由
   verdict/报告传递——非零退出会中断平台会话导致整跑 failed。
7. **不许编造**：数字/quote/模板值/渲染状态只来自机器输出；材料缺失、无法
   判断、运行失败三者分开写进 uncertainty。

## 1. 零依赖交付链（首要机制，任何一级失败就降一级，永不空手）

| 级 | 交付方式 | 触发条件 | 产物 |
|---|---|---|---|
| L1 | 脚本链 `scripts/`（build_pptx 等 8 个） | 脚本在位 | deck.pptx + 全部报告 |
| L2 | **内嵌最小 pptx 代码**（下框直抄运行，仅需 python-pptx） | 脚本不可用/缺包 | deck.pptx |
| L3 | 模型直接写 HTML（`/app/output/<case_id>/deck.html`） | L2 也失败 | 可打开可放映的 HTML 页面版 |
| L4 | 模型直接写纯文本提纲（`deck_outline.txt`） | L3 也失败 | 逐页提纲 |
| L0 | **result.json 骨架先行 + 增量写盘**（永不失败） | 一切失败 | 全字段 + 内嵌 slides |

L2 内嵌代码（直抄到 `min_build.py` 运行；plan.json 为规划脚本或模型手写产出）：

```python
import json, sys
from pptx import Presentation
from pptx.util import Inches

plan = json.load(open(sys.argv[1], encoding="utf-8"))
src = sys.argv[3] if len(sys.argv) > 3 else None      # 模板可选：克隆其母版/版式
prs = Presentation(src) if src else Presentation()
for s in plan.get("slides", []):
    try:
        sl = prs.slides.add_slide(prs.slide_layouts[5 if s.get("figure_refs") else 1])
    except Exception:
        sl = prs.slides.add_slide(prs.slide_layouts[1])
    try:
        sl.shapes.title.text = s.get("title", "")
    except Exception:
        pass
    lines = [s.get("claim", "")] + ["• " + str(b) for b in (s.get("bullets") or [])[:5]]
    try:                                        # 首选版式正文占位符
        body = sl.placeholders[1].text_frame
        body.text = lines[0] if lines else ""
        for ln in lines[1:]:
            body.add_paragraph().text = ln
    except Exception:                           # 版式无正文占位符 → 独立文本框
        box = sl.shapes.add_textbox(Inches(0.5), Inches(1.6), Inches(12.3), Inches(5.0))
        tf = box.text_frame
        tf.text = lines[0] if lines else ""
        for ln in lines[1:]:
            tf.add_paragraph().text = ln
    notes = s.get("speaker_notes") or {}
    try:                                        # 备注=讲法，不复述页面
        sl.notes_slide.notes_text_frame.text = "\n".join(
            "%s：%s" % (k, v) for k, v in notes.items() if v)
    except Exception:
        pass
prs.save(sys.argv[2])
print("saved:", sys.argv[2], "slides:", len(plan.get("slides", [])))
```

L3 HTML：模型直接写，每页一个 `<section>`，`<h1>`标题、`<p>`主张、
`<ul><li>`要点、`<footer>证据: “quote”（locator）</footer>`、备注放
`<aside class="notes">`。L4 提纲格式：`# P页号 title｜claim` + 每行
`- 要点 / - 证据: "quote"（locator）/ - 备注: ...`。**无论落到哪级，
result.json 的 deliverable.slides 都要全量内嵌（见第 6 步），且 degrade_chain
逐级登记**。

## 2. Workflow（线性 6 步，第 2 步之外全走脚本）

### 第 1 步 — 契约、骨架、材料与模板探查（全脚本）
```bash
python3 /skills/weekly-skill/scripts/pdf_extract.py <论文.pdf> --out /app/work/<case_id>/sources
python3 /skills/weekly-skill/scripts/template_inspect.py <模板或起始deck.pptx> \
    --out /app/work/<case_id>/template_report.json   # 无模板则跳过，登记 skipped_not_provided
```
- 按协议 1-2 抄契约、写骨架；听众/时长/页数上限记入 config.json。
- 模板基线（母版数、版式占位符几何、主题字体 major/minor latin+ea、accent
  配色、主题哈希、起始 deck 每页非文本形状数）**后续每条模板映射都引用这份
  机器报告的值，不许模型手抄转述**。
- 提取输出：`<stem>.txt`（文本）、`captions.json`（图/表题注+页码）、
  `figures_report.json`；纯扫描件才走 OCR，不确定处标 uncertainty。

### 第 2 步 — 内容 IR（第 1 次模型调用，按 docs/SCHEMA.md 写 ir.json）
- `objective/methods/results/limits/conclusions` 每条带 evidence
  {quote, source_loc}；**quote 逐字来自提取文本，数字必须出现在 quote 里**。
- `figures/tables` 从 captions.json 取逐字题注+页码；`kind` 必填
  （data/schematic/photo/unknown，题注含 schematic/diagram/flow 的标
  schematic——**示意图不是实验数据，页面标注，不得从图里读数**）。

### 第 3 步 — 页级规划（脚本，确定性）
```bash
python3 /skills/weekly-skill/scripts/plan_deck.py \
    --ir /app/work/<case_id>/ir.json --config /app/work/<case_id>/config.json \
    --out /app/work/<case_id>/plan.json --md /app/work/<case_id>/plan.md
```
- 排页：标题→问题→方法→结果→**限制（主线页，不进备用）**→结论→QA。**按论文
  贡献排页序，不是按章节顺序搬运**；超限先砍方法细节页，**不砍结果页与限制
  页**，取舍记 tradeoffs/change_log。主结论与支撑细节分开：支撑细节只进
  notes 或备用页。
- 页面组织规则（密度硬约束，闸门会查）：每页唯一 claim、≤5 条要点、单页文本
  ≤700 字符；备注 40-800 字且**不得复述页面文字**（takeaway/讲法/指哪里/
  过渡/可能追问/备用证据）；一页一主张，主张强度四档 direct/indirect/
  inferred/unreported。
- 第 2 次模型调用复核 plan.md：主线与论文贡献一致、页序可讲、图绑定对。

### 第 4 步 — 构建前 PLAN 闸门（fail 必须修完才准构建）
```bash
python3 /skills/weekly-skill/scripts/verify.py PLAN /app/work/<case_id>/plan.json \
    --paper /app/work/<case_id>/sources --out /app/work/<case_id>/gate_report.json
```
- **quote 闸门**：每条 quote 空白归一化后必须逐字出现在论文原文（改写/取整/
  换算一律 fail）。**数字闸门**：页面每个百分数/小数/带单位数必须在该页 quote
  里逐字出现，未命中登记 `numeric_unbacked`（有据但未回证的页面数字也要登
  uncertainty，不许编 quote 迁就页面）。**覆盖闸门**：每个内容页
  (intro/method/results/limitation/conclusion) ≥1 条带 locator 证据。
- verdict=fail → 改页面或补 quote，重跑闸门；**闸门退出码恒 0**。四态见第 4
  节：未运行的闸门在 uncertainty 登记「不得宣称已核对」。
- gate_report.json 的 `slides_embed`（每页 no/section/role/title/claim/
  bullets/figures/notes/evidence 机器合并）是 result.json 内嵌的唯一来源，
  **禁止手写**。

### 第 5 步 — 构建 + 渲染 + 构建后校验（脚本）
```bash
# 案例给模板：克隆模板构建（模板文件本身绝不修改）；给起始 deck：原位改写
python3 /skills/weekly-skill/scripts/build_pptx.py --plan plan.json \
    --template <模板路径|起始deck路径> --images /app/work/<case_id>/sources --font auto \
    --out /app/output/<case_id>/deck.pptx --report /app/work/<case_id>/build_report.json
python3 /skills/weekly-skill/scripts/render_preview.py \
    /app/output/<case_id>/deck.pptx --out-dir /app/output/<case_id>/preview
python3 /skills/weekly-skill/scripts/verify.py /app/output/<case_id>/deck.pptx plan.json \
    --paper /app/work/<case_id>/sources --ir ir.json --sources /app/work/<case_id>/sources \
    --artifacts /app/output/<case_id>/preview --contract /input/case.json \
    --template-report template_report.json --build-report build_report.json \
    --out /app/work/<case_id>/verify_report.json
```
- **模板真实继承**：模板主题含 ea 字体 → `font_mode=theme_inherit`（全册不写
  显式字体/颜色，改主题即整册换字变色）；主题无 ea 字体 → `cjk_explicit`
  （探测实存 CJK 字体，latin+ea 双写）。build_report 记录 font_mode、母版数、
  输出主题哈希。**机检三元组** `{item, template_value, applied, match}` 由
  verify 逐项生成（版式名、母版数、font_mode、主题哈希、页脚未动），整份内嵌
  result.json 的 template_fit。
- 溢出几何预算：按占位符实测几何（宽度×行数）预算，标题 20pt/正文 14pt 为
  下限，装不下→截断并逐条记 build_report.overflows，**禁止静默缩字号**。
- 图文件：figures_report 裁切文件映射图号后放 `sources/figures/figure_manifest.json`；
  裁不出就「讲时指材料原文」诚实占位，不假装有图。
- 渲染：soffice→libreoffice→unoconv→PowerPoint 链；全缺失只交 pptx 并如实记
  `render.status="no_renderer"`，不伪造。**必须检查 PDF 有内容、PNG 非空。**
- 构建后 verify：页数匹配、每页文本/备注/图嵌入、几何不越界、quote 闸门、
  数字回证、模板合规（母版数不变/版式全来自模板/主题 clrScheme+fontScheme
  语义一致/起始 deck 非文本形状保留）、导出件、result 契约。任一 FAIL → 修
  IR/plan/config 重跑 ≤2 轮（记 change_log）；仍失败按真实状态交付。

### 第 6 步 — result.json 定稿（主产物全量内嵌，全脚本）
```bash
python3 /skills/weekly-skill/scripts/compose_result.py --case /input/case.json \
    --ir ir.json --plan plan.json --verify verify_report.json --gate-report gate_report.json \
    --paper /app/work/<case_id>/sources --render-report preview/render_report.json \
    --deck deck.pptx --build-report build_report.json --template-report template_report.json \
    --change-log change_log.md --sources-dir /app/work/<case_id>/sources \
    --evidence-map-out /app/output/<case_id>/evidence_map.json --out /app/output/result.json
```
- `deliverable.slides` = slides_embed 全量内嵌（机器生成，禁止手写对账值）；
  `gates`（quote_gate/coverage_gate 四态 + numeric_unbacked + 闸门 verdict）、
  `template_fit` 三元组、`degrade_chain`、`registry_evidence`（gain_evidence.py
  基线 vs Skill 双跑：页证据覆盖率、quote 逐字可回证率、数值有据率、相对基线
  人工核对削减量）全部内嵌；status 由证据决定：
  `complete=全链通过`（success）`/ partial=有失败但有可评产物 / failed=无可用
  产物（仍写全字段）/ blocked=材料缺失无法开始`。coverage 六要素在 coverage
  与结果根镜像；output_contract 字段全部在结果根，算不出的写
  missing_information 并列 contract_unresolved，禁止静默留空。
- 内嵌超 16384 token 时分批写：先写骨架与 slides 前半，回填后再写后半，每段
  ≤1500 字。

## 3. 闸门四态（每条 Validation/闸门显式枚举，未跑 ≠ 通过）

`enforced`（已执行并计入总账）/ `skipped_not_provided`（参数未给，warn+登记）/
`not_found`（路径不存在，warn+登记）/ `unreadable`（存在但解析失败，warn+
登记）。闸门 note 一律写明「下游不得宣称已核对」。

## 4. 异常处置与降级链（每级登记 degrade_chain）

| 情形 | 处置 |
|---|---|
| 脚本缺失/崩溃 | 降级到 SKILL.md 内嵌代码直抄 → HTML → 提纲（第 1 节），逐级登记 |
| python-pptx 缺失 | template_inspect 仍用标准库取主题字体/配色/哈希（ok:false）；build 报 ok:false 退出码 0 → 走 L2/L3 |
| 模板缺失/损坏/非 pptx | 探查落失败报告正常退出 → 学术默认版式或 L2 构建 → uncertainty 登记 |
| 版式缺失/占位符不够 | 最近版式+独立文本框，登记 template_slot_insufficient，不改母版 |
| 图表提不出来 | 整页渲染 page_p{n}.png，figure_mode=page_render，禁止占位图 |
| 扫描件/加密 PDF | OCR 或页级渲染，locator 用页码，uncertainty 注明来源 |
| 页数超限 | 先砍方法细节页；结果页/限制页不砍；tradeoffs/change_log 记取舍 |
| 字体缺失/乱码 | 有模板→继承主题 ea 字体；无模板→探测实存 CJK 字体 |
| 渲染失败 | render_log 记原因，交 pptx+已完成部分，status=partial |
| 自检 FAIL | 修一轮重跑；仍失败如实写 gates/uncertainty 并交付，退出码恒 0 |

## 5. 最小调用示例（示意，非正式案例结果）

```bash
python3 scripts/pdf_extract.py /input/paper.pdf --out /app/work/<id>/sources    # → pages 12, captions 6
python3 scripts/template_inspect.py /input/template.pptx --out .../template_report.json  # → layouts 11, theme ea=宋体
python3 scripts/plan_deck.py --ir ir.json --config config.json --out plan.json   # → slides 10, backup 2
python3 scripts/verify.py PLAN plan.json --paper /app/work/<id>/sources \
    --out gate_report.json                       # → verdict:pass, quote_gate:enforced, numeric_unbacked:{}
python3 scripts/build_pptx.py --plan plan.json --template /input/template.pptx \
    --images .../sources --font auto --out deck.pptx --report build_report.json  # → font_mode:theme_inherit
python3 scripts/verify.py deck.pptx plan.json --paper ... --out verify_report.json  # → failed:0, template_fit match_all:true
python3 scripts/compose_result.py ... --out /app/output/result.json              # → status:complete, slides 内嵌
```

## 6. 交付自查清单

- [ ] result.json 含 case_id + output_contract 全部字段，无未解释 null；
      `deliverable.slides` 全量内嵌且每页带 evidence 定位
- [ ] 构建前闸门 verdict=pass（quote_gate+coverage_gate 均 enforced 且 fail=0）
- [ ] 页面数字全部回证（numeric_unbacked 为空或已登 uncertainty）；quote 逐字
- [ ] 每页一主张、要点 ≤5、单页 ≤700 字；notes 40-800 字非复述、含讲法
- [ ] 模板真实继承：build_report.font_mode=theme_inherit（主题含 ea 时）；
      template_fit 无未处理 match:false
- [ ] deck.pdf/PNG 存在且与 pptx 一致（或如实 no_renderer）；degrade_chain 完整
- [ ] registry_evidence 含基线 vs Skill 双跑指标；status/uncertainty/changelog
      诚实；每条闸门四态可解释；全部脚本退出码 0
