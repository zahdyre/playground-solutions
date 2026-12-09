# SUBMISSION — slide-adapt：学术 PPT 模板与格式适配 Skill（ppt-710fbc72）

## 好任务：解决什么真实问题，为什么值得做

科研人员经常要把一套既有学术汇报稿迁到单位/会议的新模板：迁移不是"换配色"。
母版与版式是否真的被继承、版心变化后文本是否挤出边界、旧稿里被拉变形的图表
在新版心里怎么等比重放、页脚页码是否在**每一页**一致、导出 PDF 后字体与图
片是否丢失——这些决定一份 PPT 能否进入真实科研流程。通用 Agent 在这类任务
上的典型失败，题面已列明：论文原文整段粘进默认模板（母版/版式并未继承）；
文本框溢出后靠把字号压到不可读硬塞；图表被拉伸变形、图号与正文引用错位；
只把封面和前三页修好，其余页面仍是旧模板；导出 PDF 后字体被替换、图片丢失。
本作品把"现有内容 → 指定模板内的可讲、可核验、可编辑页面"做成一条**每步可
脚本复跑、每页可逐项审计、每次截断与裁剪都有记录**的适配流水线。

## 好作品：怎么用，关键流程，输入输出，适用条件

作品是一个可被 Agent 加载的 Skill（`SKILL.md` + 11 个确定性脚本）。核心流程
六步：**契约与 result.json 骨架落盘 → 模板/材料基线 → 内容 IR+页级规划 →
模板上适配生成（零依赖交付链）→ 机检四件套（审计/三元组/回证/增益证据）→
导出渲染+result.json 终稿（全量内嵌）**。执行协议保证：result.json 骨架
先行+每一步增量写盘（任何中断点交付物完整）、预算熔断 48 请求/700 秒、
所有脚本退出码恒 0、一切失败也必交 result.json。

1. **读契约**：先逐条抠 `/input/case.json` 与 task.md 的 output_contract
   （确切文件名、JSON 字段、导出格式、证据范围）与题末「组织方具体输入修订」
   段（本任务固定案例 = 真实母版/版式模板 + 需适配的起始 deck + 固定听众/
   时长/页数 + full-source/uncertainty 规则），再读实际材料。
2. **模板与起始 deck 基线**（脚本）：template_inspect.py 记录模板的母版数、
   全部版式与占位符几何、页脚/页码占位符、主题 sha256、默认字体；起始 deck
   逐页标题/文本/备注与图片**真实像素纵横比**（旧稿拉变形的图标
   distorted=true）。
3. **内容 IR**（1 次模型调用）：研究问题/方法/结果/局限/结论，每条带
   `evidence{quote, source_loc}`（逐字引用 + 定位，数字必须出现在 quote 里）；
   图表带逐字题注与 kind；起始 deck 迁移清单；不确定点逐条写 uncertainty。
4. **页级规划**（脚本）：听众/时长/页数硬上限驱动的节权重分配；一页一主张；
   讲解备注是讲法（不与页面文字重复）；被砍内容进取舍记录与备用页；页脚
   文本、图放置模式（contain/cover）进入 plan。
5. **适配生成**（脚本）：输出 PPTX **从模板文件打开**（母版/版式/主题真实
   继承，模板文件本身绝不修改）；每页选模板已有版式、文本写入占位符；字号
   阶梯 title 24/body 16/caption 10（硬下限 18/14/10，装不下截断并记录
   at_pt，绝不静默缩字号）；图片按真实纵横比 contain 入容器（铺满才 cover
   裁剪，裁剪比例记录）；起始 deck 图片自动导出为 deckfig id 供 plan 迁移；
   CJK 字体 latin+ea 双写；页脚写入版式 FOOTER 占位符、页码继承版式
   SLIDE_NUMBER 占位符；`adapt_report.json` 落**逐页偏差记录**。
6. **逐页批量一致性审计**（脚本）：audit_deck.py 对**每一页**审计版式 ∈
   模板集合、母版数不变、主题 clrScheme/fontScheme 语义一致、占位符使用、
   字号阶梯、标题溢出、图纵横比（≤2% 偏差）、图号与题注一致、页脚继承、
   备注覆盖，`all_pages_audited=true` 才算通过——"只修前三页"在机制上不可
   能发生。
7. **导出+自检+汇总**（脚本）：render_preview.py 导出 PDF/PNG（无转换器如实
   告警）；verify.py 独立复核引用溯源/图绑定/继承/阶梯/审计/导出/契约，并做
   **数字逐字回证**（页上每个数字回指该页证据 quote，未命中登记
   numeric_unbacked）；fit_audit.py 产出逐页**机检三元组** {item,
   template_value, applied, match}（template_value 抄模板探查报告、applied
   读真实 pptx）与**闸门四态**（enforced/skipped_not_provided/not_found/
   unreadable）；gain_evidence.py 产出**基线 vs Skill 同案例对照**
   （registry_evidence）；compose_result.py 生成 result.json——status 由证据
   决定（success/partial/failed/blocked），coverage 六要素在 coverage 与
   结果根各一份，**template_rule_map（逐页四元组）、slides（逐页证据/备注/
   图）、machine_checks、consistency_check、fit_audit、numeric_unbacked、
   registry_evidence、gates 全部内嵌 result.json**（评分器不开附件即可逐条
   核验），output_contract 字段全部镜像，算不出的写 missing_information 并
   列入 contract_unresolved。

输入：`/input/case.json`（case_id、任务、材料路径、听众/时长/页数、目标模板、
起始 deck、output_contract）+ 材料文件。输出：`/app/output/result.json` +
`/app/output/<case_id>/`（deck.pptx、preview/ 的 deck.pdf+PNG、
evidence_map.json、plan.json、ir.json、verify_report、audit_report、
adapt_report、change_log.md）。适用：把论文/研究材料或既有演示稿适配进指定
模板（组会/答辩/评审，含旧稿迁移）。不适用：论文精读结论生产、科研绘图美化、
学术写作润色。依赖：Python 3.8+、python-pptx；可选 PyMuPDF、poppler-utils、
LibreOffice。脚本在案例容器 `/skills/weekly-skill/scripts/`。

## 好效果：有无对比，效果如何

- **与不加载 Skill 的基础 Agent 对比**（平台同案例/同模板/同版本对照，白板
  由组织方固定）：本 Skill 把"换配色式迁移"替换为"模板上重建 + 双审计"——
  继承关系在构建后由 audit_deck/verify 逐页核实（版式名、母版数、主题
  scheme），而不是声称用了模板；溢出靠占位符几何预算截断并记录，而不是缩
  字号到不可读；旧稿拉变形的图按真实像素纵横比重放（audit 检查 ≤2% 偏差），
  而不是照搬变形；一致性审计覆盖每一页并输出 page_rows，而不是只看前三页。
- **增益的机器证据（registry_evidence）**：gain_evidence.py 对**同案例基线
  （起始 deck 报告）与 Skill 产出**做结构化对照（变形图数、备注覆盖、
  逐页审计覆盖、版式集合、审计失败数），逐指标 before/after/delta 内嵌
  result.json；基线缺失时如实判 not_verifiable，不编造增益。
- **稳定交付设计**：result.json 骨架先行 + 增量写盘（中断点也交完整可评
  结果）；P0 主路径收敛令（骨架→主字段→可解析即达可交付态→校验器→增益层，
  增益层仅剩 ≥40% 预算才跑，预算告急即定稿写 limits）；零依赖交付链
  （python-pptx 缺失 → **立即**走 pptx_minimal.py 纯 stdlib 可编辑 pptx，
  不 import pptx、不 pip install——评测沙箱无 pip → 手写 HTML → 纯文本纲要，
  一切失败也必交 result.json）；所有脚本退出码恒 0（自检失败冒泡进 status，
  不崩 harness）；预算熔断 48 请求/700 秒。
- **效率**：提取、基线、规划、适配、审计、机检、导出、自检、汇总全部脚本化
  （模型调用仅在 IR/plan 决策点，48 请求/700 秒熔断内收口）；改一处
  （IR/config/plan）即确定性复跑整链，同一输入必得同一版式（可复跑性即复核性）。
- **示例与自检**：`example/` 给出可复现的最小全链路（合成材料，
  **示例，非正式案例答案**）：目标模板（真实母版/版式）+ 含被拉伸旧图的
  起始 deck + 合成论文 → 适配 deck + 逐页审计 + 机检三元组 + 数字回证 +
  基线对照 + 证据映射 + result.json；本地自测 verify 0 fail、audit 0 fail，
  包校验全过。平台固定 3 案例的正式结果由评测方运行，本包不提交预制答案。
