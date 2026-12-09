---
name: academic-briefing
description: "Organize research materials into an audience- and time-adapted academic presentation with verifiable page-level evidence mapping: extract the narrative thread (question, methods, results, limits, conclusions), plan one claim per slide with evidence strength labels and per-slide spoken-time rehearsal (speak_seconds), bind figures and source locations, write spoken-word speaker notes (what-to-say, not bullet repeats) and anticipated Q&A with 30-second answer skeletons (direct answer -> evidence page -> limit boundary), generate an editable PPTX (template-based or by editing a starting deck), export PDF/PNG previews, and self-verify traceability, narrative order, slide/time budget and export integrity."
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
   章节/表格行列）；**页内每个数字必须在 quote 里逐字出现**，未命中的数字
   登记 `numeric_unbacked`（见 Validation C13）。
4. 页数与各节比重由听众（组会/答辩/评审）与时长决定（速查见下节），
   不按论文目录搬运；被砍内容写入取舍记录（tradeoffs：砍了什么、为什么、
   去向备用页）。
5. 给定模板就沿用其版式与母版；给定起始演示文稿就原位改写、保留未涉及页。
6. 状态由自检决定，不由乐观决定：success 只在全部必填交付物通过自检时写；
   缺导出件写 partial + limits；核心内容没做出来写 failed。绝不假装完成。
7. **result.json 先行 + 全量内嵌**：第 1 步就写好 result.json 骨架，此后
   每步都把产出写回 result.json；交付时 deliverable.slides/evidence_map/
   machine_check/registry_evidence 全部内嵌在 result.json 本体（附件只是副本，
   评审只读 result.json 也能完整复核）。
8. **自检退出码恒 0**：verify.py 等脚本无论 pass/fail 一律 exit 0，结论
   只写在 JSON 的 status 里（不让 harness 因退出码中断）。

## 三种听众速查表（组会/答辩/评审）

同一份研究，三种听众的页级取舍不同。节比重为 content_budget 内
intro/method/results/conclusion/qa 五节占比（与步骤 2 一致）。

| 听众 | 节比重 | 第一页怎么做 | 开场与节奏 |
|---|---|---|---|
| 组会 group_meeting | 0.15/0.30/0.35/0.10/0.10 | 一句话研究问题 + 与组内当前工作的关系；背景铺垫按听众先验给（先验低加术语页） | 开场：「我要解决 X，方法 Y 测了 Z，先给结论再讲细节」；方法页讲进度，结果页讲数字 |
| 答辩 defense | 0.10/0.20/0.30/0.25/0.15 | 研究问题 + 创新点前置；少铺垫，直接进方法与证据 | 开场白模板：「各位评委，我用一句话回答研究问题：『结论』。接下来 5 分钟用『证据页号』支撑它，最后 2 分钟说明创新点与边界。」；结论页讲创新点与边界 |
| 评审 review | 0.10/0.15/0.35/0.25/0.15 | 目标 + 结论与证据强度口径前置；按证据强度展开 | 开场：「先给结论与证据强度，再按强度展开」；结论页讲证据强度，弱证据如实标出 |

节奏换算：内容页数 ≈ (时间−1)/1.4 向下取整；每页写 speak_seconds（title 页
约 30 秒），正页合计 ≤ 时限×60 秒（见步骤 2 与 Validation C12）。

## Workflow（每案例；每步产出都写回 result.json）

### 0. 读输入（工具/脚本，不占模型请求）
读 case.json、task.md、全部材料。PDF 用 pdftotext（
`pdftotext -layout -enc UTF-8 <pdf> out.txt`，失败用 `python3 -c "import fitz..."`，
再失败用 pdftoppm 转页图+OCR）。PPTX 材料用 python-pptx 打开看版式与每页内容。

### 1. result.json 骨架先行（立即写，超时也交得出部分结果）
把 output_contract 的字段**原样抄下**，直接写 `/app/output/result.json` 骨架：
`status:"in_progress"`、verification/machine_check/numeric_unbacked/registry_
evidence 置空、deliverable 置空对象、outputs 置空对象。以后每一步都增量写回
这个文件（模型直写或脚本写，见各步）。骨架示例：
```json
{"case_id":"<id>","status":"in_progress","goal":"","audience":{},
 "coverage":{"thread":{"status":"pending"},"page_structure":{"status":"pending"},
   "figure_binding":{"status":"pending"},"narrative_logic":{"status":"pending"},
   "template_compliance":{"status":"pending"},"export_rendering":{"status":"pending"}},
 "deliverable":{},"evidence_map":{},"talkplan":{},"machine_check":{},
 "numeric_unbacked":[],"registry_evidence":{},"sources":[],"uncertainty":[],
 "change_records":[],"verification":[],"limits":[],"outputs":{}}
```
（output_contract 的其他字段也全部进骨架；答不出的写 missing_information 并说明。）

### 2. 提取内容主线（1 次模型调用 → ir.json，并更新 result.json.thread/sources）
字段：objective、methods[{label,detail,evidence}]、results[{claim,value,
figures,strength,evidence}]、limits、conclusions[{claim,strength,evidence}]、
figures/tables[{id,caption,source_loc}]、terms。每条 evidence={quote,source_loc}，
quote 逐字来自材料。写完把主线一句话写进 result.json 的 thread 与 coverage.thread。

### 3. 页级规划（1 次模型调用 → plan.json）
- 页数：内容页 ≤ max_slides，且 ≈ (time_minutes−1)/1.4，向下取整。
- 顺序：标题 → 研究问题 → 方法 → 结果 → 结论 → 预期问答（备用页放最后）。
- 节比重按听众：组会 method 0.30/results 0.35；答辩 conclusion 0.25（创新点
  与边界）；评审 conclusion 0.25（证据强度）。
- 每页：{section,title,claim,claim_strength,bullets≤5,figure_refs,
  evidence_refs,speaker_notes{takeaway,tell,expect_question,speak_seconds}}。
  tell 写这页的 30 秒口语（what-to-say：开口怎么说，逐句可念出口），
  不是把 bullets 复述一遍；takeaway 才是一句话要点（可与 claim 一致）。
  speak_seconds 是这页预估讲解秒数：title 页约 30 秒，其余页按
  （时限−0.5 分钟）/内容页数折算，正页合计 ≤ 时限×60 秒。
  **页内数字规则**：claim/bullets 里出现的每个数字必须在本页某条 quote 中
  逐字出现；「方法 1」「共 N 条」这类结构标签**不要用数字**，用文字。
- tradeoffs 记录被砍内容与原因；qa **至少 4 条**（弱证据结论怎么答/图怎么读/
  每个局限的影响/方法选用依据/听众关切），每条带有效页号 pointer + 30 秒
  应答骨架 {direct,evidence_page,limit}（直接答→证据页号→一句局限边界），
  limit 就是 backup 边界（也可给 backup_slide 备用页号）。

### 4. 主产物全量内嵌 result.json（脚本优先：finalize_result.py）
```bash
python3 /skills/weekly-skill/scripts/finalize_result.py --plan plan.json \
  --ir ir.json --result /app/output/result.json
```
把 plan 逐页内嵌进 result.json：`deliverable.slides[]`（每页 index/section/
title/claim/strength/bullets/evidence[{id,quote,source_loc}]/figures[{id,
caption,source_loc}]/notes{takeaway,tell,expect_question,speak_seconds}/is_
backup）、`deliverable.qa[]`（带 pointer/backup）、`deliverable.adaptation[]`
（tradeoffs→决策三元组）、`evidence_map.pages[]`（逐条 quote+source_loc）、
`talkplan`（时长=节合计=页合计=声明合计的一致性数字，C11 机检复核）。
脚本失败→模型按 docs/SCHEMA.md §4 手工直写同样的字段，不阻塞。

### 5. 生成可编辑演示文稿（脚本优先，失败即降级）
```bash
python3 /skills/weekly-skill/scripts/build_pptx.py --plan plan.json --out out.pptx \
  [--template 模板.pptx | --start-deck 起始.pptx] [--images figures/] [--font <中文字体>]
```
- 缺 python-pptx：`python3 -m pip install python-pptx` 重试一次。
- 脚本不可用时**不要停**：直接用模型写出一个最小 python-pptx 生成脚本（
  20-30 行：Presentation()→逐页 add_slide→写 title/body/notes→save）完成同样
  内容；再失败就用以下降级链，并在 result.json limits 如实说明：
  HTML 幻灯片页（可编辑） → 纯文本分页提纲（可编辑） 。每页仍带 claim/
  证据/备注。
- 图：pdftoppm 裁出对应图区存 figures/<figid>.png 再绑定；裁不出就在页内
  保留「图 fig1：<题注>（讲时指材料原文）」占位，不假装有图。
- CJK 字体：font-discovery 找可用字体（Noto Sans CJK SC / Microsoft YaHei），
  写入 --font；找不到就记告警。
- 完成后把 outputs.pptx 写回 result.json。

### 6. 导出预览（脚本，失败不阻塞）
```bash
python3 /skills/weekly-skill/scripts/render_preview.py out.pptx --out-dir preview/
```
链：soffice → libreoffice → PowerPoint COM；全缺失则只交付 pptx 并在 limits
说明「本容器无 PPTX→PDF 转换器」。把 outputs.pdf/pngs 写回 result.json。

### 7. 增益证据 registry_evidence（脚本优先，失败则模型按公式手工写）
```bash
python3 /skills/weekly-skill/scripts/gain_evidence.py --ir ir.json \
  --config config.json --plan plan.json --result /app/output/result.json \
  --sources <材料目录> --verify-report verify_report.json --requests <本次实际请求数>
```
同案例双跑对比（基线=同一 IR 的无 Skill 朴素铺排，脚本确定性生成后过同一套
19 门；Skill=交付 plan 过同一套门）：页数合规、证据覆盖率（带逐字证据的页/
有 claim 的页）、自检通过数（x/19）、请求次数。机器算出的 delta 写进
result.json.registry_evidence（baseline/skill/delta/method 四段）。脚本不可用
时模型照同一公式手算四指标写进去，method 段如实说明「手工计算」。

### 8. 自检与交付（verify.py 机检三元组 + 闸门四态；退出码恒 0）
```bash
python3 /skills/weekly-skill/scripts/verify.py --ir ir.json --plan plan.json \
  --result result.json --deck out.pptx --sources <材料目录> --artifacts preview/ \
  --report verify_report.json --embed-result
```
- 19 项机检，每项报告 {item, template_value, applied, match} 三元组，整份内嵌
  result.json.machine_check；数字逐字回证未命中项进 result.json.numeric_unbacked。
- 闸门四态：每条规则要么 `enforced`（跑了，match=true 通过 / false 失败），
  要么登记 `skipped_not_provided`（输入未提供）/ `not_found`（目标文件不存在）/
  `unreadable`（存在但打不开）。**没跑的规则登记状态，绝不默认通过。**
- 退出码恒 0：结论只写在 machine_check.status 与 result.json.status（
  --embed-result 自动把 in_progress 定稿；success 遇机检 fail 自动降 partial）。
- 脚本不可用就按下面 Validation 逐条人工核对，把 pass/fail 与四态写进
  result.json 的 verification/machine_check。
- 交付目录 /app/output/<case_id>/，根上放带 case_id 前缀的主文件副本；多案例
  时根 result.json 含 cases 汇总。

## Validation（19 项机检；每项四态，见步骤 8）

1. C01 result_contract：case_id/status/goal/audience/coverage 六要素/
   evidence_map/sources/uncertainty/change_records/verification/outputs 齐全，
   deliverable.slides、machine_check、registry_evidence 已内嵌，status 与自检
   一致（success 配 fail 即不诚实）。
2. C02 ir_schema：ir.schema = briefing_ir/1.0。
3. C03 ir_structure_evidence：objective/methods/results/limits/conclusions
   齐全，每条有 evidence{quote,source_loc}；图/表有 caption+source_loc。
4. C04 quotes_verbatim：每条 quote 在提取的源文本中逐字命中。
5. C05 plan_schema_slides：plan.schema = deck_plan/1.0 且 slides ≥ 2。
6. C06 slide_budget：正片（title/backup 外）≤ max_slides。
7. C07 narrative_order：title→intro→method→results→conclusion→qa→backup 不回跳。
8. C08 per_slide_claim_strength：每张正片唯一非空 claim；强度四档合法。
9. C09 spoken_notes_what_to_say：takeaway + 口语 tell 齐全，tell 不复述
   bullets/claim。
10. C10 speak_seconds_rehearsal：每张正片（含 title）有 speak_seconds。
11. C11 timing_three_way：节合计 = 正片页合计 = plan.timing.total_seconds
    （±2 秒）。
12. C12 timing_fits_budget：正页讲时合计 ≤ 时限×60 秒（容差 +36 秒）。
13. C13 numbers_verbatim_in_quotes：页内每个数字（claim+bullets）在该页 quote
    中逐字出现；未命中登记 numeric_unbacked（含 in_source 标记）。
14. C14 figure_binding：页引用图存在于 IR 且有题注；未用图进取舍记录。
15. C15 qa_prep_pointer_backup：qa ≥ 4 条；每条有问、有据、pointer 为有效页号、
    backup 为边界句或备用页号。
16. C16 tradeoffs_logged：被砍结果（未上任何页）必须进 tradeoffs。
17. C17 deck_opens：deck.pptx 存在且 python-pptx 可打开（否则 not_found/
    unreadable）。
18. C18 deck_content_notes：deck 页数 ≥ plan 页数（含备用）且 ≥80% 内容页有备注。
19. C19 exports_honest：PDF/PNG 与 render_report 一致且诚实（%PDF 头或如实
    告警 no_renderer）。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| PDF 无文本层 | pdftoppm+OCR；不确定处标 uncertainty |
| 材料缺图/图糊 | 页内图引用占位+注明；不造假 |
| 公式/符号丢失 | 用材料原文文字或截图保留，注明格式限制 |
| 模板与内容冲突 | 按模板占位符精简要点；不新建母版 |
| 字体缺失 | font-discovery 换字体；记告警 |
| 无转换器 | 只交 pptx + limits 说明（C19 记 no_renderer，仍诚实） |
| 页数超限 | 减要点/提 pace，取舍进 tradeoffs |
| 数字无 quote 出处 | 改主张删数字或补 quote；绝不悄悄删数字 |
| 机检 fail | 改计划不改规则；status 由 machine_check 决定，不手写 success |
| 脚本失败 | 按阶段 4-8 降级链手动完成，绝不阻塞交付（退出码恒 0） |
| 材料歧义/缺失 | 最直接读法 + uncertainty/limits 说明 |

## Budget（严格遵守）

每案例模型请求 ≤ 10 次（上限 64）、总运行 ≤ 900 秒、单响应 ≤ 16384 token，
熔断线 48 请求/700 秒。文本提取、规划生成、内嵌、PPTX 构建、导出、自检优先
走脚本；中间产物尽早落盘（result.json 从第 1 步起就是活文件）；预算不足交付
已完成的 partial（写 limits），不放弃。

## 输入 / 输出约定

输入 `/input/case.json` 与 task.md；工作区 `/app/work/<case_id>/`；输出
`/app/output/`（result.json 与主文件副本）与 `/app/output/<case_id>/`。
脚本（提交包内，容器中位于 /skills/weekly-skill/scripts/）：build_pptx.py、
render_preview.py、verify.py（19 门机检+四态+退出码 0）、finalize_result.py
（主产物内嵌）、gain_evidence.py（增益证据）、pdf_extract.py、plan_deck.py
（后两者为可选加速器，模型可直接写同 schema JSON）。
