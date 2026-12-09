# 最小调用示例

**说明：本目录全部输入与输出均为示例（合成示例材料 + 演示性 IR），不是任何
正式案例的输入或答案。** 展示 Skill 完整调用链，供他人独立复现。SKILL.md 的
主路径是「模型直出 IR/SVG/result.json」；本目录演示的是脚本加速器路径
（render.py + verify.py），两条路径共用同一 IR schema。

## 调用方式

```bash
# 图形摘要（示例，Q/M/R/C 四面板）
python3 scripts/render.py \
  --ir example/example_gabstract_ir.json \
  --out-dir /tmp/example_gabstract_out/ \
  --title "图1 Fe-N-C 单原子催化剂电催化 CO2 还原图形摘要（示例）"

python3 scripts/verify.py \
  --ir example/example_gabstract_ir.json \
  --sources example/ \
  --artifacts /tmp/example_gabstract_out/

# 结果面板数据图（示例，数值来自示例数据表，柱长编码+误差棒）
python3 scripts/render.py \
  --ir example/example_chart_ir.json \
  --out-dir /tmp/example_chart_out/ \
  --title "图2 结果面板：不同温度下两种催化剂的转化率（示例）"

python3 scripts/verify.py \
  --ir example/example_chart_ir.json \
  --sources example/ \
  --artifacts /tmp/example_chart_out/
```

## 示意输出（每例各三件）

| 示例 | 可编辑源文件 | 预览 | 矢量导出 |
|---|---|---|---|
| 图形摘要 | `/tmp/example_gabstract_out/diagram.svg`（分层 + metadata IR，四面板） | `diagram.png` | `diagram.pdf` |
| 数据图 | `/tmp/example_chart_out/diagram.svg`（layer-chart-* + metadata IR） | `diagram.png` | `diagram.pdf` |

外加 `render_report.json`（渲染记录）与 `verify_report.json/.md`（自检结论，
两例均应全部 PASS，G01 面板角色检查对图形摘要例生效）。同一 IR 重跑
`render.py` 输出确定一致，可直接复核。
