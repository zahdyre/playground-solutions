# 最小调用示例（五组；均为「示例，非正式案例答案」）

五组示例共用合成示例材料 `example/sources.md`（材料 1 通路描述、材料 2 数据表
T1、材料 3 修订任务、材料 4 规范卡示范通路），IR 中的 evidence 逐字取自该文件，
因此 `verify.py` 的溯源检查与 `gain_evidence.py` 的逐字回证可真实复跑。**所有
示例内容均为演示用合成数据，与任何正式测试案例无关，不构成任何正式案例的答案。**

| 示例 | 场景 | 输入 | 输出 |
|---|---|---|---|
| `example_pathway.md` + `example_pathway_ir.json` | 生物机制通路图（figure_kind=pathway） | sources.md 材料 1 | 区室带通路图：结合/激活/募集/磷酸化(P)/入核转运/激活转录/负反馈 7 条边，4 区室 7 实体 |
| `example_chart.md` + `example_chart_ir.json` | 真实数据图表（figure_kind=chart） | sources.md 材料 2（数据表 T1） | 柱状图：两基因 4 时间点表达量，数值只来自数据表，无误差列不画误差棒 |
| `example_redraw.md` + `example_redraw_ir.json` | 来源保留式修订（figure_kind=redraw） | sources.md 材料 3（原图 figure03 修订任务） | 按原布局重绘，仅把 KinK→TFN 改抑制箭头，edit_log 2 条（1 改 1 保持） |
| `example_conventions_good.md` + `example_conventions_good_ir.json` | 生物图规范卡对照正例（SKILL.md R8） | sources.md 材料 4 | 抑制=T-bar ⊣/基因·mRNA 斜体/蛋白正体/区室封闭曲线/图例在图外；4 条边（inhibition/conversion/binding/transport）全链路 0 fail |
| `example_conventions_bad.md`（静态对照展品，不参与通过性自测） | 生物图规范卡对照反例（错误示范） | sources.md 材料 4（同一通路） | 同一通路故意画错三处（抑制箭头画反成开放箭头/基因正体+蛋白斜体/图例遮通路），逐条映射到 R8 规范卡与机检（V3/N02/V5）的捕获方式 |

复跑命令见各 `example_*.md` 与仓库 `README.md` 的「快速自测」。

## 开发期自测记录（可复跑）

- **正例四组全链路**（骨架先行 → render --result-update → verify
  --result-update → gain_evidence --write）：pathway/chart/redraw/
  conventions_good 四组均 render_rc=0、verify_rc=0、gain_rc=0、verify
  summary.fail=0、numeric_unbacked 为空、registry_evidence 写入成功；pathway
  7 条 relation_table 行 RT 全部 match=true，redraw 3 行全 match，
  conventions_good 4 行全 match。
- **反例对照**：`example_conventions_bad.md` 的三处画错（抑制箭头画反成开放
  箭头、基因正体/蛋白斜体、图例遮通路）按设计会被机检捕获（V3 data-glyph/
  data-from/to fail、N02 命名 fail、V5 图例 fail），故该展品不进入通过性自测链，
  只作静态对照。
- **负例八组（机检捕获，退出码恒 0）**：
  ① 删 layer-legend 层 → V5 fail；② 篡改 edge data-from/to（翻转方向）→ V3
  fail；③ 实体 data-compartment 改错 → V4 fail；④ 注入无源数字「9.99」→ NB
  numeric_unbacked + V2 fail；⑤ 删除 entity-* 组 → V1 fail；⑥ 空材料目录 →
  T01 gate=skipped_not_provided（没跑≠通过）；⑦ 删 PNG/PDF → E02/E03
  gate=not_found fail；⑧ 机检 fail 时 --result-update 把 status 从 success 冒泡
  为 partial 并写 limits。
- 说明：正/负例自测脚本位于开发工作区（不随包提交），命令见 README「快速自测」。
