---
name: academic-slides-gen-edit
description: "Generate AND edit academic presentation decks from research materials with verifiable page-level evidence mapping. Build a new deck on an actual master/layout-based editable template, or adapt an actual starting deck in place with per-slide before/after diffs and numbered version snapshots for rollback. Plans every slide as one claim with a narrative role bound to source quotes and source locations, writes speaker notes that teach instead of repeating slide text, exports real PDF/PNG previews, and independently verifies quote traceability, figure binding, fixed audience/time/slide-count constraints, template compliance and export integrity. Use when the task asks for an editable presentation file plus rendered previews, per-page evidence mapping and edit/version records from scientific source material."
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
   0.25）；被砍内容进 tradeoffs 与备用页。
5. **图表绑定防张冠李戴**：页面引用的图必须存在于材料且有逐字题注；编号、单位、
   图注与正文引用对得上；未用图进取舍记录。
6. **编辑最小侵入 + 可回退**：edit 模式只改 plan 指定的页，未涉及页原样保留
   （build_report 记 untouched_slides）；每次成稿写版本快照 deck_vN.pptx +
   change_log 一条「改了什么/为什么」；回退 = 把快照复制回 deck.pptx。
7. **备注是讲法不是复读**：备注写 takeaway/讲法/指哪里/过渡/可能追问/备用证据，
   不与页面文字重复。
8. **诚实报告**：status 由自检决定：verify 0 fail 且 PDF/PNG 齐全才写 success；
   有 fail 或缺预览写 partial+limits；核心没做完写 failed。绝不伪装完成。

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
按硬性规则 3-4 排页。每页：{section,role,title,claim,claim_strength,bullets≤5,
figure_refs,figure_notes,evidence_refs,speaker_notes{takeaway,tell,emphasis,
transition,expect_question,backup},minutes}。附 tradeoffs、qa（≥3 条，带页号与
证据）、max_slides、time_minutes、audience。同一 case 内多轮修改时，每次修改
都在 plan.json 记 `change_summary`（改了什么/为什么）。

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
- 缺 python-pptx：`python3 -m pip install python-pptx` 重试一次。仍不行**不要
  停**：模型手写 20-30 行最小 python-pptx 脚本完成同样内容；再失败用降级链：
  HTML 幻灯片页（可编辑）→ 纯文本分页提纲（可编辑），每页仍带 claim/证据/备注，
  result.json limits 如实说明。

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
  --contract /input/case.json --report verify_report.json
```
任一 FAIL → 修 IR/plan 重跑阶段 2-5（≤2 轮，每轮记 change_log.md）；仍失败按
真实状态交付。然后（第 3 次模型调用）直接写 `/app/output/result.json`，必含：
case_id、status、mode、goal、audience、narrative、slides（逐页 title/claim/role/
strength/evidence_refs/figure_refs/notes）、coverage 六要素（thread/
page_structure/figure_binding/narrative_logic/template_compliance/
export_rendering，逐项 status+file，并在结果根镜像这六项）、evidence_map、
sources、uncertainty、change_records（含版本快照与逐页 diff 摘要）、
verification（逐项 pass/fail）、limits、outputs。**output_contract 的其余字段
全部带上，答不出的写 missing_information 并说明，不静默留空。** 交付目录
`/app/output/<case_id>/` 放 deck.pptx、preview/、evidence_map.json、plan.json、
ir.json、verify_report、build_report、change_log.md、versions/；`/app/output/`
根放带 case_id 前缀的主文件副本。多案例时根 result.json 含 cases 汇总。

## Validation（每案例七项，逐项 pass/fail）

1. IR 完整：objective/methods/results/limits/conclusions 齐全，每条有
   evidence{quote,source_loc}。
2. 引用逐字溯源：每条 quote 与图/表题注在提取文本中逐字/高相似命中；数字出现
   在 quote 里。
3. 页数/时长/页序：内容页 ≤ 上限；时间分配 ≤ 时限；页序不回跳；每页有 role。
4. 一页一主张 + 备注：唯一 claim、≤5 要点、强度四档合法、备注含 takeaway 且
   与页面文字不重复。
5. 图绑定：引用图存在且有逐字题注；未用图进取舍记录；示意图标 schematic。
6. 模板/编辑合规：母版数不变、版式只来自模板、主题色/字体方案不变；edit 模式
   有逐页 diff（before/after）与 untouched 列表、版本快照存在；截断全记录。
7. 导出与契约：pptx 可打开、页数与规划一致、≥80% 内容页有备注；PDF 头合法、
   PNG 存在或如实告警；result.json 契约字段齐全、status 与自检一致。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 图区域无法定位/位图无法取数 | 页内图引用占位注明「讲时指材料原文」；入 uncertainty，不造假 |
| 公式为图片/符号丢失 | 用材料原文表述或截图保留，注明格式限制 |
| 模板占位符不足/版式装不下 | 减要点、按占位符写入；截断记录；不新建母版 |
| 起始 deck 页数与 plan 不符 | 尾部增删页，逐页 diff 记录 delete_tail/add_slide |
| 改坏了要回退 | 复制 versions/deck_vN-1.pptx 回 deck.pptx，change_log 记 rollback |
| 中文字体缺失 | --font auto 自动发现（font-discovery）；仍失败记告警 |
| 无转换器 | 只交 pptx + limits 说明（render_report 如实记录） |
| 材料歧义/冲突 | 最直接读法 + uncertainty/change_log 说明 |
| 页数超限 | 重跑规划（降 content_budget），取舍进 tradeoffs |
| 脚本失败 | 按阶段 3-5 降级链模型手工完成，绝不阻塞交付 |
| 材料缺失/无法读取 | result.json 的 sources/limits 说明，status 按实际给 |

## Budget（严格遵守）

每案例模型请求 ≤ 10 次（上限 64）、总运行 ≤ 900 秒、单响应 ≤ 16384 token
（含 reasoning）。提取、构建、导出、自检优先走脚本；中间产物尽早落盘
（ir/plan/report/change_log）；预算不足交付已完成的 partial（如只有 plan.json
+ 可编辑 pptx 而无预览，如实写 limits），不放弃。

## 输入 / 输出约定

输入 `/input/case.json` 与 task.md；工作区 `/app/work/<case_id>/`；输出
`/app/output/`（result.json 与主文件副本）与 `/app/output/<case_id>/`。
脚本（提交包内，容器中位于 /skills/weekly-skill/scripts/）：build_pptx.py
（生成+编辑+版本）、render_preview.py、verify.py。规划与 IR 由模型直接写 JSON，
无规划脚本（确定性规则见 docs/SCHEMA.md）。
