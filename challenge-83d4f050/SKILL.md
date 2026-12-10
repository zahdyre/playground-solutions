---
name: bio-pathway
description: "Draw traceable, editable biological mechanism/pathway/chart diagrams (layered SVG + PNG + PDF) directly from case source materials. Model writes everything first (result.json skeleton, entity/relation extraction, relation direction table, SVG); the 3 bundled scripts (render/verify/gain_evidence) are optional accelerators with degradation chains, all exit 0. Hard rules: gene italic / mRNA / protein roman / complex vs family naming; 11 relation kinds with explicit arrow glyphs (activation open arrow, inhibition T-bar, modification circle+P, binding dot, transport crosses compartment, feedback loop with sign); compartment topology (extracellular/membrane/cytosol/nucleus); legend bidirectional; source-preserving redraw with redraw_inventory + edit_log; R8 convention card (gene/mRNA italic, protein roman; arrow only on experimentally evidenced causality; inhibition always T-bar ⊣; closed compartment curves; legend clear of the figure; font size gradient) + three-step self-check (every arrow has evidence / every text traces to source / legend bidirectional). Every stage incrementally updates result.json, which embeds: full relation direction table (source/kind/target/direction/evidence per relation), five machine checks (element inventory, verbatim text, direction, compartment containment, legend bidirectionality) as {item, template_value, applied, match} tuples, four-state gates (enforced/skipped_not_provided/not_found/unreadable), numeric_unbacked list, and registry_evidence (baseline vs skill run). Circuit breaker 48 requests / 700 s."
---

# bio-pathway — 生物机制图与通路图 Skill（FORMULA-83 精简版）

**第一步永远是：逐条读 `/input/case.json` 与 task.md 的 output_contract，抠出确切要求的文件名、JSON 字段、导出格式与证据范围；再读全部材料文件的实际内容（PDF 先 pdftotext 提取，图表读实际数据文件，原图任务先看原图），绝不凭文件名或领域标签猜内容。** 题面「组织方具体输入修订」优先：本题是 biological_mechanism_pathway 工作单——figure03 类生物来源原图按来源保留式重绘/编辑（先看原图、记全元素清单、按原布局重绘、只做任务要求的改动），图表数值必须来自实际源数据，交付真实可编辑 SVG/PNG/PDF；箭头画反、区室画错、图例与配色不一致都是科学错误。

## 核心纪律（最高优先级）

1. **模型直出优先，脚本只是可选加速器**：IR、关系方向三列核对表、SVG、result.json 全部由模型直接写。本包只有 3 个脚本（render/verify/gain_evidence），每个调用都写明降级链；**三个脚本全部崩溃时，照本文件 Workflow 各步的「手工做法」逐条执行，也必须交出合格 result.json。**
2. **result.json 骨架先行 + 增量写盘**：步骤 1 立即落盘骨架，此后每步把新产物增量写回；任何一步中断，result.json 都保留此前全部证据。
3. **主产物全量内嵌 result.json**：评分器很可能只读 result.json、不开附件。关系方向三列核对表（relation_table）、五机检四元组（machine_checks）、闸门四态（gates）、数字回证（numeric_unbacked）、增益双跑（registry_evidence）必须全部写进 result.json 本体，附件只是副本。
4. **没跑 ≠ 通过（闸门四态）**：每条 Validation 要么 enforced（跑了并记 match 真/伪），要么登记 skipped_not_provided / not_found / unreadable；非 enforced 一律不得宣称「通过」。
5. **脚本退出码恒 0**：成败只看 JSON 报告里的 summary.failed / match 字段；自检失败要冒泡进 result.json 的 status 与 limits，绝不让非零退出码中断 Harness。
6. **预算熔断**：模型请求达到 48 次（上限 64）或运行超过 700 秒（上限 900）时，立即停止新步骤，用已有产出收尾 result.json（partial+limits），不空手。

## 硬规则表（图面科学正确性）

### R1 实体命名

| 实体 | class | 图面规范 |
|---|---|---|
| 基因 | gene | 符号斜体（*TP53*）；style.italic=true |
| mRNA | mrna | 基因符号斜体 + 「mRNA」 |
| 蛋白 | protein | 正体（TP53/p53），绝不斜体 |
| 复合物 | complex | 多亚基组装体，双线边框；成员用 containment 边或 detail 列出 |
| 家族 | family | 成员各自独立实体，虚线框分组，不合并 |
| 配体/代谢物/细胞类型/状态/注释 | ligand/metabolite/cell_type/state/note | 各用专属形状 |
| 物种前缀/实体 ID/同义名 | — | 材料给定的前缀保留；图面只画材料主名，aliases 存同义名/旧名；同名异义按上下文定，仍歧义 → uncertain + 图上「?」 |

### R2 11 种关系 kind → 图元（激活/抑制绝不画反）

| kind | 图元 | 方向规则 |
|---|---|---|
| activation 激活 | 开放箭头 →（绿） | 从原因（上游）指向结果（下游） |
| inhibition 抑制 | T-bar ⊣（红） | T 端指向被抑制者 |
| binding 结合 | 圆点 ● 无箭头（灰） | 无方向依据不画箭头 |
| catalysis 催化 | 酶端圆圈 ○→（紫） | 酶 → 底物 |
| modification 修饰 | 酶端圆圈 + 靶点徽标 P/Ub/Me/Ac（棕） | 激酶 → 底物 |
| recruitment 募集 | 虚线开放箭头（蓝） | 募集者 → 被募集者 |
| transport 转运 | 实心箭头跨区室（橙） | 原区室 → 目标区室 |
| conversion 转化 | 边上小方块 + 实心箭头（灰） | 前体 → 活性形式 |
| sequence 顺序 | 普通实心箭头（灰） | 按先后顺序 |
| feedback 反馈 | 回环车道 + ±（− 为 T-bar，品红） | 指回层级更早的上游节点，sign(+1/−1) 必填 |
| containment 包含 | 点线无箭头（棕） | 复合物/组 → 成员 |

strength → 线型：direct=实线 / indirect=虚线 / inferred=点线。图例按图面实际使用的 kind/线型/类自动生成，与图面双向一致（R5）。

### R3 方向与拓扑

每条边方向 = 材料句子中调控动词的**主语 → 宾语**（先写清主语宾语再连线）；受体跨膜放 membrane、配体放 extracellular、胞内中介放 cytosol、核因子进核后放 nucleus；上游→下游自左向右、自上向下；分支从共享节点分出；反馈指回层级更早的节点；**删除 feedback 边后通路有向图必须无环**。

### R4 不凭空造内容

实体名、数量、数值、修饰、通路连接必须来自输入材料；材料未给出的连接不补画；不确定处写 uncertainty，图上标「?」或虚线框。每条实体/关系带 evidence（原文逐字）+ source_loc（文件:页码/段落/表格行列）；**数字必须出现在引用里**。

### R5 图例与数据编码自洽

图内每种颜色/线型/线宽/形状/箭头图元都有图例条目，图例每条都被图内使用（双向一致）；用颜色/大小/线宽编码数据（表达量、显著性、置信度、时间点）时每条 encodings 带 value/unit/evidence/source_loc；图表数值只来自实际数据文件，没有误差列就不画误差棒。

### R6 来源保留式 redraw_inventory

重绘/编辑原图任务：先把原图转位图（≥300 dpi）逐区查看，**记下原图全部元素、标注、图例与坐标作为重绘基准**（redraw_inventory），按原图布局逐元素重绘，**只做任务要求的改动**，每项改动记 edit_log（before/after/reason/evidence），未改元素记 kept；SVG 保留原 id 与图层结构（改动只落在要求元素上）。

### R7 诚实报告

status 由自检结果决定，不由乐观决定；自检不过 = partial/failed + limits，绝不伪装 success；答不出的契约字段写 `missing_information` 并说明，不静默留空。

### R8 生物图规范卡 + 通路图三步自查（画图前、交付前各过一遍；正/反例见 example 示例 4/5）

| 规范 | 要求 |
|---|---|
| 斜体 | 基因/mRNA 斜体（*TP53*），蛋白正体——同 R1/N02 |
| 箭头 | 只在材料给出实验证据的因果上画箭头；仅关联/无因果证据改点线并标「?」（R4） |
| 抑制 | 一律 T-bar ⊣，绝不画成开放箭头（R2/V3） |
| 区室 | 区室封闭曲线（带/圆角矩形闭合轮廓），实体几何落于带内（R3/V4） |
| 图例 | 放图外空白区，不遮通路/图表内容（R5/V5） |
| 字号 | 图题 > 实体 > 边标签 > 图注 梯度，最小 7pt |

三步自查：① 每个箭头有证据——逐条 edge 回 evidence/source_loc，无证据边删除或改点线+「?」；② 每个文字可回源——每个 `<text>` 命中 IR 或来源语料（V2）；③ 图例双向一致——图面每种图元在图例有条目、图例每条被图面使用（V5）。

## Workflow（编号步骤；每步都增量写 result.json）

### 0. 读输入（命令行工具，不占模型请求）

读 `/input/case.json`（抄 case_id 与 output_contract 全键）、task.md、全部材料。PDF：`pdftotext -layout 材料.pdf 提取.txt`；纯扫描件 `pdftoppm -r 300` 转页图 + OCR；原图任务把原图转位图逐区查看并记 redraw_inventory；图表读实际数据文件（CSV/XLSX）记行列来源。提取文本落盘 `/app/work/<case_id>/`。

### 1. result.json 骨架先行（模型直写，立即）

**读材料后第一件事**：写 `/app/output/result.json` 骨架（含全部内嵌槽位 + case.json 里 output_contract 声明的全部其余字段；答不出的先写 `missing_information`，不得留空、不得编造）：

```json
{"case_id": "<与 case.json 一致>", "status": "partial",
 "task_summary": "", "figure_kind": "pathway | redraw | chart", "outputs": [],
 "editable_sources": {}, "exports": [], "provenance_records": {},
 "content_map": {"entities": [], "relations": []},
 "relation_table": [], "machine_checks": [], "relation_checks": [],
 "gates": {}, "numeric_unbacked": [], "verification": {}, "registry_evidence": {},
 "coverage": {"biological_entities": null, "interaction_semantics": null, "pathway_topology": null,
   "data_encoding_legend": null, "editable_sources": null, "export_files": null},
 "evidence": [], "sources": [], "uncertainty": [],
 "change_records": [], "exceptions": [], "limits": []}
```

写盘后立即自检：`python3 -c "import json;json.load(open('/app/output/result.json'))"`。此后每一步（2–6）结束都把新产物增量写回。

### 2. 抽取实体与关系 + 关系方向三列核对表（模型直写，直接内嵌 result.json）

按 R1–R4 抽取实体（label/class/compartment/aliases/detail/state/evidence/source_loc）与关系（from/to/kind/strength/mod/sign/label/evidence/source_loc），写入 `content_map`。**每条关系写一行方向核对表（起点/关系kind/终点/方向/证据）全量内嵌 `relation_table`**：

```json
{"id": "r2", "source": "RecR", "kind": "activation", "target": "KinK",
 "direction": "RecR → KinK", "evidence": "…原文逐字…", "source_loc": "P1.pdf:第3页"}
```

方向核对方法：把每条边写成「原文句子 → 判定 kind → 方向 A→B」三列，与原文逐条比对后再画图；**方向拿不准取最保守解释（虚线“关联”）并登记 exceptions**。凡 content_map/relation_table 中无证据的实体或关系，一律不画。

### 3. 出图（模型直写 SVG 为主；render.py 可选）

**默认做法——模型直接写** `/app/output/<case_id>/diagram.svg`：分层组 `layer-frame / layer-relations / layer-entities / layer-labels / layer-legend / layer-annotations`（图表用 layer-chart-frame/series/legend）；每个实体/边/区室包 `<g id="entity-<id>" data-compartment="…" data-class="…">`、`<g id="edge-<id>" data-from="…" data-to="…" data-kind="…" data-glyph="…">`、`<g id="compartment-<id>">`（几何画在带内）；`<metadata id="ir-metadata">` 内嵌完整 IR JSON；真文字 `<text>`、字号 ≥7pt、font-family 含 CJK 回退。重绘/编辑任务按 R6 保原布局、只改要求元素。

盒式通路/区室带布局可改用确定性渲染器（可选加速器）：

```bash
python3 /skills/weekly-skill/scripts/render.py --ir /app/work/<case_id>/ir.json \
  --out-dir /app/output/<case_id>/ --title "<图题>" --result-update /app/output/result.json
```

产出 diagram.svg/png/pdf + render_report.json，exports 四元组与 render_evidence 自动写回 result.json；**render.py 失败或不适用（重绘/自由版式）就回到模型直写，绝不等待脚本。**

导出 PNG/PDF（命令行逐个试，不占模型请求）：`chromium --headless --screenshot / --print-to-pdf` → inkscape → rsvg-convert → cairosvg → matplotlib 最小脚本兜底；全失败只交付 SVG 并在 limits 写「容器无 SVG→PNG/PDF 转换器」。

产出后目检 SVG/PNG：区室落位、箭头图元与语义一致（抑制是 T-bar、修饰有圆圈+P）、通路方向、图例、文字无方框；发现问题直接改 SVG，改动记 `change_log.md`。

### 4. 五机检（手工清单为主；verify.py 可选）

先试脚本（可选加速器，退出码恒 0，成败看输出）：

```bash
python3 /skills/weekly-skill/scripts/verify.py --ir /app/work/<case_id>/ir.json \
  --sources <材料目录> --artifacts /app/output/<case_id>/ --result-update /app/output/result.json
```

**脚本不可用/失败就按下表手工核对**，把每条检查结果手写成四元组数组，整份写进 `result.json.machine_checks`（同时 `verification` 记汇总；fail 冒泡 status）：

| 检查 | 逐条核对什么（手工做法） | template_value 示例 |
|---|---|---|
| V1 元素清单 | 逐个比对：IR 的每个实体/关系/区室 id 在 SVG 有对应 `entity-*`/`edge-*`/`compartment-*` 组，SVG 里每个此类 id 也都在 IR；多/缺的逐条列出（in_svg_not_in_map / in_map_not_in_svg） | 「IR↔SVG id 双向一致」 |
| V2 文字逐字 | 打开 SVG，每个 `<text>` 内容逐字命中 IR（label/detail/状态徽标/边 label/区室 label/图题/图注/图例条目/uncertainty/edit_log）或来源语料；不命中的逐条列出 | 「每个 SVG text 命中 IR 或来源」 |
| V3 方向 | 每条 `edge-*` 的 data-from→data-to 与 IR from→to 一致；data-kind 合法；data-glyph 与 kind 图元约定一致（inhibition=T-bar、modification=圆圈+P、binding=圆点无箭头、transport=实心跨区室） | 「data-from→data-to=IR 且 glyph 匹配 kind」 |
| V4 区室包含 | 每个实体几何中心落在其 data-compartment 对应 compartment-* 带内；transport 边必须跨区室 | 「实体中心在其区室带内；transport 跨区室」 |
| V5 图例双向 | 图面用到的 kind/类/状态在图例有条目；图例每条都被图面使用 | 「图例↔图面双向一致」 |
| R05 去反馈无环 | 删掉 feedback 边后对剩余边拓扑排序，无残留环 | 「去 feedback 后有向无环」 |
| RT 关系表回证 | relation_table 每行（起点/kind/终点/方向/证据）与 IR 逐条一致，evidence 逐字命中来源 | 「关系表与 IR 一致、证据逐字命中」 |
| NB 数字回证 | 图面每个数字（encodings/实体/关系/图表/SVG text）必须逐字命中其 evidence 或来源语料；未命中逐条登记 `numeric_unbacked` | 「每个数字在证据中逐字出现」 |

四元组格式（每条）：`{"item":"V3","template_value":"…","applied":"实测描述（含不通过项的明细）","match":true/false,"gate":"enforced"}`。每条规则四态登记见「闸门四态」节；非 enforced 不得宣称通过。任一 match:false → 修 IR/图稿重查（≤2 轮，每轮记 change_log.md）；修不动 → 按真实状态交付并写 limits。机械核对只查形式，科学正确性（箭头语义、区室、方向）同时按 R1–R3 逐条复核并在 verification 记录。

### 5. 数字逐字回证 + gain_evidence（手工计数为主；脚本可选）

- 手工做法（数字回证）：把图面出现的每个数字抄成一行「数字｜出处（encodings.x / entities.y / 图表系列）｜其 evidence 原文」，检查数字在 evidence 或来源语料中逐字出现；未命中的逐条写入 `result.json.numeric_unbacked`：`{"number":"9.99","where":"svg.layer-entities","evidence":"…","evidence_matches":false}`。**numeric_unbacked 非空必须改图补证或删数字，禁止改 quote 迁就图**；仍不行登记 limits。
- 可选加速：`python3 /skills/weekly-skill/scripts/gain_evidence.py --result /app/output/result.json --source <材料目录> --write`（写回 registry_evidence + numeric_unbacked）。
- 手工做法（增益证据，写 `registry_evidence`，`machine_checked:false`）：skill_run = {登记条目总数、带证据数、证据逐字命中材料数、图面数字总数/回证数、关系方向核对通过数/总数、需人工核对条目数}；baseline_run = 材料中出现但 result.json 未登记/未回证的实体候选词与数值计数（人工粗数）；baseline_comparison.reduction = baseline 人工核对项 − skill 人工核对项；efficiency = 本次运行计数（模型请求数/用时如实抄 Harness 记录）。

### 6. 终装 result.json（模型直写，1 次调用）

- `case_id`、`status`（由自检结果决定：全过 success；有 fail/缺口 partial 或 failed + limits）、`task_summary`、`outputs`（文件清单）、`figure_caption`。
- 题面「Skill 运行后的输出要求」三组镜像：`editable_sources`（分层源文件及完成标准自评）、`exports`（目标格式/尺寸/分辨率/字体/色彩逐项四元组）、`provenance_records`（元素来源、版本、数据映射、人工确认）。
- `coverage` 六要素（biological_entities / interaction_semantics / pathway_topology / data_encoding_legend / editable_sources / export_files）逐项写落点，并在 result 根镜像一份。
- FORMULA-83 六要素确认全部在位：`relation_table`（三列核对表全量）/ `machine_checks`+`relation_checks`（四元组整份）/ `gates`（四态）/ `numeric_unbacked` / `verification` / `registry_evidence`。
- output_contract 其余字段全部带上；答不出的写 `missing_information` 并说明。
- 写盘后：`python3 -c "import json;json.load(open('/app/output/result.json'))"` 可解析；键集合与 output_contract 一致；case_id 一致。
- 文件布局：`/app/output/<case_id>/`（diagram.svg/png/pdf、ir.json、render_report.json、verify_report.json/.md、change_log.md）；根上放 result.json 与带 `<case_id>_` 前缀的主图副本。

## 闸门四态（每条 Validation 规则，没跑 ≠ 通过）

| 状态 | 含义 | 处置 |
|---|---|---|
| enforced | 已执行并得出真/伪结论（match=true/false） | match:false 就是 fail，必须修或登记 limits |
| skipped_not_provided | 规则所需输入未提供（如任务没给显著性数据） | 登记 + 说明「下游不得宣称已核对」 |
| not_found | 检查对象文件缺失（如缺 PNG/PDF） | fail 级登记，修或进 limits |
| unreadable | 文件存在但解析失败 | fail 级登记，修或进 limits |

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 材料缺失/歧义/冲突 | 不补造；取最直接读法，图上「?」+ uncertainty；冲突以数据文件/原图为准 |
| 同名基因/蛋白歧义 | 按上下文定 class；仍歧义标 uncertain |
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 原图看不清 | 转 300 dpi 位图逐区放大；仍看不清标「?」，不猜画 |
| 通路方向信息缺失 | 只连材料明确的边；推断边用 inferred 线型并标「?」 |
| 图面元素过多不可读 | 精简到关键实体与边、增大画布、字号下限 7pt；次要内容进图注 |
| 中文字体缺失 | fc-list/常见路径发现 CJK 字体；仍缺 SVG 照常交付并记告警 |
| 无 SVG→PNG/PDF 转换器 | 转换链逐个试 → matplotlib 兜底 → 只交付 SVG 并记 limits |
| 脚本失败/不可用 | 按步骤 0–5 各步「手工做法」由模型完成，绝不阻塞交付 |
| 机检 match:false | 修 IR/图稿重查（≤2 轮），每轮记 change_log；修不动按真实状态交付 |
| numeric_unbacked 非空 | 改图补证或删数字；禁止改 quote；仍不行登记 limits |

## Budget（严格遵守）

每案例模型请求 ≤ **48 次**（熔断；平台上限 64）、总运行 ≤ **700 秒**（熔断；平台上限 900）、单次响应 ≤ 16384 tokens。提取/渲染/自检优先走命令行与脚本；中间产物尽早落盘；脚本退出码恒 0（成败看 JSON 报告）。熔断或预算不足时交付已完成的 partial（写 limits），不放弃。

## 输入 / 输出约定

- 输入：`/input/case.json`（case_id、任务、材料路径、output_contract）+ task.md + 材料与工单；工作区 `/app/work/<case_id>/`。输出：`/app/output/` 根（result.json + 主图副本）与 `/app/output/<case_id>/`（完整交付集）。
- 脚本（提交包内，容器中位于 `/skills/weekly-skill/scripts/`，均为可选加速器，退出码恒 0）：`render.py`（IR→分层 SVG/PNG/PDF，exports 四元组 + --result-update）、`verify.py`（独立自检：五机检 V1–V5 + IR 组 + RT + NB，--result-update，本地 CI 可用 --strict-exit）、`gain_evidence.py`（基线 vs Skill 双跑 → registry_evidence + numeric_unbacked，--write）。PDF 提取不用脚本：直接用 pdftotext/pdftoppm/OCR 命令行（步骤 0）。IR 格式与交付 SVG 约定详见 docs/SCHEMA.md。
