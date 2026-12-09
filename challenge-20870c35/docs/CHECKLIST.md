# 提交前检查单（CHECKLIST）

## 包结构

- [ ] `SKILL.md` 在包根，YAML frontmatter 含 name/description（有效 YAML）。
- [ ] 只含 UTF-8 文本文件：SKILL.md、scripts/*.py、docs/*.md、example/*、
      GITHUB_URL.txt；无 .log/.pdf/.docx/.pptx 混入。
- [ ] 文件数 ≤ 50，单个 ≤ 500KB，总量 ≤ 2MB，无符号链接。
- [ ] `GITHUB_URL.txt` 在包根，第一行为公开 GitHub 链接（已匿名验证可打开）。

## 功能（本地对 example/ 全部跑通）

- [ ] `python3 scripts/plan_deck.py --ir example/example_meeting_ir.json
      --config example/example_meeting_config.json --out /tmp/plan.json
      --md /tmp/plan.md` 成功且 plan 合理。
- [ ] `python3 scripts/build_pptx.py --plan /tmp/plan.json --out /tmp/deck.pptx`
      成功；用 python-pptx 重开检查页数与备注。
- [ ] `python3 scripts/render_preview.py /tmp/deck.pptx --out-dir /tmp/prev/`
      记录转换器与告警（无转换器时如实记录即可）。
- [ ] `python3 scripts/verify.py --ir example/example_meeting_ir.json
      --plan <plan.json> --result example/example_meeting_result.json
      --deck <deck.pptx> --sources example/ --artifacts <preview/>`
      结果 fail=0（warn 逐个确认合理）。

## 案例运行时（按 SKILL.md Workflow 逐条执行）

- [ ] 先读 output_contract，抠出确切文件名与字段。
- [ ] IR/plan/result 由模型直接产出（脚本为可选加速器）；任何脚本失败按
      阶段 3–5 降级链手工完成，绝不阻塞交付。
- [ ] 每条 claim/数字有逐字 evidence 与 source_loc；quote 能在源文本命中。
- [ ] 页数 ≤ 上限；每页 `speaker_notes.speak_seconds` 有值、正页合计 ≤
      时限×60 秒；叙事顺序不回跳（verify.py 自动核对时间演练）。
- [ ] 每页一个 claim + 讲解备注；备注 tell 是本页 30 秒口语（what-to-say），
      不复述 bullets（takeaway 可与 claim 一致）；强度标签如实。
- [ ] 图绑定存在且题注来自材料；未用图进取舍记录。
- [ ] 预期问答 ≥3 条且口径与页面一致，每条带 30 秒应答骨架（直接答→
      证据页号→局限边界）。
- [ ] deck.pptx 可打开可编辑；PDF/PNG 预览存在（或如实告警）。
- [ ] result.json 含 case_id、status（由自检决定）、coverage 六要素（根上
      镜像）、evidence_map、sources、uncertainty、change_records、
      verification、limits、outputs；output_contract 其他字段全带。
- [ ] 未完成项如实写入 limits；无虚构软件状态/数据/成绩。

## 提交

- [ ] trace.jsonl 真实记录本次工作（含 decision/error/fix/验证），
      `playground trace validate` 通过。
- [ ] `playground submit --challenge-id challenge-20870c35 --outputs <目录>
      --trace <trace>` 返回 submitted + attempt_id。
