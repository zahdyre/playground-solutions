---
name: academic-briefing
description: "Organize research materials into an audience- and time-adapted academic presentation with verifiable page-level evidence mapping: extract the narrative thread (question, methods, results, limits, conclusions), plan one claim per slide with evidence strength labels, bind figures and source locations, write spoken-word speaker notes with per-slide spoken-time rehearsal (speak_seconds), script the opening 90 seconds (research question -> one-sentence answer -> evidence tour) and closing 30 seconds (conclusion -> boundary -> next step), prepare anticipated Q&A with page pointers and backup boundaries, generate an editable PPTX (template-based or by editing a starting deck), export PDF/PNG previews, and self-verify traceability, narrative order, slide/time budget and export integrity."
---

# academic-briefing — 按听众与时长组织学术汇报的 Skill

把论文/研究材料组织成可直接上台的汇报：**先直接产出交付物，脚本只是加速器**。
每一步都有降级路径——脚本失败绝不阻塞交付。判断做没做对看三件事：页面上每个
论断能否在源材料里找到对应位置、叙事顺序是否服务于指定听众与时长、从材料到
成稿的取舍能否被他人复核。

**第一步：逐条读 `/input/case.json` 与 task.md 的 output_contract，抠出确切
要求的文件名、JSON 字段、导出格式与证据范围；同时记下听众类型、时长、页数
上限、模板/起始演示文稿路径。全部材料文件读实际内容，不凭文件名猜。**

## 适用条件

输入：论文 PDF/研究报告/数据材料 + 任务说明（听众、时长、页数、模板或需
改写的既有演示文稿）。输出：可编辑演示文件 + 讲解备注 + 页级证据映射 +
result.json。**不适用**：论文精读、学术写作成稿、绘图素材生产。

## 硬性规则（写进每个案例交付物）

1. 页面每个论断、数字、图引用必须来自材料原文；材料没有的不补造，写进
   `uncertainty`。
2. 每页一个唯一主张（claim），标注证据强度四档之一：direct（直接数据/原文）、
   indirect（间接）、inferred（推断）、unreported（未报告）；强度与证据匹配。
3. 每页 claim 带证据：材料逐字引用（quote）+ 位置（source_loc，文件:页码/
   章节/表格行列）；**页内每个数字必须在 quote 里逐字出现**，未命中登记
   `numeric_unbacked`。
4. 页数与各节比重由听众（组会/答辩/评审）与时长决定，不按论文目录搬运；
   被砍内容写取舍记录（tradeoffs：砍了什么、为什么、去向备用页）。
5. 给定模板沿用其版式与母版；给定起始演示文稿原位改写、保留未涉及页。
6. 状态由自检决定，不由乐观决定：success 只在全部必填交付物通过自检时写；
   缺导出件写 partial + limits；核心内容没做出来写 failed。绝不假装完成。
7. **主产物全量内嵌 result.json**：`deliverable.slides` 每页内嵌 title/claim/
   evidence/bullets/notes/figures，`talkplan` 时长=节合计=页合计一致，`qa` ≥4
   条带 pointer/backup；机检三元组内嵌 `machine_check`（一行一条）。评审只读
   result.json 即可复核，附件只是副本。**脚本退出码恒 0**：结论只写在 JSON
   的 status 里，不让 harness 因退出码中断。

## 页级模板卡（听众速查 + what-to-say + speak_seconds + qa 骨架，一卡搞定）

每页只填 5 行字段：section+title ／ claim+claim_strength ／ evidence（quote+
source_loc+figure_refs）／ notes（takeaway + 30 秒口语 tell + speak_seconds）／
expect_question。三种听众只有三处不同：

| 听众 | 节比重 intro/method/results/conclusion/qa | 第一页 | 结论页讲法 |
|---|---|---|---|
| 组会 group_meeting | 0.15/0.30/0.35/0.10/0.10 | 一句话研究问题 + 与组内当前工作的关系 | 进度与下一步 |
| 答辩 defense | 0.10/0.20/0.30/0.25/0.15 | 研究问题 + 创新点前置，少铺垫 | 创新点与边界 |
| 评审 review | 0.10/0.15/0.35/0.25/0.15 | 目标 + 结论与证据强度口径前置 | 证据强度，弱证据如实标出 |

- 时间换算：内容页 ≈ (时间−1)/1.4 向下取整；每页写 speak_seconds（title 页约
  30 秒），正页合计 ≤ 时限×60 秒。notes.tell 写本页 30 秒口语（what-to-say：
  逐句可念出口，不复述 bullets）；takeaway 才是一句话要点。
- qa ≥ 4 条（弱证据结论怎么答/图怎么读/每个局限的影响/方法选用依据/听众关切），
  每条 {question, direct 一句话答案, evidence_page 有效页号, limit 一句边界或
  backup_slide}。
- 页内数字规则：「方法 1」「共 N 条」这类结构标签**不要用数字**，用文字。

## 开场 90 秒与收尾 30 秒（答辩/评审的评委主观分主战场；必写进第一页与结论页 notes.tell）

开场 90 秒三句话，照此顺序念：①研究问题：「我们研究的问题是 \<一句话\>」；
②一句话答案：「答案是 \<一句话结论\>」（先给结论再讲细节）；③证据导览：
「接下来 \<X\> 分钟，我用第 \<起\>–\<止\> 页支撑这个答案，最后 2 分钟讲
\<创新点与边界（答辩）/证据强度（评审）/进度与下一步（组会）\>」。
收尾 30 秒三句话：①结论：「回到开头的问题，答案是 \<一句话结论\>」；
②边界：「\<一句主要局限\> 限定了这个答案的适用范围」；③下一步：「\<下一步
工作一句\>。谢谢，请提问。」
开场与收尾的「一句话答案」必须与结论页 claim 同口径；qa 每条回答也按
「直接答→证据页→边界」同构。计划里可带 opening/closing 字段（见
docs/SCHEMA.md §3，最终内嵌进 deliverable.opening/closing）。

## Workflow（6 步；先模型直出，脚本只是加速器，失败即手工完成）

### 1. 读契约与材料（工具/脚本，不占模型请求）
读 case.json、task.md、全部材料。PDF：`pdftotext -layout -enc UTF-8 <pdf> out.txt`；
失败→`pdf_extract.py`→pdftoppm+OCR。手工替代：逐页读文本层/转写可见文字。
PPTX 材料用 python-pptx 打开看版式与每页内容。

### 2. 写 result.json 骨架（立即落盘；超时也交得出部分结果）
把 output_contract 字段原样抄下，写 `/app/output/result.json` 骨架
（`status:"in_progress"`，deliverable/evidence_map/machine_check 置空），此后
每步增量写回。手工替代：按 docs/SCHEMA.md §4 手写同 schema 骨架。

### 3. 提取内容主线 IR（1 次模型调用，直写 /app/work/<case_id>/ir.json）
字段 objective、methods、results、limits、conclusions、figures/tables、terms；
每条 evidence={quote,source_loc}，quote 逐字来自材料。主线一句话写回
result.json.thread/sources。

### 4. 页级规划（1 次模型调用，直写 plan.json；plan_deck.py 为可选加速器）
`python3 /skills/weekly-skill/scripts/plan_deck.py --ir ir.json --config config.json --out plan.json`
失败→模型按页级模板卡直写同 schema 的 plan.json。
页数/顺序/节比重/每页 5 字段/qa≥4 见页级模板卡；开场 90 秒与收尾 30 秒写进
第一页与结论页 notes.tell（或 opening/closing 字段）；tradeoffs 记录被砍内容
与去向（备用页）。

### 5. 生成可编辑演示 + 内嵌 + 预览（脚本优先，失败即降级，绝不阻塞）
```bash
python3 /skills/weekly-skill/scripts/build_pptx.py --plan plan.json --out out.pptx \
  [--template 模板.pptx | --start-deck 起始.pptx] [--images figures/] [--font 中文字体]
```
缺 python-pptx 装一次；失败→模型直写最小 python-pptx 生成脚本（20–30 行）→
HTML 分页→纯文本分页提纲，每页仍带 claim/证据/备注，limits 如实说明。手工
替代：任何一步失败就写下一个可编辑形态的产物，不空手。
图：pdftoppm 裁图存 figures/<figid>.png 再绑定；裁不出用页内占位「图 fig1：
\<题注\>（讲时指材料原文）」，不假装有图。
内嵌：`python3 /skills/weekly-skill/scripts/finalize_result.py --plan plan.json --ir ir.json --result result.json`
（失败→模型按 docs/SCHEMA.md §4 手工直写 deliverable.slides/evidence_map/
talkplan 同字段）。
预览：`python3 /skills/weekly-skill/scripts/render_preview.py out.pptx --out-dir preview/`
（失败不阻塞；无转换器只交 pptx + limits）。

### 6. 自检与交付（verify.py 机检三元组；退出码恒 0）
```bash
python3 /skills/weekly-skill/scripts/verify.py --ir ir.json --plan plan.json \
  --result result.json --deck out.pptx --sources <材料目录> --artifacts preview/ \
  --report verify_report.json --embed-result
```
机检每项 {item, template_value, applied, match} 一行一条，内嵌
result.json.machine_check；没跑的规则登记 skipped_not_provided/not_found/
unreadable，绝不默认通过；数字未命中进 numeric_unbacked（先补 quote 或改
主张，不悄悄删数字）。status 由机检定稿（success/partial/failed），不手写
success。手工替代：按 Validation 表人工逐条核对，pass/fail 与四态写进
result.json.verification/machine_check。
交付：`/app/output/result.json` + 主文件副本 + `/app/output/<case_id>/`；
outputs 列全部产物路径；没做的写 limits。

## Validation（19 门机检，verify.py 实现，一行一条；脚本不可用则人工逐条 pass/fail）

| 门 | 检查 |
|---|---|
| C01 result_contract | 契约字段齐全 + deliverable.slides/machine_check 内嵌 + status 与自检一致（registry_evidence 可选，见下） |
| C02 ir_schema | ir.schema = briefing_ir/1.0 |
| C03 ir_structure_evidence | 五要素齐全，每条 evidence{quote,source_loc}；图/表有 caption+source_loc |
| C04 quotes_verbatim | 每条 quote 在源文本逐字命中 |
| C05 plan_schema_slides | deck_plan/1.0 且 slides ≥ 2 |
| C06 slide_budget | 正片（title/backup 外）≤ max_slides |
| C07 narrative_order | title→intro→method→results→conclusion→qa→backup 不回跳 |
| C08 per_slide_claim_strength | 每张正片唯一非空 claim；强度四档合法 |
| C09 spoken_notes_what_to_say | takeaway + 口语 tell 齐全；tell 不复述 bullets/claim |
| C10 speak_seconds_rehearsal | 每张正片（含 title）有 speak_seconds |
| C11 timing_three_way | 节合计 = 正片页合计 = plan.timing.total_seconds（±2 秒） |
| C12 timing_fits_budget | 正页讲时合计 ≤ 时限×60 秒（容差 +36 秒） |
| C13 numbers_verbatim_in_quotes | 页内每个数字（claim+bullets）在该页 quote 逐字出现；未命中进 numeric_unbacked |
| C14 figure_binding | 页引用图存在于 IR 且有题注；未用图进取舍记录 |
| C15 qa_prep_pointer_backup | qa ≥ 4；每条 pointer 有效页号 + backup（边界句/备用页号） |
| C16 tradeoffs_logged | 被砍结果（未上任何页）必须进 tradeoffs |
| C17 deck_opens | deck.pptx 存在且 python-pptx 可打开 |
| C18 deck_content_notes | 页数 ≥ plan 页数（含备用），≥80% 内容页有备注 |
| C19 exports_honest | PDF/PNG 与 render_report 一致且诚实；无渲染器如实记 no_renderer |

## 可选增益层（仅预算充足时跑，不跑不影响 status）

预算剩余 ≥40%（约 26 请求/360 秒）时：`python3 /skills/weekly-skill/scripts/
gain_evidence.py --ir ir.json --config config.json --plan plan.json --result
result.json --sources <材料目录> --verify-report verify_report.json --requests
<本次实际请求数>`（失败或没跑→在 result.json.registry_evidence 写
{method:"not_run", reason:...}，机器算出的基线 vs Skill 四指标对比写
baseline/skill/delta/method）。

## Failure modes（症状 → 动作，8 条）

| 症状 | 动作 |
|---|---|
| PDF 无文本层 | pdftoppm+OCR；不确定处标 uncertainty |
| 材料缺图/图糊 | 页内图引用占位+注明；不造假 |
| 公式/符号丢失 | 用材料原文文字或截图保留，注明格式限制 |
| 模板与内容冲突 | 按模板占位符精简要点；不新建母版 |
| 字体缺失/无转换器 | font-discovery 换字体；只交 pptx + limits |
| 页数超限/数字无 quote | 减要点提 pace，取舍进 tradeoffs；补 quote 或删数字（绝不悄悄删） |
| 机检 fail | 改计划不改规则；status 由 machine_check 决定，不手写 success |
| 脚本失败/材料歧义 | 按步骤 4–6 降级链手工完成；最直接读法 + uncertainty/limits 说明 |

## Budget（熔断线）

64 请求/900 秒/16384 token 每响应；模型请求 ≤10 次（步骤 3/4 各 1 次，其余
走工具/脚本）。熔断线 48 请求/700 秒：碰到即停止新步骤，落盘交付已完成的
partial（写 limits），不放弃；同一脚本重试 ≤2 次，失败改手工。

## 输入 / 输出约定

输入 `/input/case.json` 与 task.md；工作区 `/app/work/<case_id>/`；输出
`/app/output/`（result.json 与主文件副本）与 `/app/output/<case_id>/`。
脚本（提交包内，容器中位于 /skills/weekly-skill/scripts/）：build_pptx.py、
render_preview.py、verify.py（19 门机检+四态+退出码 0）、finalize_result.py
（主产物内嵌）、gain_evidence.py（可选增益证据）、pdf_extract.py、
plan_deck.py（后两者为可选加速器，模型可直接写同 schema JSON）。
