# academic-briefing Skill — 提交包说明（v3）

本包为题目「按听众与时长组织学术汇报的 Skill」（challenge-20870c35）的提交作品：
一个可被 Agent 调用的学术汇报内容组织 Skill。v3 原则：**先直接产出交付物，脚本
只是可选加速器**——模型按 SKILL.md Workflow 直接写 IR / plan / result JSON，
每个脚本步骤都有降级链，脚本崩溃绝不阻塞交付，且**全部脚本退出码恒 0**
（结论只写在 JSON 的 status 里）。

v3 相对 v2（保留其全部已验证内容）的增量（FORMULA-83 六要素）：
**① result.json 骨架先行+增量写盘**（Workflow 第 1 步写好骨架，此后每步写回）；
**② 主产物全量内嵌**（deliverable.slides 每页 title/claim/evidence/bullets/
notes/figures，evidence_map 逐条 quote+source_loc，talkplan 时长=节合计=页合计
一致性，qa≥4 带 pointer/backup——评审只读 result.json 即可复核）；
**③ 机检三元组+闸门四态**（verify.py 每项 {item,template_value,applied,match}，
没跑的规则登记 skipped_not_provided/not_found/unreadable，绝不默认通过）；
**④ 数字逐字回证**（页内每个数字必须在本页 quote 逐字命中，未命中登记
numeric_unbacked）；**⑤ gain_evidence**（基线与 Skill 同案例双跑的页数合规/
证据覆盖率/自检通过数/请求次数对比，机器计算，写 registry_evidence）；
**⑥ 退出码恒 0**（机检失败也 exit 0，状态写在 machine_check.status 与
result.status）。

## 包结构

- `SKILL.md` — Skill 本体（v3）：YAML frontmatter（name/description）→ 第一步
  读 output_contract → 适用条件 → 硬性规则 8 条（含骨架先行/全量内嵌/退出码 0）
  → 「三种听众速查表」（组会/答辩/评审的节比重、第一页做法、开场白模板）→
  编号 Workflow（阶段 0–8：读输入→骨架先行→IR→页级规划→全量内嵌→可编辑演示→
  预览→增益证据→自检交付，每步「模型直接产出 + 脚本加速 + 降级链」）→
  Validation 19 项机检（每项四态）→ Failure modes 症状表 → Budget →
  输入/输出约定。
- `scripts/` — 脚本（纯标准库 + python-pptx，无其他依赖；退出码恒 0）：
  - 核心脚本（案例中推荐运行）：`build_pptx.py`（plan → 可编辑 PPTX；模板模式
    与起始演示文稿原位改写模式、备注、CJK 字体、图绑定）、`finalize_result.py`
    （主产物全量内嵌 result.json：deliverable.slides/evidence_map/talkplan）、
    `gain_evidence.py`（基线 vs Skill 双跑 → registry_evidence）、`verify.py`
    （独立自检：19 门机检三元组+闸门四态+数字逐字回证 numeric_unbacked+
    --embed-result 定稿 status，与生成脚本分离）。
  - 可选加速器（模型可直接产出同 schema 的内容，脚本失败即按 SKILL.md 降级链
    手工完成）：`pdf_extract.py`（材料文本提取）、`plan_deck.py`（听众/时长
    驱动的确定性页级规划）、`render_preview.py`（PPTX → PDF/PNG 预览，
    render_report 带 status）。
- `docs/` — `SCHEMA.md`（IR/配置/规划/结果/证据映射 schema，v2.0 含骨架/
  内嵌/机检/registry 全字段）、`USAGE.md`（模型直出路径 + 脚本路径、三种
  听众规则、v3 变更与维护）、`CHECKLIST.md`（提交前检查单，含负例回归）。
- `example/` — 最小调用示例（合成材料，**示例，非正式案例答案**）：源材料、
  内容 IR、听众配置、示意规划输出（plan_deck.py 可复现）、示意 result.json
  （v3 全字段演示）；`README.md` 给出可复现命令与预期输出。
- `GITHUB_URL.txt` — 作品公开链接（按题面要求放于提交目录根）。

## 评分维度 → 对应产出

| 评分维度（分值） | 评分点（分值） | 对应产出（文件与字段） |
|---|---|---|
| 实际效果 40 | 任务完成度 15 | SKILL.md Workflow 阶段 0–8 全流程：读 contract → 骨架先行 → 内容主线 IR → 页级规划 → 全量内嵌 → 可编辑演示 → 预览 → 增益证据 → 自检交付；每案例产物清单见 SKILL.md 步骤 8 与 result.json `outputs`。 |
| 实际效果 40 | 结果正确性 15 | SKILL.md 硬性规则 1–3（每个论断/数字/图引用逐字来自材料、数字必须出现在 quote 里、证据强度四档）；verify.py C04「quotes verbatim」、C13「numbers verbatim in quotes」+ `numeric_unbacked` 逐数字登记；docs/SCHEMA.md §1。 |
| 实际效果 40 | 结果完整性 5 | result.json `coverage` 六要素（thread/page_structure/figure_binding/narrative_logic/template_compliance/export_rendering）并在结果根镜像；`deliverable.slides` 每页全字段内嵌 + `evidence_map.pages` 逐条 quote+source_loc + `talkplan` 时长一致性（docs/SCHEMA.md §4、SKILL.md 步骤 4）。 |
| 实际效果 40 | 结果可核验性 5 | `machine_check` 19 门机检三元组（item/template_value/applied/match）+ 闸门四态整份内嵌 result.json；`change_records` + `tradeoffs`（取舍）+ `verification` 逐项（docs/SCHEMA.md §3–5）；评审只读 result.json 即可复核，无需打开附件。 |
| 使用增益 25 | 质量增益 15 | SKILL.md 步骤 3 节比重表 + 「三种听众速查表」（节比重/第一页做法/开场白模板，组会/答辩/评审差异化）+ 一页一主张 + 备注口语 what-to-say + 时间演练 speak_seconds + 问答预演（30 秒应答骨架）+ 取舍记录；plan_deck.py 确定性实现（docs/USAGE.md 三种听众模式表）。 |
| 使用增益 25 | 效率增益 5 | build_pptx.py / render_preview.py / finalize_result.py / verify.py 一次生成、导出、内嵌、自检，减少人工修改与返工；脚本失败即降级，不阻塞（SKILL.md 阶段 4–8 降级链）。 |
| 使用增益 25 | 增益可验证性 5 | `registry_evidence` 机器证据：同案例基线（无 Skill 朴素铺排）与 Skill 双跑，页数合规/证据覆盖率/自检通过数/请求次数四指标对比（gain_evidence.py 确定性计算，example 实测 9/15→18/19、证据 0/11→8/10）；本地可用 example/ 全链路复现（README 命令，自测 0 fail）。 |
| 创新增益 15 | 新增能力 5 | 听众/时长驱动的页级规划、证据强度四档标注、每页讲时演练（speak_seconds）、备注口语 what-to-say、预期问答 30 秒应答骨架、数字逐字回证（SKILL.md 硬性规则 2–3、步骤 3、速查表）。 |
| 创新增益 15 | 方法改进 5 | 叙事顺序规则（title→intro→method→results→conclusion→qa→backup）、节比重、取舍记录全程可复核；主产物全量内嵌 + 机检三元组 + 闸门四态把「组织质量」变成可机械判定的契约（SKILL.md 步骤 3–4、docs/SCHEMA.md §4）。 |
| 创新增益 15 | 创新证据 5 | 规则的确定性实现 plan_deck.py（纯规则、无随机、可复跑）+ verify.py 负例回归（注入无 quote 数字 → C13 fail + numeric_unbacked + status 自动降级，退出码仍 0）+ example 本地全链路自测记录。 |
| 可靠体验 10 | 调用与易用性 3 | SKILL.md frontmatter + 适用条件 + 「三种听众速查表」（含答辩开场白模板）+ docs/USAGE.md 两条调用路径的完整步骤。 |
| 可靠体验 10 | 运行稳定性 4 | 脚本纯标准库 + python-pptx、确定性可复跑、**退出码恒 0**（失败只改 JSON status，不崩 harness）；时间演练 speak_seconds 由 plan_deck.py 确定性计算、verify.py 自动核对（C10–C12）；模型直出路径保证脚本缺失时仍可交付。 |
| 可靠体验 10 | 异常处理 3 | SKILL.md Failure modes 表（11 种症状 → 动作）+ 每个脚本步骤的降级链 + 机检闸门四态（skipped_not_provided/not_found/unreadable 如实登记）。 |
| 生态贡献 10 | 文档完整性 3 | README（本表）+ docs/USAGE.md + docs/SCHEMA.md + docs/CHECKLIST.md + example/README.md。 |
| 生态贡献 10 | 资源可复用性 4 | 脚本与 schema 可独立复用（plan_deck.py 可单独作为页级规划器；verify.py 的 19 门机检可复用为页级金标准；SCHEMA.md 可作页级金标准字段定义）。 |
| 生态贡献 10 | 分享推广价值 3 | example 最小示例 + GitHub 公开仓库（GITHUB_URL.txt）。 |
| GitHub 附加 5 | 链接有效性 | `GITHUB_URL.txt` 第一行公开链接，提交前已匿名验证可打开（200）。 |

## 运行依赖

Python 3.8+、python-pptx（`pip install python-pptx`）、poppler-utils
（pdftotext/pdftoppm，仅 pdf_extract.py 需要）、PPTX→PDF 预览需 soffice /
LibreOffice / PowerPoint 之一（缺失时如实记录并只交付 PPTX）。案例容器按题目
resources 提供 scientific-python、office-renderer、pdf-text/render-tool。

## 本地复现（example 全链路，全部脚本退出码 0）

```bash
python3 scripts/plan_deck.py --ir example/example_meeting_ir.json \
  --config example/example_meeting_config.json \
  --out /tmp/example_plan.json --md /tmp/example_plan.md
python3 scripts/build_pptx.py --plan /tmp/example_plan.json --out /tmp/example_deck.pptx
python3 scripts/render_preview.py /tmp/example_deck.pptx --out-dir /tmp/prev/
# 骨架先行（SKILL.md 步骤 1 模板），然后：
python3 scripts/finalize_result.py --plan /tmp/example_plan.json \
  --ir example/example_meeting_ir.json --result /tmp/result.json
python3 scripts/verify.py --ir example/example_meeting_ir.json \
  --plan /tmp/example_plan.json --result /tmp/result.json \
  --deck /tmp/example_deck.pptx --sources example/ --artifacts /tmp/prev/ \
  --report /tmp/verify_report.json
python3 scripts/gain_evidence.py --ir example/example_meeting_ir.json \
  --config example/example_meeting_config.json --plan /tmp/example_plan.json \
  --result /tmp/result.json --sources example/ \
  --verify-report /tmp/verify_report.json --requests 8
python3 scripts/verify.py --ir example/example_meeting_ir.json \
  --plan /tmp/example_plan.json --result /tmp/result.json \
  --deck /tmp/example_deck.pptx --sources example/ --artifacts /tmp/prev/ \
  --report /tmp/verify_report2.json --embed-result
# 预期：machine_check 19/19 enforced pass、numeric_unbacked=[]、
# result.status 由 in_progress 自动定稿 success；example/example_meeting_result.json
# 即此链路的示意产物（本机实测，非正式案例答案）。
```

模型直出路径（不跑 plan_deck.py）时，plan.json 按 docs/SCHEMA.md §3 直接写出，
其余步骤不变。example/ 内所有产物均为**示意输出**，不是正式案例答案。
