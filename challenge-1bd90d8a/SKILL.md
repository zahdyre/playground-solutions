---
name: scichart-sourcebound
description: "科研数据图表生成与编辑：从案例源数据表或论文材料生成/保源编辑可投稿科研图，交付可编辑 SVG + 300dpi PNG + 矢量 PDF 与图元级双向溯源。核心纪律：数值只由脚本从源文件读出（spec 只写列名，零抄写）；每个图元带 data-cell（文件!表!列行号）；独立自检重算数值与几何；result.status 由检查决定，绝不乐观标注。FORMULA-83 内置：源表全量嵌入 result.json.source_table 与图元双向印证；机检四元组与闸门四态整份内嵌 result.json.machine_checks（口径细则见 docs/CHECKLIST.md）；图内每个数字逐字回证、未命中登记 numeric_unbacked；reproducibility 块含同参数复跑 SHA-256 与种子/版本；result.json 骨架先行每步增量写盘；所有脚本退出码恒 0（失败信号走 JSON 与 status）；预算熔断 48 请求/700 秒。scripts/ 4 个脚本全部可选，每步有模型直出降级链。附数据图表规范卡（轴标签含单位/误差线类型/显著性方式/图例双向一致/每系列 ≤8 个视觉元素）与图表三步自查（轴单位/图例双向/每点回源）。覆盖柱/折线/散点/箱线/热图/多面板组合图、机制示意图、既有 SVG 保留式编辑。"
---

# 科研数据图表生成与编辑（scichart-sourcebound）

**第一句永远是：逐条读 `/input/case.json` 与 `/input/task.md` 的 output_contract，抠出确切要求的文件名、JSON 字段、导出格式与证据范围；再读全部材料（PDF 正文/表格/既有图），一切判断以实际文件内容为准，绝不凭文件名或领域标签猜。** 判卷不看图好不好看，看三件事：图上每个图元能否回到源数据字段、标注与图例是否与数据一致、交付物是否可编辑可复核。

## 主线纪律（贯穿 6 步）

1. **零抄写（硬规则）**：数值只由脚本从源文件读出；你在 spec 里只写列名/标签/文字，绝不手抄数字。图上每个数值必须能从 SVG 内嵌 `data-cell` 回到源表单元格。
2. **模型直出优先**：contract.json/spec.json/plan.json/result.json 由你直接落盘是主线；`$S/scripts/` 4 个脚本是**可选加速器**，每步写清降级链，脚本崩溃绝不阻塞交付。
3. **状态由检查决定**：result.status 由最后自检决定（0 fail 且图齐→`complete`；有图有 fail→`partial`；无图→`failed`），不存在「看起来完成但没查」的状态。
4. **退出码恒 0**：所有脚本无论成败退出码都是 0；成败只看打印 JSON 的 `summary.failed`/`ok`/`match` 字段，绝不看 exit code。
5. **每步增量写 result.json**：骨架→source_table→stage/reproducibility→machine_checks→registry_evidence→终装；任何一步中断，已落盘证据不丢。
6. **诚实**：答不出写 `missing_information` 并进 limits；不编造数据、工具状态或来源。

## 数据图表规范卡（写 spec 时逐条满足；交付前过「图表三步自查」）

| 规范点 | 要求 | 机器检查（sc_check.py verify 全查，fail 必改） |
|---|---|---|
| 轴标签含单位 | xlabel/ylabel 带单位与量级（如 `Mean Signal (mV)`）；无量纲的在 note 说明 | axis labels with units / chart-card y-axis unit stated |
| 误差线类型标注 | error_meaning 写明 SD/SEM/95% CI 且与任务口径一致，error_quote 逐字回源 | error meaning stated |
| 显著性标注方式 | 只画任务已给结论：label + 恰好两个目标 + quote 逐字回源；没给就留空 | significance rendered and sourced |
| 图例双向一致 | 图例条目 == 数据系列：每条图例对应存在系列，每个系列有图例 | legend matches series / chart-card 双向 |
| 每系列 ≤8 个视觉元素 | 分组类图每系列类别 ≤8；超过拆面板或换图型（散点/折线为逐点数据，仅告警） | chart-card series ≤8（advisory） |
| 样本量可见 | n 列写进 spec.n；箱线/聚合图面显示 n | sample size visible |
| 出版体例 | `style.preset` 从 `default/nature/science/ieee/cell/plos/cjk` 选一个与目标期刊匹配的（任务未指明时按学科惯例：生物医学→nature，工程→ieee，中文期刊→cjk）；多面板自动带粗体面板字母 a/b/…，需要关掉写 `style.panel_labels=false` | render.json 的 `style_preset`/`panel_labels`/`panel_count` 可回查；面板字母目检 PNG |

**图表三步自查**（目检 PNG 时逐条过，结果写 `$W/visual.json`）：
1. **轴单位**：每个面板 x/y 轴标签有单位与量级，刻度范围含全部数据点。
2. **图例双向**：每条图例 ↔ 一个真实系列；误差线含义与显著性标记在图面/图注可见。
3. **每点回源**：任取 3 个图元，按 `data-cell` 回到源表单元格，数值逐字一致。

## 0. 路径与预算

```sh
S=/skills/weekly-skill; PY=$(command -v python3 || command -v python)
W=/app/work/sc; OUT=/app/output; mkdir -p "$W" "$OUT"
```

- 平台预算 64 请求/900s/16384tok；**本 Skill 模型请求目标 ≤10 次/案例**，**硬熔断 48 次请求/700 秒**——触顶立即停细调转入第 6 步收尾，已落盘部分照交。读题 1、骨架+spec 2、目检 1、收尾 1–2，其余全走脚本。不把 SVG/大 JSON 贴进回复，只读脚本摘要。

## 1. 读契约（1 次请求，模型直出）

读 `/input/case.json` + `/input/task.md`（+ 材料），模型直出 `$W/contract.json`：`{case_id, required_files（文件名逐字）, contract_fields（逐字段）, evidence_scope, task_branch(chart|diagram|edit)}`，并判明本案例图型与数据文件在哪。

## 2. 写骨架（模型直出，1 次请求）

模型直出 `$W/result.json` 骨架：status=partial、stage=skeleton、六要素占位（source_table/machine_checks/numeric_unbacked/gates/reproducibility/registry_evidence）、limits 注明进行中；output_contract 必填字段先放 `missing_information`。**骨架先行保证任何中断都不空手。**

## 3. 源表提取（脚本一行；失败降级）

```sh
"$PY" -B "$S/scripts/sc_chart.py" ingest --case /input/case.json --task /input/task.md \
  --work "$W" --result-out "$OUT/result.json" --auto-spec "$W/auto_spec.json"
```

产出：材料清单、表 profile（列名/类型/样例）、**每张源表全量嵌入 result.json.source_table**（≤60 行全量；更大表首/中/尾抽样+行列数）、PDF 提取文本/页图、工具与 CJK 字体探测、auto_spec 草稿（heuristic，需人工精修）。
**降级链**：ingest 失败 → `ls -R /input` 后逐个读文本文件（≤3 次请求），手写 contract.json，source_table 手工嵌首/中/尾抽样行；PDF 读不出→limits 说明，只用能读的部分。

## 4. 制图（脚本一行 + 手工替代；编辑分支走 sc_edit）

把 auto_spec 精修为 `$W/spec.json`（格式 `$S/docs/SCHEMA.md`）：每面板 `kind/x/y/series/error/error_meaning/error_quote/n/aggregation/x_order/filters/xlabel/ylabel（含单位）/note/ylim/significance/entity_checks`。**spec 里不出现任何数值**（quote 引用的原文数字除外）；quote 必须能从材料逐字找到；任务给的制图规范照抄进 `style`（可加 `"preset":"nature|science|ieee"`）。然后一行出图：

```sh
"$PY" -B "$S/scripts/sc_chart.py" render --spec "$W/spec.json" --out "$OUT" \
  --repro --result-update "$OUT/result.json"
```

产出 figure.svg（文字全 `<text>` 可编辑、图元带 data-cell）+ figure.png（300dpi 不透明 sRGB）+ figure.pdf（矢量嵌字体）+ figure.map.json（图元↔源单元格双向映射+sha256）+ figure.render.json（data→device 变换+真实刻度）+ reproducibility.json（同参数复跑第二遍，SVG/PNG/PDF 剔除时间戳与随机 id 后 SHA-256 一致，含种子 83+版本）。
**手工替代**：脚本崩溃 → `"$PY" -c` 读表打印所需列值（**数值仍来自脚本读表**），按打印值写 ~10 行 matplotlib 脚本或直接手写 SVG（图元同样写 data-cell/data-value），再手写 figure.map.json/figure.render.json；复跑跑不出就写 reproducibility `status:"pending"`+limits；无 CJK 字体换英文标签或记告警。溯源是硬要求，降级只换工具不换纪律。
**保源编辑分支**（figure03 类既有图编辑，不走 render）：

```sh
"$PY" -B "$S/scripts/sc_edit.py" apply --in <原始SVG> --ops "$W/ops.json" \
  --out "$OUT/figure.svg" --ledger "$OUT/edit-record.json"
```

ops 逐条 `{"id","attribute","before","after","source"}`；before 必须与现状精确一致，未命中整体拒绝（rejected+match=false，退出码仍 0，不写目标文件）；原文件只读；台账记录 before/after、两端 sha256、允许范围外结构 diff（必须为空）。预览导出：`"$PY" -B "$S/scripts/sc_chart.py" export-svg "$OUT/figure.svg" --out "$OUT" --dpi 300`（自动探测转换器，缺哪个如实记 figure.export.json）。数据几何要改（柱高/点位/数值）→ 不用 sc_edit，改 spec 重跑本步（重绘=新版本）。

## 5. 自检（verify --embed-result 一行；结论必须落地）

```sh
"$PY" -B "$S/scripts/sc_check.py" verify --spec "$W/spec.json" --out "$OUT" \
  --materials "$W/extracted" --plan "$W/plan.json" --report "$OUT/checks.json" \
  --embed-result "$OUT/result.json"
```

独立读取器**重读源表**重算每个值/误差/箱统计/热图色值，解析 SVG 实际几何（柱顶/误差端点/箱四分位/点位）比对（容差 1.5pt）；六类标注、quote 逐字、entity、CJK、PNG/PDF 导出全查；**source_table 双向印证（图→表 + 表→图）**、**数字逐字回证（numeric_unbacked）**、**机检四元组+闸门四态**整份内嵌 result.json.machine_checks（口径细则见 `$S/docs/CHECKLIST.md`）。plan.json 可写探针 `{"probes":[{"glyph":"bar-a-s0-c1","value":6.4}]}` 抽查。**成败看 `summary.failed`（退出码恒 0）**：failed>0 → 读 fail 的 detail → 修 spec/quote 重跑（≤3 轮，每轮记 `$W/change_log.jsonl`）。
编辑分支：`sc_check.py verify --exports-only --out "$OUT" [--svg-name figure_edited] [--expect-labels "必须出现的文字"] [--allow-missing-previews] --embed-result "$OUT/result.json"`（`--allow-missing-previews` 只在 export-svg 确认环境无 SVG 转换器时加，缺 PNG/PDF 降 warn；有转换器不加，缺失仍 fail）。
**降级链**：verify 不可用 → 按 docs/CHECKLIST.md 的 V1–V7 逐条人工核对：脚本读表打印源值 vs SVG `data-value`、打开 PNG 目检，结果手写进 `$OUT/checks.json`（同样含 summary.failed、四元组、四态、numeric_unbacked）。status 仍由检查决定；修不动就按真实状态交付。

## 6. 交付（1–2 次请求；增益证据预算有余才做）

目检 `$OUT/figure.png`（单位量级/图例/遮挡/豆腐块/显著性位置）→ 写 `$W/visual.json`（每条含 sha256+status+一句话）；发现问题回 spec 修（≤2 轮），来不及就 partial+limits。
**gain_evidence 双跑（可选：只在预算剩余 ≥40%，即已用 ≤28 请求且 ≤540 秒时执行）**：

```sh
"$PY" -B "$S/scripts/gain_evidence.py" --result "$OUT/result.json" --source "$W/extracted" --baseline --write
"$PY" -B "$S/scripts/gain_evidence.py" --result "$OUT/result.json" --source "$W/extracted" --write
```

不做时 registry_evidence 写 `status:"pending"`+note「预算优先」，不扣交付完整度。
装配终装（一行；失败就手写）：

```sh
"$PY" -B "$S/scripts/sc_check.py" assemble --case /input/case.json --work "$W" \
  --output "$OUT" --spec "$W/spec.json"
```

result.json：case_id、status（由 checks 决定）、artifacts（相对 /app/output 真实清单）、sources（材料+sha256）、checks、uncertainty、data_map、change_records、verification；**FORMULA-83 六要素整份内嵌（source_table/machine_checks/numeric_unbacked/gates/reproducibility/registry_evidence）**；output_contract 全部必填字段在根镜像，填不出写 `missing_information` 并进 limits。
**降级链**：assemble 失败 → 对照 contract.json 手写 result.json；六要素块从 checks.json/reproducibility.json/ingest.json 原样粘入（不许重写数字）；artifacts 用 `ls` 核对真实存在。

## Validation（7 条，交付前逐条过；每条在 result.json.gates 落四态闸门，口径见 docs/CHECKLIST.md）

1. result.json 根含 case_id/status 与 output_contract 全部必填字段（镜像），无静默空值（可 `missing_information`+limits）。
2. 每个图元 value == 脚本重读源表的单元格值；聚合 == 重算 mean/median；n == 行数；图→表四元组全 match=true。
3. SVG 几何 == 重算值经记录的 data→device 变换（柱顶/误差端点/箱四分位/点位）。
4. 图元 glyph id 唯一且带 data-cell；图例与系列双向一致；误差含义可见；显著性带来源；样本量可见。
5. 轴标签含单位与量级、无数据点被裁切；quote 与实体名逐字回材料；无 U+FFFD/□。
6. 可编辑 SVG（文字 `<text>`）+ PNG（宽×dpi、不透明 sRGB、非空白）+ PDF（页尺寸、文本层未转曲）真实存在。
7. status 与 checks 一致；未完成项全部进 limits；中间产物（contract/ingest/spec/plan/visual/change_log）落盘；numeric_unbacked 为空或逐条已登记；reproducibility 有同参数复跑哈希结论；**数据图表规范卡 6 条与图表三步自查已过（visual.json 记录）**。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 材料/表缺失或读不出 | status=failed/partial + limits 指明缺什么；gate 记 not_found/unreadable；不画无源图 |
| 列名对不上 | 看 ingest 表 profile 改 spec 列名；禁止猜列 |
| 缺值/非数值 | 图元跳过并记 uncertainty；不补 0 |
| quote 在材料中找不到 | 回材料改正 quote 原文，改不了就删该断言 |
| 无 CJK 字体 | render 带回退链；仍失败换英文标签或记告警，不提交豆腐块 PNG |
| SVG→PNG/PDF 无转换器 | 如实记 figure.export.json + limits；SVG 仍是交付件 |
| sc_edit op 未命中 | 输出 rejected+match=false（退出码仍 0，目标文件未写）；改 before 重跑，不猜目标 |
| verify fail | 看 summary.failed（不看退出码，恒 0）读 detail 修 spec/quote 重跑（≤3 轮），每轮记 change_log |
| numeric_unbacked 非空 | 数字来自 spec 文字→补 spec 标签；来自材料→补材料 quote；真没有来源→删该文字或登记 limits |
| machine_checks 有 match=false 或 gate 非 enforced | 逐个消解：enforced 修到 match=true；skipped_not_provided 补输入或确认不适用并写 note；not_found 补文件；unreadable 修编码 |
| reproducibility conclusion≠identical | 检查 spec/数据是否在同一次运行中被改；重跑 --repro；仍不一致登记 limits |
| **任何脚本崩溃** | 按该步降级链手工继续；工具失败不阻塞交付（退出码仍 0） |
| 目检发现错位/遮挡 | 改 ylim/布局/字号重绘；不动数据映射 |
| 请求≥48 或运行≥700 秒 | **硬熔断**：立即收尾填 result.json（六要素缺的写 pending/unknown+limits），交 partial 不放弃 |

## Budget（严格遵守）

- 每案例模型请求目标 **≤10 次**：读题 1、骨架+spec 2、目检 1、收尾 1–2；其余（ingest/render/verify/编辑/导出）全脚本，脚本请求不算模型请求。
- **硬熔断 48 次请求 / 700 秒**：触顶立即转第 6 步收尾；六要素缺的写 pending/unknown 并进 limits，交 partial 不放弃。
- 900 秒内先落骨架 result.json（第 2 步），之后每步增量回写，再逐级升级为完整交付。
- gain_evidence 双跑只在预算剩余 ≥40% 时执行（第 6 步），不做不扣交付完整度。

## 输入 / 输出约定

- 输入：`/input/case.json`、`/input/task.md` 与材料（CSV/TSV/XLSX/PDF/SVG）。
- 工作区 `/app/work/sc/`：contract.json、ingest.json、spec.json、plan.json、visual.json、change_log.jsonl、提取文本与页图。
- 输出 `/app/output/`：result.json（六要素内嵌）+ figure.svg/png/pdf + figure.map.json + figure.render.json + reproducibility.json + checks.json（+ edit-record.json / figure.export.json）。
- 脚本在 `$S/scripts/`：sc_chart.py（ingest/skeleton/render/export-svg）、sc_check.py（verify/--exports-only/assemble）、sc_edit.py、gain_evidence.py，全部可选、退出码恒 0；格式见 docs/SCHEMA.md、docs/USAGE.md；机检/四态细则 docs/CHECKLIST.md；数据图表规范卡 docs/CHART_CARD.md；最小示例 example/README.md（合成数据，示例非正式案例答案）。
