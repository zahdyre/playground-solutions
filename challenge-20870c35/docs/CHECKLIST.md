# 提交前检查单（CHECKLIST，v4）

## 包结构

- [ ] `SKILL.md` 在包根，YAML frontmatter 含 name/description（有效 YAML）。
- [ ] 只含 UTF-8 文本文件：SKILL.md、scripts/*.py、docs/*.md、example/*、
      GITHUB_URL.txt；无 .log/.pdf/.docx/.pptx 混入。
- [ ] 文件数 ≤ 50，单个 ≤ 500KB，总量 ≤ 2MB，无符号链接。
- [ ] `GITHUB_URL.txt` 在包根，第一行为公开 GitHub 链接（已匿名验证可打开）。

## 功能（本地对 example/ 全部跑通，全部脚本退出码 0）

- [ ] `plan_deck.py --ir example/example_meeting_ir.json --config
      example/example_meeting_config.json --out /tmp/plan.json --md /tmp/plan.md`
      成功且 plan 合理（8 正片+2 备用，qa=5，页内数字全部有 quote，
      含 opening/closing 开场收尾脚本）。
- [ ] `build_pptx.py --plan /tmp/plan.json --out /tmp/deck.pptx` 成功；用
      python-pptx 重开检查页数（10）与备注。
- [ ] `render_preview.py /tmp/deck.pptx --out-dir /tmp/prev/` 记录转换器与
      告警，render_report.json 带 status 字段（无转换器=no_renderer）。
- [ ] 骨架先行：按 SKILL.md 步骤 2 写 result.json（status:in_progress），
      `finalize_result.py` 内嵌 deliverable.slides/evidence_map/talkplan/
      opening/closing。
- [ ] `verify.py --report`：19 门机检三元组一行一条，闸门四态齐全；0 fail。
- [ ] （可选增益层，预算 ≥40% 才跑）`gain_evidence.py`：registry_evidence
      双跑对比写入 result.json；没跑写 {method:"not_run", reason:...}，
      C01 不判 fail。
- [ ] `verify.py --embed-result`：machine_check 整份内嵌、numeric_unbacked=[]、
      status 自动定稿 success；再次 verify 仍 19/19 pass。
- [ ] 负例回归：向 plan 注入无 quote 数字 → C13 fail + numeric_unbacked 登记
      + status 自动降 partial + 退出码仍 0。

## 案例运行时（按 SKILL.md 6 步 Workflow 逐条执行）

- [ ] 先读 output_contract，抠出确切文件名与字段；第 2 步立即写 result.json
      骨架，之后每步增量写回。
- [ ] IR/plan/result 由模型直接产出（脚本为可选加速器）；任何脚本失败按
      步骤 4–6 降级链手工完成，绝不阻塞交付。
- [ ] 每条 claim/数字有逐字 evidence 与 source_loc；quote 能在源文本命中；
      页内每个数字在本页 quote 里逐字出现（未命中进 numeric_unbacked，
      先改主张/补 quote，不悄悄删数字）。
- [ ] 页数 ≤ 上限；每页 `speaker_notes.speak_seconds` 有值、正页合计 ≤
      时限×60 秒；节合计=页合计=声明合计；叙事顺序不回跳。
- [ ] 每页一个 claim + 讲解备注；tell 是本页 30 秒口语（what-to-say），
      不复述 bullets；强度标签如实。
- [ ] 开场 90 秒（研究问题→一句话答案→证据导览）写进第一页 notes.tell，
      收尾 30 秒（结论→边界→下一步）写进结论页 notes.tell（或
      plan.opening/closing）；与页面 claim 同口径。
- [ ] 图绑定存在且题注来自材料；未用图进取舍记录。
- [ ] 预期问答 ≥4 条且口径与页面一致，每条带有效页号 pointer + backup（边界
      句/备用页号）与 30 秒应答骨架。
- [ ] deck.pptx 可打开可编辑；PDF/PNG 预览存在（或 render_report 如实告警）。
- [ ] result.json 主产物全量内嵌（deliverable.slides/evidence_map/talkplan/
      machine_check），coverage 六要素（根上镜像）、sources、uncertainty、
      change_records、verification、limits、outputs 齐全；output_contract
      其他字段全带；status 由 machine_check 决定。
- [ ] verify.py 等脚本退出码恒 0（结论只在 JSON status 里）。
- [ ] 未完成项如实写入 limits；无虚构软件状态/数据/成绩。

## 提交

- [ ] trace.jsonl 真实记录本次工作（含 decision/error/fix/验证），
      `playground trace validate` 通过。
- [ ] `playground submit --challenge-id challenge-20870c35 --outputs <目录>
      --trace <trace>` 返回 submitted + attempt_id。
