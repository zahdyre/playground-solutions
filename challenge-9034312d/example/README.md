# 最小调用示例

**说明：本目录全部输入与输出均为示例（合成示例材料 + 演示性 IR），不是任何
正式案例的输入或答案。** 展示 Skill 完整调用链，供他人独立复现。SKILL.md 的
主路径是「模型直出 IR/SVG/result.json」；本目录演示的是脚本加速器路径
（render.py + verify.py），两条路径共用同一 IR schema。

## 调用方式

```bash
# 装置图（示例）
python3 scripts/render.py \
  --ir example/example_apparatus_ir.json \
  --out-dir /tmp/example_apparatus_out/ \
  --title "图1 多孔配位聚合物合成装置示意图（示例）"

python3 scripts/verify.py \
  --ir example/example_apparatus_ir.json \
  --sources example/ \
  --artifacts /tmp/example_apparatus_out/

# 流程图（示例，含并行支路与循环回流）
python3 scripts/render.py \
  --ir example/example_flow_ir.json \
  --out-dir /tmp/example_flow_out/ \
  --title "图2 溶剂热合成工艺流程（示例）"

python3 scripts/verify.py \
  --ir example/example_flow_ir.json \
  --sources example/ \
  --artifacts /tmp/example_flow_out/

# 数据图（示例，数值来自示例数据表）
python3 scripts/render.py \
  --ir example/example_chart_ir.json \
  --out-dir /tmp/example_chart_out/ \
  --title "图3 不同温度下两种催化剂的转化率（示例）"

python3 scripts/verify.py \
  --ir example/example_chart_ir.json \
  --sources example/ \
  --artifacts /tmp/example_chart_out/
```

## 示意输出（每例各三件）

| 示例 | 可编辑源文件 | 预览 | 矢量导出 |
|---|---|---|---|
| 装置图 | `/tmp/example_apparatus_out/diagram.svg`（分层 + metadata IR） | `diagram.png` | `diagram.pdf` |
| 流程图 | `/tmp/example_flow_out/diagram.svg` | `diagram.png` | `diagram.pdf` |
| 数据图 | `/tmp/example_chart_out/diagram.svg` | `diagram.png` | `diagram.pdf` |

外加 `render_report.json`（渲染记录）与 `verify_report.json/.md`（自检结论，
三例均应全部 PASS）。同一 IR 重跑 `render.py` 输出确定一致，可直接复核。
