# CHECKLIST — 每案例交付前逐项核对

SKILL.md 主线只要求一行自检（`verify.py … --embed-result result.json`）；
本文件是四态登记口径与逐项核对清单（机检细节），SKILL.md 不再重复。

## 闸门四态（verify.py 的 gates 自动登记；手工核对也用同一口径）

每条 Validation 检查必须登记四态之一——**没跑 ≠ 通过**：

| 态 | 含义 | 例子 |
|---|---|---|
| enforced | 跑了，记 pass/warn/fail | 自检脚本执行过 |
| skipped_not_provided | 所需输入没提供 | 无 sources 目录 → 引用逐字比对没跑 |
| not_found | 所需产物缺失 | deck.pptx 不存在 |
| unreadable | 文件在但解析失败 | ir.json 非法 JSON |

机检三元组：verify 报告 machine_checks 每条 `{item, template_value, applied,
match}`（检查项 / 要求值 / 实际值 / 是否命中），经 `--embed-result` 整份并入
result.json。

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

## 版式预算（阶段 2-3，逐页对照 SKILL.md 版式预算卡）

- [ ] 标题 ≤ 12 词；每页要点 ≤ 5 条；每条要点 ≤ 2 行
- [ ] 图占页面积 30–60%（图过大缩小保题注；过小说明以文字为主，可接受）
- [ ] 字号梯度：标题 ≥ 24 / 正文 ≥ 16 / 标注 ≥ 12 pt（不达标先减文字量）
- [ ] 备注 = 30 秒口语：speak_seconds 与 tell 字数对齐（中文约 4–5 字/秒）
- [ ] 截断全部记录（build_report.overflows），禁止静默缩字号

## 构建与编辑（阶段 3）

- [ ] generate：只用模板已有母版/版式；模板文件未被修改
- [ ] edit：逐页 diff（before/after）在 build_report；untouched_slides 列表在
- [ ] versions.jsonl 每轮一行（ts/op/per_slide_diff 内嵌/untouched/哈希）
      + versions/deck_vN.pptx 快照 + versions.json
- [ ] 非文本形状（图/logo/装饰）保留；每次成稿有 --version vN 快照 + change_log
- [ ] 脚本退出码恒 0；失败看脚本打印 JSON 的 ok/error（再走降级链）

## 汇总与导出（阶段 4-5）

- [ ] edit 模式：result.json 的 change_records 有 per_page 逐页对照表
      （页号/改了什么/保留了什么）+ versions.jsonl 逐行内嵌，页数与
      build_report 改写页对上——主流程必产物
- [ ] preview/ 有 deck.pdf（%PDF- 头合法）与 ≥1 张非空 PNG（或 limits 如实告警）
- [ ] **verify.py --embed-result 已跑**：machine_checks 三元组 + gates 四态已
      并入 result.json；verdict=pass 或只有 warn（看 JSON 不看退出码）；
      hard_failures 必须修复，环境 warn（转换器/字体）记 limits
- [ ] **交付前 5 问逐问过**：页数/讲时、claim 可回源、模板母版继承、
      逐页 diff 台账、版本可回退——全部「是」才可 status=success
- [ ] 可选加速器（预算 ≥40% 才跑，不跑不阻塞）：
      - evidence_check.py 闸门（计划期 plan.json / 交付期 result.json）：
        quote 逐字命中、numeric_unbacked 为空（非空 = 硬伤 fail）
      - gain_metrics.py → registry_evidence（页数合规/证据覆盖/逐字命中率/
        自检通过/请求数/用时）内嵌 result.json
- [ ] result.json：case_id/status/mode/goal/audience/narrative/slides（逐页
      title/claim/role/strength/evidence_refs/figure_refs/bullets/notes/
      figures/evidence/speak_seconds）/coverage 六要素（对象+根镜像）/
      evidence_map/sources/uncertainty/change_records/verification（含 verify
      --embed-result 条目）/limits/outputs 齐全
- [ ] output_contract 其余字段有值或 missing_information+说明，无静默留空
- [ ] status 与自检一致（success 只在 verdict=pass 且预览齐全时写）
- [ ] result.json JSON 自检通过（手工写时 json.load 一遍）
