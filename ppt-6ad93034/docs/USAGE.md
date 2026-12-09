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
2. **IR**（1 次模型调用）：主张+逐字证据+图/表定位 → ir.json。
3. **规划**（1 次模型调用）：按听众速查表/时长/页数约束排页，每页
   speak_seconds + 口语备注（what-to-say）+ qa 30 秒应答骨架 → plan.json。
4. **构建**（脚本）：`--template` 生成模式 / `--start-deck` 编辑模式 /
   无参数 blank 模式，`--version vN` 每次落版本快照；脚本失败用 SKILL.md
   降级链（模型手写最小 python-pptx → HTML → 纯文本提纲），不阻塞交付。
5. **导出**（脚本）：PDF + 首页起 N 页 PNG；无转换器则 limits 说明（warn）。
6. **自检**（脚本 verify.py）：硬伤项（页数超限/claim 无证据/结构 diff 异常）
   fail 必须修复；可降级项（转换器/字体）warn 记 limits。
7. **汇总**（1 次模型调用）：直接写 result.json，契约字段全部镜像；edit 模式
   必须把改写页 before/after 逐页对照表（页号/改了什么/保留了什么）写进
   change_records 的 per_page——主流程必产物，不是脚本附带品。

## 输入输出解释

- 输入：case.json + task.md + 材料文件（PDF/PPTX/数据表/图）。
- 输出：`/app/output/result.json` + `/app/output/<case_id>/`（deck.pptx、
  preview/（pdf+png）、evidence_map.json、plan.json、ir.json、verify_report、
  build_report、change_log.md、versions/）。

## 适用场景与限制

- 适用：组会/开题/中期/答辩/评审的学术汇报；论文→PPT 生成；既有 deck 的
  逐页改写与多轮迭代；需要证据映射与版本回退的场合。
- 限制：不做论文精读结论生产、不做科研绘图美化、不做学术写作润色；页数、
  时长由案例固定约束；无 PPTX→PDF 转换器的环境只交可编辑 pptx 并如实告警。

## 失败处理与自查

- 每个脚本步骤都有降级链（SKILL.md Workflow 3-5），脚本失败绝不阻塞交付。
- 自检：`python3 scripts/verify.py …`（参数见 SKILL.md 阶段 5）；0 硬伤 fail
  且预览齐全 → success；硬伤 fail 必须修复，环境 warn（转换器/字体）记
  limits 即可；仍有硬伤按真实状态 partial/failed + limits。
- 回退：`versions/deck_vN-1.pptx` 复制回 deck.pptx，change_log.md 记 rollback。
