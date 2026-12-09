# 使用与方法说明（v3）

v3 与 v2 的差别（FORMULA-83 增量强化，保留 v2 全部有效内容）：
**result.json 骨架先行 + 逐步写回**（第 1 步写好骨架，每步增量内嵌）、
**主产物全量内嵌**（deliverable.slides/evidence_map/talkplan/qa 逐条带
quote+source_loc，评审只读 result.json 即可复核）、**机检三元组 + 闸门四态**
（verify.py 每项 {item,template_value,applied,match}，没跑的规则登记
skipped_not_provided/not_found/unreadable，绝不默认通过）、**数字逐字回证**
（页内每个数字必须在 quote 里逐字命中，未命中进 numeric_unbacked）、
**增益证据**（registry_evidence：同案例基线 vs Skill 双跑的四指标对比）、
**退出码恒 0**（机检结论只在 JSON 的 status 里，不靠退出码崩 harness）。
两条路径（模型直出 / 脚本流水线）产出的 schema 完全一致（docs/SCHEMA.md），
自检用同一套 verify.py 或人工按 SKILL.md Validation 逐条核对。

## 依赖与安装

- Python 3.8+；`python-pptx`（仅 build_pptx.py / verify.py 需要）：
  `python3 -m pip install python-pptx`
- PDF 处理：`pdftotext` / `pdftoppm`（poppler-utils）；PPTX→PDF 预览：
  soffice / LibreOffice / PowerPoint 之一；`font-discovery` 工具提供 CJK 字体名
  （或 `--font` 直接指定）。
- 所有脚本只用标准库 + python-pptx，无其他第三方依赖；全部脚本**退出码恒 0**。

## 路径 A：模型直出（默认，SKILL.md Workflow 0–8）

1. 读 `/input/case.json`、task.md 与全部材料（pdftotext 或 pdf_extract.py，任选）。
2. **立刻写 result.json 骨架**（output_contract 全字段 + status:in_progress +
   空 verification/machine_check/numeric_unbacked/registry_evidence），此后每步
   增量写回。
3. 模型 1 次调用直接写 `ir.json`（SCHEMA §1：objective/methods/results/limits/
   conclusions/figures/tables/terms，每条 evidence={quote,source_loc}）。
4. 模型 1 次调用直接写 `plan.json`（SCHEMA §3；页数、节比重、叙事顺序规则见
   SKILL.md 步骤 3 与「三种听众速查表」；tradeoffs 与 qa≥4 必写；每页
   `speaker_notes.tell` 写 30 秒口语（what-to-say）、`speak_seconds` 写预计
   讲秒数；qa 每条带 pointer（有效页号）+ backup（边界句/备用页号）与 30 秒
   应答骨架 direct→evidence_page→limit；claim/bullets 内每个数字必须在本页
   quote 里逐字出现，结构标签不用数字）。
5. 内嵌主产物：`scripts/finalize_result.py`（失败则模型按 SCHEMA §4 手工直写
   deliverable.slides/evidence_map/talkplan 到 result.json）。
6. 生成演示：优先 `scripts/build_pptx.py`；失败按 SKILL.md 阶段 5 降级链——
   模型写最小 python-pptx 生成脚本（20–30 行）→ HTML 分页 → 纯文本分页提纲，
   并如实写 limits。
7. 导出预览：`scripts/render_preview.py`（render_report 带 status 字段）；失败
   不阻塞，只交 PPTX 并记 limits（C19 如实记 no_renderer）。
8. 增益证据：`scripts/gain_evidence.py --requests <实际请求数>`（失败则按公式
   手算四指标写 registry_evidence）。
9. 自检交付：`scripts/verify.py --embed-result`（19 门机检三元组整份内嵌
   machine_check，自动定稿 status）；脚本不可用按 SKILL.md Validation 人工
   逐条核对并把 pass/fail+四态写进 result.json。

## 路径 B：脚本流水线（可选加速器，任一脚本失败即回退路径 A）

```bash
# 0) 提取材料（可跳过，直接读材料）
python3 scripts/pdf_extract.py paper.pdf --out work/c1/

# 1) 骨架先行（模型写或按 SKILL.md 步骤 1 模板写 output/result.json）

# 2) 内容 IR：模型按 docs/SCHEMA.md 写 work/c1/ir.json

# 3) 页级规划（可选；跳过则由模型按 SKILL.md 步骤 3 直接写 plan.json）
python3 scripts/plan_deck.py --ir work/c1/ir.json --config work/c1/config.json \
  --out work/c1/plan.json --md work/c1/plan.md

# 4) 主产物全量内嵌（核心脚本；失败按 SCHEMA §4 手工直写）
python3 scripts/finalize_result.py --plan work/c1/plan.json \
  --ir work/c1/ir.json --result output/result.json

# 5) 生成/改写演示文稿（核心脚本；失败按 SKILL.md 阶段 5 降级链）
python3 scripts/build_pptx.py --plan work/c1/plan.json \
  --out output/c1/deck.pptx --template <模板.pptx> [--images work/c1/figures] [--font "Noto Sans CJK SC"]

# 6) 导出预览（可选；失败不阻塞）
python3 scripts/render_preview.py output/c1/deck.pptx --out-dir output/c1/preview/

# 7) 自检（先出 report）
python3 scripts/verify.py --ir work/c1/ir.json --plan work/c1/plan.json \
  --result output/result.json --deck output/c1/deck.pptx \
  --sources <材料目录> --artifacts output/c1/preview/ \
  --report output/c1/verify_report.json

# 8) 增益证据（读 verify report）
python3 scripts/gain_evidence.py --ir work/c1/ir.json \
  --config work/c1/config.json --plan work/c1/plan.json \
  --result output/result.json --sources <材料目录> \
  --verify-report output/c1/verify_report.json --requests <实际请求数>

# 9) 终检 + 内嵌 machine_check + 定稿 status（退出码恒 0）
python3 scripts/verify.py --ir work/c1/ir.json --plan work/c1/plan.json \
  --result output/result.json --deck output/c1/deck.pptx \
  --sources <材料目录> --artifacts output/c1/preview/ \
  --report output/c1/verify_report2.json --embed-result
```

## 三种听众模式的规划规则（模型直出与 plan_deck.py 通用）

| | 组会 group_meeting | 答辩 defense | 评审 review |
|---|---|---|---|
| 方法比重 | 0.30（讲进度与方法） | 0.20 | 0.15 |
| 结论比重 | 0.10 | 0.25（创新点与边界） | 0.25（证据强度） |
| 问答比重 | 0.10 | 0.15 | 0.15 |
| 背景铺垫 | 按听众先验 | 少铺垫 | 少铺垫 |

- 听众先验 low 且页数允许时自动加「背景与术语」页。
- 证据强度规则：defense 模式下非 direct 的结果优先进入备用页（取舍记录写
  reason=audience）。
- 预期问答规则：弱证据结论 →「证据强度如何」；带图结果 →「图怎么读」；
  每个局限 →「对结论的影响」；每个方法 →「选用依据」；听众关切关键词
  （创新/风险/意义/成本）→ 对应口径回答。每条问答带 30 秒应答骨架：
  直接答（一句话结论）→ 证据页号 → 一句局限边界（plan.json `qa[].skeleton`），
  pointer 必须是有效页号（C15 机检）。
- 时间演练：plan_deck.py 按（时限−0.5 分钟）折算每页 `speak_seconds`（title 页
  30 秒），正页合计 ≤ 时限×60 秒，写进 `timing.total_seconds`；verify.py 自动
  核对 C11（节合计=页合计=声明合计）与 C12（≤ 预算）。模型直出路径同样写
  `speak_seconds` 并人工按 SKILL.md Validation 第 10–12 条核对。
- 第一页做法与开场白模板（组会/答辩/评审）见 SKILL.md「三种听众速查表」。

## 适用边界与限制

- 只做「已有材料 → 可讲页面」的组织与交付；不精读论文、不代写论文、不生产
  绘图素材（图文件需从材料提取/裁切，裁不出则页内保留引用占位）。
- 页级主张的取舍是规则驱动（听众类型+时长+证据强度），规则之外的叙事判断
  需要人工在 plan.json 上微调后再跑 build_pptx.py。
- 导出预览依赖本机转换器；缺失时只交付可编辑 PPTX 并在 result.json limits
  如实说明（C19 记 no_renderer 仍视为诚实通过）。
- 机检覆盖机械判据（逐字/数字/时长/页数/结构），语义层（图号张冠李戴、quote
  断章取义）无法判定，靠 locator 回查原文兜底——SKILL.md 与 README 均写明。
- 脚本不可用时交付物由模型直出路径保证：脚本失败只损失确定性加速，不损失
  交付能力。

## 维护信息

- 版本：3.0（2026-12）。v2 变更：脚本降为可选加速器、模型直出为主路径、
  每步写降级链（依据：带长脚本流水线的 Skill 在固定案例上仅得 5 分，精简
  优先的纯规则 Skill 得 72 分）。v3 增量（FORMULA-83）：result.json 骨架先行
  +增量写盘；主产物全量内嵌；机检三元组+闸门四态；数字逐字回证
  numeric_unbacked；gain_evidence/registry_evidence；全部脚本退出码恒 0。
  保留 v2 已验证内容：三种听众速查表、what-to-say、speak_seconds、qa 30 秒
  应答骨架、评分维度对照表（README）。
- 维护方式：修改 scripts/ 与 SKILL.md 后重跑 example/ 全链路与本地自检即可
  回归（目标 verify.py machine_check 0 fail、19/19 enforced pass、退出码 0）。
- 已知限制：build_pptx.py 对非常规占位符的模板（无标题/正文占位符）降级为
  写入首个文本框；既有演示文稿改写模式按页序对应改写，页序不匹配时优先保
  留原页设计。
