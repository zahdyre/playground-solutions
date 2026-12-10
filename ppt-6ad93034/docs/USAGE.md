# USAGE — 使用与方法说明

## 触发与调用

本 Skill 由平台 Harness 加载（安装于 /skills/weekly-skill），输入固定为
`/input/case.json` + `/input/task.md`。case.json 给：case_id、任务说明、材料
路径（论文 PDF/数据表）、模板 .pptx 或起始 deck .pptx、听众/时长/页数上限、
output_contract。Agent 按 SKILL.md 的 Workflow 0→5 执行即可，无需外部登录。

## 关键流程（生成 与 编辑 两条链）

判完模式后按 SKILL.md「三模式最小路径卡」执行——blank / template / edit 各
一张 5 步卡（每步：做什么 → 产物 → 失败去哪），任何模式下 30 秒内知道下一步：

1. **读输入与基线**（0 模型调用）：pdftotext/fitz 提取论文文本与图/表题注；
   python-pptx 记录模板/起始 deck 基线（母版、版式、非文本形状）。
   result_update.py --init 写 result.json 骨架是可选加速器，模型也可以最后
   一次写完整 result.json；每步摘要增量写回（--step）有助于中途超时兜底。
2. **IR**（1 次模型调用）：主张+逐字证据+图/表定位 → ir.json；摘要写回
   result.json。
3. **规划**（1 次模型调用）：按听众速查表/时长/页数约束 + 版式预算卡排页，
   每页 speak_seconds + 口语备注（what-to-say）+ qa 30 秒应答骨架 →
   plan.json。预算允许时跑 evidence_check 闸门 1（计划期 quote 逐字 + 数字
   回证），pass 后结论写回（可选加速器）。
4. **构建**（脚本）：`--template` 生成模式 / `--start-deck` 编辑模式 /
   无参数 blank 模式，`--version vN` 每次落版本快照 + versions.jsonl（逐行
   内嵌 per_slide_diff before/after + 哈希）；脚本失败用 SKILL.md 降级链
   （模型手写最小 python-pptx → HTML → 纯文本提纲），不阻塞交付。
5. **导出**（脚本）：PDF + 首页起 N 页 PNG；无转换器则 limits 说明（warn）。
6. **自检**（脚本 verify.py）：硬伤项（页数超限/claim 无证据/结构 diff 异常/
   slides 未全量内嵌/numeric_unbacked 非空）fail 必须修复；可降级项（转换器/
   字体）warn 记 limits。**`--embed-result result.json` 一行把报告
   machine_checks 三元组（item/template_value/applied/match）与 gates 四态
   （enforced/skipped_not_provided/not_found/unreadable，口径见
   docs/CHECKLIST.md）整份并入 result.json。退出码恒 0，看 JSON verdict。**
7. **交付复查**：按 SKILL.md「交付前 5 问」逐问过（页数/讲时、claim 可回源、
   模板母版继承、逐页 diff 台账、版本可回退），全部 yes 才写 success；预算
   ≥40% 时可跑 evidence_check 闸门 2 与 gain_metrics.py（registry_evidence），
   不跑不阻塞。
8. **汇总**（1 次模型调用）：result.json 终稿——slides 全量内嵌（每页
   title/claim/role/strength/evidence_refs/figure_refs/bullets/notes/
   figures/evidence/speak_seconds）、evidence_map 内嵌数组、change_records
   （per_page 逐页对照表 + versions.jsonl 逐行内嵌）、verification（含 verify
   --embed-result 条目）、pre_delivery_5q；edit 模式改写页 before/after 逐页
   对照表是主流程必产物，不是脚本附带品。

## 输入输出解释

- 输入：case.json + task.md + 材料文件（PDF/PPTX/数据表/图）。
- 输出：`/app/output/result.json`（主产物全量内嵌 + verify --embed-result
  机检内嵌）+ `/app/output/<case_id>/`（deck.pptx、preview/（pdf+png）、
  evidence_map.json、plan.json、ir.json、verify_report（machine_checks
  三元组+gates 四态）、build_report、change_log.md、versions/（快照 +
  versions.json + versions.jsonl）；预算允许时另有 evidence_check.json、
  registry_evidence.json）。

## 适用场景与限制

- 适用：组会/开题/中期/答辩/评审的学术汇报；论文→PPT 生成；既有 deck 的
  逐页改写与多轮迭代；需要证据映射与版本回退的场合。
- 限制：不做论文精读结论生产、不做科研绘图美化、不做学术写作润色；页数、
  时长由案例固定约束；无 PPTX→PDF 转换器的环境只交可编辑 pptx 并如实告警。

## 失败处理与自查

- 每个脚本步骤都有降级链（SKILL.md Workflow 3-5），脚本失败绝不阻塞交付；
  **全部脚本退出码恒 0**——失败信息在脚本打印的 JSON（ok/error）与报告文件
  的 verdict 里，不看退出码。
- 自检：`python3 scripts/verify.py … --embed-result result.json`（参数见
  SKILL.md 阶段 5）；verdict=pass 且预览齐全 → success；hard_failures 必须
  修复，环境 warn（转换器/字体）记 limits 即可；仍有硬伤按真实状态
  partial/failed + limits。
- 证据：evidence_check.py（可选加速器）双闸门 quote 逐字 + 数字回证；
  numeric_unbacked 非空必须逐条修到空。
- 回退：`versions/deck_vN-1.pptx` 复制回 deck.pptx，change_log.md 记 rollback
  （versions.jsonl 不删）。
