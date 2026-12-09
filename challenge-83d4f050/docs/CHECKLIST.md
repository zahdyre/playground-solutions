# 交付前自查清单（CHECKLIST）

每案例交付 result.json 前逐项打勾；不满足就按 SKILL.md 的 Failure modes 处置。

## A. 契约

- [ ] 逐条读过 /input/case.json 与 task.md 的 output_contract，确切文件名/JSON
  字段/导出格式/证据范围全部有落点。
- [ ] 题面「组织方具体输入修订」已读并执行（本题：biological_mechanism_pathway
  工作单；figure03 类生物来源原图按来源保留式重绘/编辑；图表数值来自实际源
  数据；交付真实可编辑 SVG/PNG/PDF；科学判断由评委按科学正确性评）。
- [ ] output_contract 的每个字段在 result.json 有值；答不出的写
  `missing_information` 并说明。

## B. 科学内容（图面正确性）

- [ ] 实体 class 正确（基因斜体/mRNA/蛋白/复合物/家族/细胞类型/配体不混用），
  同名异义已消歧或标「?」。
- [ ] 每条关系 kind 与材料的调控动词语义一致（促进=activation、抑制=inhibition、
  磷酸化=modification(P)、结合=binding、募集=recruitment、入核=transport…）。
- [ ] 每条边方向 = 材料的主语→宾语；删除 feedback 边后通路无环（verify R05）。
- [ ] 区室落位正确：受体跨膜、配体胞外、核因子在核内；上下游顺序与材料一致。
- [ ] 反馈环指回上游节点且带 sign（+/−）。

## C. 溯源与图例

- [ ] 每个实体/关系带 evidence（逐字 quote）+ source_loc；图面数字出现在引用里。
- [ ] 图上每种颜色/线型/线宽/形状都有图例条目；图例每条都被图内使用（双向）。
- [ ] 数据编码（表达量/显著性/置信度/时间）有 encodings 条目（value/unit/
  evidence/source_loc），数值只来自实际数据文件。

## D. 交付物

- [ ] 分层可编辑 SVG：layer-frame/relations/entities/labels/legend/annotations
  组齐全；`<metadata id="ir-metadata">` 内嵌合法 IR；真文字、mm+viewBox、
  font-family 含 CJK 回退。
- [ ] PNG ≥200 dpi、PDF 矢量存在且与 SVG 内容一致（无转换器时如实记 limits）。
- [ ] redraw 任务：edit_log 逐条 before/after/reason/evidence；未改元素记 kept。
- [ ] render_report.json / verify_report.json(.md) / change_log.md 落盘。
- [ ] result.json：case_id、status（由自检决定）、outputs、coverage 六要素
  与根镜像、editable_sources/exports/provenance_records、verification（逐项
  pass/fail）、limits。

## E. 脚本降级

- [ ] 每个脚本步骤失败时已按 SKILL.md 降级链由模型完成，未阻塞交付。
- [ ] 状态诚实：自检不过 = partial/failed + limits，不伪装 success。
