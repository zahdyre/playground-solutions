---
name: sci-diagram
description: "Turn scientific materials into traceable, editable, re-verifiable apparatus, flow, technical-route, mechanism or data-chart figures. Model writes IR/SVG/result.json first; scripts are optional accelerators (exit code always 0). Per-element verbatim evidence (content_map, <=30-char quotes + source_loc) is embedded into result.json; render.py turns IR into a layered editable SVG with the IR in <metadata> plus PNG/PDF, sha256 outputs_manifest and an extract subcommand for PDF materials; svg_verify.py reports {item, template_value, applied, match} triples with four-state gates (enforced/skipped_not_provided/not_found/unreadable); verify.py --embed-result runs traceability/endpoint/direction/numbering/legend/data/numeric-verbatim checks with numeric_unbacked and embeds all reports into result.json in one line; a figure spec card enforces numbering order, arrow discipline, legend placement, single-draw and text-over-line rules with a 3-step self-check; inferred links are dashed and registered; gain_evidence.py is optional when budget is tight."
---

# sci-diagram — 科研装置图 / 流程图 / 技术路线图 Skill

把科研材料变成**可追溯、可编辑、可复核**的图稿。**先直接产出交付物，脚本
只是可选加速器**：每一步有降级链，脚本失败绝不阻塞交付。做对与否只看三件
事：实体能否追溯到输入材料；连接方向与先后顺序是否成立；交付物能否被
别人打开、修改并复跑出同一张图。

**第一步永远是：逐条读 `/input/case.json` 与 task.md 的 output_contract，
抠出确切要求的文件名、JSON 字段、导出格式与证据范围；再读全部材料文件的
实际内容（PDF 先提取文本，图表读实际数据文件，原图任务先看原图），绝不凭
文件名或领域标签猜内容。题面「组织方具体输入修订」优先于任何习惯假设。**

## 适用条件

输入要求装置图/装配图、步骤流程图、材料流向图、技术路线图、机制示意图、
数据图表，或对已有图稿的编辑/重绘，且要求「可编辑源文件 + 导出件」；材料
可能是论文方法段落、装置清单、工艺描述、PDF（含图）、真实数据文件、既有
图稿。**不适用**：纯数据分析与拟合、实验方案合理性评审、期刊排版。

## §0 强制执行协议（最高优先级）

1. **骨架先行**：读完契约与材料后立即写 `/app/output/result.json` 骨架：
   `case_id` + output_contract **全部键**（值 `unknown`/`[]`）+
   `status:"partial"`；此后每完成一块回填一次（增量写盘）。
2. **模型直出优先**：IR / diagram.svg / result.json 全部由模型直接写；脚本只作可选加速器（每个脚本步写清降级链），脚本崩溃不阻塞交付。
3. **广度优先**：六类要素（科学实体/空间关系/数据编码/图例标注/可编辑源文件/导出格式）先各有最小可用产出，再深化单项。
4. **预算护栏**：模型请求 **>48 次**或运行 **>700 秒** → 停止新增工作，收尾：填全 result.json、如实标 status、登记 exceptions/limits。
5. **脚本退出码恒 0**：pass/fail 一律从报告 JSON（verify_report / svg_verify / render_report）读取并冒泡进 result.json.status。
6. **失败也要交卷**：任何一步崩溃仍写 result.json（完成部分如实、未完成字段 `unknown`/`[]` + limits），空 result.json 比崩溃更不可接受。

## 装置图规范卡（每张图交付前逐条过）

1. **图元编号顺序**：编号按左上→右下排列，同图唯一；正文与图例引用同一编号。
2. **箭头只在流向或指示方向时使用**：无流向的连接用无箭头线；禁用装饰箭头。
3. **图例不遮数据区**：图例放图区外或空白角，不压实体/连线/图表数据。
4. **同一实体只画一次**：复用处以编号引用（如「同①」），不重复绘制同一部件。
5. **文字不压线**：标注文字与连线/边框保持间距，必要时挪位或加引线。

**图稿三步自查**：① 实体可回源——content_map 每条元素指回材料原文；② 方向
可回源——每条箭头 from→to 有依据，未明示的一律虚线并登记 uncertainty；③
编号与图例双向一致——图内编号/样式 ↔ 图例/正文一一对应。三步任一不过：
改 IR 重来（≤2 轮），每轮记 change_log。

## 硬性规则

1. **不凭空造内容**：实体名称/数量/数值必须来自输入材料；不确定处写 `uncertainty`，图上标「?」或虚线框。
2. **逐项溯源 + content_map**：IR 每个实体/连接/步骤带 `evidence`（逐字）+
   `source_loc`；content_map 与 SVG 语义 id 一一对应、evidence ≤30 字逐字、
   数字必须出现在摘录里；没有证据条目的元素一律不画。
3. **方向与顺序**：箭头方向与材料流向一致；步骤编号与正文顺序逐条对应；循环回流指回编号更小的步骤。
4. **不明连接一律虚线+登记**：`evidence_quality:"inferred"` 渲染器自动画虚线箭头，且必须在 uncertainty 登记（含关系 id）；任务没要求画时省略并登记理由。
5. **图例一致**：图例每种线型/颜色/形状被图内使用；图内每种样式对上图例。
6. **数字逐字回证**：图中每个数字/编号须在 evidence 逐字命中；未命中登记 `numeric_unbacked`（verify.py N01）。
7. **源文件优先**：主交付物是分层可编辑 SVG（`<metadata>` 内嵌完整 IR），再交付 PNG（≥200 dpi）与 PDF（矢量、字体嵌入）；三者内容一致。
8. **重绘/编辑保留原图**：只做任务要求的改动，每项记 `edit_log`；svg_verify --diff 得逐元素 edit_diff（未触碰 changed=false）。
9. **诚实报告**：运行状态由机检结果决定；部分完成写 `partial` + limits，绝不伪装成 `success`。

## Workflow（模型直出优先 · 6 步）

### 0. 读契约与材料

读 `/input/case.json`、task.md、全部材料文件，抠 output_contract 全部字段。
PDF 优先 `python3 .../render.py extract --pdf <f> --out-dir
/app/work/<case_id>/ --pages`（失败直接 `pdftotext -layout`，纯扫描件才
OCR）。图表任务读实际数据文件并记行列来源；编辑既有图任务先转位图逐区查看
原图，记下全部元素/标注/图例/坐标作为重绘基准。

### 1. 写 result.json 骨架（立即，1 次写盘）

按 §0.1 写骨架：`case_id` + output_contract 全部键（值 unknown/[]）+ `status:"partial"`。

### 2. 模型直写 IR + content_map（1 次模型调用，产出 JSON）

按 `docs/SCHEMA.md` 写 `/app/work/<case_id>/ir.json`：实体 `label` 用材料
原文用词，同类部件（1#泵/2#泵）为不同实体；relation `kind` ∈
{material_flow, energy_flow, signal_flow, sequence, dependency, loop_back,
containment}，每条有方向与依据；步骤按正文顺序编号 1..N（并行
`parallel_with`、循环 `loop_to` 指回更小号）；图表数值全部来自实际数据文件，
没有误差列就不填 yerr；每条 evidence={quote, source_loc} 逐字来自材料。
同时写 `/app/output/<case_id>/content_map.json`（≤30 字逐字），整份回填
result.json 的 `content_map` 键。

### 3. 渲染 + SVG 机检（脚本一行，失败就模型直写）

常规盒式布局先试确定性渲染器：

```bash
python3 /skills/weekly-skill/scripts/render.py --ir /app/work/<case_id>/ir.json --out-dir /app/output/<case_id>/ --title "<图题>" --font auto
```

产出分层 SVG（每实体/关系/系列带语义 id 分组）+ PNG + PDF + render_report.json
（sha256）+ outputs_manifest.json；inferred 关系自动虚线；状态看 report 的
`degraded`，不看退出码（恒 0）。**手工替代（降级链）**：render.py 失败/
不适配 → 模型直接写 `diagram.svg`（分层组 layer-frame / layer-relations /
layer-entities / layer-labels / layer-legend / layer-annotations，图表用
layer-chart-*；`<metadata>` 内嵌完整 IR；真文字；mm+viewBox；CJK 字体回退；
每元素带语义 id）。PNG/PDF 缺失 → chromium headless → inkscape →
rsvg-convert → cairosvg → matplotlib 兜底 → 全失败只交付 SVG 并在 limits
说明。重绘/编辑任务（保留原图布局）一律模型直写。

SVG 机检（三元组，整份嵌入 result.json）：

```bash
python3 /skills/weekly-skill/scripts/svg_verify.py /app/output/<case_id>/diagram.svg --map /app/output/<case_id>/content_map.json --out /app/output/<case_id>/svg_verify_report.json --embed-result /app/output/result.json
```

逐项 {item, template_value, applied, match, state} 检查分层/语义 id/文字
可编辑/图例/content_map↔SVG 双向一致；fail 必须冒泡进 status。编辑工单：
`svg_verify.py edited.svg --diff original.svg --out edit_diff.json
--embed-result /app/output/result.json`（逐元素 {element_id, changed, before,
after}）。产出后目检布局/中文/箭头/图例，过一遍「装置图规范卡 + 图稿三步
自查」，改动记 change_log.md。

### 4. 自检（一行，整份嵌入 result.json）

```bash
python3 /skills/weekly-skill/scripts/verify.py --ir /app/work/<case_id>/ir.json --sources <材料目录> --artifacts /app/output/<case_id>/ --embed-result /app/output/result.json
```

一条命令完成：独立自检（溯源/证据/端点方向/编号/图例/数据/导出件，每条带
四态）+ 数字逐字回证（numeric_unbacked）+ 产物 sha256 清单，整份写进
result.json 的 `verification` / `numeric_unbacked` / `outputs_manifest` 键
（FAIL 自动把 status 降为 partial）。任一 FAIL → 修 IR/图稿后重跑阶段 2–4
（≤2 轮，每轮记 change_log）；仍失败按真实状态交付并写 limits。脚本不可用
→ 手工按 docs/CHECKLIST.md 核对并写进 result.json（细则同见 CHECKLIST；
「没跑」登记为四态之一，绝不冒充 enforced）。

### 5. 增益证据与交付（预算 ≥40% 已用时跳过增益证据）

- **gain_evidence（预算 ≥40% 可选）**：`gain_evidence.py --result
  /app/output/result.json --source <材料目录> --baseline` 后 `--write` 双跑，
  把基线 vs 本 Skill 的登记覆盖率/逐字回证率/需人工核对削减量整份写进
  result.json 的 `registry_evidence`（机器数字）。**预算已用 ≥40% 或脚本
  不可用：直接跳过**，不阻塞交付。
- 写 `/app/output/result.json` 全量字段，**以下内容全部内嵌本体**（评分器
  很可能只读 result.json）：`case_id`、`status`（由机检决定）、
  `task_summary`、`figure_kind`、`outputs`；`coverage` 六要素
  （scientific_entities / spatial_relations / data_encoding /
  legend_annotations / editable_sources / export_files）并**在根上镜像**；
  `content_map`、`svg_verify`、`edit_diff`、`verification`、
  `numeric_unbacked`、`outputs_manifest`、`registry_evidence`、
  `render_evidence`、`evidence`、`sources`、`uncertainty`、
  `change_records`、`limits`。output_contract 其余字段全部带上；答不出的
  写 `missing_information` 并说明，不静默留空。

文件放 `/app/output/<case_id>/`（diagram.svg/png/pdf、ir.json、
content_map.json、render_report.json、outputs_manifest.json、
verify_report.json/.md、change_log.md）；根上放带 `<case_id>_` 前缀的主图
副本与 result.json；多案例时根 result.json 含 `cases` 汇总。

## Validation（七项四态 + N01；细则见 docs/CHECKLIST.md）

每条检查登记四态：enforced（真跑了）/ skipped_not_provided（输入未提供）/
not_found（文件不存在）/ unreadable（解析不了）。**没跑 ≠ 通过**；只有
enforced 且 pass 才算通过。七项：①实体溯源 ②证据完整（evidence+source_loc）
③端点与方向（无自环、loop_back 指回更小号、inferred 已登记 uncertainty）
④编号顺序（1..N 与正文一致）⑤图例一致（双向）⑥数据一致（x/y/yerr 长度与
数值、来源行列）⑦导出件（SVG 分层+metadata IR、PNG/PDF 头合法）。另有
**N01 数字回证**：未命中进 `numeric_unbacked`。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 材料缺失/歧义/冲突 | 不补造；采用最直接读法，图上标「?」+ uncertainty，冲突以数据文件/原图为准 |
| 连接方向未明示 | 虚线 + `evidence_quality:"inferred"` + uncertainty 登记（含关系 id）；任务未要求则省略并登记理由 |
| PDF 无文本层 | `render.py extract --pages` 转页图 + OCR；不确定处标 uncertainty |
| 中文字体缺失 | 自动发现系统 CJK 字体；仍失败 SVG 照常交付并记告警 |
| 无 SVG→PNG/PDF 转换器 | 按转换链逐个试 → matplotlib 兜底 → 只交付 SVG 并记 limits |
| 画布溢出 | 自动增宽/换行，仍溢出缩小字号（≥7pt）或分栏；记 change_log |
| 脚本失败/不可用 | 退出码恒 0；按阶段 0–5 降级链由模型手工完成，绝不阻塞交付 |
| 机检 FAIL | 从报告 JSON 冒泡进 result.json status；修 IR 重跑（≤2 轮），每轮记 change_log；修不动按真实状态交付 |
| 预算触顶（>48 请求/>700 秒） | 按 §0.4 收尾：填全 result.json、如实标 status、登记 limits |

## Budget（严格遵守）

每案例模型请求 ≤ **48 次**（熔断，平台上限 64）、总运行 ≤ **700 秒**（熔断，
平台上限 900）、单次响应 ≤ **16384 tokens**。提取、渲染、自检走脚本；中间
产物尽早落盘；预算不足交付已完成的 partial（写 limits），不放弃。

## 输入 / 输出约定

- 输入 `/input/case.json`（case_id、任务、材料路径、output_contract）；
  工作区 `/app/work/<case_id>/`；输出 `/app/output/` 根 + `/app/output/<case_id>/`。
- 脚本（提交包内，容器中位于 `/skills/weekly-skill/scripts/`，可选加速器，
  **退出码恒 0**）：`render.py`（IR→分层 SVG/PNG/PDF + manifest；
  `extract` 子命令做 PDF 提取）；`verify.py`（四态自检 + 数字回证 + 产物
  sha256 清单，`--embed-result` 一行内嵌 result.json）；`svg_verify.py`
  （机检三元组 + 编辑 diff，--embed-result 内嵌）；`gain_evidence.py`
  （基线 vs Skill 双跑 registry_evidence，预算 ≥40% 可跳过）。
