# example/ 最小调用示例（示意，非正式案例答案）

本目录提供一个**虚构**的组会场景示例，展示 Skill 的输入、调用与示意输出。
所有内容为演示用途的合成材料，不冒充任何正式案例结果；正式案例的答案由
平台固定案例运行时按 SKILL.md 实际生成。

文件：

- `example_meeting.md`：示意源材料（合成的研究摘要与方法/结果段落）。
- `example_meeting_ir.json`：从该材料提取的内容 IR（每条 evidence.quote
  与材料原文逐字一致）。
- `example_meeting_config.json`：听众/时长配置（组会，10 分钟，8 页上限）。
- `example_meeting_plan.json`：`plan_deck.py` 的示意输出（可用下面命令重新
  生成，内容一致；每页带 `speak_seconds` 时间演练、qa 30 秒应答骨架、
  opening/closing 开场收尾脚本）。
- `example_meeting_result.json`：示意 result.json（v4 形态演示：骨架先行 →
  deliverable.slides 全量内嵌 → evidence_map 逐条 quote+source_loc →
  talkplan 时长一致性 → opening/closing 内嵌 → machine_check 19 门机检三元组
  （一行一条）+四态 → numeric_unbacked → registry_evidence 增益对比（可选层）；
  coverage 六要素齐全）。

复现示意输出（模型直出路径时 plan.json 按 SCHEMA §3 直接写，其余不变）：

```bash
python3 scripts/plan_deck.py --ir example/example_meeting_ir.json \
  --config example/example_meeting_config.json \
  --out /tmp/example_plan.json --md /tmp/example_plan.md
python3 scripts/build_pptx.py --plan /tmp/example_plan.json --out /tmp/example_deck.pptx
python3 scripts/render_preview.py /tmp/example_deck.pptx --out-dir /tmp/prev/
# 骨架先行（SKILL.md 步骤 2 的骨架），再逐步内嵌：
python3 scripts/finalize_result.py --plan /tmp/example_plan.json \
  --ir example/example_meeting_ir.json --result /tmp/result.json
python3 scripts/verify.py --ir example/example_meeting_ir.json \
  --plan /tmp/example_plan.json --result /tmp/result.json \
  --deck /tmp/example_deck.pptx --sources example/ --artifacts /tmp/prev/ \
  --report /tmp/verify_report.json          # 19 门机检三元组，一行一条
# 可选增益层（仅预算 ≥40% 时跑；跳过不影响 status）：
python3 scripts/gain_evidence.py --ir example/example_meeting_ir.json \
  --config example/example_meeting_config.json --plan /tmp/example_plan.json \
  --result /tmp/result.json --sources example/ \
  --verify-report /tmp/verify_report.json --requests 8   # registry_evidence
python3 scripts/verify.py --ir example/example_meeting_ir.json \
  --plan /tmp/example_plan.json --result /tmp/result.json \
  --deck /tmp/example_deck.pptx --sources example/ --artifacts /tmp/prev/ \
  --report /tmp/verify_report2.json --embed-result
# 预期：machine_check.status=pass、19/19 enforced pass、numeric_unbacked=[]、
# deliverable.opening/closing 已内嵌、result.status 由 in_progress 自动定稿
# success；所有脚本退出码恒 0。
```

生成的 deck.pptx / 预览件是**示意输出**，不是正式案例结果。
