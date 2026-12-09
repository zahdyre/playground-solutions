# CHECKLIST — 每案例交付前逐项核对

## 输入与契约（阶段 0）

- [ ] 读了 case.json 的 output_contract，确切文件名/字段/导出格式已记下
- [ ] 读了「组织方具体输入修订」段（模板/起始 deck/听众/时长/页数/全源规则）
- [ ] 全部材料读了实际内容（PDF 提取文本+题注；PPTX 记了母版/版式基线）
- [ ] 模式判定正确：generate（有模板）/ edit（有起始 deck）/ blank
- [ ] 按 SKILL.md 三模式最小路径卡执行：每一步知道产物与失败去向

## 内容（阶段 1-2）

- [ ] 每条主张/结果/结论带 evidence{quote,source_loc}，quote 逐字、数字在 quote 里
- [ ] 一页一主张 + role；≤5 要点；强度四档合法；claim 都有 evidence_refs/
      figure_refs 支撑（claim 无证据是硬伤）
- [ ] 页数 ≤ max_slides 且时间合计 ≤ time_minutes；节比重符合听众速查表
- [ ] 每页 speak_seconds 有值，正页合计 ≤ 时限×60 秒
- [ ] 每页 tell 是本页 30 秒口语（what-to-say，逐句可念），不与 bullets 复述
- [ ] qa ≥3 条，每条有 30 秒应答骨架 {direct,evidence_page,limit}
- [ ] 图引用存在且有逐字题注；未用图进取舍；示意图标注
- [ ] tradeoffs 齐备

## 构建与编辑（阶段 3）

- [ ] generate：只用模板已有母版/版式；模板文件未被修改
- [ ] edit：逐页 diff（before/after）在 build_report；untouched_slides 列表在
- [ ] 非文本形状（图/logo/装饰）保留；截断全部记录，无静默缩字号
- [ ] 每次成稿有 --version vN 快照 + change_log 记录「改了什么/为什么」

## 汇总与导出（阶段 4-5）

- [ ] edit 模式：result.json 的 change_records 有 per_page 逐页对照表
      （页号/改了什么/保留了什么），页数与 build_report 改写页对上——主流程必产物
- [ ] preview/ 有 deck.pdf（%PDF- 头合法）与 ≥1 张非空 PNG（或 limits 如实告警）
- [ ] verify.py 0 硬伤 fail；硬伤 fail 必须修复，环境 warn（转换器/字体）记 limits
- [ ] result.json：case_id/status/mode/goal/audience/narrative/slides/coverage
      六要素（对象+根镜像）/evidence_map/sources/uncertainty/change_records/
      verification/limits/outputs 齐全
- [ ] output_contract 其余字段有值或 missing_information+说明，无静默留空
- [ ] status 与自检一致（success 只在 0 硬伤 fail + 预览齐全时写）
