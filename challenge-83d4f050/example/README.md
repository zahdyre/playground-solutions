# 最小调用示例（三组；均为「示例，非正式案例答案」）

三组示例共用合成示例材料 `example/sources.md`（材料 1 通路描述、材料 2 数据表
T1、材料 3 修订任务），IR 中的 evidence 逐字取自该文件，因此 `verify.py` 的
溯源检查可真实复跑。**所有示例内容均为演示用合成数据，与任何正式测试案例
无关，不构成任何正式案例的答案。**

| 示例 | 场景 | 输入 | 输出 |
|---|---|---|---|
| `example_pathway.md` + `example_pathway_ir.json` | 生物机制通路图（figure_kind=pathway） | sources.md 材料 1 | 区室带通路图：结合/激活/募集/磷酸化(P)/入核转运/激活转录/负反馈 7 条边，4 区室 7 实体 |
| `example_chart.md` + `example_chart_ir.json` | 真实数据图表（figure_kind=chart） | sources.md 材料 2（数据表 T1） | 柱状图：两基因 4 时间点表达量，数值只来自数据表，无误差列不画误差棒 |
| `example_redraw.md` + `example_redraw_ir.json` | 来源保留式修订（figure_kind=redraw） | sources.md 材料 3（原图 figure03 修订任务） | 按原布局重绘，仅把 KinK→TFN 改抑制箭头，edit_log 2 条（1 改 1 保持） |

复跑命令见各 `example_*.md` 与仓库 `README.md` 的「快速自测」。
