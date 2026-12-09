# 示例 2：真实数据图表（示例，非正式案例答案）

- 输入材料：`example/sources.md`（合成示例材料，材料 2 数据表 T1）。
- 任务：把数据表 T1 的两基因 mRNA 表达量画成柱状图，数值只来自数据表；
  无误差列不画误差棒；柱长编码在 legend 中说明。
- 产出：`example_chart_ir.json`。

```bash
python3 scripts/render.py --ir example/example_chart_ir.json --out-dir /tmp/ex2 --title "图2 示例数据图"
python3 scripts/verify.py --ir example/example_chart_ir.json --sources example --artifacts /tmp/ex2
```
