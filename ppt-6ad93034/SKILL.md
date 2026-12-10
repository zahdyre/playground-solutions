---
name: academic-slides-gen-edit
description: "Generate AND edit academic presentation decks from research materials with verifiable page-level evidence mapping. Three mode path cards (blank/template/start-deck, <=5 steps each) tell the agent the next step in 30 seconds. Builds a new deck on an actual master/layout-based editable template, or adapts an actual starting deck in place with a per-page before/after comparison table (slide number, what changed, what was kept) written into result.json change_records, plus numbered version snapshots for rollback. Plans every slide as one claim with a narrative role bound to source quotes and source locations, writes spoken-word speaker notes (what-to-say, speak_seconds time rehearsal) that teach instead of repeating slide text, prepares anticipated Q&A with 30-second answer skeletons (direct answer -> evidence page -> limit boundary), obeys a layout budget card (title <=12 words, <=5 bullets, <=2 lines per bullet, figure 30-60% of page, font ladder >=24/>=16/>=12 pt, notes = 30 seconds of speech), and passes a 5-question pre-delivery gate (slide cap, claim traceability, template inheritance, per-page diff ledger, rollback-able snapshots) before writing status. Exports real PDF/PNG previews and independently verifies quote traceability, figure binding, fixed audience/time/slide-count constraints, template compliance and export integrity with one verify --embed-result run. Use when the task asks for an editable presentation file plus rendered previews, per-page evidence mapping and edit/version records from scientific source material."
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
每步 = 做什么 → 产物 → 失败去哪。每步结束把摘要增量写回 result.json
（可用 result_update.py --file … --step …，可选加速器）。

**模式 A · blank（无模板无起始 deck）**

| 步 | 做什么 → 产物 | 失败去哪 |
|---|---|---|
| 1 | 判模式：无模板无起始 deck → mode=blank | 重读 case.json 材料清单，记入 limits |
| 2 | 写 IR（主张+逐字证据+图/表定位）→ ir.json | 材料读不了：uncertainty+limits，不臆造 |
| 3 | 写页级规划（页数≤上限、每页 speak_seconds）→ plan.json | 页数超限：砍内容进 tradeoffs，重排 |
| 4 | `build_pptx.py --plan plan.json --out deck.pptx`（默认 16:9 建页）→ deck.pptx+build_report.json | 脚本失败：手写 20-30 行最小 python-pptx → HTML 幻灯片 → 纯文本提纲 |
| 5 | `verify.py … --embed-result result.json` 自检 → result.json（status 由交付前 5 问决定） | FAIL 修 ≤2 轮；仍失败按真实状态交付 |

**模式 B · template（只给模板）**

| 步 | 做什么 → 产物 | 失败去哪 |
|---|---|---|
| 1 | 判模式：只给模板 .pptx → mode=generate；python-pptx 记母版/版式基线 | 模板打不开：limits 说明，降级为 blank |
| 2 | 写 IR → ir.json | 同上（uncertainty，不臆造） |
| 3 | 写规划（只用模板已有版式能装下的要点数）→ plan.json | 槽位不足：减要点/按占位符写入，截断记录 |
| 4 | `build_pptx.py --plan plan.json --template 模板.pptx --out deck.pptx`（模板文件绝不修改）→ deck.pptx+build_report.json | 脚本失败：同上降级链；模板只读不改 |
| 5 | `verify.py … --embed-result result.json`（模板合规：母版数不变、版式只来自模板、主题哈希一致）→ result.json | FAIL 修 ≤2 轮；仍失败按真实状态交付 |

**模式 C · start-deck（给起始 deck，需要 edit/adapt）**

| 步 | 做什么 → 产物 | 失败去哪 |
|---|---|---|
| 1 | 判模式：给起始 deck → mode=edit；记源基线（母版/版式/非文本形状/主题哈希） | 起始 deck 打不开：limits 说明，降级为 blank |
| 2 | 写 IR → ir.json | 同上（uncertainty，不臆造） |
| 3 | 写规划（改写哪些页、保留哪些页；plan.json 记 change_summary）→ plan.json | 起始 deck 页数与 plan 不符：尾部增删页并记 delete_tail/add_slide |
| 4 | `build_pptx.py --plan plan.json --start-deck 起始deck.pptx --version vN --out deck.pptx` → deck.pptx+build_report.json（per_slide_diff/untouched_slides/versions/deck_vN.pptx + versions.jsonl） | 改坏：复制 versions/deck_vN-1.pptx 回 deck.pptx；脚本失败同上降级链 |
| 5 | 写**改写页 before/after 逐页对照表**（页号、改了什么、保留了什么）进 result.json change_records → `verify.py … --embed-result result.json` → result.json | 对照表缺页：回 build_report 的 per_slide_diff/versions.jsonl 逐页补；仍失败按真实状态交付 |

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

## 版式预算卡（写 plan 与构建时逐页对照；超预算页必须处理并记录）

| 项 | 预算 | 超预算怎么办 |
|---|---|---|
| 标题 | ≤ 12 词（或 ≤ 24 字） | 截成 claim 短语，其余进备注/副标题 |
| 要点 | 每页 ≤ 5 条 | 合并同类、砍次要项，被砍的进 tradeoffs |
| 每条要点 | ≤ 2 行（每行约 ≤ 25 字） | 缩成短语；再装不下就拆页 |
| 图 | 占页面面积 30–60% | 图过大缩小但保题注可读；图过小说明该页以文字为主（可接受） |
| 字号梯度 | 标题 ≥ 24 / 正文 ≥ 16 / 标注 ≥ 12 pt | 字号不达标先减文字量；禁止静默缩字号 |
| 备注 | 每页 = 30 秒口语（tell） | speak_seconds 与 tell 字数对齐（中文约 4–5 字/秒），超时重排页 |

正文 ≥14pt、禁止静默缩字号、截断全部记录（build_report.overflows）——
版式合规由 verify.py 机器核（machine_checks）逐项记录，不在 SKILL 里口头担保。

## Workflow（每案例）

### 0. 读取输入（工具/脚本，不占模型请求）
读 case.json、task.md、全部材料。PDF 用 pdftotext（`pdftotext -layout -enc UTF-8
<论文.pdf> out.txt`；失败换 `python3 -c "import fitz..."`，再失败 pdftoppm 转页图
+OCR）；提取图/表题注与页码。PPTX（模板/起始 deck）用 python-pptx 打开记录基线
（母版数、版式清单、每页非文本形状数、主题哈希）——**这一步在 build_pptx.py 内
自动完成并写进 build_report 的 source_baseline**，无需单独脚本；如需先看模板再
规划，可用一行 python-pptx 打印版式名。材料实际缺失/打不开就记录，不臆造。

### 1. 内容 IR（1 次模型调用，直接写 JSON → /app/work/<case_id>/ir.json）
字段：objective、methods[{label,detail,evidence}]、results[{claim,value,figures,
strength,evidence}]、limits、conclusions[{claim,strength,evidence}]、
figures/tables[{id,caption,kind,source_loc}]、terms、uncertainty。每条 evidence=
{quote,source_loc}，quote 逐字来自提取文本。

### 2. 页级规划（1 次模型调用，直接写 JSON → /app/work/<case_id>/plan.json）
按硬性规则 3-4 与版式预算卡排页。每页：{section,role,title,claim,claim_strength,
bullets≤5,figure_refs,figure_notes,evidence_refs,speaker_notes{takeaway,tell,
emphasis,transition,expect_question,backup},speak_seconds}。tell 写本页 30 秒口语
（what-to-say：开口怎么说，逐句可念出口），不是把 bullets 复述一遍；takeaway
才是一句话要点（可与 claim 一致）。speak_seconds 是这页预估讲解秒数：title 页
约 30 秒，其余页按（时限−0.5 分钟）/内容页数折算，正页合计 ≤ 时限×60 秒。
附 tradeoffs、qa（≥3 条，带页号与证据；每条给 30 秒应答骨架
{direct,evidence_page,limit}：直接答（一句话结论）→ 证据页号 → 一句局限边界）、
max_slides、time_minutes、audience。同一 case 内多轮修改时，每次修改都在
plan.json 记 `change_summary`（改了什么/为什么）。

### 3. 生成/编辑演示文稿（脚本优先，失败即降级）
```bash
python3 /skills/weekly-skill/scripts/build_pptx.py --plan plan.json \
  --template <模板.pptx> | --start-deck <起始deck.pptx> \
  [--images <材料图目录>] [--font auto] --version vN \
  --out /app/output/<case_id>/deck.pptx --report build_report.json
```
- 图：按图号存 `<figid>.png`（或 figure_manifest.json 映射）；裁不出就页内
  占位「图 figX：<题注>（讲时指材料原文）」，不假装有图。
- 版式：按版式预算卡排（标题 ≥24/正文 ≥16/标注 ≥12 pt）；溢出逐条记录
  build_report.overflows，禁止静默缩字号；CJK 字体 --font auto 自动发现。
- **版本留痕**：`--version vN` 每次落 versions/deck_vN.pptx 快照 + versions.json
  + **versions.jsonl**（每行含 ts/op/页级 per_slide_diff（before/after 内嵌）/
  untouched_slides/文件哈希）——回退 = 快照复制回来，versions.jsonl 不删。
- 缺 python-pptx：`python3 -m pip install python-pptx` 重试一次。仍不行**不要
  停**：模型手写 20-30 行最小 python-pptx 脚本完成同样内容；再失败用降级链：
  HTML 幻灯片页（可编辑）→ 纯文本分页提纲（可编辑），每页仍带 claim/证据/备注，
  result.json limits 如实说明。
- 脚本失败（build_report 的 ok:false 或打印 JSON 报错）→ 降级链照走；所有脚本
  退出码恒 0，失败只看 JSON。

### 4. 导出预览（脚本，失败不阻塞）
```bash
python3 /skills/weekly-skill/scripts/render_preview.py deck.pptx --out-dir preview/
```
链：soffice → libreoffice → unoconv → office-renderer（容器工具）→ PowerPoint
COM。全缺失只交 pptx + limits 说明，render_report 如实记录。**必须检查 PDF 有
内容、PNG 非空**（用 pdf-text-tool/pdf-render-tool 抽查首页文字与图片）。

### 5. 自检与交付（脚本优先，失败按硬性规则人工逐条核对）
```bash
python3 /skills/weekly-skill/scripts/verify.py --ir ir.json --plan plan.json \
  --deck deck.pptx --sources <提取文本目录> --artifacts preview/ \
  --build-report build_report.json \
  --contract /input/case.json --report verify_report.json \
  --embed-result /app/output/result.json
```
`--embed-result` 把 verify 报告的 machine_checks 三元组（item/template_value/
applied/match）与 gates 四态整份并入 result.json（四态口径见 docs/CHECKLIST），
一行完成机检内嵌；verify 退出码恒 0——**看 verify_report.json 的 verdict/tier，
不看退出码**。任一 FAIL → 修 IR/plan 重跑阶段 2-5（≤2 轮，每轮记
change_log.md）；仍失败按真实状态交付。**edit 模式先把改写页 before/after 逐页
对照表写进 result.json 的 change_records**（每页：slide 页号、before_title/
after_title、changed 改了什么、kept 保留了什么；来源 = build_report 的
per_slide_diff 与 untouched_slides、versions.jsonl 逐行，逐页整理，缺页即补——
这是主流程必产物）。预算 ≥40% 时可选跑 `evidence_check.py`（quote 逐字 +
numeric_unbacked 数字回证）与 `gain_metrics.py`（registry_evidence 增益机器
证据）——都是加速器，不跑不阻塞，跑的结果同样内嵌 result.json。然后（第 3 次
模型调用）直接写 `/app/output/result.json`，必含：
case_id、status、mode、goal、audience、narrative、slides（逐页 title/claim/role/
strength/evidence_refs/figure_refs/notes/bullets/evidence/figures/speak_seconds）、
coverage 六要素（thread/page_structure/figure_binding/narrative_logic/
template_compliance/export_rendering，逐项 status+file，并在结果根镜像这六项）、
evidence_map、sources、uncertainty、change_records（版本快照 + edit 模式逐页对照表
per_page + diff 摘要）、verification（逐项 pass/fail，含 verify --embed-result
条目）、limits、outputs。**output_contract 的其余字段全部带上，答不出的写
missing_information 并说明，不静默留空。**
交付目录 `/app/output/<case_id>/` 放 deck.pptx、preview/、evidence_map.json、
plan.json、ir.json、verify_report、build_report、change_log.md、versions/；
`/app/output/` 根放带 case_id 前缀的主文件副本。多案例时根 result.json 含
cases 汇总。

## 交付前 5 问（写 status 之前逐问过；全部「是」才可 success）

| # | 问 | 答案来源 |
|---|---|---|
| 1 | 页数 ≤ 上限、正页讲时 ≤ 时限？ | plan.max_slides/speak_seconds；verify「hard slide cap」「spoken time fits budget」 |
| 2 | 每页有唯一 claim，且 quote 逐字可回源到材料？ | verify「claim per slide」「quotes found in source text」+ evidence_map |
| 3 | 模板/母版继承无破坏（母版数、版式、主题哈希与基线一致）？ | build_report.source_baseline；verify「template compliance / theme preserved」 |
| 4 | edit 模式逐页 diff 台账全（每改写页 before/after，per_page 对照页页对上）？ | build_report.per_slide_diff + result.json change_records.per_page + versions.jsonl |
| 5 | 版本快照可回退（versions/deck_vN.pptx 存在、复制回 deck.pptx 即恢复）？ | verify「version snapshot exists」；回退路径在 Failure modes |

任一问为「否」→ status=partial（写明缺什么）/failed + limits，绝不写 success。

## Validation（每案例九项，逐项 pass/fail；自检脚本把项分两级）

**硬伤项（fail 即 status 不得 success，必须修复或如实 partial/failed）**：
页数超限、claim 无证据（claim 存在但没有 evidence_refs/figure_refs 支撑）、
结构 diff 异常（deck 页数与 plan 不符、edit 模式缺 per_slide_diff 或改写页缺
before/after、页序回跳）。**可降级项（warn，环境或质量项，记录进 limits 即可）**：
转换器缺失（PDF/PNG 导出）、字体缺失、备注/要点/强度档的轻度不合规。
每条的登记四态（enforced/skipped_not_provided/not_found/unreadable）由
verify.py 的 gates 自动写入并经 --embed-result 内嵌；口径与核对清单见
docs/CHECKLIST.md。

九项核对：
1. IR 完整：objective/methods/results/limits/conclusions 齐全，每条有
   evidence{quote,source_loc}。
2. 引用逐字溯源：每条 quote 与图/表题注在提取文本中逐字/高相似命中；数字出现
   在 quote 里（claim 无证据 = fail）。
3. 页数/时长/页序：内容页 ≤ 上限（超限 = fail）；每页 speak_seconds 有值且
   正页合计 ≤ 时限×60 秒；页序不回跳（回跳 = fail）；每页有 role。
4. 一页一主张 + 口语备注：唯一 claim、≤5 要点、强度四档合法；tell 是本页 30
   秒口语（读出来成句），不与 bullets 逐字复述（takeaway 可与 claim 一致）。
5. 图绑定：引用图存在且有逐字题注；未用图进取舍记录；示意图标 schematic。
6. 问答：≥3 条，有问、有据、有页号、有 30 秒应答骨架（直接答→证据页号→局限
   边界）。
7. 模板/编辑合规 + 版式预算：母版数不变、版式只来自模板、主题色/字体方案不变；
   edit 模式有逐页 diff（before/after）与 untouched 列表、版本快照存在（缺失 =
   fail）；字号梯度/要点数/截断按版式预算卡核对；截断全记录。
8. edit 模式 change_records 逐页对照表：result.json 的 change_records 有
   per_page 表（页号、改了什么、保留了什么），页数与 build_report 的改写页
   对上（缺表 = fail）。
9. 导出与契约：pptx 可打开、页数与规划一致（不符 = fail）、≥80% 内容页有备注；
   PDF 头合法、PNG 存在或如实告警（环境项 warn）；result.json 契约字段齐全、
   status 与自检一致；脚本退出码一律 0，只看报告 JSON 的 verdict。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 图区域无法定位/位图无法取数 | 页内图引用占位注明「讲时指材料原文」；入 uncertainty，不造假 |
| 公式为图片/符号丢失 | 用材料原文表述或截图保留，注明格式限制 |
| 模板占位符不足/版式装不下 | 减要点、按占位符写入；截断记录；不新建母版 |
| 起始 deck 页数与 plan 不符 | 尾部增删页，逐页 diff 记录 delete_tail/add_slide |
| 改坏了要回退 | 复制 versions/deck_vN-1.pptx 回 deck.pptx，change_log 记 rollback |
| 中文字体缺失 | --font auto 自动发现（font-discovery）；仍失败记告警（warn，不阻塞） |
| 无转换器 | 只交 pptx + limits 说明（render_report 如实记录；warn，不阻塞） |
| 材料歧义/冲突 | 最直接读法 + uncertainty/change_log 说明 |
| 页数超限 | 重跑规划（降 content_budget），取舍进 tradeoffs（硬伤，必须修） |
| 版式预算超支（要点>5/标题>12 词/字号不达标） | 按版式预算卡处理：合并、砍要点进 tradeoffs、缩字号前先减文字；逐条记 change_log |
| speak_seconds 缺/超预算 | 按（时限−0.5 分钟）/内容页数补齐；正页合计超时限重排页数 |
| edit 模式 result.json 缺逐页对照表 | 回 build_report 的 per_slide_diff/untouched_slides/versions.jsonl 逐页补 per_page 表 |
| 脚本失败 | 脚本退出码恒 0：先读脚本打印 JSON 的 ok/error 与报告文件的 verdict，再按阶段 3-5 降级链模型手工完成，绝不阻塞交付 |
| result.json 非法 JSON | 手工写时 `python3 -c "import json;json.load(open('/app/output/result.json',encoding='utf-8'))"` 通过再继续 |
| 材料缺失/无法读取 | result.json 的 sources/limits 说明，gates 登记 skipped_not_provided，status 按实际给 |

## Budget（严格遵守）

每案例模型请求 ≤ 10 次（上限 64）、总运行 ≤ 900 秒、单响应 ≤ 16384 token
（含 reasoning）。提取、构建、导出、自检优先走脚本；中间产物尽早落盘
（ir/plan/report/change_log）；可选加速器（evidence_check/gain_metrics）只在
预算 ≥40% 时跑；预算不足交付已完成的 partial（如只有 plan.json + 可编辑 pptx
而无预览，如实写 limits），不放弃。

## 输入 / 输出约定

输入 `/input/case.json` 与 task.md；工作区 `/app/work/<case_id>/`；输出
`/app/output/`（result.json 与主文件副本）与 `/app/output/<case_id>/`。
脚本（提交包内，容器中位于 /skills/weekly-skill/scripts/，**全部退出码恒 0**）：
build_pptx.py（生成+编辑+版本）、render_preview.py、verify.py（案例自检，硬伤/
可降级两级 + machine_checks 三元组 + gates 四态 + --embed-result 内嵌）、
result_update.py（增量写盘加速器）、evidence_check.py 与 gain_metrics.py
（可选加速器）、selfcheck.py（提交包自检，作者侧使用）。规划与 IR 由模型直接写
JSON，无规划脚本（确定性规则见 docs/SCHEMA.md）。
