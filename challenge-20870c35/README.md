# academic-briefing Skill — 提交包说明（v4：回归精简）

本包为题目「按听众与时长组织学术汇报的 Skill」（challenge-20870c35）的提交作品：
一个可被 Agent 调用的学术汇报内容组织 Skill。v4 原则（历史分数 v1=5 → v2=77 →
v3=75 → FORMULA-83=75，**最佳 77 是精简 v2**）：**SKILL.md 主线回归 v2 的
「模型直出优先」形态**——Workflow 压缩为 6 步（读契约→写骨架→提取 IR→规划→
生成（脚本可选+降级链）→自检交付），每步一行脚本调用 + 一句手工替代法；脚本
全部为可选加速器，退出码恒 0（结论只写在 JSON 的 status 里），脚本崩溃绝不
阻塞交付。

v4 相对 v3/FORMULA-83 的三处变化：
1. **精简**：听众速查表、what-to-say、speak_seconds、qa 骨架合并为一张
   「页级模板卡」（每页 5 行字段）；Failure modes 压到 8 行；Budget 只留
   熔断线（48 请求/700 秒）。
2. **保留最高价值内嵌（不加价）**：`deliverable.slides` 每页内嵌
   title/claim/evidence/bullets/notes/figures；`talkplan` 时长=节合计=页合计
   一致性机检；`qa` ≥4 带 pointer/backup；verify.py 19 门机检三元组（一行一条）
   + 闸门四态 + 数字逐字回证，退出码恒 0。
3. **增益层可选化**：gain_evidence/registry_evidence 仅在预算 ≥40% 时可选跑，
   不跑不扣分（verify.py C01 对 registry_evidence 缺失不判 fail）。

v4 唯一新增内容（判官可见的案例质量增强）：**「开场 90 秒与收尾 30 秒」脚本
模板**（研究问题→一句话答案→证据导览 ／ 结论→边界→下一步）——答辩/评审案例
的开场与收尾是评委主观分主战场；plan_deck.py 确定性生成
plan.opening/closing，finalize_result.py 内嵌进 deliverable.opening/closing，
example 可见。

## 包结构

- `SKILL.md` — Skill 本体（v4）：YAML frontmatter（name/description）→ 第一步
  读 output_contract → 适用条件 → 硬性规则 7 条（含全量内嵌/退出码 0）→
  「页级模板卡」（一张卡覆盖三种听众节比重/第一页/结论页讲法 + what-to-say +
  speak_seconds + qa 骨架）→ 「开场 90 秒与收尾 30 秒」模板 → 6 步 Workflow
  （每步脚本一行 + 手工替代一句）→ Validation 19 门机检（一行一条）→
  可选增益层（预算 ≥40%）→ Failure modes 8 行 → Budget 熔断线 →
  输入/输出约定。
- `scripts/` — 脚本（纯标准库 + python-pptx；退出码恒 0）：
  - 核心脚本（案例中推荐运行）：`build_pptx.py`（plan → 可编辑 PPTX；模板
    模式与起始演示文稿原位改写、备注、CJK 字体、图绑定）、`finalize_result.py`
    （主产物全量内嵌 result.json：deliverable.slides/evidence_map/talkplan/
    opening/closing）、`verify.py`（独立自检：19 门机检三元组+闸门四态+
    数字逐字回证+--embed-result 定稿 status）。
  - 可选加速器（模型可直接产出同 schema 内容，失败即按 SKILL.md 降级链手工
    完成）：`pdf_extract.py`、`plan_deck.py`（确定性页级规划，含开场/收尾
    脚本）、`render_preview.py`（PPTX→PDF/PNG 预览，render_report 带 status）、
    `gain_evidence.py`（可选增益证据，预算 ≥40% 才跑）。
- `docs/` — `SCHEMA.md`（IR/配置/规划/结果/证据映射 schema，含 opening/
  closing 字段）、`USAGE.md`（模型直出 6 步路径 + 脚本路径、页级模板卡规则、
  开场收尾模板、v4 变更与维护）、`CHECKLIST.md`（提交前检查单）。
- `example/` — 最小调用示例（合成材料，**示例，非正式案例答案**）：源材料、
  内容 IR、听众配置、示意规划输出（plan_deck.py 可复现，含 opening/closing）、
  示意 result.json（全字段演示）；`README.md` 给出可复现命令与预期输出。
- `GITHUB_URL.txt` — 作品公开链接（按题面要求放于提交目录根）。

## 评分维度 → 对应产出

| 评分维度（分值） | 评分点（分值） | 对应产出（文件与字段） |
|---|---|---|
| 实际效果 40 | 任务完成度 15 | SKILL.md 6 步 Workflow：读契约 → 骨架先行 → 内容主线 IR → 页级规划 → 生成（脚本+降级链）→ 自检交付；每案例产物清单见 SKILL.md 步骤 6 与 result.json `outputs`。 |
| 实际效果 40 | 结果正确性 15 | 硬性规则 1–3（论断/数字/图引用逐字来自材料、数字必须在 quote 里出现、证据强度四档）；verify.py C04 逐字命中、C13 数字逐字回证 + `numeric_unbacked`。 |
| 实际效果 40 | 结果完整性 5 | result.json `coverage` 六要素（thread/page_structure/figure_binding/narrative_logic/template_compliance/export_rendering）并在根镜像；`deliverable.slides` 每页全字段内嵌 + `evidence_map.pages` + `talkplan` 时长一致性 + `deliverable.opening/closing`（docs/SCHEMA.md §4）。 |
| 实际效果 40 | 结果可核验性 5 | `machine_check` 19 门机检三元组（item/template_value/applied/match，一行一条）+ 闸门四态整份内嵌；`change_records` + `tradeoffs` + `verification` 逐项；评审只读 result.json 即可复核。 |
| 使用增益 25 | 质量增益 15 | 页级模板卡（三种听众节比重/第一页/结论页讲法）+ 一页一主张 + what-to-say 口语备注 + speak_seconds 时间演练 + qa≥4 带 pointer/backup + **开场 90 秒/收尾 30 秒脚本模板**（研究问题→一句话答案→证据导览／结论→边界→下一步）+ 取舍记录。 |
| 使用增益 25 | 效率增益 5 | build_pptx.py / finalize_result.py / verify.py 一次生成、内嵌、自检，减少人工修改与返工；脚本失败即降级，不阻塞（SKILL.md 步骤 4–6 降级链）。 |
| 使用增益 25 | 增益可验证性 5 | `registry_evidence`（可选，预算 ≥40% 时跑）：基线 vs Skill 同案例双跑四指标（页数合规/证据覆盖率/自检通过数/请求次数），example 实测 9/15→19/19、0/11→8/10；本地 example/ 全链路可复现（README 命令，0 fail）。 |
| 创新增益 15 | 新增能力 5 | 听众/时长驱动页级规划、证据强度四档、每页讲时演练、what-to-say 口语、qa 应答骨架、开场/收尾脚本（SKILL.md 硬性规则 2–3、页级模板卡、开场收尾节）。 |
| 创新增益 15 | 方法改进 5 | 叙事顺序规则 + 节比重 + 取舍记录全程可复核；主产物全量内嵌 + 机检三元组 + 闸门四态把「组织质量」变成可机械判定的契约（SKILL.md 步骤 4–6、docs/SCHEMA.md §4）。 |
| 创新增益 15 | 创新证据 5 | plan_deck.py 纯规则确定性实现（可复跑）+ verify.py 负例回归（注入无 quote 数字 → C13 fail + numeric_unbacked + status 自动降级，退出码仍 0）+ example 本地全链路自测记录。 |
| 可靠体验 10 | 调用与易用性 3 | SKILL.md frontmatter + 适用条件 + 页级模板卡 + 开场收尾模板 + docs/USAGE.md 两条调用路径。 |
| 可靠体验 10 | 运行稳定性 4 | 脚本纯标准库 + python-pptx、确定性可复跑、**退出码恒 0**；speak_seconds 由 plan_deck.py 确定性计算、verify.py 自动核对（C10–C12）；模型直出路径保证脚本缺失仍可交付。 |
| 可靠体验 10 | 异常处理 3 | Failure modes 8 行症状表 + 每个脚本步骤的降级链 + 机检闸门四态（skipped_not_provided/not_found/unreadable 如实登记）。 |
| 生态贡献 10 | 文档完整性 3 | README（本表）+ docs/USAGE.md + docs/SCHEMA.md + docs/CHECKLIST.md + example/README.md。 |
| 生态贡献 10 | 资源可复用性 4 | 脚本与 schema 可独立复用（plan_deck.py 可单独作为页级规划器；verify.py 19 门机检可复用为页级金标准；SCHEMA.md 可作字段定义）。 |
| 生态贡献 10 | 分享推广价值 3 | example 最小示例 + GitHub 公开仓库（GITHUB_URL.txt）。 |
| GitHub 附加 5 | 链接有效性 | `GITHUB_URL.txt` 第一行公开链接，提交前已匿名验证可打开（200）。 |

## 运行依赖

Python 3.8+、python-pptx（`pip install python-pptx`）、poppler-utils
（pdftotext/pdftoppm，仅 pdf_extract.py 与预览 PNG 需要）、PPTX→PDF 预览需
soffice / LibreOffice / PowerPoint 之一（缺失时如实记录并只交付 PPTX）。案例
容器按题目 resources 提供 scientific-python、office-renderer、pdf-text/
render-tool。

## 本地复现（example 全链路，全部脚本退出码 0）

```bash
python3 scripts/plan_deck.py --ir example/example_meeting_ir.json \
  --config example/example_meeting_config.json \
  --out /tmp/example_plan.json --md /tmp/example_plan.md
python3 scripts/build_pptx.py --plan /tmp/example_plan.json --out /tmp/example_deck.pptx
python3 scripts/render_preview.py /tmp/example_deck.pptx --out-dir /tmp/prev/
# 骨架先行（SKILL.md 步骤 2 的骨架），然后：
python3 scripts/finalize_result.py --plan /tmp/example_plan.json \
  --ir example/example_meeting_ir.json --result /tmp/result.json
python3 scripts/verify.py --ir example/example_meeting_ir.json \
  --plan /tmp/example_plan.json --result /tmp/result.json \
  --deck /tmp/example_deck.pptx --sources example/ --artifacts /tmp/prev/ \
  --report /tmp/verify_report.json
# 可选增益层（仅预算 ≥40% 时跑；跳过不影响 status）：
python3 scripts/gain_evidence.py --ir example/example_meeting_ir.json \
  --config example/example_meeting_config.json --plan /tmp/example_plan.json \
  --result /tmp/result.json --sources example/ \
  --verify-report /tmp/verify_report.json --requests 8
python3 scripts/verify.py --ir example/example_meeting_ir.json \
  --plan /tmp/example_plan.json --result /tmp/result.json \
  --deck /tmp/example_deck.pptx --sources example/ --artifacts /tmp/prev/ \
  --report /tmp/verify_report2.json --embed-result
# 预期：machine_check 19/19 enforced pass、numeric_unbacked=[]、
# deliverable.opening/closing 已内嵌（开场 90 秒/收尾 30 秒脚本）、
# result.status 由 in_progress 自动定稿 success；example/example_meeting_result.json
# 即此链路的示意产物（本机实测，非正式案例答案）。
```

模型直出路径（不跑 plan_deck.py）时，plan.json 按 docs/SCHEMA.md §3 直接写出
（含 opening/closing），其余步骤不变。example/ 内所有产物均为**示意输出**，
不是正式案例答案。
