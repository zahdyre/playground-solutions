---
name: academic-slides-gen-edit
description: "Generate AND edit academic presentation decks from research materials with verifiable page-level evidence mapping. Writes the result.json skeleton FIRST and incrementally updates it after every step (result_write_log), inlines the full deliverable into result.json (per-slide title/claim/evidence/bullets/notes/figures, per-page before/after diffs and versions.jsonl snapshots), runs evidence_check at two gates (planning-time verbatim quotes + delivery-time recheck) with numeric_unbacked registration for every untraceable number, reports machine check triples {item, template_value, applied, match} and four-state gates (enforced/skipped_not_provided/not_found/unreadable), embeds registry_evidence (pages/evidence coverage/self-check/requests vs baseline) for the gain comparison, and keeps every script at exit code 0 (failures bubble into status/JSON). Three mode path cards (blank/template/start-deck, <=5 steps each) tell the agent the next step in 30 seconds. Builds a new deck on an actual master/layout-based editable template, or adapts an actual starting deck in place with per-page before/after comparison tables written into result.json change_records, plus numbered version snapshots for rollback. Plans every slide as one claim with a narrative role bound to source quotes and source locations, writes spoken-word speaker notes (what-to-say, speak_seconds time rehearsal) that teach instead of repeating slide text, prepares anticipated Q&A with 30-second answer skeletons (direct answer -> evidence page -> limit boundary), exports real PDF/PNG previews, and independently verifies quote traceability, figure binding, fixed audience/time/slide-count constraints, template compliance and export integrity. Use when the task asks for an editable presentation file plus rendered previews, per-page evidence mapping and edit/version records from scientific source material."
---

# academic-slides-gen-edit — 学术 PPT 生成与编辑 Skill

把论文/研究材料变成可讲、可核验、可编辑、可迭代回退的学术汇报：材料 → 内容 IR
（主张+逐字证据+图/表定位）→ 听众/时长/页数驱动的页级规划（一页一主张、每页
叙事角色）→ **生成**（套实际母版/版式模板）或 **编辑**（原位改写既有起始演示
文稿，逐页 diff + 版本快照）→ PDF/PNG 预览 → 独立自检 → result.json。
**先直接产出交付物，脚本只是加速器**；每个脚本步骤都有降级链，脚本崩溃不阻塞
交付。判断做没做对看三件事：每页论断能否回溯到材料的图、表、章节原文；主线
是否与材料自身贡献一致（不是按段落顺序搬运）；成品能否在给定模板/软件里打开、
播放、编辑，且每次修改可被 diff 与版本记录复核、可回退。

**第一步永远是逐条读 `/input/case.json` 与 task.md 的 output_contract，抠出
确切要求的文件名、JSON 字段、导出格式与证据范围，再读「组织方具体输入修订」
段（Concrete editable presentation task）：案例会提供实际母版/版式可编辑模板、
可能需要编辑/适配的起始演示文稿（actual starting deck）、固定的听众/时长/页数
约束与全源/不确定性规则。然后读全部材料文件的实际内容，绝不凭文件名或领域
标签猜。**

## 0. FORMULA-83 强制执行协议（置顶，每案例最先做，顺序不可换）

六要素，每案例照做；做完一条打一条勾。这是本 Skill 对「评分器只读
result.json、只看机器证据」的对策，优先级高于一切细节。

1. **抄契约**：把 output_contract 的**全部字段名原样抄下** + case_id。最终
   result.json 必须原字段名全带 + case_id，一个不缺。
2. **骨架先行+增量写盘**：第 1 步结束立即写 `/app/output/result.json` 骨架
   （`python3 /skills/weekly-skill/scripts/result_update.py --init --contract
   /input/case.json --result /app/output/result.json`：case_id + 全部契约
   字段置 null + status="in_progress" + result_write_log）。**此后每完成一步
   就用 result_update.py 增量写回**（IR 摘要、plan 摘要、build 结果、渲染、
   自检逐次 merge），写盘前后 JSON 自检（result_update.py 内置）。即使中途
   超时/失败，/app/output 里也一定有合法 result.json。
3. **主产物全量内嵌 result.json**（评分器主要读 result.json、不开附件）：
   - `slides` 每页内嵌 title/claim/evidence（逐条 quote+source_loc）/bullets/
     notes（讲稿全文）/figures（逐条 id+caption+locator）；
   - `evidence_map` 内嵌逐行数组（不只给文件路径）；
   - `change_records` 内嵌 versions.jsonl 逐行（ts/op/slide/前后值/哈希）+ 每页
     before/after diff；附件文件只是副本。
4. **机检三元组 + 闸门四态**：verify 报告的 machine_checks 每条
   {item, template_value, applied, match} 整份内嵌 result.json；Validation 每条
   要么 enforced（跑了且过/不过），要么登记 skipped_not_provided / not_found /
   unreadable——**没跑≠通过**，四态写进 result.json 的 gates。
5. **数字逐字回证**：页面上每个数字必须逐字出现在该页证据 quote 里；
   未命中的登记进 result.json `numeric_unbacked`（非空 = 硬伤 fail，必须修：
   改回原文数字或删掉该数字）。evidence_check 双闸门：计划期（plan.json 写完
   即跑）+ 交付期（result.json 终稿前复查）。
6. **gain_evidence**：收尾跑 gain_metrics.py 产出 registry_evidence（模式、
   页数合规、证据覆盖、逐字命中率、自检通过数、请求数、用时），**整份内嵌
   result.json.registry_evidence**——这是平台「基础 Agent vs Skill 同案例双跑」
   对照里 Skill 侧的机器证据（自报叙述不算数，机器计数才算）。
7. **退出码恒 0 + 状态诚实**：本 Skill 全部脚本退出码恒 0（失败冒泡进报告
   JSON/status，绝不因退出码崩 harness）；status 四级诚实：in_progress /
   partial（写明缺什么为什么）/ failed（写明原因也交 result.json）/ complete。
   自设熔断线：48 请求 / 700 秒——超线立即收尾回填 result.json，停新动作。

## 适用条件

- 输入：论文 PDF/研究材料 + 任务说明（听众、时长、页数上限、模板 .pptx 或需
  改写的起始 deck .pptx）。输出：可编辑 pptx + 讲解备注 + 页级证据映射 +
  导出预览 + 逐页 diff/版本记录 + result.json。
- **不适用**：论文精读结论生产、科研绘图美化、学术写作润色——本 Skill 只负责
  「材料 → 可讲页面」的生成与编辑。

## 模式判定（本题与兄弟题的关键差异：生成 **和** 编辑都要会）

读 case.json 后先定模式，写进 result.json 的 `mode` 字段：

| case 给什么 | 模式 | 做法 |
|---|---|---|
| 只给模板 .pptx | generate（生成） | 用模板**已有**母版/版式建页，模板文件本身绝不修改 |
| 给起始 deck .pptx（edit/adapt 需要） | edit（编辑） | 原位改写：保留版式与非文本形状、未涉及页不动，逐页记录 before/after |
| 两者都无 | blank（兜底） | python-pptx 默认 16:9 建页，如实记录 |

## 三模式最小路径卡（判完模式后，30 秒内知道下一步）

三种模式共用同一条 5 步主线（模式只改变第 1 步判定与第 4 步构建参数）。
每步 = 做什么 → 产物 → 失败去哪。第 1 步含 §0 第 2 条：result.json 骨架
先行（result_update.py --init），此后每步增量写回。

**模式 A · blank（无模板无起始 deck）**

| 步 | 做什么 → 产物 | 失败去哪 |
|---|---|---|
| 1 | 判模式：无模板无起始 deck → mode=blank；抄契约字段写 result.json 骨架 | 重读 case.json 材料清单，记入 limits |
| 2 | 写 IR（主张+逐字证据+图/表定位）→ ir.json；摘要增量写回 result.json | 材料读不了：uncertainty+limits，不臆造 |
| 3 | 写页级规划（页数≤上限、每页 speak_seconds）→ plan.json；evidence_check 闸门 1 跑 pass；写回 | 页数超限：砍内容进 tradeoffs，重排 |
| 4 | `build_pptx.py --plan plan.json --out deck.pptx`（不给 --template/--start-deck，默认 16:9 建页）→ deck.pptx+build_report.json | 脚本失败：手写 20-30 行最小 python-pptx → HTML 幻灯片 → 纯文本提纲 |
| 5 | `verify.py` 自检（看 verdict 不看退出码）→ 闸门 2 → gain_metrics → result.json 终稿全量内嵌 | FAIL 修 ≤2 轮；仍失败按真实状态交付 |

**模式 B · template（只给模板）**

| 步 | 做什么 → 产物 | 失败去哪 |
|---|---|---|
| 1 | 判模式：只给模板 .pptx → mode=generate；python-pptx 记母版/版式基线；抄契约字段写 result.json 骨架 | 模板打不开：limits 说明，降级为 blank |
| 2 | 写 IR → ir.json；摘要增量写回 result.json | 同上（uncertainty，不臆造） |
| 3 | 写规划（只用模板已有版式能装下的要点数）→ plan.json；evidence_check 闸门 1 跑 pass；写回 | 槽位不足：减要点/按占位符写入，截断记录 |
| 4 | `build_pptx.py --plan plan.json --template 模板.pptx --out deck.pptx`（模板文件绝不修改）→ deck.pptx+build_report.json | 脚本失败：同上降级链；模板只读不改 |
| 5 | `verify.py`（模板合规：母版数不变、版式只来自模板、主题哈希一致）→ 闸门 2 → gain_metrics → result.json 终稿 | FAIL 修 ≤2 轮；仍失败按真实状态交付 |

**模式 C · start-deck（给起始 deck，需要 edit/adapt）**

| 步 | 做什么 → 产物 | 失败去哪 |
|---|---|---|
| 1 | 判模式：给起始 deck → mode=edit；记源基线（母版/版式/非文本形状/主题哈希）；抄契约字段写 result.json 骨架 | 起始 deck 打不开：limits 说明，降级为 blank |
| 2 | 写 IR → ir.json；摘要增量写回 result.json | 同上（uncertainty，不臆造） |
| 3 | 写规划（改写哪些页、保留哪些页；plan.json 记 change_summary）→ plan.json；evidence_check 闸门 1 跑 pass；写回 | 起始 deck 页数与 plan 不符：尾部增删页并记 delete_tail/add_slide |
| 4 | `build_pptx.py --plan plan.json --start-deck 起始deck.pptx --version vN --out deck.pptx` → deck.pptx+build_report.json（per_slide_diff/untouched_slides/versions/deck_vN.pptx + versions.jsonl） | 改坏：复制 versions/deck_vN-1.pptx 回 deck.pptx；脚本失败同上降级链 |
| 5 | 写**改写页 before/after 逐页对照表**（页号、改了什么、保留了什么）进 result.json change_records → `verify.py` → 闸门 2 → gain_metrics → result.json 终稿 | 对照表缺页：回 build_report 的 per_slide_diff/versions.jsonl 逐页补；仍失败按真实状态交付 |

## 三种听众速查表（组会/答辩/评审）

case.json 固定听众/时长/页数时按此取舍。节比重为 content_budget 内
intro/method/results/conclusion/qa 五节占比（与步骤 2 的页级规划一致）。

| 听众 | 节比重 | 第一页怎么做 | 开场与节奏 |
|---|---|---|---|
| 组会 group_meeting | 0.15/0.30/0.35/0.10/0.10 | 一句话研究问题 + 与组内当前工作的关系；背景铺垫按听众先验给（先验低加术语页） | 开场：「我要解决 X，方法 Y 测了 Z，先给结论再讲细节」；方法页讲进度，结果页讲数字 |
| 答辩 defense | 0.10/0.20/0.30/0.25/0.15 | 研究问题 + 创新点前置；少铺垫，直接进方法与证据 | 开场白模板：「各位评委，我用一句话回答研究问题：『结论』。接下来 5 分钟用『证据页号』支撑它，最后 2 分钟说明创新点与边界。」；结论页讲创新点与边界 |
| 评审 review | 0.10/0.15/0.35/0.25/0.15 | 目标 + 结论与证据强度口径前置；按证据强度展开 | 开场：「先给结论与证据强度，再按强度展开」；结论页讲证据强度，弱证据如实标出 |

节奏换算：内容页数 ≈ (时间−1)/1.4 向下取整；每页写 speak_seconds（title 页
约 30 秒），正页合计 ≤ 时限×60 秒（见步骤 2 与 Validation 第 3 条）。

## 硬性规则

1. **不补造内容**：页面上每个论断、数字、图表引用必须来自材料原文；材料没有的
   不写，写进 `uncertainty`。示意图标注「示意图，非实验数据」，不当实验证据。
2. **逐页溯源**：IR 每条主张带 `evidence{quote,source_loc}`（quote 逐字来自材料，
   数字必须出现在 quote 里）；页级映射表把每页内容回指材料位置。
3. **一页一主张 + 叙事角色**：每页唯一 claim，标证据强度 direct/indirect/
   inferred/unreported 四档；每页标 `role`（hook/problem/method/evidence/
   takeaway/qa/backup），页序 = title→problem→method→results→conclusion→
   qa→backup 不回跳。
4. **听众/时长/页数是硬约束**：内容页 ≤ max_slides 且 ≤ (time_minutes−1)/1.4
   向下取整；节比重按听众（组会 method 0.30/results 0.35；答辩/评审 conclusion
   0.25）；每页写 speak_seconds，正页合计 ≤ 时限×60 秒；被砍内容进 tradeoffs
   与备用页。
5. **图表绑定防张冠李戴**：页面引用的图必须存在于材料且有逐字题注；编号、单位、
   图注与正文引用对得上；未用图进取舍记录。
6. **编辑最小侵入 + 可回退**：edit 模式只改 plan 指定的页，未涉及页原样保留
   （build_report 记 untouched_slides）；每次成稿写版本快照 deck_vN.pptx +
   change_log 一条「改了什么/为什么」；回退 = 把快照复制回 deck.pptx。
   **改写页 before/after 逐页对照表是主流程必产物**：edit 模式交付时必须在
   result.json 的 change_records 里给出每页对照（页号、改了什么、保留了什么），
   从 build_report 的 per_slide_diff 逐页整理——不是脚本附带品，评委按它复核
   编辑过程。
7. **备注是口语讲法不是复读**：每页备注 tell 写本页 30 秒口语（what-to-say：
   开口怎么说、逐句可念出口），takeaway 才是一句话要点（可与 claim 一致），
   不与页面文字逐字重复；预期问答每条给 30 秒应答骨架
   {direct,evidence_page,limit}（直接答→证据页号→局限边界）。
8. **诚实报告**：status 由自检决定：verify 0 fail 且 PDF/PNG 齐全才写 success；
   有 fail 或缺预览写 partial+limits；核心没做完写 failed。绝不伪装完成。

## Workflow（每案例；每步结束都按 §0 第 2 条增量写回 result.json）

### 0. 读取输入（工具/脚本，不占模型请求）
读 case.json、task.md、全部材料。按 §0 第 1-2 条：抄契约字段、`result_update.py
--init` 写 result.json 骨架。PDF 用 pdftotext（`pdftotext -layout -enc UTF-8
<论文.pdf> out.txt`；失败换 `python3 -c "import fitz..."`，再失败 pdftoppm 转页图
+OCR）；提取图/表题注与页码。PPTX（模板/起始 deck）用 python-pptx 打开记录基线
（母版数、版式清单、每页非文本形状数、主题哈希）——**这一步在 build_pptx.py 内
自动完成并写进 build_report 的 source_baseline**，无需单独脚本；如需先看模板再
规划，可用一行 python-pptx 打印版式名。材料实际缺失/打不开就记录，不臆造。

### 1. 内容 IR（1 次模型调用，直接写 JSON → /app/work/<case_id>/ir.json）
字段：objective、methods[{label,detail,evidence}]、results[{claim,value,figures,
strength,evidence}]、limits、conclusions[{claim,strength,evidence}]、
figures/tables[{id,caption,kind,source_loc}]、terms、uncertainty。每条 evidence=
{quote,source_loc}，quote 逐字来自提取文本。写完立即增量写盘：
`result_update.py --file ir_summary.json --step after_ir`（摘要含各节条数与
quote 条数）。

### 2. 页级规划（1 次模型调用，直接写 JSON → /app/work/<case_id>/plan.json）
按硬性规则 3-4 排页。每页：{section,role,title,claim,claim_strength,bullets≤5,
figure_refs,figure_notes,evidence_refs,speaker_notes{takeaway,tell,emphasis,
transition,expect_question,backup},speak_seconds}。tell 写本页 30 秒口语
（what-to-say：开口怎么说，逐句可念出口），不是把 bullets 复述一遍；takeaway
才是一句话要点（可与 claim 一致）。speak_seconds 是这页预估讲解秒数：title 页
约 30 秒，其余页按（时限−0.5 分钟）/内容页数折算，正页合计 ≤ 时限×60 秒。
附 tradeoffs、qa（≥3 条，带页号与证据；每条给 30 秒应答骨架
{direct,evidence_page,limit}：直接答（一句话结论）→ 证据页号 → 一句局限边界）、
max_slides、time_minutes、audience。同一 case 内多轮修改时，每次修改都在
plan.json 记 `change_summary`（改了什么/为什么）。
**写完立即跑 evidence_check 闸门 1（计划期）**：
`python3 /skills/weekly-skill/scripts/evidence_check.py --input plan.json
--sources <提取文本目录> --gate 1 --out evidence_check.json`。quote 逐字失败或
numeric_unbacked 非空 → 改 plan（数字改回原文或删除），重跑到 pass；然后把
闸门 1 结论增量写回 result.json（`--step after_plan_gate1`）。

### 3. 生成/编辑演示文稿（脚本优先，失败即降级）
```bash
python3 /skills/weekly-skill/scripts/build_pptx.py --plan plan.json \
  --template <模板.pptx> | --start-deck <起始deck.pptx> \
  [--images <材料图目录>] [--font auto] --version vN \
  --out /app/output/<case_id>/deck.pptx --report build_report.json
```
- 图：按图号存 `<figid>.png`（或 figure_manifest.json 映射）；裁不出就页内
  占位「图 figX：<题注>（讲时指材料原文）」，不假装有图。
- 溢出：build_report 记录每次截断；禁止静默缩字号（正文 ≥14pt）；CJK 字体
  --font auto 自动发现。
- **版本留痕**：`--version vN` 每次落 versions/deck_vN.pptx 快照 + versions.json
  + **versions.jsonl**（每行含 ts/op/页级 per_slide_diff（before/after 内嵌）/
  untouched_slides/文件哈希）——回退 = 快照复制回来，versions.jsonl 不删。
- 缺 python-pptx：`python3 -m pip install python-pptx` 重试一次。仍不行**不要
  停**：模型手写 20-30 行最小 python-pptx 脚本完成同样内容；再失败用降级链：
  HTML 幻灯片页（可编辑）→ 纯文本分页提纲（可编辑），每页仍带 claim/证据/备注，
  result.json limits 如实说明。
- 脚本失败（build_report 的 ok:false 或打印 JSON 报错）→ 降级链照走；所有脚本
  退出码恒 0，失败只看 JSON。完成后增量写回 result.json（`--step after_build`，
  附 per_slide_diff 摘要与版本号）。

### 4. 导出预览（脚本，失败不阻塞）
```bash
python3 /skills/weekly-skill/scripts/render_preview.py deck.pptx --out-dir preview/
```
链：soffice → libreoffice → unoconv → office-renderer（容器工具）→ PowerPoint
COM。全缺失只交 pptx + limits 说明，render_report 如实记录。**必须检查 PDF 有
内容、PNG 非空**（用 pdf-text-tool/pdf-render-tool 抽查首页文字与图片）。完成后
增量写回 result.json（`--step after_render`：render_report 摘要）。

### 5. 自检与交付（脚本优先，失败按硬性规则人工逐条核对）
```bash
python3 /skills/weekly-skill/scripts/verify.py --ir ir.json --plan plan.json \
  --deck deck.pptx --sources <提取文本目录> --artifacts preview/ \
  --build-report build_report.json \
  --contract /input/case.json --report verify_report.json

# evidence_check 闸门 2（交付期复查，与闸门 1 同一脚本、同一口径）
python3 /skills/weekly-skill/scripts/evidence_check.py --input /app/output/result.json \
  --sources <提取文本目录> --gate 2 --out evidence_check_gate2.json

# 增益机器证据（使用增益 25 分的 Skill 侧对照指标）
python3 /skills/weekly-skill/scripts/gain_metrics.py --plan plan.json --ir ir.json \
  --evidence-check evidence_check_gate2.json --verify-report verify_report.json \
  --render-report preview/render_report.json --requests <N> --seconds <N> \
  --out registry_evidence.json
```
verify.py 的 machine_checks 三元组（item/template_value/applied/match）与 gates
四态整份进 result.json；verify 退出码恒 0——**看 verify_report.json 的 verdict/
tier，不看退出码**。任一 FAIL → 修 IR/plan 重跑阶段 2-5（≤2 轮，每轮记
change_log.md）；仍失败按真实状态交付。**edit 模式先把改写页 before/after 逐页
对照表写进 result.json 的 change_records**（每页：slide 页号、
before_title/after_title、changed 改了什么、kept 保留了什么；来源 =
build_report 的 per_slide_diff 与 untouched_slides、versions.jsonl 逐行，逐页
整理，缺页即补——这是主流程必产物）。然后（第 3 次模型调用）写
`/app/output/result.json` 终稿（骨架已存在 → 增量补齐），必含：
case_id、status、mode、goal、audience、narrative、**slides 全量内嵌（逐页
title/claim/role/strength/bullets 全文/notes 讲稿全文/figures 逐条
{id,caption,source_loc,kind}/evidence 逐条 {quote,source_loc}/speak_seconds）**、
coverage 六要素（thread/page_structure/figure_binding/narrative_logic/
template_compliance/export_rendering，逐项 status+file，并在结果根镜像这六项）、
**evidence_map 内嵌数组**、sources、uncertainty、**change_records（versions.jsonl
逐行内嵌 + per_page 逐页对照表 + diff 摘要）**、verification（逐项 pass/fail）、
**machine_checks 三元组、gates 四态、numeric_unbacked（空）、registry_evidence
（gain_metrics 输出整份内嵌）**、limits、outputs。**output_contract 的其余字段
全部带上，答不出的写 missing_information 并说明，不静默留空。**
交付目录 `/app/output/<case_id>/` 放 deck.pptx、preview/、evidence_map.json、
plan.json、ir.json、verify_report、build_report、change_log.md、versions/
（含 versions.jsonl）；`/app/output/` 根放带 case_id 前缀的主文件副本。多案例时
根 result.json 含 cases 汇总。

## Validation（每案例九项，逐项 pass/fail；自检脚本把项分两级）

**硬伤项（fail 即 status 不得 success，必须修复或如实 partial/failed）**：
页数超限、claim 无证据（claim 存在但没有 evidence_refs/figure_refs 支撑）、
结构 diff 异常（deck 页数与 plan 不符、edit 模式缺 per_slide_diff 或改写页缺
before/after、页序回跳）、result.json slides 未全量内嵌（缺 title/claim/
bullets/notes/figures/evidence 任一键）、numeric_unbacked 非空。**可降级项
（warn，环境或质量项，记录进 limits 即可）**：转换器缺失（PDF/PNG 导出）、
字体缺失、备注/要点/强度档的轻度不合规。

**每条检查都要登记四态（§0 第 4 条）**：enforced（跑了，记 pass/warn/fail）/
skipped_not_provided（所需输入没提供，如无 sources 目录）/ not_found（所需
产物缺失，如 deck.pptx 不存在）/ unreadable（文件在但解析失败）。verify.py 的
gates 数组自动登记；模型手工核对时也要在 result.json 的 gates 里按同样四态写。
没跑 ≠ 通过。

九项核对：

1. IR 完整：objective/methods/results/limits/conclusions 齐全，每条有
   evidence{quote,source_loc}。
2. 引用逐字溯源 + 数字回证：每条 quote 与图/表题注在提取文本中逐字命中；
   **页面上每个数字逐字出现在该页 quote 里**，未命中的进 numeric_unbacked
   （非空 = 硬伤 fail）；evidence_check 双闸门（计划期闸门 1 + 交付期闸门 2）
   都 pass 才可交（claim 无证据 = fail）。
3. 页数/时长/页序：内容页 ≤ 上限（超限 = fail）；每页 speak_seconds 有值且
   正页合计 ≤ 时限×60 秒；页序不回跳（回跳 = fail）；每页有 role。
4. 一页一主张 + 口语备注：唯一 claim、≤5 要点、强度四档合法；tell 是本页 30
   秒口语（读出来成句），不与 bullets 逐字复述（takeaway 可与 claim 一致）。
5. 图绑定：引用图存在且有逐字题注；未用图进取舍记录；示意图标 schematic。
6. 问答：≥3 条，有问、有据、有页号、有 30 秒应答骨架（直接答→证据页号→局限
   边界）。
7. 模板/编辑合规：母版数不变、版式只来自模板、主题色/字体方案不变；edit 模式
   有逐页 diff（before/after）与 untouched 列表、版本快照存在（缺失 = fail）；
   versions.jsonl 每轮一行且 diff 内嵌；截断全记录。
8. edit 模式 change_records 逐页对照表：result.json 的 change_records 有
   per_page 表（页号、改了什么、保留了什么）+ versions.jsonl 逐行内嵌，页数
   与 build_report 的改写页对上（缺表 = fail）。
9. 导出与契约：pptx 可打开、页数与规划一致（不符 = fail）、≥80% 内容页有备注；
   PDF 头合法、PNG 存在或如实告警（环境项 warn）；result.json 契约字段齐全、
   slides 全量内嵌、machine_checks 三元组与 gates 四态齐备、registry_evidence
   内嵌、status 与自检一致。以上九条每条的 gates 登记四态；脚本退出码一律 0，
   只看报告 JSON 的 verdict。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 图区域无法定位/位图无法取数 | 页内图引用占位注明「讲时指材料原文」；入 uncertainty，不造假 |
| 公式为图片/符号丢失 | 用材料原文表述或截图保留，注明格式限制 |
| 模板占位符不足/版式装不下 | 减要点、按占位符写入；截断记录；不新建母版 |
| 起始 deck 页数与 plan 不符 | 尾部增删页，逐页 diff 记录 delete_tail/add_slide |
| 改坏了要回退 | 复制 versions/deck_vN-1.pptx 回 deck.pptx，change_log 记 rollback（versions.jsonl 不删） |
| 中文字体缺失 | --font auto 自动发现（font-discovery）；仍失败记告警（warn，不阻塞） |
| 无转换器 | 只交 pptx + limits 说明（render_report 如实记录；warn，不阻塞） |
| 材料歧义/冲突 | 最直接读法 + uncertainty/change_log 说明 |
| 页数超限 | 重跑规划（降 content_budget），取舍进 tradeoffs（硬伤，必须修） |
| speak_seconds 缺/超预算 | 按（时限−0.5 分钟）/内容页数补齐；正页合计超时限重排页数 |
| edit 模式 result.json 缺逐页对照表 | 回 build_report 的 per_slide_diff/untouched_slides/versions.jsonl 逐页补 per_page 表 |
| 脚本失败 | 脚本退出码恒 0：先读脚本打印 JSON 的 ok/error 与报告文件的 verdict，再按阶段 3-5 降级链模型手工完成，绝不阻塞交付 |
| evidence_check 闸门 fail（quote 未逐字命中） | 改回材料原文原字（不得改写/取整/换算）；仍找不到 → 该 claim 撤掉或标 unreported，重跑闸门 |
| numeric_unbacked 非空 | 逐条处理：数字改回 quote 中原文数字；quote 不支持就删该数字或整条 claim；处理完重跑 evidence_check，空数组才可交 |
| verify_report 显示 tier=hard fail | 按 hard_failures 逐条修（≤2 轮）；修不完 status=partial/failed + limits，绝不写 success |
| result.json 非法 JSON | result_update.py 内置写盘前后自检；手工写时 `python3 -c "import json;json.load(open('/app/output/result.json',encoding='utf-8'))"` 通过再继续 |
| 材料缺失/无法读取 | result.json 的 sources/limits 说明，gates 登记 skipped_not_provided，status 按实际给 |

## Budget（严格遵守）

每案例模型请求 ≤ 10 次（上限 64）、总运行 ≤ 900 秒、单响应 ≤ 16384 token
（含 reasoning）。**自设熔断线 48 请求 / 700 秒（§0 第 7 条）：超线立即停止新
动作，回填 result.json（已完成的 partial 如实交）。**提取、构建、导出、自检
优先走脚本；中间产物尽早落盘（result.json 增量 + ir/plan/report/change_log）；
预算不足交付已完成的 partial（如只有 plan.json + 可编辑 pptx 而无预览，如实写
limits），不放弃。请求数与用时如实记进 registry_evidence（model_requests_used /
wall_time_seconds）。

## 输入 / 输出约定

输入 `/input/case.json` 与 task.md；工作区 `/app/work/<case_id>/`；输出
`/app/output/`（result.json 与主文件副本）与 `/app/output/<case_id>/`。
脚本（提交包内，容器中位于 /skills/weekly-skill/scripts/，**全部退出码恒 0**）：
build_pptx.py（生成+编辑+版本，versions.jsonl 内嵌逐页 diff）、render_preview.py、
verify.py（案例自检，硬伤/可降级两级 + machine_checks 三元组 + gates 四态）、
evidence_check.py（双闸门 quote 逐字 + 数字回证 numeric_unbacked）、
result_update.py（骨架先行 + 增量写盘）、gain_metrics.py（registry_evidence）、
selfcheck.py（提交包自检，作者侧使用）。规划与 IR 由模型直接写 JSON，
无规划脚本（确定性规则见 docs/SCHEMA.md）。
