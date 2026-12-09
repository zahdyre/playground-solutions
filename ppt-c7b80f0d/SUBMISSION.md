# SUBMISSION — paper2slides：论文转学术汇报 Skill（ppt-c7b80f0d）

## 好任务：解决什么真实问题，为什么值得做

科研人员每周都要把论文讲成组会/答辩/评审 PPT。论文是连续叙事，PPT 是页级
离散表达：一页一个主张，主张背后要挂着论文里某张图、某张表或某段结论，还要
在指定模板里排得下、讲得通、打开就能放映。通用 Agent 最常失败的恰恰不是
"生成不出幻灯片"，而是生成"看起来像 PPT、进不了真实科研流程"的产物：按段落
顺序贴摘要、第三页引用了不存在的图、示意图被当实验数据、数值单位在搬运中
被改写、长句溢出页面、模板标题/页脚/配色被覆盖、备注只是页面文字的复读、
换机导出后字体崩坏。本作品把"论文 → 可讲、可核验、可编辑的学术 PPT"做成一条
**每步可脚本复跑、每句可回溯原文、每次截断都有记录**的流水线，让汇报材料
从"编出来"变成"组织出来、核得出来"。

## 好作品：怎么用，关键流程，输入输出，适用条件

作品是一个可被 Agent 加载的 Skill（`SKILL.md` + 8 个确定性脚本）。核心流程
六步：**读契约+骨架先行 → 建 IR → 页级规划 → 构建前 PLAN 闸门 → 模板生成/
原位改写+渲染+校验 → result.json 定稿（主产物全量内嵌）**。零依赖 4 级交付链
（脚本 → pptx_minimal.py 纯 stdlib 兜底（zipfile+OOXML 可编辑 pptx）→ HTML → 纯文本提纲）保证任何环境下
result.json 必交付。

1. **读契约+骨架**：先逐条抠 `/input/case.json` 与 task.md 的 output_contract
   （确切文件名、JSON 字段、导出格式、证据范围）与「组织方具体输入修订」段，
   再读实际材料（PDF 无预解析层，用实际提取文本）；**首个响应内写
   result.json 骨架（全字段 null），此后每步增量回填**。
2. **内容 IR**（1 次模型调用）：研究问题/方法/结果/局限/结论，每条带
   `evidence{quote, source_loc}`（逐字引用 + 文件:页码定位），图表清单带逐字
   题注与 `kind`（data/schematic/photo/unknown），不确定点逐条写 uncertainty。
3. **页级规划**（脚本）：按听众类型/时长/页数硬上限做节权重分配；一页一主张；
   **限制页在主线（不进备用）**；讲解备注是讲法（takeaway/讲法/指哪里/过渡/
   可能追问/备用证据），不与页面文字重复；被砍内容进取舍记录与备用页。
4. **构建前 PLAN 闸门**（脚本，fail 必修才准构建）：quote 逐字回证论文原文
   （改写/取整/换算一律 fail）；页面百分数/小数/带单位数必须在该页 quote 里
   逐字出现（未命中登记 numeric_unbacked）；内容页必须有带定位证据；闸门四态
   显式（enforced/skipped_not_provided/not_found/unreadable，未跑≠通过），
   退出码恒 0。
5. **生成+渲染+校验**（脚本）：模板模式只用模板已有母版/版式/占位符，主题
   真实继承（主题含 ea 字体 → 全册不写显式字体/颜色，font_mode=theme_inherit
   记入报告）；起始 deck 原位改写（保留版式与非文本形状）；溢出按占位符几何
   预算截断并逐条记录；soffice→libreoffice→unoconv→PowerPoint 链导出 PDF/PNG
   （缺转换器如实告警）；构建后校验生成**机检三元组** {item, template_value,
   applied, match}（版式名/母版数/font_mode/主题哈希/页脚未动）与
   slides_embed。
6. **result.json 定稿**（脚本）：`deliverable.slides` 全量内嵌（评审不开附件
   即可逐页核对）；gates（四态+numeric_unbacked+闸门 verdict）、template_fit
   三元组、degrade_chain、registry_evidence（gain_evidence.py 同输入基线 vs
   Skill 双跑：页证据覆盖率、quote 逐字可回证率、数值有据率、相对基线人工
   核对削减量）全部内嵌；status 由证据决定（success/partial/failed/blocked）；
   coverage 六要素在 coverage 与结果根各一份；output_contract 字段全部镜像，
   算不出的写 missing_information 并列 contract_unresolved。

输入：`/input/case.json`（case_id、任务、材料路径、听众/时长/页数、模板或
起始 deck、output_contract）+ 材料文件。输出：`/app/output/result.json` +
`/app/output/<case_id>/`（deck.pptx、preview/ 的 deck.pdf+PNG、
evidence_map.json、plan.json、ir.json、verify_report、change_log.md）。
适用：论文/研究报告转学术汇报（组会/答辩/评审），含模板或既有 deck 改编。
不适用：论文精读结论生产、科研绘图美化、学术写作润色。

依赖：Python 3.8+、python-pptx（有则 L1 完整构建）；可选 PyMuPDF（图裁切）、poppler-utils、
LibreOffice。脚本全部缺失/缺包时按 SKILL.md 零依赖链降级（pptx_minimal.py →
HTML → 纯文本提纲），result.json 必交付；所有脚本退出码恒 0。脚本在案例
容器 `/skills/weekly-skill/scripts/`，调用方式见 `SKILL.md` Workflow 与
`docs/USAGE.md`。

## 好效果：有无对比，效果如何

- **与不加载 Skill 的基础 Agent 对比**（平台同案例/同模板/同版本对照，白板
  由组织方固定）：本 Skill 把"看图说话式生成"替换为"引用先行的结构化重写"——
  每个页上论断先有逐字证据与来源定位、**通过构建前闸门**才允许上页（quote
  未命中源文即 FAIL、数字未回证进 numeric_unbacked），从机制上消除段落搬运、
  图表错位、数字改写三类高频失败；备注由规则生成讲法而非复读页面文字；模板
  合规由构建前基线（template_inspect 主题字体/配色/哈希）与构建后机检三元组
  双向校验。
- **机器可验证的增益证据**（registry_evidence，同输入双跑实测）：本地合成
  示例全链路上，基线（不做证据映射/不回证）需人工核对 30 条，加载 Skill 后
  降至 1 条（削减率 96.7%）；quote 逐字可回证率 1.0，数值有据率 0.975，
  页证据覆盖率 0.9。示例为合成材料，**示例，非正式案例结果**；平台固定案例
  的正式对照由评测方运行。
- **效率**：文本提取、模板检查、规划、闸门、生成、导出、自检、结果汇总全部
  脚本化，模型请求 ≤10 次/案例（官方上限 64，熔断 48/700 秒留裕量）；改一处
  （IR/config）即可确定性复跑整链，同一输入必得同一版式（可复跑性即复核性）。
- **可靠性**：全部脚本退出码恒 0（失败只经 verdict/报告传递，不中断会话）；
  零依赖 4 级降级链保证脚本崩溃也不空手；本机自测：正例全链路 gate/verify
  双 pass、模板三元组 match_all、负例（改写 quote/删 quote/缺参/缺文件）全部
  被闸门按四态抓获。
- **示例与自检**：`example/` 给出可复现的最小全链路（合成材料，
  **示例，非正式案例答案**）：IR→规划→闸门→模板生成/起始 deck 改写→导出→
  自检→result.json→增益双跑；本地自测 verify 0 fail，包校验全过。平台固定
  3 案例的正式结果由评测方运行，本包不提交预制答案。
