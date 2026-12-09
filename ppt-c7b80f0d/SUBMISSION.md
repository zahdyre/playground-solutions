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

作品是一个可被 Agent 加载的 Skill（`SKILL.md` + 7 个确定性脚本）。核心流程
五步：**读契约 → 建 IR → 页级规划 → 模板生成/原位改写 → 导出+自检+汇总**。

1. **读契约**：先逐条抠 `/input/case.json` 与 task.md 的 output_contract
   （确切文件名、JSON 字段、导出格式、证据范围）与「组织方具体输入修订」段，
   再读实际材料（PDF 无预解析层，用实际提取文本）。
2. **内容 IR**（1 次模型调用）：研究问题/方法/结果/局限/结论，每条带
   `evidence{quote, source_loc}`（逐字引用 + 文件:页码定位），图表清单带逐字
   题注与 `kind`（data/schematic/photo/unknown），不确定点逐条写 uncertainty。
3. **页级规划**（脚本）：按听众类型/时长/页数硬上限做节权重分配；一页一主张；
   讲解备注是讲法（takeaway/讲法/指哪里/过渡/可能追问/备用证据），不与页面
   文字重复；被砍内容进取舍记录与备用页。
4. **生成**（脚本）：模板模式只用模板已有母版/版式/占位符（不新建母版、不改
   主题，主题 XML 哈希前后比对）；起始 deck 原位改写（保留版式与非文本形状，
   改写前基线记录）；图有裁切文件就插图+图注，没有就"讲时指材料原文"占位；
   CJK 字体 latin+ea 双写；文本溢出按占位符几何预算截断并逐条记录。
5. **导出+自检+汇总**（脚本）：soffice→libreoffice→unoconv→PowerPoint 链导出
   PDF/PNG 预览（缺转换器如实告警）；verify.py 独立复核引用溯源/图绑定/页数/
   模板合规/导出件/契约字段；compose_result.py 生成 result.json——status 由
   证据决定（success/partial/failed），coverage 六要素（主线/页结构/图引用/
   讲解逻辑/模板约束/导出渲染）在 coverage 与结果根各一份，output_contract
   字段全部镜像，算不出的写 missing_information 并列入 contract_unresolved。

输入：`/input/case.json`（case_id、任务、材料路径、听众/时长/页数、模板或
起始 deck、output_contract）+ 材料文件。输出：`/app/output/result.json` +
`/app/output/<case_id>/`（deck.pptx、preview/ 的 deck.pdf+PNG、
evidence_map.json、plan.json、ir.json、verify_report、change_log.md）。
适用：论文/研究报告转学术汇报（组会/答辩/评审），含模板或既有 deck 改编。
不适用：论文精读结论生产、科研绘图美化、学术写作润色。

依赖：Python 3.8+、python-pptx；可选 PyMuPDF（图裁切）、poppler-utils、
LibreOffice。脚本在案例容器 `/skills/weekly-skill/scripts/`，调用方式见
`SKILL.md` Workflow 与 `docs/USAGE.md`。

## 好效果：有无对比，效果如何

- **与不加载 Skill 的基础 Agent 对比**（平台同案例/同模板/同版本对照，白板
  由组织方固定）：本 Skill 把"看图说话式生成"替换为"引用先行的结构化重写"——
  每个页上论断先有逐字证据与来源定位才允许上页（verify 中 quote 未命中源文
  即 FAIL），从机制上消除段落搬运、图表错位、数字改写三类高频失败；备注由
  规则生成讲法而非复读页面文字；模板合规由构建前基线（template_report）与
  构建后比对（母版数/版式名/主题哈希）双向校验。
- **效率**：文本提取、模板检查、规划、生成、导出、自检、结果汇总全部脚本化，
  模型请求 ≤10 次/案例（官方上限 64），重活不走模型；改一处（IR/config）
  即可确定性复跑整链，同一输入必得同一版式（可复跑性即复核性）。
- **示例与自检**：`example/` 给出可复现的最小全链路（合成材料，
  **示例，非正式案例答案**）：IR→规划→模板生成/起始 deck 改写→导出→自检→
  result.json；本地自测 verify 0 fail，包校验全过。平台固定 3 案例的正式
  结果由评测方运行，本包不提交预制答案。
