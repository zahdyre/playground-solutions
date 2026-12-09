# academic-briefing Skill — 提交包说明（v2）

本包为题目「按听众与时长组织学术汇报的 Skill」（challenge-20870c35）的提交作品：
一个可被 Agent 调用的学术汇报内容组织 Skill。v2 原则：**先直接产出交付物，脚本
只是可选加速器**——模型按 SKILL.md 阶段 1/2/5 直接写 IR / plan / result JSON，
每个脚本步骤都有降级链，脚本崩溃绝不阻塞交付（阶段 3–5）。

## 包结构

- `SKILL.md` — Skill 本体（v2）：YAML frontmatter（name/description）→ 第一步
  读 output_contract → 适用条件 → 硬性规则 6 条 → 「三种听众速查表」（组会/答辩/
  评审的节比重、第一页做法、开场白模板）→ 编号 Workflow（阶段 0–5，每步
  「模型直接产出 + 脚本加速 + 降级链」）→ Validation 八项（新增备注口语
  what-to-say 检查；问答 30 秒应答骨架；时间演练 speak_seconds）→ Failure
  modes 症状表 → Budget → 输入/输出约定。
- `scripts/` — 脚本（纯标准库 + python-pptx，无其他依赖）：
  - 核心脚本（案例中推荐运行）：`build_pptx.py`（plan → 可编辑 PPTX；模板模式
    与起始演示文稿原位改写模式、备注、CJK 字体、图绑定）、`verify.py`（独立
    自检，与生成脚本分离）。
  - 可选加速器（模型可直接产出同 schema 的内容，脚本失败即按 SKILL.md 降级链
    手工完成）：`pdf_extract.py`（材料文本提取）、`plan_deck.py`（听众/时长
    驱动的确定性页级规划）、`render_preview.py`（PPTX → PDF/PNG 预览）。
- `docs/` — `SCHEMA.md`（IR/配置/规划/结果/证据映射 schema）、`USAGE.md`
  （模型直出路径 + 脚本路径、三种听众规则、边界与维护）、`CHECKLIST.md`
  （提交前检查单）。
- `example/` — 最小调用示例（合成材料，**示例，非正式案例答案**）：源材料、
  内容 IR、听众配置、示意规划输出（plan_deck.py 可复现）、示意 result.json；
  `README.md` 给出可复现命令。
- `GITHUB_URL.txt` — 作品公开链接（按题面要求放于提交目录根）。

## 评分维度 → 对应产出

| 评分维度（分值） | 评分点（分值） | 对应产出（文件与字段） |
|---|---|---|
| 实际效果 40 | 任务完成度 15 | SKILL.md Workflow 阶段 0–5 全流程：读 contract → 内容主线 IR → 页级规划 → 可编辑演示 → 预览 → 自检交付；每案例产物清单见 SKILL.md 步骤 5 与 result.json `outputs`。 |
| 实际效果 40 | 结果正确性 15 | SKILL.md 硬性规则 1–3（每个论断/数字/图引用逐字来自材料、数字必须出现在 quote 里、证据强度四档）；verify.py「quotes found in source text」「strength enum」检查；docs/SCHEMA.md §1。 |
| 实际效果 40 | 结果完整性 5 | result.json `coverage` 六要素（thread/page_structure/figure_binding/narrative_logic/template_compliance/export_rendering）并在结果根镜像（docs/SCHEMA.md §4、SKILL.md 步骤 5）。 |
| 实际效果 40 | 结果可核验性 5 | `evidence_map`（页级证据映射）+ `change_records`（修改记录）+ plan.json `tradeoffs`（取舍）+ `verification` 逐项 pass/fail（docs/SCHEMA.md §3–5）。 |
| 使用增益 25 | 质量增益 15 | SKILL.md 步骤 2 节比重表 + 「三种听众速查表」（节比重/第一页做法/开场白模板，组会/答辩/评审差异化）+ 一页一主张 + 备注口语 what-to-say + 时间演练 speak_seconds + 问答预演（30 秒应答骨架）+ 取舍记录；plan_deck.py 确定性实现（docs/USAGE.md 三种听众模式表）。 |
| 使用增益 25 | 效率增益 5 | build_pptx.py / render_preview.py / verify.py 一次生成、导出、自检，减少人工修改与返工；脚本失败即降级，不阻塞（SKILL.md 阶段 3–5 降级链）。 |
| 使用增益 25 | 增益可验证性 5 | 质量/效率对照由平台固定案例运行（本包不含预制答案与白板）；本地可用 example/ 全链路复现（README 命令，自测 0 fail）。 |
| 创新增益 15 | 新增能力 5 | 听众/时长驱动的页级规划、证据强度四档标注、每页讲时演练（speak_seconds）、备注口语 what-to-say、预期问答 30 秒应答骨架（SKILL.md 硬性规则 2–3、步骤 2、速查表）。 |
| 创新增益 15 | 方法改进 5 | 叙事顺序规则（title→intro→method→results→conclusion→qa→backup）、节比重、取舍记录，全程可复核（SKILL.md 步骤 2、docs/SCHEMA.md §3）。 |
| 创新增益 15 | 创新证据 5 | 规则的确定性实现 plan_deck.py（纯规则、无随机、可复跑）+ example 本地全链路自测记录。 |
| 可靠体验 10 | 调用与易用性 3 | SKILL.md frontmatter + 适用条件 + 「三种听众速查表」（含答辩开场白模板）+ docs/USAGE.md 两条调用路径的完整步骤。 |
| 可靠体验 10 | 运行稳定性 4 | 脚本纯标准库 + python-pptx、确定性可复跑；时间演练 speak_seconds 由 plan_deck.py 确定性计算、verify.py 自动核对（合计 ≤ 时限）；模型直出路径保证脚本缺失时仍可交付。 |
| 可靠体验 10 | 异常处理 3 | SKILL.md Failure modes 表（9 种症状 → 动作）+ 每个脚本步骤的降级链。 |
| 生态贡献 10 | 文档完整性 3 | README（本表）+ docs/USAGE.md + docs/SCHEMA.md + docs/CHECKLIST.md + example/README.md。 |
| 生态贡献 10 | 资源可复用性 4 | 脚本与 schema 可独立复用（plan_deck.py 可单独作为页级规划器；SCHEMA.md 可作页级金标准字段定义）。 |
| 生态贡献 10 | 分享推广价值 3 | example 最小示例 + GitHub 公开仓库（GITHUB_URL.txt）。 |
| GitHub 附加 5 | 链接有效性 | `GITHUB_URL.txt` 第一行公开链接，提交前已匿名验证可打开（200）。 |

## 运行依赖

Python 3.8+、python-pptx（`pip install python-pptx`）、poppler-utils
（pdftotext/pdftoppm，仅 pdf_extract.py 需要）、PPTX→PDF 预览需 soffice /
LibreOffice / PowerPoint 之一（缺失时如实记录并只交付 PPTX）。案例容器按题目
resources 提供 scientific-python、office-renderer、pdf-text/render-tool。

## 本地复现（example 全链路）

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

模型直出路径（不跑 plan_deck.py）时，plan.json 按 docs/SCHEMA.md §3 直接写出，
其余步骤不变。example/ 内所有产物均为**示意输出**，不是正式案例答案。
