# 最小调用示例（示例，非正式案例答案）

本目录数据为**合成传感器读数**，仅用于演示接口与完整流程；正式案例在评测
运行时另行提供，本示例不代表任何正式答案。

- `example_case.json`：output_contract 示例（required 六字段）。
- `example_statistics.csv`：汇总表（均值±SD、n）。
- `example_observations.csv`：原始观测（每条一行）。
- `example_spec.json`：双面板 spec——A 面板分组柱图（均值±SD，图例、误差
  说明），B 面板箱线图（Tukey 1.5 IQR、叠加观测、合并口径写进 note）。

从 Skill 根目录执行（Linux/macOS 示例，Windows 用 python 同理）：

```sh
S=$(pwd); PY=python3; W=/tmp/sc_example; OUT=/tmp/sc_example_out
mkdir -p "$W" "$OUT"
cp example/*.csv "$W/"

"$PY" -B scripts/sc_chart.py ingest --case example/example_case.json \
      --task example/example_case.json --work "$W" --result-out "$OUT/result.json"
"$PY" -B scripts/sc_chart.py render --spec example/example_spec.json \
      --out "$OUT" --repro --result-update "$OUT/result.json"
"$PY" -B scripts/sc_check.py verify --spec example/example_spec.json --out "$OUT" \
      --report "$OUT/checks.json" --embed-result "$OUT/result.json"
"$PY" -B scripts/gain_evidence.py --result "$OUT/result.json" \
      --source "$W" --baseline --write
"$PY" -B scripts/gain_evidence.py --result "$OUT/result.json" \
      --source "$W" --write
"$PY" -B scripts/sc_check.py assemble --case example/example_case.json \
      --work "$W" --output "$OUT" --spec example/example_spec.json
```

预期（本机实测 D:\anaconda3，Python 3.12.4 / numpy 1.26.4 / matplotlib 3.8.4；
所有脚本退出码恒 0，成败看打印 JSON）：

- 产出 `figure.svg`、`figure.png`（8.8×3.3 英寸 @300dpi=2640×990px）、
  `figure.pdf`（8.8×3.3 英寸）、`figure.map.json`（7 个 marks）、
  `figure.render.json`（含真实 xticks/yticks）、`reproducibility.json`、
  `checks.json`、`result.json`。
- `figure.map.json` 中 `bar-a-s0-c1`（Coated/Wet）的 value=6.4，源定位
  `example_statistics.csv!C4`，误差 ±0.5 → 误差区间 5.9–6.9 mV；
  `box-b-c0` 的 n=10，Q1/中位/Q3/须端由 10 行原始观测重算。
- `checks.json` 全部 pass（summary.failed=0）：81 条检查全部
  {item,template_value,applied,match} 四元组；闸门四态 gate_counts 含
  enforced 与 skipped_not_provided（显著性/CJK/entity 无输入即登记
  skipped，不静默跳过）；双向印证（glyph->cell 与 cell->glyph）全 match；
  source_table 嵌入副本与实读文件逐字一致；numeric_unbacked 为空；
  **数据图表规范卡 6 条机检可见**（chart-card series ≤8 / y 轴单位 /
  图例双向 均为 pass，advisory 不给 fail）。
- `reproducibility.json` conclusion=identical：SVG/PNG/PDF 同参数复跑
  SHA-256 一致（PNG 逐字节；SVG/PDF 剔除时间戳与随机 id 后逐字节），
  随机种子 83。
- `registry_evidence`：baseline_run（不做嵌入/回证的路径需人工核对 340 项）
  vs skill_run（实测 0 项），baseline_comparison.reduction=340。
- `result.json` status=complete，六要素整份内嵌（source_table 含 44 行×3 列
  观测表全量 + 4 行汇总表全量 + panel 分记视图）。

**负例验证（本机实测，FORMULA-83 防线有效）**：

1. 往 SVG 塞入 `9.99` 文本 → verify 的 numeric_unbacked 登记 `9.99`
   （match=false），summary.failed 冒泡，退出码仍 0。
2. 删数据文件 → 相关检查 gate=not_found；把二进制当 .xlsx → gate=unreadable。
3. 篡改 result.json 里嵌入的 source_table 单元格（5.2→9.9）→ 「嵌入副本 vs
   实读文件」检查抓出 mismatch（summary.failed=1）。
4. 篡改 figure.map.json 的 glyph 值（6.4→99.9）→ 图→表 glyph->cell 检查
   match=false。
5. sc_edit op 未命中 → 输出 rejected=True+match=false、退出码 0、目标文件未写。

保留式编辑示例（对刚生成的 SVG 改色与改图例文字）：

```sh
cat > "$W/ops.json" <<'EOF'
[
  {"id": "bar-a-s0-c0", "attribute": "fill", "before": "#176888",
   "after": "#aa0000", "source": "示例：重着色"},
  {"id": "legend-a-s0", "attribute": "text", "before": "Reference",
   "after": "Reference (control)", "source": "示例：改名"}
]
EOF
"$PY" -B scripts/sc_edit.py apply --in "$OUT/figure.svg" --ops "$W/ops.json" \
      --out "$OUT/figure_edited.svg" --ledger "$OUT/edit-record.json"
"$PY" -B scripts/sc_chart.py export-svg "$OUT/figure_edited.svg" --out "$OUT" --dpi 150
# 编辑件导出级自检（编辑分支专用，不要求源表/数值重算）
"$PY" -B scripts/sc_check.py verify --exports-only --out "$OUT" --svg-name figure_edited \
      --expect-labels "Reference (control)" --report "$OUT/checks_edit.json"
```

预期：edit-record.json 的 status=applied、structural_diffs_outside_edits=[]；
原 SVG 未被动；预览导出件与所用转换器记录在 figure.export.json；
`checks_edit.json` 0 fail。**Windows/无转换器环境**：export-svg 探测不到
inkscape/rsvg-convert/soffice/cairosvg 时如实记入 figure.export.json，此时
`--exports-only` 加 `--allow-missing-previews`（缺失 PNG/PDF 降 warn，SVG 仍必查）：
```sh
"$PY" -B scripts/sc_check.py verify --exports-only --out "$OUT" --svg-name figure_edited \
      --expect-labels "Reference (control)" --allow-missing-previews \
      --report "$OUT/checks_edit.json"
```
本机实测该命令 `summary.failed=0`（预览缺失降 warn）。
