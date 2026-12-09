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

"$PY" -B scripts/sc_render.py render --spec example/example_spec.json --out "$OUT"
"$PY" -B scripts/sc_verify.py --spec example/example_spec.json --out "$OUT" \
      --report "$OUT/checks.json"
"$PY" -B scripts/sc_result.py --case example/example_case.json --work "$W" --output "$OUT"
```

预期（本机实测）：

- 产出 `figure.svg`、`figure.png`（8.8×3.3 英寸 @300dpi=2640×990px）、
  `figure.pdf`（8.8×3.3 英寸）、`figure.map.json`（7 个 marks）、
  `figure.render.json`、`checks.json`、`result.json`。
- `figure.map.json` 中 `bar-a-s0-c1`（Coated/Wet）的 value=6.4，源定位
  `example_statistics.csv!C4`，误差 ±0.5 → 误差区间 5.9–6.9 mV；
  `box-b-c0` 的 n=10，Q1/中位/Q3/须端由 10 行原始观测重算。
- `checks.json` 全部 pass（0 fail），result.json status=complete。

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
"$PY" -B scripts/sc_render.py export-svg "$OUT/figure_edited.svg" --out "$OUT" --dpi 150
# 编辑件导出级自检（编辑分支专用，不要求源表/数值重算）
"$PY" -B scripts/sc_verify.py --exports-only --out "$OUT" --svg-name figure_edited \
      --expect-labels "Reference (control)" --report "$OUT/checks_edit.json"
```

预期：edit-record.json 的 status=applied、structural_diffs_outside_edits=[]；
原 SVG 未被动；预览导出件与所用转换器记录在 figure.export.json；
`checks_edit.json` 0 fail。
