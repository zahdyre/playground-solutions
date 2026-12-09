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
   章节/表格行列）；数字必须出现在 quote 里。
4. 页数与各节比重由听众（组会/答辩/评审）与时长决定（速查见下节），
   不按论文目录搬运；被砍内容写入取舍记录（tradeoffs：砍了什么、为什么、
   去向备用页）。
5. 给定模板就沿用其版式与母版；给定起始演示文稿就原位改写、保留未涉及页。
6. 状态由自检决定，不由乐观决定：success 只在全部必填交付物通过自检时写；
   缺导出件写 partial + limits；核心内容没做出来写 failed。绝不假装完成。

## 三种听众速查表（组会/答辩/评审）

同一份研究，三种听众的页级取舍不同。节比重为 content_budget 内
intro/method/results/conclusion/qa 五节占比（与步骤 2 一致）。

| 听众 | 节比重 | 第一页怎么做 | 开场与节奏 |
|---|---|---|---|
| 组会 group_meeting | 0.15/0.30/0.35/0.10/0.10 | 一句话研究问题 + 与组内当前工作的关系；背景铺垫按听众先验给（先验低加术语页） | 开场：「我要解决 X，方法 Y 测了 Z，先给结论再讲细节」；方法页讲进度，结果页讲数字 |
| 答辩 defense | 0.10/0.20/0.30/0.25/0.15 | 研究问题 + 创新点前置；少铺垫，直接进方法与证据 | 开场白模板：「各位评委，我用一句话回答研究问题：『结论』。接下来 5 分钟用『证据页号』支撑它，最后 2 分钟说明创新点与边界。」；结论页讲创新点与边界 |
| 评审 review | 0.10/0.15/0.35/0.25/0.15 | 目标 + 结论与证据强度口径前置；按证据强度展开 | 开场：「先给结论与证据强度，再按强度展开」；结论页讲证据强度，弱证据如实标出 |

节奏换算：内容页数 ≈ (时间−1)/1.4 向下取整；每页写 speak_seconds（title 页
约 30 秒），正页合计 ≤ 时限×60 秒（见步骤 2 与 Validation 第 3 条）。

## Workflow（每案例）

### 0. 读输入（工具/脚本，不占模型请求）
读 case.json、task.md、全部材料。PDF 用 pdftotext（
`pdftotext -layout -enc UTF-8 <pdf> out.txt`，失败用 `python3 -c "import fitz..."`，
再失败用 pdftoppm 转页图+OCR）。PPTX 材料用 python-pptx 打开看版式与每页内容。

### 1. 提取内容主线（1 次模型调用，直接写 JSON 到 /app/work/<case_id>/ir.json）
字段：objective、methods[{label,detail,evidence}]、results[{claim,value,
figures,strength,evidence}]、limits、conclusions[{claim,strength,evidence}]、
figures/tables[{id,caption,source_loc}]、terms。每条 evidence={quote,source_loc}，
quote 逐字来自材料。

### 2. 页级规划（1 次模型调用，直接写 plan JSON 到 /app/work/<case_id>/plan.json）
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
- tradeoffs 记录被砍内容与原因；qa 至少 3 条（弱证据结论怎么答/图怎么读/
  每个局限的影响/方法选用依据/听众关切），每条带页号与证据，并给 30 秒
  应答骨架 {direct,evidence_page,limit}：直接答（一句话结论）→ 证据页号 →
  一句局限边界。

### 3. 生成可编辑演示文稿（脚本优先，失败即降级）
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

### 4. 导出预览（脚本，失败不阻塞）
```bash
python3 /skills/weekly-skill/scripts/render_preview.py out.pptx --out-dir preview/
```
链：soffice → libreoffice → PowerPoint COM；全缺失则只交付 pptx 并在 limits
说明「本容器无 PPTX→PDF 转换器」。

### 5. 自检与交付（脚本优先，失败按第 1 条硬规则人工逐条核对）
```bash
python3 /skills/weekly-skill/scripts/verify.py --ir ir.json --plan plan.json \
  --result result.json --deck out.pptx --sources <材料目录> --artifacts preview/ \
  --report verify_report.json
```
脚本不可用就手动核对下面 Validation 八项并把逐项 pass/fail 写进 result.json
的 verification 字段。然后写 /app/output/result.json，必含：
case_id、status、goal、audience、narrative、slides（逐页 title/claim/strength/
evidence_refs/figure_refs/notes）、coverage 六要素（thread/page_structure/
figure_binding/narrative_logic/template_compliance/export_rendering，逐项
status+file，并在根上镜像这六项）、evidence_map、sources、uncertainty、
change_records、verification（逐项 pass/fail）、limits、outputs（pptx/pdf/
png/plan/ir 路径清单）。output_contract 的其他字段全部带上，答不出的写
missing_information 并说明。交付目录 /app/output/<case_id>/，根上放带
case_id 前缀的主文件副本。多案例时根 result.json 含 cases 汇总。

## Validation（每案例八项，逐项给 pass/fail）

1. IR 结构：objective/methods/results/limits/conclusions 齐全，每条有
   evidence{quote,source_loc}。
2. 引用溯源：每条 quote 在提取的源文本中逐字命中；数字出现在 quote 里。
3. 页数/时长/顺序：内容页 ≤ 上限；每页 speak_seconds 有值且正页合计 ≤
   时限×60 秒；顺序 title→intro→method→results→conclusion→qa→backup
   不回跳。
4. 一页一主张：每页有唯一 claim + 备注；强度四档合法且与证据匹配。
5. 备注是口语（what-to-say）：每页 tell 是本页 30 秒的口语表达（读出来
   成句），不与 bullets 逐字复述（takeaway 可与 claim 一致）。
6. 图绑定：引用的图存在于材料且有题注；未用图进取舍记录。
7. 问答：≥3 条，有问、有据、有页号、有 30 秒应答骨架（直接答→证据页号→
   局限边界）。
8. 导出与契约：pptx 可打开、页数与规划一致、≥80% 内容页有备注；PDF/PNG
   存在或如实告警；result.json 字段齐全且 status 与自检一致。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| PDF 无文本层 | pdftoppm+OCR；不确定处标 uncertainty |
| 材料缺图/图糊 | 页内图引用占位+注明；不造假 |
| 公式/符号丢失 | 用材料原文文字或截图保留，注明格式限制 |
| 模板与内容冲突 | 按模板占位符精简要点；不新建母版 |
| 字体缺失 | font-discovery 换字体；记告警 |
| 无转换器 | 只交 pptx + limits 说明 |
| 页数超限 | 减要点/提 pace，取舍进 tradeoffs |
| 脚本失败 | 按阶段 3-5 降级链手动完成，绝不阻塞交付 |
| 材料歧义/缺失 | 最直接读法 + uncertainty/limits 说明 |

## Budget（严格遵守）

每案例模型请求 ≤ 10 次（上限 64）、总运行 ≤ 900 秒、单响应 ≤ 16384 token。
文本提取、规划生成、PPTX 构建、导出、自检优先走脚本；中间产物尽早落盘；
预算不足交付已完成的 partial（写 limits），不放弃。

## 输入 / 输出约定

输入 `/input/case.json` 与 task.md；工作区 `/app/work/<case_id>/`；输出
`/app/output/`（result.json 与主文件副本）与 `/app/output/<case_id>/`。
脚本（提交包内，容器中位于 /skills/weekly-skill/scripts/）：build_pptx.py、
render_preview.py、verify.py、pdf_extract.py、plan_deck.py（plan_deck 为可选
加速器，模型可直接写 plan JSON）。
