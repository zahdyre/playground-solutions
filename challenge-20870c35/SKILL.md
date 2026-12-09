---
name: academic-briefing
description: Organize research materials (papers, reports, data) into an evidence-mapped, audience- and time-adapted academic presentation: extract the narrative thread (question, methods, results, limits, conclusions), plan slides with one claim per page, bind figures and evidence locations, write speaker notes and anticipated Q&A, then generate an editable PPTX from a provided template or adapt an existing deck, export PDF/PNG previews, and independently verify claim traceability, narrative order, slide/time budget, template compliance and export integrity.
---

# academic-briefing — 按听众与时长组织学术汇报的 Skill

把固定论文/研究材料变成**可直接上台的汇报材料**：材料 → 内容 IR（主张+证据定位）
→ 听众/时长驱动的页级规划（含取舍记录）→ 可编辑 PPTX（模板或既有演示文稿）
→ PDF/PNG 预览导出 → 独立自检。判断做没做对，不看页数，看三件事：页面上每个
论断能否在源材料里找到对应位置、叙事顺序是否服务于指定听众与时长、从材料到
成稿的取舍能否被他人复核。

**第一步永远是逐条读 `/input/case.json` 与 task.md 的 output_contract，抠出
确切要求的文件名、JSON 字段、导出格式与证据范围；再读全部材料文件，从实际
内容提取，绝不凭文件名或领域标签猜内容。**

## 适用条件

- 输入任务要求：把论文/研究报告/科研材料组织成**学术汇报**（组会/答辩/评审/
  课程报告），交付可编辑演示文件 + 讲解备注 + 页级证据映射 + 导出件。
- 输入材料可能是：论文 PDF（正文+图表）、数据表、方法文档、汇报模板
  （.pptx）、需改写的既有演示文稿（.pptx）。
- **不适用**：论文精读、学术写作成稿、科研绘图素材本身的生产——本 Skill 只做
  「从已有内容材料到可讲页面」的组织与交付。

## 硬性规则

1. **不补造内容**。页面上每个论断、每个数字、每个图表引用必须来自输入材料；
   材料未给出的结论、对照、参数一律不得补写。无法确定的写 `uncertainty`。
2. **逐页溯源**。IR 中每个主张/方法/结果/局限/结论都要带 `evidence`
   （材料原文逐字引用）与 `source_loc`（文件:页码/章节/表格行列）；页级映射
   表（evidence_map.json）把每页内容回指材料位置。
3. **一页一主张**。每页只有一个可讲的一句话结论（claim），其余都是支撑它的
   证据、数字或图表；结论强度必须与证据匹配，用 direct/indirect/inferred/
   unreported 四档标注，不夸大。
4. **听众与时长优先**。页数与每节比重由听众类型（组会/答辩/评审）与时长预算
   决定，不按论文目录逐节搬运；被砍掉的内容必须进入取舍记录（tradeoffs）与
   备用页，让取舍可复核。
5. **图表绑定**。页面引用的图必须存在于材料中且有题注；没有可插入图片时在页
   内保留图引用占位并注明「讲时指材料原文」，不得声称已插图。
6. **模板合规**。给定模板就用模板的版式与母版，不新建母版、不破坏模板文件；
   给定既有演示文稿就原位改写（保留其余页面与设计），不重做整份。
7. **诚实报告**。运行状态由自检结果决定：自检全过才写 `success`；导出件缺失
   写 `partial` 并说明 limits；核心内容无法完成写 `failed`。绝不伪装完成。

## Workflow

### 阶段 0 — 读取输入（全部用工具/脚本，不占模型请求）

1. 读 `/input/case.json` 与 `/input/task.md`：确认 `case_id`、任务类型、材料
   文件清单、听众/时长/页数约束、模板或起始演示文稿、output_contract 字段。
2. 读全部材料：`.txt/.md/.json/.csv` 直接读；`.pdf` 用
   `python3 /skills/weekly-skill/scripts/pdf_extract.py <pdf> --out /app/work/<case_id>/`
   提取文本与页图（内部用 pdftotext/pdftoppm，纯扫描件才 OCR）。
3. `.pptx` 材料（模板/既有演示文稿）用 python-pptx 打开，记录版式数量、每页
   标题与备注，作为改写基线；需要看图时用 render_preview.py 先导 PDF/PNG 查看。

### 阶段 1 — 构建内容 IR（模型调用 1–2 次，产出 JSON）

按 `docs/SCHEMA.md` 把材料整理成 IR，写 `/app/work/<case_id>/ir.json`：

- `objective`：研究问题/本次汇报目标（带 evidence）。
- `methods`：方法步骤列表，每条 `{id,label,detail,evidence}`。
- `results`：结论性结果，每条 `{id,claim,value,figures,tables,strength,
  evidence}`；`strength` 四档必须如实标注。
- `limits`、`conclusions`（每条带 strength 与 evidence）。
- `figures`/`tables`：材料中的图表清单（id、caption、source_loc）。
- `terms`：听众可能不懂的术语与一句话解释（听众先验低时上页）。
- `qa_extra`：结合听众关切补充的预期问题（可选）。
- 每条 evidence 的 quote 必须逐字来自材料；数字必须出现在 quote 里。

### 阶段 2 — 页级规划（脚本，确定性）

```bash
python3 /skills/weekly-skill/scripts/plan_deck.py \
  --ir /app/work/<case_id>/ir.json \
  --config /app/work/<case_id>/config.json \
  --out /app/work/<case_id>/plan.json --md /app/work/<case_id>/plan.md
```

config.json 写：`audience_type`（group_meeting/defense/review）、
`audience_prior`、`audience_concerns`、`goal`、`time_minutes`、`max_slides`。
脚本按听众类型的节权重 + 时长折算页数，输出：逐页 {title, claim, strength,
bullets, figure_refs, evidence_refs, speaker_notes}、预期问答（规则生成：
弱证据结论怎么答、每张图怎么读、每个局限怎么解释、听众关切怎么回应）、
取舍记录（砍了什么、为什么、去向）、时间分配。检查 plan.md 是否合理，
明显不合理时改 config 或 IR 重跑（记 change_log）。

### 阶段 3 — 生成/改写演示文稿（脚本）

```bash
# 有模板：按模板版式新建
python3 /skills/weekly-skill/scripts/build_pptx.py --plan plan.json \
  --out /app/output/<case_id>/deck.pptx --template <模板路径> \
  [--images /app/work/<case_id>/figures] [--font <中文字体>]
# 有既有演示文稿：原位改写（保留设计与未涉及页）
python3 /skills/weekly-skill/scripts/build_pptx.py --plan plan.json \
  --out /app/output/<case_id>/deck.pptx --start-deck <起始文件> [--images ...]
```

- 每页写入：标题、加粗的一句话主张、支撑要点（≤5 条）、图引用（有图文件则
  插入图片，否则保留占位标注）、讲解备注（一句话结论/证据强度/讲法/可能追问）。
- 图文件：用 pdftoppm 从 PDF 页图裁出对应图区存为 `figures/<figid>.png`，再
  传 `--images`；裁不出就保留占位，不假装有图。
- CJK 字体：`--font` 指定；缺省按 font-discovery 自动选（Microsoft YaHei /
  Noto Sans CJK SC）。python-pptx 缺失时先 `python3 -m pip install python-pptx`。
- 每步改动记 `/app/work/<case_id>/change_log.md`（改了什么、为什么、依据）。

### 阶段 4 — 导出预览

```bash
python3 /skills/weekly-skill/scripts/render_preview.py \
  /app/output/<case_id>/deck.pptx --out-dir /app/output/<case_id>/preview/
```

转换链 soffice → libreoffice → PowerPoint COM；全缺失时只交付 deck.pptx 并在
result.json limits 里如实说明。输出 render_report.json（转换器、PDF/PNG 清单、
告警）。**导出必须能打开、可编辑、可复核；检查 PDF 有内容、PNG 非空。**

### 阶段 5 — 自检与交付

```bash
python3 /skills/weekly-skill/scripts/verify.py \
  --ir ir.json --plan plan.json --result result.json --deck deck.pptx \
  --sources <材料目录> --artifacts /app/output/<case_id>/preview/ \
  --report /app/output/<case_id>/verify_report.json
```

任一 FAIL → 修 IR/plan/config 重跑阶段 2–5（≤2 轮，每轮记 change_log）；仍
失败按真实状态交付并写明限制。然后写 `/app/output/result.json`，字段必须含：

- `case_id`、`status`（由 verify 结果决定，success/partial/failed）、`goal`、
  `audience`（类型/先验/关切）、`narrative`（讲述顺序）、`slides`（逐页
  title/claim/strength/evidence_refs/figure_refs/notes）；
- `coverage` 六要素逐项给文件：thread（论文主线）/ page_structure（页结构）/
  figure_binding（图表引用）/ narrative_logic（讲解逻辑）/ template_compliance
  （模板约束）/ export_rendering（导出渲染）——并把六项在结果根上镜像；
- `evidence_map`（页级映射文件路径）、`sources`（材料清单与版本）、
  `uncertainty`、`change_records`、`verification`（逐项 pass/fail，对应
  verify_report）、`limits`、`outputs`（pptx/pdf/png/plan/ir 清单）。
  若 output_contract 另有字段，全部带上。
- 交付目录 `/app/output/<case_id>/`：deck.pptx、preview/（pdf+png）、
  plan.json、ir.json、evidence_map.json、verify_report.json/md、
  change_log.md；`/app/output/` 根放带 `<case_id>_` 前缀的主文件副本。
- 多案例时根 result.json 含 `cases` 汇总。

## Validation（每案例自检清单）

1. **IR 结构**：objective/methods/results/limits/conclusions 齐全，每条有
   evidence{quote, source_loc}。
2. **引用逐字溯源**：每条 quote 在提取的源文本中逐字或高相似度命中；数字
   出现在 quote 中。
3. **页数与时长**：内容页 ≤ max_slides；每页时长合计 ≤ 时限；叙事顺序
   title→intro→method→results→conclusion→qa→backup 不回跳。
4. **一页一主张**：每页有唯一 claim 与讲解备注；强度标签四档合法且与证据
   匹配（有直接数据不标 unreported，反之亦然）。
5. **图绑定**：页面引用的图存在于材料且有题注；未用到的图在取舍记录中说明。
6. **问答准备**：预期问答 ≥3 条（有结果时），每条有问、有据可答、有页号。
7. **导出件**：deck.pptx 可被 python-pptx 打开、页数匹配规划、≥80% 内容页有
   备注；PDF 头合法；PNG 预览存在（或如实告警）；result.json 字段齐全且
   status 与自检结果一致。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 材料缺图/图分辨率不足 | 页内保留图引用占位 + 注明；不入 limits 不造假 |
| 公式/符号丢失 | 用材料原文表述或截图保留，注明格式限制 |
| 模板与内容冲突（版式装不下） | 减要点、按模板占位符写入；不新建母版 |
| 中文字体缺失 | font-discovery 选可用字体；仍失败记告警 |
| 无 soffice 等转换器 | 只交付 pptx + 说明 limits（导出链在 render_report 中如实记录） |
| 材料歧义/冲突 | 采用最直接读法，写入 uncertainty 与 change_log |
| 页数超限 | 重跑规划（降 max_slides/升 pace），取舍进 tradeoffs |
| 自检 FAIL | 修 IR/plan 重跑（≤2 轮），每轮记 change_log；修不动按真实状态交付 |
| 材料缺失/无法读取 | result.json 的 sources/limits 说明，status 按实际给 |

## Budget（严格遵守）

- 每案例模型请求 ≤ **10 次**（官方上限 64 次）；总运行 ≤ **900 秒**；单次
  响应 ≤ **16384 tokens**。文本提取、规划、生成、导出、自检全部走脚本。
- 中间产物尽早落盘；预算不足时交付已完成的 partial（比如只有 plan.json +
  可编辑 pptx 而无 PDF 预览，如实写 limits）。

## 输入 / 输出约定

- 输入：`/input/case.json`（case_id、任务、材料路径、听众/时长/模板约束、
  output_contract）；材料按 case.json 路径读取。
- 工作区：`/app/work/<case_id>/`（提取文本、IR、config、plan、图裁切）。
- 输出：`/app/output/` 根（result.json + 前缀副本）与
  `/app/output/<case_id>/`（完整交付集）。
- 关键脚本（提交包内）：`scripts/pdf_extract.py`、`scripts/plan_deck.py`、
  `scripts/build_pptx.py`、`scripts/render_preview.py`、`scripts/verify.py`。
  案例容器中位于 `/skills/weekly-skill/scripts/`。
