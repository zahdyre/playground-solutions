# 最小调用示例

**说明：本目录全部输入与输出均为示例（合成示例材料 + 演示性 IR），不是任何
正式案例的输入或答案。** 展示 Skill 完整调用链，供他人独立复现。SKILL.md 的
主路径是「模型直出 IR/SVG/result.json」；本目录演示的是脚本加速器路径
（render.py + verify.py），两条路径共用同一 IR schema。

## 调用方式

```bash
# 1. 图形摘要（示例，Q/M/R/C 四面板，要点带证据强度四档 + data-zone 四分区）
python3 scripts/render.py \
  --ir example/example_gabstract_ir.json \
  --out-dir /tmp/example_gabstract_out/ \
  --title "图1 Fe-N-C 单原子催化剂电催化 CO2 还原图形摘要（示例）"

python3 scripts/verify.py \
  --ir example/example_gabstract_ir.json \
  --sources example/ \
  --artifacts /tmp/example_gabstract_out/

python3 scripts/svg_audit.py /tmp/example_gabstract_out/diagram.svg \
  --canvas 210x280 --zones question,methods,results,conclusion \
  --out /tmp/example_gabstract_out/svg_audit.json
# 期望：verify 0 fail；AUDIT fail=0（七项三元组+gate：panel_zones 机检
#       每个面板要点落在对应 data-zone 分区）；退出码 0

# 2. 结果面板数据图（示例，数值来自示例数据表，柱长编码+误差棒）
python3 scripts/render.py \
  --ir example/example_chart_ir.json \
  --out-dir /tmp/example_chart_out/ \
  --title "图2 结果面板：不同温度下两种催化剂的转化率（示例）"

python3 scripts/verify.py \
  --ir example/example_chart_ir.json \
  --sources example/ \
  --artifacts /tmp/example_chart_out/

python3 scripts/svg_audit.py /tmp/example_chart_out/diagram.svg \
  --canvas 210x280 --out /tmp/example_chart_out/svg_audit.json
# 期望：verify 0 fail；AUDIT fail=0（panel_zones 登记 skipped_not_provided +
#       gate_note「非 Q/M/R/C 面板图」，绝不冒充已核对）

# 3. 来源保留式重绘（示例，redraw_inventory 原图元素清单 + RI1-RI4 机械复核）
python3 scripts/render.py \
  --ir example/example_redraw_ir.json \
  --out-dir /tmp/example_redraw_out/ \
  --title "图3 细胞信号通路图：来源保留式重绘（示例）"

python3 scripts/verify.py \
  --ir example/example_redraw_ir.json \
  --sources example/ \
  --artifacts /tmp/example_redraw_out/

python3 scripts/svg_audit.py /tmp/example_redraw_out/diagram.svg \
  --canvas 210x280 --out /tmp/example_redraw_out/svg_audit.json
# 期望：verify 0 fail（RI1-RI4 全 PASS）；AUDIT fail=0；退出码 0
```

## 增益双跑（以案例实际 result.json 运行，两套指标写回本体）

```bash
python3 scripts/result_init.py --case /input/case.json --out /tmp/result.json
python3 scripts/gain_evidence.py --result /tmp/result.json --source <材料目录> --baseline
python3 scripts/gain_evidence.py --result /tmp/result.json --source <材料目录> --write
# registry_evidence: baseline（不登记证据的路径需人工核对条数）vs skill
# （登记覆盖率/证据逐字回证率/数字回证率/方向核对/需人工核对条数）+ reduction；
# numeric_unbacked: 图面数字未逐字命中其 quote 的清单（须为空或已登记）。

## 示意输出（每例各三件）

| 示例 | 可编辑源文件 | 预览 | 矢量导出 |
|---|---|---|---|
| 图形摘要 | `/tmp/example_gabstract_out/diagram.svg`（分层 + metadata IR，四面板） | `diagram.png` | `diagram.pdf` |
| 数据图 | `/tmp/example_chart_out/diagram.svg`（layer-chart-* + metadata IR） | `diagram.png` | `diagram.pdf` |
| 来源保留式重绘 | `/tmp/example_redraw_out/diagram.svg`（分层 + metadata IR，按 redraw_inventory 的显式 row/col 布图） | `diagram.png` | `diagram.pdf` |

外加 `render_report.json`（渲染记录）、`verify_report.json/.md`（自检结论，每条
带 gate 四态；三例均应 0 fail：例 1 生效 G01-G05 面板/叙事配方/强度检查；例 3
生效 RI1-RI4 重绘清单机械检查）与 `svg_audit.json`（七项机检三元组；例 1 另
生效 panel_zones 要点落区机检）。同一 IR 重跑 `render.py` 输出确定一致，可直接
复核。
