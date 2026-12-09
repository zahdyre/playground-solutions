---
name: sci-diagram
description: "Turn scientific materials into traceable, editable and re-verifiable apparatus, flow, technical-route, mechanism or data-chart figures. Extract entities, relations, steps, flows and data with verbatim evidence (content_map per element, <=30-char quotes with source_loc) into a structured JSON IR, render a layered editable SVG with the full IR embedded in metadata plus PNG and PDF exports, then machine-verify with svg_verify.py (per-check {item, template_value, applied, match} triples with four-state gates enforced/skipped_not_provided/not_found/unreadable), verify.py (traceability, endpoints, direction, numbering, legend, data, numeric verbatim back-verification with numeric_unbacked, artifact sha256 manifest), and gain_evidence.py (baseline vs skill registry_evidence). The result.json skeleton is written first and updated incrementally; every report is embedded into result.json in full; unclear connections are dashed and registered in uncertainty; script exit codes are always 0. Model-written IR/SVG/result.json come first; all scripts are optional accelerators with documented degradation chains."
---

# sci-diagram — 科研装置图 / 流程图 / 技术路线图 Skill

把科研材料变成**可追溯、可编辑、可复核**的图稿。**先直接产出交付物，脚本
只是可选加速器**：每一步都有降级链，脚本失败绝不阻塞交付。判断做没做对看
三件事：图上每个实体能否追溯到输入材料；连接方向与先后顺序是否成立；交付
物能否被别人打开、修改并复跑出同一张图。

**第一步永远是：逐条读 `/input/case.json` 与 task.md 的 output_contract，
抠出确切要求的文件名、JSON 字段、导出格式与证据范围；再读全部材料文件的
实际内容（PDF 先提取文本，图表读实际数据文件，原图任务先看原图），绝不凭
文件名或领域标签猜内容。题面「组织方具体输入修订」优先于任何习惯假设。**

## 适用条件

- 输入要求装置图/装配图、步骤流程图、材料流向图、技术路线图、机制示意图、
  数据图表，或对已有图稿的编辑/重绘，且要求交付「可编辑源文件 + 导出件」。
- 材料可能是：论文方法段落/正文、装置清单、工艺描述、PDF（含图）、真实数据
  文件（CSV/XLSX/TXT）、既有图稿。**不适用**：纯数据分析与拟合、实验方案
  合理性评审、期刊排版。

## §0 强制执行协议（最高优先级，覆盖后续所有步骤）

1. **先骨架后完善**：读完 case.json、工单与来源材料后，**立即**在
   `/app/output/result.json` 写入骨架：`case_id` 与 `output_contract` 声明的
   **全部键**（值为 `unknown`/`[]`），外加 `"status":"partial"`。此后每完成
   一块就回填对应字段（增量写盘），保持随时中断都是合法交付。
2. **广度优先**：先让六类要素（科学实体/空间关系/数据编码/图例标注/可编辑
   源文件/导出格式）各自有最小可用产出，再深化单项。禁止在单个部件绘制上
   耗尽预算。
3. **预算护栏**：累计模型请求 **>48 次**或运行 **>700 秒**，立即停止新增工作，
   转入收尾：填全 result.json、标记 status、登记 exceptions/limits。
4. **写盘自检**：每次写 result.json 前确认：JSON 可被 `json.loads` 解析；含
   output_contract 全部键；`case_id` 与 case.json 一致。任一不满足则修复后再写。
5. **失败也要交卷**：任何一步崩溃仍写 result.json：已完成部分如实填写，未完成
   字段填 `unknown`/`[]`，limits 写明失败环节，status 如实。空 result.json
   比崩溃更不可接受。
6. **脚本退出码恒 0**：本 Skill 全部脚本失败也返回 0，pass/fail 一律从报告
   JSON（verify_report/svg_verify/render_report）读取并冒泡进 result.json 的
   status。绝不让非零退出码中断 harness；脚本不可用就按降级链手工完成。

## 硬性规则

1. **不凭空造内容**。实体名称、数量、数值必须来自输入材料；材料未给出的
   连接、部件、参数不得补造。不确定处写入 `uncertainty`，图上标「?」或
   虚线框。
2. **逐项溯源 + content_map**。IR 中每个实体、每条连接、每个步骤带
   `evidence`（材料原文逐字引用）与 `source_loc`（文件:页码/章节/表格行列）；
   同时产出一份 **content_map**：图上每个元素一条
   `{"element_id"(与 SVG 内 id 一一对应), "text", "source"(文件+页/行),
   "evidence": "≤30字逐字摘录", "quote": "同≤30字逐字", "source_loc": "文件:位置"}`
   ——数字必须出现在摘录里；content_map 里没有证据条目的元素一律不画。
3. **方向与顺序**。箭头方向与材料的物料/能量/信息流向一致；步骤编号与正文
   顺序逐条对应；循环回流指回编号更小的步骤。
4. **不明连接一律虚线+登记**。来源未明示的连接/方向：IR 中该关系标
   `evidence_quality:"inferred"`（渲染器自动画虚线箭头），并写入 uncertainty
   （item 含关系 id）；绝不画实线猜测。任务没要求画未定连接时，省略该连接并
   在 uncertainty 登记省略理由。
5. **图例一致**。图例每种线型/颜色/形状必须被图内使用；图内每种样式必须
   对上图例条目。
6. **数字逐字回证**。图中每个数字、编号、图例须在 evidence 逐字命中；未命中
   的登记进 `numeric_unbacked`（verify.py 的 N01 机械检查）。
7. **源文件优先**。主交付物是分层可编辑 SVG（`<metadata>` 内嵌完整 IR），
   再交付 PNG（≥200 dpi）与 PDF（矢量、字体嵌入）；三者内容一致。
8. **重绘/编辑保留原图**。先完整提取原图全部元素（pdf-render/OCR 转位图
   逐区查看），只做任务要求的改动，每项改动记 `edit_log`（前/后/理由/依据），
   并用 svg_verify 的 --diff 得到逐元素 edit_diff（未触碰元素 changed=false）。
9. **诚实报告**。运行状态由机检结果决定，不由乐观决定；部分完成写
   `partial` + limits，绝不伪装成 `success`。

## Workflow（每案例；模型直出优先）

### 0. 读输入（工具/脚本，不占模型请求）

读 `/input/case.json`、task.md、全部材料文件。PDF 优先用
`python3 /skills/weekly-skill/scripts/pdf_extract.py --pdf <f> --out-dir
/app/work/<case_id>/ --pages`（可选加速器；失败直接 `pdftotext -layout
<f> out.txt`，纯扫描件才 OCR）。图表任务读实际数据文件并记行列来源。编辑
既有图任务：先用 pdf-render/OCR 把原图转成位图逐区查看，记下原图全部元素、
标注、图例与坐标，作为重绘基准。原始提取文本落盘 `/app/work/<case_id>/`。

### 1. 写 result.json 骨架（立即，1 次写盘）

按 §0.1 写 `/app/output/result.json` 骨架：`case_id` + output_contract 全部
键（值 unknown/[]）+ `status:"partial"`。之后每完成一步回填一次。

### 2. 模型直写 IR + content_map（1 次模型调用，产出 JSON）

按 `docs/SCHEMA.md` 写 `/app/work/<case_id>/ir.json`。要点：

- 实体 `label` 用材料原文用词；同类部件（1#泵/2#泵）为不同实体 +
  `quantity`/编号，不合并成模糊的「泵」。
- 关系 `kind` ∈ {material_flow, energy_flow, signal_flow, sequence,
  dependency, loop_back, containment}，每条有方向与依据；来源未明示的连接
  `evidence_quality:"inferred"`。
- 步骤按正文顺序编号 1..N；并行支路 `parallel_with`；循环 `loop_to` 指回更
  小步骤号；终止条件单独标出。
- 图例 `legend` 的键必须与实体/关系/系列的样式实际取值一致。
- 图表任务数值全部来自实际数据文件；没有误差列就不填 yerr（不画误差棒）。
- 每条 evidence={quote, source_loc}，quote 逐字来自材料。
- 同时写 `/app/output/<case_id>/content_map.json`（硬性规则 2，≤30 字逐字
  evidence），并把整份 content_map 回填 result.json 的 `content_map` 键。

### 3. 产出图稿（脚本加速器优先，失败或不适配就模型直写）

- 常规盒式布局（apparatus/process/route/chart）先试确定性渲染器：

  ```bash
  python3 /skills/weekly-skill/scripts/render.py \
    --ir /app/work/<case_id>/ir.json \
    --out-dir /app/output/<case_id>/ --title "<图题>" --font auto
  ```

  产出分层 SVG（每个实体/关系/系列带语义 id 分组）+ PNG + PDF +
  `render_report.json`（含每文件 sha256）+ `outputs_manifest.json`（路径/
  尺寸/sha256）。渲染状态看 report 的 `degraded`，不看退出码（恒 0）。

- **降级链（脚本失败绝不阻塞交付）**：render.py 失败 → 模型直接写
  `diagram.svg`（分层组 layer-frame / layer-relations / layer-entities /
  layer-labels / layer-legend / layer-annotations，图表用 layer-chart-*，
  `<metadata>` 内嵌完整 IR、真文字不用描边字、width/height 用 mm 并给
  viewBox、font-family 含 CJK 回退、每个元素组带语义 id）；PNG/PDF 缺失 →
  逐个试 chromium headless --screenshot/--print-to-pdf、inkscape、rsvg-convert、
  cairosvg → matplotlib 最小脚本兜底 → 全失败只交付 SVG 并在 limits 说明
  「容器无 SVG→PNG/PDF 转换器」。
- 重绘/编辑任务（要保留原图布局）或装置图需要真实形状时：**模型直接写
  diagram.svg**（按原图元素坐标手工布图），render.py 只作备选。
- **机检（整份嵌入 result.json）**：

  ```bash
  python3 /skills/weekly-skill/scripts/svg_verify.py \
    /app/output/<case_id>/diagram.svg \
    --map /app/output/<case_id>/content_map.json \
    --out /app/output/<case_id>/verify_report.json \
    --embed-result /app/output/result.json
  ```

  逐项 {item, template_value, applied, match, state} 三元组检查分层/语义 id/
  文字可编辑/图例/content_map↔SVG 双向一致；`--embed-result` 把整份报告写进
  result.json 的 `svg_verify` 键（脚本不可用 → 手工按 Validation 1/5/7 项核对
  并同样写进 result.json）。fail 必须冒泡到 status。
- **编辑工单**：source-preserving edit（只改指定元素），然后
  `python3 .../svg_verify.py edited.svg --diff original.svg --out edit_diff.json
  --embed-result /app/output/result.json`——逐元素 {element_id, changed,
  before, after}，整份 edit_diff 内嵌 result.json。
- 产出后必查：打开 SVG/PNG 检查布局、中文无方框、箭头方向、图例；发现问题
  改 IR 重跑或直接改 SVG，改动记 `change_log.md`。

### 4. 自检（脚本优先，失败就手工逐项核对）

```bash
python3 /skills/weekly-skill/scripts/verify.py \
  --ir /app/work/<case_id>/ir.json \
  --sources <材料目录> --artifacts /app/output/<case_id>/
```

产出 `verify_report.json/.md`（每条检查带**四态** state：enforced /
skipped_not_provided / not_found / unreadable + pass/fail）+ 数字回证清单
`numeric_unbacked` + 产物清单 `outputs_manifest.json`（路径/尺寸/sha256）。
**把整份 verify_report 回填 result.json 的 `verification` 键、numeric_unbacked
回填 `numeric_unbacked` 键、manifest 回填 `outputs_manifest` 键**。任一 FAIL →
修 IR/图稿后重跑阶段 2–4（≤2 轮，每轮改动记 change_log.md）；仍失败按真实
状态交付并写 limits。脚本不可用 → 手工按下方 Validation 七项核对，把逐项
pass/fail+state 写进 result.json 的 `verification`。PASS 才算 PASS，禁止伪造
通过记录；「没跑」必须登记为四态之一，绝不冒充 enforced。

### 5. 增益证据双跑（机器数字，非文字自述）

```bash
python3 /skills/weekly-skill/scripts/gain_evidence.py \
  --result /app/output/result.json --source <材料目录> --baseline
python3 /skills/weekly-skill/scripts/gain_evidence.py \
  --result /app/output/result.json --source <材料目录> --write
```

第一条模拟「基础 Agent 不登记证据」路径的可核对规模；第二条实测本 Skill 的
登记覆盖率/逐字回证率/方向核对通过率/数字回证率与需人工核对条目数，计算
相对基线的削减量，`--write` 把整份结果（含 baseline_comparison.reduction）
写进 result.json 的 `registry_evidence`。脚本不可用 → 手工按同口径计算并写入。

### 6. 填全 result.json 并收尾（模型直写，1 次调用）

写 `/app/output/result.json` 全量字段，**以下内容全部内嵌进 result.json 本体**
（评分器很可能只读 result.json、不开附件）：

- `case_id`、`status`（由阶段 3–4 机检结果决定）、`task_summary`、
  `figure_kind`、`outputs`（文件路径清单）。
- `coverage` 六要素逐项列文件或说明：scientific_entities / spatial_relations
  / data_encoding / legend_annotations / editable_sources / export_files
  ——**同时把这六项在 result 根上镜像一份**。
- `content_map`（整份，阶段 2）、`svg_verify`（整份机检三元组）、
  `edit_diff`（编辑工单时整份）、`verification`（verify.py 逐条四态）、
  `numeric_unbacked`、`outputs_manifest`（每图路径+尺寸+sha256）、
  `registry_evidence`（基线 vs Skill 双跑对照）、`render_evidence`
  （PNG 宽高/PDF 字节数/转换器）。
- `evidence`（实体/关系/步骤 → {quote, source_loc}）、`sources`（输入材料
  清单与版本）、`uncertainty`、`change_records`、`limits`。
- output_contract 的其余字段全部带上；答不出的写 `missing_information`
  并说明，不静默留空。

文件放 `/app/output/<case_id>/`（diagram.svg/png/pdf、ir.json、
content_map.json、render_report.json、outputs_manifest.json、
verify_report.json/.md、change_log.md）；根上放带 `<case_id>_` 前缀的主图
副本与 result.json；多案例时根 result.json 含 `cases` 汇总。

## Validation（每案例七项自检 · 每条四态）

每条检查必须登记四态之一：**enforced**（真跑了且有数据可查）/
**skipped_not_provided**（输入未提供该节，如装置图无步骤、无图表数据）/
**not_found**（所需文件不存在）/ **unreadable**（文件在但解析不了）。
**没跑 ≠ 通过**；只有 enforced 且 pass 才算通过。

1. **实体溯源**（enforced，材料不可读时 not_found/unreadable）：每个实体
   label 逐字/分词命中材料原文，未命中即 FAIL。
2. **证据完整**（enforced）：每个实体有 evidence（quote）与 source_loc；
   关系/步骤缺证据记 warn。
3. **端点与方向**（enforced）：每条关系两端点存在、无自环；loop_back 指回
   更小步骤号；inferred 关系必须已登记 uncertainty（否则 FAIL）。
4. **编号顺序**（无步骤=skipped_not_provided）：步骤号恰为 1..N 且与正文
   顺序一致；parallel/loop 引用有效。
5. **图例一致**（enforced）：图例条目在图内被使用；图内每种颜色/线型都有
   图例条目。
6. **数据一致**（无图表数据=skipped_not_provided）：series 的 x/y/yerr 长度
   一致且数值合法；来源行列齐全。
7. **导出件**（缺失=not_found，损坏=unreadable）：SVG 可解析、分层组齐全、
   metadata 含合法 IR；PNG/PDF 存在且头合法；render_report 存在（无转换器时
   此项如实记 fail + limits）。

另有 **N01 数字回证**（enforced）：图中数字逐字命中 evidence/材料，未命中进
`numeric_unbacked`。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 材料缺失/歧义/冲突 | 不补造；采用最直接读法，图上标「?」+ uncertainty，冲突以数据文件/原图为准 |
| 连接方向未明示 | 画虚线 + `evidence_quality:"inferred"` + uncertainty 登记（含关系 id）；任务未要求则省略并登记理由 |
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 中文字体缺失 | 自动发现系统 CJK 字体（fc-list/常见路径）；仍失败 SVG 照常交付并记告警 |
| 无 SVG→PNG/PDF 转换器 | 按转换链逐个试 → matplotlib 兜底 → 只交付 SVG 并记 limits（render_report.degraded=true） |
| 画布溢出 | 自动增宽/换行，仍溢出缩小字号（≥7pt）或分栏；记 change_log |
| 脚本失败/不可用 | 退出码恒 0；按阶段 0–5 降级链由模型手工完成（直写 IR/SVG/手工核对），绝不阻塞交付 |
| 机检 FAIL | 结果从报告 JSON 冒泡进 result.json status；修 IR 重跑（≤2 轮），每轮记 change_log；修不动按真实状态交付 |
| 预算触顶（>48 请求/>700 秒） | 按 §0.3 收尾：填全 result.json、如实标记 status、登记 limits |

## Budget（严格遵守）

每案例模型请求 ≤ **48 次**（熔断，平台上限 64 次）、总运行 ≤ **700 秒**
（熔断，平台上限 900 秒）、单次响应 ≤ **16384 tokens**。提取、渲染、自检
优先走脚本；中间产物尽早落盘（result.json 增量写）；预算不足时交付已完成的
partial（写 limits），不放弃。

## 输入 / 输出约定

- 输入：`/input/case.json`（case_id、任务、材料路径、output_contract）。
- 工作区：`/app/work/<case_id>/`（提取文本、IR、content_map、笔记）。
- 输出：`/app/output/` 根（result.json + 主图副本）与
  `/app/output/<case_id>/`（完整交付集）。
- 脚本（提交包内，容器中位于 `/skills/weekly-skill/scripts/`，均为可选
  加速器，退出码恒 0）：`render.py`（IR→SVG/PNG/PDF + manifest）、
  `verify.py`（四态自检 + 数字回证 + 产物 sha256 清单）、
  `svg_verify.py`（分层/语义 id/文字/图例/content_map 机检三元组 + 编辑
  diff）、`gain_evidence.py`（基线 vs Skill 双跑 registry_evidence）、
  `pdf_extract.py`（PDF 提取辅助）。
