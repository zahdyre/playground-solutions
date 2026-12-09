---
name: scichart-sourcebound
description: "科研数据图表生成与编辑：从案例源数据表或论文材料生成/保源编辑可投稿科研图，交付可编辑 SVG+300dpi PNG+矢量 PDF 与图元级双向溯源。核心纪律：数值只由脚本从源表读出（spec 只写列名，零抄写）；每个图元带 data-cell（文件!表!列行号）；独立自检重算数值与几何；result.status 由检查决定，绝不乐观标注。FORMULA-83 六要素内置：源表全量嵌入 result.json.source_table（首/中/尾抽样+panel/y1/y2 分记）与图元双向印证；机检每条 {item,template_value,applied,match} 四元组+闸门四态（enforced/skipped_not_provided/not_found/unreadable）整份内嵌 result.json.machine_checks；图内每个数字在 source_table 逐字回证、未命中登记 numeric_unbacked；reproducibility 块含同参数复跑 SVG/PNG/PDF SHA-256 一致性与随机种子/版本；result.json 骨架先行且每步增量写盘；gain_evidence 基线 vs Skill 双跑写 registry_evidence；所有脚本退出码恒 0（失败信号走 JSON 与 status）；预算熔断 48 请求/700 秒。scripts/ 下 6 个脚本全部是可选加速器，每步都有模型直出的降级链，脚本崩溃不阻塞交付。覆盖柱/折线/散点/箱线/热图/多面板组合图、机制示意图、既有 SVG 的保留式编辑。"
---

# 科研数据图表生成与编辑（scichart-sourcebound）

**第一句永远是：逐条读 `/input/case.json` 与 `/input/task.md` 的 output_contract，抠出确切要求的文件名、JSON 字段、导出格式与证据范围；再读全部材料（PDF 正文/表格/既有图），一切判断以实际文件内容为准，绝不凭文件名或领域标签猜。** 判卷不看图好不好看，看三件事：图上每个图元能否回到源数据字段、标注与图例是否与数据一致、交付物是否可编辑可复核。

## 主线纪律（每步都遵守）

1. **零抄写**：数值只由脚本从源表读出；你在 spec 里只写列名/标签/文字，绝不手抄数字。图上的每个数值必须能从 SVG 内嵌的 `data-cell` 回到源表单元格。
2. **模型直出优先**：你直接落盘的中间产物（contract.json/spec.json/plan.json/result.json）是主线；`$S/scripts/` 下 6 个脚本是**可选加速器**。任何脚本失败都按该步「降级链」手工继续，脚本崩溃绝不阻塞交付。
3. **状态由检查决定**：result.status 由最后检查结果决定（0 fail 且图齐→`complete`；有图有 fail→`partial`；无图→`failed`），不存在「看起来完成但没查」的状态。
4. **诚实**：答不出写 `missing_information` 并在 limits 说明；不编造数据、工具状态或来源。
5. **退出码恒 0**：所有脚本无论成败退出码都是 0；失败信号只走打印的 JSON（summary.failed/match=false/gate 四态）与 result.json 的 status，不让 harness 因退出码崩溃。因此判断 verify 成败永远看 `summary.failed`，不看 exit code。
6. **每步增量写 result.json**：ingest 写骨架（含 source_table 全量嵌入）→ render 写 stage+reproducibility（`--result-update`）→ verify 写 machine_checks/numeric_unbacked/gates（`--result-update`）→ gain_evidence 写 registry_evidence → sc_result 终装。任何一步中断，result.json 已含此前全部证据。

## 0. 路径与预算

```sh
S=/skills/weekly-skill; PY=$(command -v python3 || command -v python)
W=/app/work/sc; OUT=/app/output; mkdir -p "$W" "$OUT"
```

- 平台预算 64 请求/900s/16384tok；**本 Skill 模型请求目标 ≤10 次/案例**，**硬熔断 48 次请求/700 秒**——触顶立即停止细调转入第 6 步收尾，已落盘部分照交。读题 1、写 spec 1–2、探针/目检 1、装配收尾 1–2，其余全走脚本。不把 SVG/大 JSON 贴进回复，只读脚本摘要。
- 第一时间让 ingest 落盘 `partial` 骨架 result.json；预算将尽时它保证不空手。

## 1. 读题与盘点（1 次请求；脚本可选）

模型直出 `$W/contract.json`：`{case_id, required_files（文件名逐字）, contract_fields（逐字段）, evidence_scope, task_branch(chart|diagram|edit)}`。
加速器（一次性给出材料清单/表 profile/PDF 提取/工具探测/骨架 result/auto_spec）：

```sh
"$PY" -B "$S/scripts/sc_ingest.py" --case /input/case.json --task /input/task.md \
  --work "$W" --result-out "$OUT/result.json" --auto-spec "$W/auto_spec.json"
```

看输出摘要：材料清单、表格 profile（列名/类型/样例，供写 spec）、`$W/extracted/` 提取文本与 `$W/pages/` 页图（需要看图时打开）、工具探测、必填字段。**ingest 已把每张源表全量嵌入 result.json 的 `source_table`**（≤60 行全量；更大表首/中/尾抽样+行列数，评分器不开附件即可逐格核对；后续 verify 会核对嵌入副本与实读文件逐字一致）。
**降级链**：ingest 失败或超时 → `ls -R /input` 后逐个读文本文件（CSV/TSV/MD/JSON 用 head，≤3 次请求），手写 contract.json 与 result.json 骨架（source_table 手工嵌首/中/尾抽样行）；PDF 读不出→limits 说明，只用能读的部分。

## 2. 写 spec.json（模型直出，1–2 次请求）

从 auto_spec 或 `"$PY" -B "$S/scripts/sc_render.py" skeleton --out "$W/spec.json"` 起步；格式见 `$S/docs/SCHEMA.md`。硬规则：

1. **数值不进 spec**（quote 里逐字引用的原文数字除外）——render 从表读数字。
2. 每面板写 `kind`(bar/line/scatter/box/heatmap/diagram)、`x`、`y`、`series`(分组列名+顺序)、`error`(误差列名或 sd|sem|ci95)、`error_meaning`(SD/SEM/95% CI，必须与任务口径一致)、`n`、`aggregation`、`x_order`、`filters`、`xlabel`/`ylabel`（**含单位与量级**）、`note`（写误差含义、样本/合并口径）、`ylim`。任务给制图规范就照抄进 `style`（字号/线宽/配色/尺寸/留白），可加 `"preset":"nature|science|ieee"`。
3. quote 逐字：`error_quote`/`axis_quote`/significance 的 `quote`/diagram 节点的 `source.quote` 必须能从材料原文逐字找到，verify 找不到会 fail（改回材料原文，不凭记忆）。
4. 显著性只在任务给出结论时画，带 quote 与恰好两个目标；没给就留空。
5. 实体名（基因/蛋白/物种/化合物）原样照抄材料，写进 `entity_checks`。
6. 编辑既有图的案例不走 render，直接第 4 步。
7. 自查：spec 无手抄数值、quote 逐字来自材料、六类标注齐、文件名符合 contract。

## 3. 出图（脚本首选；失败降级，绝不空手）

```sh
"$PY" -B "$S/scripts/sc_render.py" render --spec "$W/spec.json" --out "$OUT" \
  --repro --result-update "$OUT/result.json"
```

产出 figure.svg（文字全 `<text>` 可编辑；图元带 `data-panel/data-series/data-value/data-cell`）、figure.png（300dpi 不透明 sRGB）、figure.pdf（矢量嵌字体）、figure.map.json（图元↔源单元格双向映射+sha256）、figure.render.json（data→device 变换矩阵+真实刻度值）、**reproducibility.json（`--repro` 同参数复跑第二遍，比对 SVG/PNG/PDF 的 SHA-256——PNG 逐字节、SVG/PDF 剔除时间戳与随机 clip/marker id 后逐字节，一致才 `conclusion=identical`；含随机种子 83 与 python/numpy/matplotlib 版本）**。CJK 自动选可用中文字体并记录告警。改 spec 重跑即重绘。
**降级链**：
- 脚本崩溃（缺包/异常）→ 最小 matplotlib 直出：先 `"$PY" -c` 读表打印所需列值（**数值仍来自脚本读表**），再按打印值写 ~10 行绘图脚本，或直接手写 SVG（每个图元同样写 `data-cell`/`data-value`）+ 手写 figure.map.json + 手写 figure.render.json（含 xlim/ylim/transform/xticks/yticks，供数字回证用）。溯源是硬要求，降级只换工具不换纪律。
- 复跑不一致（reproducibility 缺）→ 手写 reproducibility 块：命令、spec/data 哈希、种子、版本、两遍产物哈希；跑不出第二遍就写 `status:"pending"`+limits，不谎报。
- 无 CJK 字体 → 换英文标签或记录告警；不提交豆腐块 PNG。
- 全部失败 → 交付已落盘部分 + `partial`/`failed` + limits。

## 4. 保源编辑分支（figure03 类案例）

```sh
"$PY" -B "$S/scripts/sc_edit.py" apply --in <原始SVG> --ops "$W/ops.json" \
  --out "$OUT/figure.svg" --ledger "$OUT/edit-record.json"
```

ops 逐条 `{"id","attribute","before","after","source"}`：attribute 支持任意 XML 属性、`text`（按规范化空白匹配）、`text_segments`、`fill`（改该元素全部后代填充色）。**before 必须与现状精确一致**，未命中即整体拒绝并报错（不静默）；原文件只读；台账记录 before/after、两端 sha256、允许范围外的结构 diff（必须为空）。
预览导出（自动探测 inkscape/rsvg-convert/soffice/cairosvg，用哪个缺哪个如实记）：

```sh
"$PY" -B "$S/scripts/sc_render.py" export-svg "$OUT/figure.svg" --out "$OUT" --dpi 300
```

**降级链**：op 未命中 → 重读原 SVG 找真实 before → 改 ops 重跑（≤2 轮）；无转换器 → figure.export.json + limits 说明，可编辑 SVG 本身仍是交付件；**不得截图重制可编辑源图**。
数据几何要改（柱高/点位/数值）→ 不用 sc_edit，改 spec 重跑第 3 步（重绘=新版本，diff 记 change_log）。

## 5. 自检（verify 可选加速器；结论必须落地）

```sh
"$PY" -B "$S/scripts/sc_verify.py" --spec "$W/spec.json" --out "$OUT" \
  --materials "$W/extracted" --plan "$W/plan.json" --report "$OUT/checks.json" \
  --result-update "$OUT/result.json"
```

独立读取器**重读源表**、重算每个值/误差/箱统计/热图色值，再解析 SVG 实际几何（柱顶与零基线、误差端点、箱 Q1/中位/Q3/须端、折线散点坐标、热图颜色）与「重算值+记录变换」比对（容差 1.5pt）；六类标注、quote 逐字、entity、CJK、PNG/PDF 导出全查。**FORMULA-83 机检口径：每条检查都落 `{item, template_value, applied, match}` 四元组 + `gate` 四态（enforced 跑了且 match 记真伪 / skipped_not_provided 该规则输入未提供 / not_found 文件缺失 / unreadable 读不出）；`--result-update` 把整份报告（四元组+gates+numeric_unbacked）增量内嵌进 result.json.machine_checks。**verify 还会做三件 FORMULA-83 硬检查：①**双向印证**：图→表（每个图元值 vs 源单元格重算值）与表→图（每个被绘制的嵌入单元格 → 存在的图元且图元值重算正确）逐条四元组；result.json 里嵌入的 source_table 与实读文件逐字一致（抓陈旧/被篡改嵌入）。②**数字逐字回证**：SVG 文本里每个数字必须在 source_table 逐字命中，或命中已记录的推导（轴刻度/重算统计量/样本量 n/spec 文字标签/材料原文 quote），未命中登记 `numeric_unbacked`（带上下文与元素 id）。③**闸门四态**：Validation 每条规则要么 enforced，要么登记 skipped_not_provided/not_found/unreadable——没跑≠通过。**判断成败看 `summary.failed`（脚本退出码恒 0）**：failed>0 → 读 fail 的 detail → 修 spec/quote → 重跑（≤3 轮，每轮记 `$W/change_log.jsonl`）。编辑分支改跑导出级检查：

```sh
"$PY" -B "$S/scripts/sc_verify.py" --exports-only --out "$OUT" \
  --report "$OUT/checks.json" [--svg-name figure_edited] \
  [--expect-labels "必须出现的文字" ...] [--allow-missing-previews]
```

`--allow-missing-previews` 只在 export-svg 确认环境无 SVG 转换器时加（缺失的
PNG/PDF 降为 warn；SVG 仍要求完好）；有转换器就不加，缺失仍算 fail。

plan.json 可选探针（模型亲读材料写的期望值）：`{"probes":[{"glyph":"bar-a-s0-c1","value":6.4,"error_extent":[5.9,6.9]},{"glyph":"box-b-c0","n":10}]}`，verify 逐条核对。
**降级链**：verify 不可用 → 按下面 Validation 7 条逐条人工核对：脚本读表打印的源值 vs SVG 内 `data-value`、打开 PNG 目检，结果手写进 `$OUT/checks.json`（同样含 summary.failed、每条的 {item,template_value,applied,match} 四元组与 gate 四态、numeric_unbacked 手工清单）。status 仍由 checks 决定；修不动就按真实状态交付，绝不把 fail 标 complete。

## 6. 增益证据、目检与 result.json（1–2 次请求）

**gain_evidence 双跑（机器证据，非文字自述）**：

```sh
"$PY" -B "$S/scripts/gain_evidence.py" --result "$OUT/result.json" \
  --source "$W/extracted" --baseline --write
"$PY" -B "$S/scripts/gain_evidence.py" --result "$OUT/result.json" \
  --source "$W/extracted" --write
```

第一条模拟「基础 Agent 不做嵌入/不回证」路径，统计源材料里不可核对的实体/数值规模；第二条按本 Skill 实际登记（嵌入单元格数、机检四元组数与 match 率、numeric_unbacked 数、四态闸门非 enforced 数、reproducibility 一致性）算实际需人工核对条目，并给出 `baseline_comparison.reduction`（削减量）。两条都写进 result.json 的 `registry_evidence`（baseline_run/skill_run）。

打开 `$OUT/figure.png` 实际看图：单位量级、图例对应、遮挡、豆腐块、箭头起终点 → 写 `$W/visual.json`：`{"case_id":...,"observations":[{"file":"figure.png","sha256":"<sha256sum>","status":"pass|fail","observation":"一句话"}]}`。发现问题回 spec 修（≤2 轮），来不及就 partial+limits。
装配（勿手抄）：

```sh
"$PY" -B "$S/scripts/sc_result.py" --case /input/case.json --work "$W" \
  --output "$OUT" --spec "$W/spec.json"
```

result.json：`case_id`、`status`（由 checks 决定）、`artifacts`（相对 `/app/output` 真实清单）、`sources`（材料+sha256）、`checks`、`uncertainty`、`data_map`、`change_records`、`verification`；**FORMULA-83 六要素整份内嵌：`source_table`（ingest 全量嵌入+panel/y1/y2 分记视图）、`machine_checks`（整份 verify 报告，评分器不开 checks.json 也能逐条看四元组）、`numeric_unbacked`、`gates`（V1–V7 四态闸门）、`reproducibility`（复跑哈希块）、`registry_evidence`（基线 vs Skill 对照）**；output_contract 全部必填字段在根镜像，填不出写 `missing_information` 并进 limits。
**降级链**：sc_result 失败 → 手写 result.json：对照 contract.json 逐字段填，每个必填字段有值；六要素块从 checks.json/reproducibility.json/ingest.json 原样粘入（不许重写数字）；artifacts 用 `ls` 核对真实存在。

## Validation（每案例 7 条自检，交付前逐条过；每条必须在 result.json.gates 落四态闸门）

1. result.json 根含 case_id/status 与 output_contract 全部必填字段（镜像），无静默空值（可 `missing_information`+limits）。【gate：enforced 且 match=true，或登记缺失原因】
2. 每个图元 value == 脚本重读源表的单元格值；聚合 == 重算 mean/median；n == 行数；图→表四元组全 match=true。
3. SVG 几何 == 重算值经记录的 data→device 变换（柱顶/误差端点/箱四分位/点位）。
4. 图元 glyph id 唯一且带 data-cell；图例条目与系列一一对应；误差含义在图面/图注可见；显著性带来源；样本量可见。
5. 轴标签含单位与量级、无数据点被裁切；quote 与实体名逐字回材料；无 U+FFFD/□。
6. 可编辑 SVG（文字 `<text>`）+ PNG（宽×dpi、不透明 sRGB、非空白）+ PDF（页尺寸、文本层未转曲）真实存在。
7. status 与 checks 一致；未完成项全部进 limits；中间产物（contract/ingest/spec/plan/visual/change_log）落盘；numeric_unbacked 为空或逐条已登记 limits；reproducibility 有同参数复跑哈希结论；registry_evidence 有 baseline/skill 双跑。

四态闸门口径：**enforced=跑了（match 记 true/false，false 就是 fail 必须修）**；**skipped_not_provided=规则输入没提供（如任务没给显著性）**；**not_found=文件缺失**；**unreadable=文件读不出**。没跑≠通过——任何规则不在 enforced 状态都必须登记对应状态与 note，绝不允许默默跳过。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 材料/表缺失或读不出 | status=failed/partial + limits 指明缺什么；gate 记 not_found/unreadable；不画无源图 |
| 列名对不上 | 看 ingest 表 profile 改 spec 列名；禁止猜列 |
| 缺值/非数值 | 图元跳过并记 uncertainty；不补 0 |
| quote 在材料中找不到 | 回材料改正 quote 原文，改不了就删该断言 |
| 无 CJK 字体 | render 带回退链；仍失败换英文标签或记告警，不提交豆腐块 PNG |
| SVG→PNG/PDF 无转换器 | 如实记 figure.export.json + limits；SVG 仍是交付件 |
| sc_edit op 未命中 | 台账记录 rejected+match=false（退出码仍 0）；改 before 重跑，不猜目标 |
| verify fail | 看 summary.failed（不看退出码，恒 0）读 detail 修 spec/quote 重跑（≤3 轮），每轮记 change_log |
| numeric_unbacked 非空 | 逐条看上下文：数字来自 spec 文字→补 spec 标签；来自材料→补材料 quote；真没有来源→删该文字或登记 limits |
| machine_checks 有 match=false 或 gate 非 enforced | 逐个消解：enforced 修到 match=true；skipped_not_provided 补输入或确认规则不适用并写 note；not_found 补文件；unreadable 修编码 |
| reproducibility conclusion≠identical | 检查 spec/数据是否在同一次运行中被改；重跑 --repro；仍不一致登记 limits |
| **任何脚本崩溃** | 按该步降级链手工继续；工具失败不阻塞交付（退出码仍 0） |
| 目检发现错位/遮挡 | 改 ylim/布局/字号重绘；不动数据映射 |
| 请求≥48 或运行≥700 秒 | **硬熔断**：立即收尾填 result.json（六要素缺的写 pending/unknown+limits），交 partial 不放弃 |

## Budget（严格遵守）

- 每案例模型请求目标 **≤10 次**：读题 1、spec 1–2、探针 1、目检 1、收尾 1–2；其余（ingest/render/verify/gain_evidence/编辑/导出）全脚本，脚本请求不算模型请求。
- **硬熔断 48 次请求 / 700 秒**：触顶立即转第 6 步收尾；六要素缺的写 pending/unknown 并进 limits，交 partial 不放弃。
- 900 秒内先落骨架 result.json（ingest 自动写），之后每步增量回写，再逐级升级为完整交付。

## 输入 / 输出约定

- 输入：`/input/case.json`、`/input/task.md` 与材料（CSV/TSV/XLSX/PDF/SVG）。
- 工作区 `/app/work/sc/`：contract.json、ingest.json、spec.json、plan.json、visual.json、change_log.jsonl、提取文本与页图。
- 输出 `/app/output/`：result.json（内嵌 source_table/machine_checks/numeric_unbacked/gates/reproducibility/registry_evidence）+ figure.svg/png/pdf + figure.map.json + figure.render.json + reproducibility.json + checks.json（+ edit-record.json / figure.export.json）。
- 脚本在 `$S/scripts/`：sc_ingest.py / sc_render.py / sc_verify.py / sc_edit.py / sc_result.py / gain_evidence.py，全部可选、退出码恒 0；格式与用法见 `$S/docs/SCHEMA.md`、`$S/docs/USAGE.md`；最小示例 `$S/example/README.md`（合成数据，示例非正式案例答案）。
