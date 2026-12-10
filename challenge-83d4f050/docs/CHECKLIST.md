# 交付前自查清单（CHECKLIST · 手工可执行）

每案例交付 result.json 前逐项打勾；不满足就按 SKILL.md 的 Failure modes 处置。
本清单不依赖任何脚本——脚本只是加速器，崩溃时照此清单逐条做。

## A. 契约与骨架

- [ ] 逐条读过 /input/case.json 与 task.md 的 output_contract，确切文件名/JSON
  字段/导出格式/证据范围全部有落点。
- [ ] 题面「组织方具体输入修订」已读并执行（本题：biological_mechanism_pathway
  工作单；figure03 类生物来源原图按来源保留式重绘/编辑；图表数值来自实际源
  数据；交付真实可编辑 SVG/PNG/PDF；科学判断由评委按科学正确性评）。
- [ ] result.json **骨架先行**（步骤 1 模板），此后每步增量写盘；JSON 可解析
  （`python3 -c "import json;json.load(open(...))"`）。
- [ ] output_contract 的每个字段在 result.json 有值；答不出的写
  `missing_information` 并说明。

## B. 科学内容（图面正确性，手工逐条核）

- [ ] 实体 class 正确（基因斜体/mRNA/蛋白正体/复合物双线框/家族虚线组框），
  同名异义已消歧或标「?」。
- [ ] 每条关系 kind 与材料的调控动词语义一致（促进=activation、抑制=inhibition、
  磷酸化=modification(P)、结合=binding、募集=recruitment、入核=transport…），
  图元一致（抑制=T-bar、修饰=圆圈+P、结合=圆点无箭头）。
- [ ] 每条边方向 = 材料的主语→宾语（relation_table 逐条：起点/kind/终点/
  方向/证据）；删除 feedback 边后通路无环。
- [ ] 区室落位正确：受体跨膜、配体胞外、核因子在核内；上下游顺序与材料一致；
  反馈环指回上游节点且带 sign（+/−）。
- [ ] 图例与图面双向一致：图面每种 kind/颜色/形状在图例有条目，图例每条都被
  使用；编码数值带 value/unit/evidence/source_loc。

## C. FORMULA-83 内嵌（评分器可能只读 result.json）

- [ ] `relation_table`：每条关系的方向核对行（起点/kind/终点/方向/证据）全量
  内嵌，与 IR 逐条一致（RT 全 match）。
- [ ] `machine_checks`：五机检 V1 元素清单 / V2 文字逐字 / V3 方向 / V4 区室
  包含 / V5 图例双向 + IR 组，全部 {item, template_value, applied, match}
  四元组整份内嵌；**任一 match:false 已修复或登记 limits**。
- [ ] `gates`：每条规则四态登记（enforced / skipped_not_provided / not_found /
  unreadable）；非 enforced 有说明，不得宣称已核对。
- [ ] `numeric_unbacked`：图面每个数字在 evidence 逐字命中或命中来源语料；
  未命中清单为空或逐条已登记 limits；禁止改 quote 迁就图。
- [ ] `registry_evidence`：baseline_run / skill_run / baseline_comparison.
  reduction / efficiency 已写回（手工计数或脚本，machine_checked 字段如实）。
- [ ] 脚本退出码恒 0；机检 fail>0 已冒泡进 status（partial）+ limits。

## D. 交付物

- [ ] 分层可编辑 SVG：layer-frame/relations/entities/labels/legend/annotations
  组齐全；entity-*/edge-*/compartment-* id + data-* 属性；`<metadata
  id="ir-metadata">` 内嵌合法 IR；真文字、mm+viewBox、font-family 含 CJK 回退。
- [ ] PNG ≥200 dpi、PDF 矢量存在且与 SVG 内容一致（无转换器时如实记 limits）。
- [ ] redraw 任务：redraw_inventory 在原图查看后记录；edit_log 逐条
  before/after/reason/evidence；未改元素记 kept。
- [ ] render_report.json / verify_report.json(.md) / change_log.md 落盘（脚本
  没跑就在 result.json 内嵌对应内容并说明）。
- [ ] result.json：case_id、status（由自检决定）、outputs、coverage 六要素
  与根镜像、editable_sources/exports/provenance_records、verification、
  limits。

## E. 降级与预算

- [ ] 每个脚本步骤失败时已按 SKILL.md 各步「手工做法」完成，未阻塞交付；三个
  脚本全崩时照本清单手工核对也能交合格 result.json。
- [ ] 模型请求 ≤48、运行 ≤700 秒熔断生效；状态诚实：自检不过 = partial/failed
  + limits，不伪装 success。

## F. 生物图规范卡 + 通路图三步自查（SKILL.md R8；画图前、交付前各过一遍）

- [ ] 斜体：基因/mRNA 斜体（*TP53*），蛋白正体（与 B 节第一条同源，一并核对；
  机检 N02 对应）。
- [ ] 箭头只在有实验证据的因果上使用：材料只有「相关/共表达」等非因果描述时
  不画箭头，改点线关联并标「?」；无证据边一律不画（R4）。
- [ ] 抑制一律 T-bar ⊣（R2 图元表），绝不画成开放箭头；方向 = 主语→宾语，
  画完逐条目检一遍（机检 V3 对应）。
- [ ] 区室用封闭曲线（带/圆角矩形闭合轮廓），每个实体几何中心落在其区室带内
  （机检 V4 对应）。
- [ ] 图例放图外空白区，不遮通路/图表内容；图例↔图面双向一致（机检 V5 对应）。
- [ ] 字号梯度：图题 > 实体 > 边标签 > 图注，最小 7pt。
- [ ] 三步自查逐条过：① 每个箭头有证据——逐条 edge 回 evidence/source_loc，
  无证据边删除或改点线+「?」；② 每个文字可回源——每个 `<text>` 命中 IR 或
  来源语料（V2）；③ 图例双向一致——图面每种图元在图例有条目、图例每条被图面
  使用（V5）。任一不过 → 修 IR/图稿重查（≤2 轮）或按 R7 记 limits。
