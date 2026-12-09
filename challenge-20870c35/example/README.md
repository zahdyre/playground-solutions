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
  生成，内容一致；每页带 `speak_seconds` 时间演练与 qa 30 秒应答骨架）。
- `example_meeting_result.json`：示意 result.json（按 docs/SCHEMA.md §4 写
  出，coverage 六要素、verification 八项齐全，仅供接口演示）。

复现示意输出（模型直出路径时 plan.json 按 SCHEMA §3 直接写，其余不变）：

```bash
python3 scripts/plan_deck.py --ir example/example_meeting_ir.json \
  --config example/example_meeting_config.json \
  --out /tmp/example_plan.json --md /tmp/example_plan.md
python3 scripts/build_pptx.py --plan /tmp/example_plan.json --out /tmp/example_deck.pptx
python3 scripts/render_preview.py /tmp/example_deck.pptx --out-dir /tmp/prev/
python3 scripts/verify.py --ir example/example_meeting_ir.json \
  --plan /tmp/example_plan.json --result example/example_meeting_result.json \
  --deck /tmp/example_deck.pptx --sources example/ --artifacts /tmp/prev/ \
  --report /tmp/verify_report.json
```

生成的 deck.pptx / 预览件是**示意输出**，不是正式案例结果。
