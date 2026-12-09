# 使用与方法说明（v4：回归精简）

v4 原则（分数史 v1=5 → v2=77 → v3=75 → FORMULA-83=75，最佳是精简 v2）：
**主线回归 v2 的「模型直出优先」**，Workflow 压到 6 步，每步一行脚本调用 +
一句手工替代；保留 v3/FORMULA-83 验证过的高价值内嵌（deliverable.slides 每页
title/claim/evidence/bullets/notes/figures、talkplan 时长=节合计=页合计、
qa≥4 带 pointer/backup、19 门机检三元组一行一条、闸门四态、数字逐字回证、
退出码恒 0）；gain_evidence 降为「预算 ≥40% 才可选跑」；唯一新增
「开场 90 秒与收尾 30 秒」脚本模板（研究问题→一句话答案→证据导览／
结论→边界→下一步）。两条路径（模型直出 / 脚本流水线）产出的 schema 完全一致
（docs/SCHEMA.md），自检用同一套 verify.py 或人工按 SKILL.md Validation 表
逐条核对。

## 依赖与安装

- Python 3.8+；`python-pptx`（仅 build_pptx.py / verify.py 需要）：
  `python3 -m pip install python-pptx`
- PDF 处理：`pdftotext` / `pdftoppm`（poppler-utils）；PPTX→PDF 预览：
  soffice / LibreOffice / PowerPoint 之一；`font-discovery` 工具提供 CJK 字体名
  （或 `--font` 直接指定）。
- 所有脚本只用标准库 + python-pptx，无其他第三方依赖；全部脚本**退出码恒 0**。

## 路径 A：模型直出（默认，SKILL.md 6 步 Workflow）

1. 读 `/input/case.json`、task.md 与全部材料（pdftotext 或 pdf_extract.py，
   任选；抠出 output_contract 的确切文件名/字段/证据范围）。
2. **立刻写 result.json 骨架**（output_contract 全字段 + status:in_progress +
   空 deliverable/evidence_map/machine_check），此后每步增量写回。
3. 模型 1 次调用直接写 `ir.json`（SCHEMA §1：objective/methods/results/limits/
   conclusions/figures/tables/terms，每条 evidence={quote,source_loc}）。
4. 模型 1 次调用直接写 `plan.json`（SCHEMA §3；页数/节比重/叙事顺序/每页 5
   字段/qa≥4 见 SKILL.md「页级模板卡」；开场 90 秒写进第一页 notes.tell、
   收尾 30 秒写进结论页 notes.tell，或写 opening/closing 字段；tradeoffs 必写；
   claim/bullets 内每个数字必须在本页 quote 里逐字出现，结构标签不用数字）。
5. 生成+内嵌+预览：优先 `build_pptx.py`（失败按降级链：模型写 20–30 行最小
   python-pptx 脚本 → HTML 分页 → 纯文本分页提纲，如实写 limits）；
   `finalize_result.py` 内嵌 deliverable.slides/evidence_map/talkplan/
   opening/closing（失败按 SCHEMA §4 手工直写）；`render_preview.py` 导出预览
   （失败不阻塞，只交 PPTX + limits，C19 如实记 no_renderer）。
6. 自检交付：`verify.py --embed-result`（19 门机检三元组一行一条内嵌
   machine_check，自动定稿 status）；脚本不可用按 Validation 表人工逐条核对
   并把 pass/fail+四态写进 result.json。

## 路径 B：脚本流水线（可选加速器，任一脚本失败即回退路径 A）

```bash
# 0) 提取材料（可跳过，直接读材料）
python3 scripts/pdf_extract.py paper.pdf --out work/c1/

# 1) 骨架先行（模型写或按 SKILL.md 步骤 2 写 output/result.json）

# 2) 内容 IR：模型按 docs/SCHEMA.md 写 work/c1/ir.json

# 3) 页级规划（可选；跳过则由模型按 SKILL.md 步骤 4 直接写 plan.json）
python3 scripts/plan_deck.py --ir work/c1/ir.json --config work/c1/config.json \
  --out work/c1/plan.json --md work/c1/plan.md

# 4) 主产物全量内嵌（核心脚本；失败按 SCHEMA §4 手工直写）
python3 scripts/finalize_result.py --plan work/c1/plan.json \
  --ir work/c1/ir.json --result output/result.json

# 5) 生成/改写演示文稿（核心脚本；失败按 SKILL.md 步骤 5 降级链）
python3 scripts/build_pptx.py --plan work/c1/plan.json \
  --out output/c1/deck.pptx --template <模板.pptx> [--images work/c1/figures] [--font "Noto Sans CJK SC"]

# 6) 导出预览（可选；失败不阻塞）
python3 scripts/render_preview.py output/c1/deck.pptx --out-dir output/c1/preview/

# 7) 自检终检 + 内嵌 machine_check + 定稿 status（退出码恒 0）
python3 scripts/verify.py --ir work/c1/ir.json --plan work/c1/plan.json \
  --result output/result.json --deck output/c1/deck.pptx \
  --sources <材料目录> --artifacts output/c1/preview/ \
  --report output/c1/verify_report.json --embed-result
```

## 页级模板卡规则（模型直出与 plan_deck.py 通用）

- 每页 5 行字段：section+title ／ claim+claim_strength ／ evidence（quote+
  source_loc+figure_refs）／ notes（takeaway+30 秒口语 tell+speak_seconds）／
  expect_question。
- 节比重：组会 0.15/0.30/0.35/0.10/0.10（method 讲进度）；答辩
  0.10/0.20/0.30/0.25/0.15（conclusion 讲创新点与边界）；评审
  0.10/0.15/0.35/0.25/0.15（conclusion 讲证据强度，弱证据如实标出）。
- 第一页：组会=一句话研究问题+与组内工作的关系；答辩=研究问题+创新点前置；
  评审=目标+结论与证据强度口径前置。
- 时间演练：内容页 ≈(时间−1)/1.4 向下取整；每页 speak_seconds（title 页约
  30 秒），正页合计 ≤ 时限×60 秒；plan_deck.py 确定性计算，verify.py 自动
  核对 C11（节合计=页合计=声明合计）与 C12（≤ 预算）。
- 证据强度规则：defense 模式下非 direct 的结果优先进备用页（取舍记录写
  reason=audience）。
- 预期问答 ≥4 条（弱证据结论/图怎么读/每个局限的影响/方法选用依据/听众关切），
  每条 {question, direct 一句话答案, evidence_page 有效页号, limit 一句边界或
  backup_slide}；pointer 必须是有效页号（C15 机检）。

## 开场 90 秒与收尾 30 秒（答辩/评审评委主观分主战场）

- 开场 90 秒三句：①研究问题：「我们研究的问题是 \<一句话\>」；②一句话答案：
  「答案是 \<一句话结论\>」（先给结论再讲细节）；③证据导览：「接下来 \<X\>
  分钟，我用第 \<起\>–\<止\> 页支撑这个答案，最后 2 分钟讲 \<创新点与边界/
  证据强度/进度与下一步\>」。
- 收尾 30 秒三句：①结论：「回到开头的问题，答案是 \<一句话结论\>」；
  ②边界：「\<一句主要局限\> 限定了这个答案的适用范围」；③下一步：
  「\<下一步工作一句\>。谢谢，请提问。」
- 落点：第一页与结论页 notes.tell（plan_deck.py 确定性生成 plan.opening/
  plan.closing，finalize_result.py 内嵌进 deliverable.opening/closing）；
  开场/收尾与页面 claim 同口径，qa 回答同构（直接答→证据页→边界）。

## 可选增益层（仅预算 ≥40% 时跑，不跑不影响 status）

`gain_evidence.py --requests <实际请求数>`：同案例同 IR 的基线（朴素铺排）与
Skill 双跑，页数合规/证据覆盖率/自检通过数/请求次数四指标对比写
result.json.registry_evidence（baseline/skill/delta/method）。失败或没跑：
registry_evidence 写 {method:"not_run", reason:...}；verify.py C01 对
registry_evidence 缺失不判 fail。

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

- 版本：4.0（2026-12）。v2 变更：脚本降为可选加速器、模型直出为主路径、每步
  写降级链（依据：带长脚本流水线的 Skill 在固定案例上仅得 5 分，精简优先的
  纯规则 Skill 得 72 分）。v3/FORMULA-83 增量：骨架先行+增量写盘、主产物全量
  内嵌、机检三元组+闸门四态、数字逐字回证、gain_evidence、退出码恒 0。
  v4 回归精简：6 步 Workflow、页级模板卡（听众速查/what-to-say/speak_seconds/
  qa 骨架合卡）、Failure modes 8 行、Budget 只留熔断线、gain_evidence 可选化；
  唯一新增「开场 90 秒与收尾 30 秒」脚本模板。
- 维护方式：修改 scripts/ 与 SKILL.md 后重跑 example/ 全链路与本地自检即可
  回归（目标 verify.py machine_check 19/19 enforced pass、退出码 0）。
- 已知限制：build_pptx.py 对非常规占位符的模板（无标题/正文占位符）降级为
  写入首个文本框；既有演示文稿改写模式按页序对应改写，页序不匹配时优先保
  留原页设计。
