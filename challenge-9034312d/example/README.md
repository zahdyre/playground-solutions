# 最小调用示例

**说明：本目录全部输入与输出均为示例（合成示例材料 + 演示性 IR），不是任何
正式案例的输入或答案。** 展示 Skill 完整调用链，供他人独立复现。SKILL.md 的
主路径是「模型直出 IR/SVG/result.json」；本目录演示的是脚本加速器路径
（render.py + svg_verify.py + verify.py + gain_evidence.py），两条路径共用
同一 IR schema。

## 文件

| 文件 | 内容 |
|---|---|
| `example_apparatus.md` / `example_apparatus_ir.json` / `example_apparatus_content_map.json` | 装置图示例：15 实体、14 连接、逐元素 ≤30 字 content_map |
| `example_flow.md` / `example_flow_ir.json` / `example_flow_content_map.json` | 流程图示例：8 步骤、并行支路 + 循环回流、逐元素 content_map |
| `example_chart.md` / `example_chart_ir.json` / `example_chart_content_map.json` | 数据图示例：两组真实数值序列、逐系列 content_map |

## 调用方式

```bash
# 装置图（示例）
python3 scripts/render.py \
  --ir example/example_apparatus_ir.json \
  --out-dir /tmp/example_apparatus_out/ \
  --title "图1 多孔配位聚合物合成装置示意图（示例）"
python3 scripts/svg_verify.py /tmp/example_apparatus_out/diagram.svg \
  --map example/example_apparatus_content_map.json \
  --out /tmp/example_apparatus_out/svg_verify_report.json
python3 scripts/verify.py \
  --ir example/example_apparatus_ir.json \
  --sources example/ \
  --artifacts /tmp/example_apparatus_out/

# 流程图（示例，含并行支路与循环回流）
python3 scripts/render.py \
  --ir example/example_flow_ir.json \
  --out-dir /tmp/example_flow_out/ \
  --title "图2 溶剂热合成工艺流程（示例）"
python3 scripts/svg_verify.py /tmp/example_flow_out/diagram.svg \
  --map example/example_flow_content_map.json \
  --out /tmp/example_flow_out/svg_verify_report.json
python3 scripts/verify.py \
  --ir example/example_flow_ir.json \
  --sources example/ \
  --artifacts /tmp/example_flow_out/

# 数据图（示例，数值来自示例数据表）
python3 scripts/render.py \
  --ir example/example_chart_ir.json \
  --out-dir /tmp/example_chart_out/ \
  --title "图3 不同温度下两种催化剂的转化率（示例）"
python3 scripts/svg_verify.py /tmp/example_chart_out/diagram.svg \
  --map example/example_chart_content_map.json \
  --out /tmp/example_chart_out/svg_verify_report.json
python3 scripts/verify.py \
  --ir example/example_chart_ir.json \
  --sources example/ \
  --artifacts /tmp/example_chart_out/
```

## 示意输出（每例各三件）

| 示例 | 可编辑源文件 | 预览 | 矢量导出 |
|---|---|---|---|
| 装置图 | `/tmp/example_apparatus_out/diagram.svg`（分层 + 语义 id + metadata IR） | `diagram.png` | `diagram.pdf` |
| 流程图 | `/tmp/example_flow_out/diagram.svg` | `diagram.png` | `diagram.pdf` |
| 数据图 | `/tmp/example_chart_out/diagram.svg` | `diagram.png` | `diagram.pdf` |

外加 `render_report.json`（渲染记录含 sha256）、`outputs_manifest.json`
（路径/尺寸/sha256）、`verify_report.json/.md`（四态自检结论 + 数字回证）与
`svg_verify` 机检报告（三元组），三例均应全部 PASS。同一 IR 重跑 `render.py`
输出确定一致，可直接复核。
