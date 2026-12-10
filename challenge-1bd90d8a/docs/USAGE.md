# USAGE — 使用与异常处理说明

## 依赖与版本

- 运行依赖：Python 3.8+、numpy、matplotlib（≥3.5）。`openpyxl` 仅在材料含
  .xlsx/.xlsm 时需要（缺失时脚本报错并提示 `python3 -m pip install openpyxl`）。
- 可选工具（缺失自动降级并如实记录）：pdftotext/pdftoppm（PDF 提取与文本层
  检查）、inkscape / rsvg-convert / soffice / cairosvg（编辑件 SVG→PDF/PNG
  预览）、pdffonts（PDF 字体检查）。评测容器已含 scientific-python、
  pdf-text-tool、pdf-render-tool、office-renderer、font-discovery。
- 中文字体：自动从 Noto Sans CJK SC / Noto Sans SC / 微软雅黑 / 文泉驿等
  可用字体中选择；选不到时记录告警（SKILL.md 第 4 步降级链：换英文标签或
  记 limits），不静默出豆腐块。

## 完整调用流程（SKILL.md 6 步；脚本全部可选，4 个脚本退出码恒 0）

```sh
S=/skills/weekly-skill; PY=python3; W=/app/work/sc; OUT=/app/output
# 1 读契约：模型直出 $W/contract.json（output_contract 逐字段）
# 2 写骨架：模型直出 $W/result.json（status=partial，六要素占位）
# 3 源表提取（可选加速器；失败则模型手工盘点；自动把源表全量嵌入 result.json.source_table）
"$PY" -B "$S/scripts/sc_chart.py" ingest --case /input/case.json --task /input/task.md \
      --work "$W" --result-out "$OUT/result.json" --auto-spec "$W/auto_spec.json"
# 4 制图：模型把 auto_spec 精修为 "$W/spec.json"（只写列名，无数值），然后一行出图
"$PY" -B "$S/scripts/sc_chart.py" render --spec "$W/spec.json" --out "$OUT" \
      --repro --result-update "$OUT/result.json"
# 5 自检（可选加速器；--embed-result 把机检四元组/闸门四态/numeric_unbacked 增量写盘）
"$PY" -B "$S/scripts/sc_check.py" verify --spec "$W/spec.json" --out "$OUT" \
      --materials "$W/extracted" --plan "$W/plan.json" --report "$OUT/checks.json" \
      --embed-result "$OUT/result.json"
# 失败→看 summary.failed 修 spec/quote 重跑（退出码恒 0，不看退出码）；通过→目检 PNG 写 visual.json
# 6 交付：gain_evidence 双跑只在预算剩余 ≥40% 时执行（基线 vs Skill → registry_evidence）
"$PY" -B "$S/scripts/gain_evidence.py" --result "$OUT/result.json" \
      --source "$W/extracted" --baseline --write
"$PY" -B "$S/scripts/gain_evidence.py" --result "$OUT/result.json" \
      --source "$W/extracted" --write
# 6b 装配（可选加速器；失败则对照 contract.json 手写；六要素整份内嵌）
"$PY" -B "$S/scripts/sc_check.py" assemble --case /input/case.json --work "$W" \
      --output "$OUT" --spec "$W/spec.json"
```

## 退出码约定（FORMULA-83）

**所有脚本退出码恒 0**。成败看打印 JSON 与落盘文件：verify 看
`checks.json.summary.failed`（或打印里的 `"failed"` 字段）；render 看是否产出
figure.svg；编辑看 `edit-record.json.status` 与 `"rejected"`；装配看
`result.json.status`。这样 harness 不会因脚本非零退出码中断整个案例。

## 降级链总则（脚本崩溃不阻塞交付）

| 步骤 | 脚本失败时的降级 |
|---|---|
| 读契约 | 本来就是模型直出 contract.json |
| 写骨架 | 本来就是模型直出 result.json（六要素占位） |
| 源表提取 | `ls -R /input` + 读文本文件，手写 source_table（首/中/尾抽样） |
| spec | 模型直写 spec.json（auto_spec 只是草稿） |
| 出图 | `python -c` 读表打印列值 → 最小 matplotlib 脚本或手写 SVG（数值仍来自脚本读表；图元仍写 data-cell） |
| 编辑 | 重读原 SVG 找真实 before → 改 ops 重跑；改不动记 limits，不得截图重制 |
| 自检 | 按 CHECKLIST.md 的 V1–V7 人工核对，手写 checks.json（含 summary.failed） |
| 装配 | 对照 contract.json 手写 result.json，artifacts 用 ls 核对 |

## 各脚本单条用法

- `sc_chart.py ingest --case C --task T --work W --result-out R [--auto-spec A]
  [--input-dir DIR]`：清单+表 profile+PDF 提取+工具探测+**source_table 全量
  嵌入**+骨架 result.json。
- `sc_chart.py skeleton --out spec.json`：spec 骨架模板。
- `sc_chart.py render --spec S --out DIR [--repro] [--result-update R]`：
  出 figure.svg/png/pdf + map/render +（--repro）reproducibility.json 复跑
  哈希；（--result-update）把 stage/reproducibility 增量写回 result.json。
- `sc_chart.py export-svg SVG --out DIR [--dpi N]`：任意 SVG（编辑件）→
  PDF/PNG，探测转换器并写 figure.export.json。
- `sc_check.py verify --spec S --out DIR [--materials M] [--plan P] [--report R]
  [--embed-result R]`：独立自检（重算+几何+六类标注+导出+**机检四元组/
  闸门四态/双向印证/数字逐字回证/图表规范卡**）；`--embed-result`
  （=--result-update）把整份 machine_checks 报告内嵌进 result.json。exit 恒 0，
  成败看 summary.failed；`--exports-only [--expect-labels L ...]
  [--svg-name NAME] [--allow-missing-previews] [--materials M]`：编辑分支导出级
  检查（默认查 figure.svg/png/pdf；--svg-name figure_edited 查 figure_edited.*，
  不要求 map/render/源表）；--allow-missing-previews 仅在确认环境无 SVG 转换器
  时使用（缺失预览降 warn，SVG 本身仍必查）；--materials 给定时对编辑件内
  数字做材料逐字回证，不给则登记 skipped_not_provided。
- `sc_check.py assemble --case C --work W --output DIR [--spec S]
  [--status-override X]`：装配 result.json（六要素整份内嵌，保留
  registry_evidence）。
- `sc_edit.py apply --in A.svg --ops ops.json --out B.svg --ledger L.json`：
  保源编辑（未命中→rejected+match=false，退出码仍 0，目标文件未写）；
  `sc_edit.py check --in X.svg`：id 唯一性/文本元素统计。
- `gain_evidence.py --result R --source M [--baseline] [--write]`：基线
  （--baseline）与 Skill 双跑对照，--write 写入 result.json.registry_evidence。

## 适用范围

- 适用：有真实数值来源的柱/折线/散点/箱线/热图/多面板组合图；从论文文本+
  图注提取实体关系画机制/流程示意图（每个节点/边带原文定位与逐字 quote）；
  既有 SVG 的明确范围编辑（改色/改字/改属性），保留未涉及内容。
- 不适用（会如实拒绝或降级）：无数据源的数字「回忆」、从位图曲线目测取点
  （无数值来源时标 `missing_information`，不补造）、饼图/双 Y 轴（改 bar 或
  拆面板）、显著性检验本身（只照抄材料已给的结论与标记）。

## 失败与限制的诚实报告

- 每个未完成项、材料缺失、转换器缺失、字体回退、无法核对的 quote 都进入
  result.json 的 `uncertainty`/`limits`；status 由 checks 决定：
  `complete`（0 fail 且交付件齐）/ `partial`（有图有 fail 或部分交付）/
  `failed`（无图）。环境敏感项（如 pdftotext 文本层提取差异）在 verify 中
  记为 warn（计入 uncertainty，不把案例卡成 partial）。
- 多案例场景：每个 case_id 独立走一轮流程，`/app/output/result.json` 按
  output_contract 装配；如需多案例汇总，在 result.json 的 `cases` 字段列出
  每个 case_id 的 status 与产物清单。

## 自查方法（他人可独立复跑）

1. 用与案例完全相同的输入文件与 spec.json 重跑 render，比较 figure.map.json
   与 figure.svg 的 sha256 是否一致（确定性渲染）。
2. 重跑 verify：所有 pass 项可复现；fail 项带具体 glyph 与期望/实际值。
3. 打开 figure.svg 文本，任选一个图元按 data-cell 回到源表单元格核对数字。
4. 编辑案例：重跑 sc_edit 同一 ops，edit-record.json 的 before/after 与
   两端 sha256 可复现；`--exports-only` 复核编辑件与导出件。
