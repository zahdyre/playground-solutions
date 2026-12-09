# USAGE — 使用与异常处理说明

## 依赖与版本

- 运行依赖：Python 3.8+、numpy、matplotlib（≥3.5）。`openpyxl` 仅在材料含
  .xlsx/.xlsm 时需要（缺失时脚本报错并提示 `python3 -m pip install openpyxl`）。
- 可选工具（缺失自动降级并如实记录）：pdftotext/pdftoppm（PDF 提取）、
  inkscape / rsvg-convert / LibreOffice / cairosvg（SVG→PDF/PNG 预览）、
  pdffonts（PDF 字体检查）。评测容器已含 scientific-python、pdf-text-tool、
  pdf-render-tool、office-renderer、font-discovery。
- 中文字体：自动从 Noto Sans CJK SC / Noto Sans SC / 微软雅黑 / 文泉驿等
  可用字体中选择；选不到时记录告警，不静默出豆腐块。

## 完整调用流程（详见 SKILL.md）

```sh
S=/skills/weekly-skill; PY=python3; W=/app/work/sc; OUT=/app/output
"$PY" -B "$S/scripts/sc_ingest.py" --case /input/case.json --task /input/task.md \
      --work "$W" --result-out "$OUT/result.json" --auto-spec "$W/auto_spec.json"
# （模型）从 auto_spec 精修为 "$W/spec.json"
"$PY" -B "$S/scripts/sc_render.py" render --spec "$W/spec.json" --out "$OUT"
"$PY" -B "$S/scripts/sc_verify.py" --spec "$W/spec.json" --out "$OUT" \
      --materials "$W/extracted" --plan "$W/plan.json" --report "$OUT/checks.json"
# 失败→修 spec/quote 重跑；通过→目检 PNG，然后：
"$PY" -B "$S/scripts/sc_result.py" --case /input/case.json --work "$W" --output "$OUT"
```

## 各脚本单条用法

- `sc_ingest.py --case C --task T --work W --result-out R [--auto-spec A]
  [--input-dir DIR]`：清单+表 profile+PDF 提取+工具探测+骨架 result.json。
- `sc_render.py skeleton --out spec.json`：spec 骨架。
- `sc_render.py render --spec S --out DIR`：出 figure.svg/png/pdf + map/render。
- `sc_render.py export-svg SVG --out DIR [--dpi N]`：任意 SVG（编辑件）→
  PDF/PNG，探测转换器并写 figure.export.json。
- `sc_verify.py --spec S --out DIR [--materials M] [--plan P] [--report R]`：
  独立自检，exit 0=无 fail。
- `sc_edit.py apply --in A.svg --ops ops.json --out B.svg --ledger L.json`：
  保源编辑；`sc_edit.py check --in X.svg`：id 唯一性/文本元素统计。
- `sc_result.py --case C --work W --output DIR`：装配 result.json。

## 适用范围

- 适用：有真实数值来源的柱/折线/散点/箱线/热图/多面板组合图；从论文文本+
  图注提取实体关系画机制/流程示意图（每个节点/边带原文定位与逐字 quote）；
  既有 SVG 的明确范围编辑（改色/改字/改属性），保留未涉及内容。
- 不适用（会如实拒绝或降级）：无数据源的数字“回忆”、从位图曲线目测取点
  （无数值来源时标 `missing_information`，不补造）、饼图/双 Y 轴（改 bar 或
  拆面板）、显著性检验本身（只照抄材料已给的结论与标记）。

## 失败与限制的诚实报告

- 每个未完成项、材料缺失、转换器缺失、字体回退、无法核对的 quote 都进入
  result.json 的 `uncertainty`/`limits`；status 由 checks 决定：
  `complete`（0 fail 且交付件齐）/ `partial`（有图有 fail 或部分交付）/
  `failed`（无图）。不存在“看起来完成了”但 checks 没跑的状态。
- 多案例场景：每个 case_id 独立走一轮流程，`/app/output/result.json` 按
  output_contract 装配；如需多案例汇总，在 result.json 的 `cases` 字段列出
  每个 case_id 的 status 与产物清单。

## 自查方法（他人可独立复跑）

1. 用与案例完全相同的输入文件与 spec.json 重跑 render，比较 figure.map.json
   与 figure.svg 的 sha256 是否一致（确定性渲染）。
2. 重跑 verify：所有 pass 项可复现；fail 项带具体 glyph 与期望/实际值。
3. 打开 figure.svg 文本，任选一个图元按 data-cell 回到源表单元格核对数字。
