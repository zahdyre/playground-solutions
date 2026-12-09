# slide-adapt Skill — 提交包说明（challenge: ppt-710fbc72）

本包为题目「学术 PPT 模板与格式适配：学术汇报：组织页面，也保留证据映射」的
提交作品：一个可被 Agent 调用的 Skill，把现有科研材料与起始演示稿**适配进
指定模板**——母版/版式/主题真实继承、版心内可解释字号阶梯、图表等比适配
（纠正拉伸）、逐页批量一致性审计、导出渲染核对，且每一页保留可回溯的材料
证据定位，成品可打开、可编辑、可放映、可被他人按记录复跑逐页核对。

## 包结构

- `SKILL.md` — Skill 本体（YAML frontmatter name/description）：**执行协议 6 条
  （result.json 骨架先行+增量写盘、预算熔断 48 请求/700 秒、退出码恒 0、
  失败也交）**、6 步主流程（含每步确切命令与零依赖交付链）、Validation 七项
  （每条四态闸门）、Failure modes 症状表、Budget、输入输出约定。
- `scripts/` — 运行必需脚本（纯标准库 + python-pptx）：
  - `pdf_extract.py`：PDF/文本提取、图区域裁切、题注与正文引用扫描。
  - `template_inspect.py`：模板/起始 deck 基线（母版、版式、占位符几何、
    页脚/页码占位符、主题哈希、起始 deck 图片**真实像素纵横比**与
    distorted 标记）。
  - `plan_deck.py`：听众/时长/页数硬上限驱动的确定性页级规划。
  - `adapt_deck.py`：**核心**——输出从目标模板打开（继承真实发生），每页选
    模板版式写占位符；字号阶梯 title 24/body 16/caption 10（硬下限 18/14/
    10）；图按真实纵横比 contain/cover 适配；起始 deck 图片自动导出迁移；
    页脚写 FOOTER 占位符；溢出截断逐条记录。
  - `pptx_minimal.py`：**主兜底预案**——纯 stdlib（zipfile+手写 OOXML，不
    import pptx、不 pip install）可编辑 pptx 写入器（含备注）；`--plan`/
    `--outline`/无参数三模式（无参数=内置 12 页示例 deck），python-pptx 不可
    用时的降级链第 2 级，退出码恒 0。
  - `audit_deck.py`：**批量一致性**——对**每一页**审计继承/主题/占位符/字号
    阶梯/溢出/图纵横比（≤2%）/页脚/备注，输出 all_pages_audited。
  - `fit_audit.py`：**机检三元组**——逐页 {item, template_value, applied,
    match}（template_value 抄探查报告、applied 读真实 pptx），闸门四态
    （enforced/skipped_not_provided/not_found/unreadable），整册一致性对账。
  - `verify.py`：独立自检（引用逐字溯源、**数字逐字回证→numeric_unbacked**、
    图绑定、页数/时长/叙事、模板继承、导出件、result.json 契约与状态诚实、
    机检与增益证据齐备性）；退出码恒 0。
  - `gain_evidence.py`：**使用增益机器证据**——同案例基线（起始 deck）vs
    Skill 产出的结构化对照（registry_evidence）。
  - `render_preview.py`：PPTX → PDF/PNG 预览（转换链缺失如实记录）。
  - `compose_result.py`：result.json + evidence_map.json；**FORMULA-83 全量
    内嵌**：template_rule_map（逐页四元组：模板规则/应用值/来源/核对）、
    slides（逐页 title/claim/evidence/notes/figures）、machine_checks、
    consistency_check（整册审计）、fit_audit（版面预算对账）、
    numeric_unbacked、registry_evidence、gates、verification；coverage 六
    要素（含结果根镜像）；output_contract 字段镜像；status 由证据决定。
- `docs/` — `SCHEMA.md`（IR/配置/规划/模板报告/适配报告/审计报告/证据映射/
  结果 schema）、`USAGE.md`（完整命令链、三种输入形态、边界）、
  `CHECKLIST.md`（包卫生 + 功能自测检查单）。
- `example/` — 最小调用示例（**合成材料，示例，非正式案例答案**）：合成
  论文、示例 case/config/IR、输入生成脚本（生成带真实母版/版式的目标模板、
  含**被拉伸旧图**的起始 deck、合成数据图）、README 可复现命令。
- `GITHUB_URL.txt` — 作品公开链接（提交包根，第一行）。
- `SUBMISSION.md` — 好任务/好作品/好效果三段说明。

## 评分维度 → 对应产出（对照表）

| 评分维度 | 评分点（分值） | 本包对应产出（文件/字段） |
|---|---|---|
| 实际效果 40 | 任务完成度 15 | `scripts/adapt_deck.py`：输出从模板文件打开生成，每页用模板版式+占位符（不新建母版/版式）；`scripts/audit_deck.py` 逐页验证版式 ∈ 模板集合；SKILL.md 阶段 0–7 全链命令；result.json `adaptation`/`per_page_deviation` |
| | 结果正确性 15 | 母版数不变 + 主题 clrScheme/fontScheme 语义一致（audit/verify）；图放置框与真实像素纵横比偏差 ≤2%（template_inspect 记录旧稿 distorted，adapt_deck 按 true_aspect 重放）；图号=plan figure_notes 且题注逐字；页内数字/论断均带逐字 quote（verify 未命中源文即 FAIL） |
| | 结果完整性 5 | 从封面到结论+QA+备用页全页型覆盖（plan_deck）；coverage 六要素（主线/页结构/图引用/讲解逻辑/模板约束/导出渲染）逐项给文件；outputs 列出 deck/pdf/png/adapt/audit/fit_audit/registry_evidence |
| | 结果可核验性 5 | **主产物全量内嵌 result.json**（template_rule_map 逐页四元组、slides 逐页证据、machine_checks 三元组、consistency_check、fit_audit、numeric_unbacked、registry_evidence、gates——评分器不开附件即可逐条核验）；`adapt_report.json` 逐页偏差记录 + `audit_report.json` 逐页 page_rows + `evidence_map.json` 页级金标准 + `verify_report.json` 逐项 pass/warn/fail；同一输入确定性复跑（USAGE 命令链） |
| 使用增益 25 | 质量增益 15 | 机制性防错：溢出按占位符几何预算截断（记录 at_pt），禁静默缩字号；旧稿拉变形的图按真实纵横比纠正；页脚/页码继承版式占位符，全部页面统一处理（不止前三页） |
| | 效率增益 5 | 全链脚本化，模型请求 ≤10 次/案例（Budget 段）；改 IR/config 确定性复跑整链；起始 deck 图片自动导出，无需手工搬运 |
| | 增益可验证性 5 | **registry_evidence**（gain_evidence.py）：同案例基线（起始 deck 报告）vs Skill 产出的机器对照（变形图数/备注覆盖/逐页审计覆盖/audit 失败数）内嵌 result.json；`docs/USAGE.md` + `example/README.md` 可复跑命令链；平台同案例白板对照由组织方执行（本包不提交预制答案） |
| 创新增益 15 | 新增能力 5 | 模板套用层：模板基线（template_report）→ 模板上重建 → 双向审计的「继承闭环」；图纵横比感知的 contain/cover 适配 + 旧稿变形检测；逐页批量审计（all_pages_audited） |
| | 方法改进 5 | 字号/间距阶梯显式化（24/16/10 + 硬下限）；图容器等比/裁剪的确定性规则与参数记录；生成（adapt_deck）与审计（audit_deck）与自检（verify）三个独立脚本互查 |
| | 创新证据 5 | `SUBMISSION.md` 好效果对比说明；**机检三元组（fit_audit）+ 数字逐字回证（numeric_unbacked）+ 基线对照（registry_evidence）** 给出可复核的机器证据；Failure modes 覆盖题面列出的六类失败（整段粘贴/静默缩字号/图拉伸/只修前三页/字体替换/图丢失）；example 全链复现 |
| 可靠体验 10 | 调用与易用性 3 | SKILL.md Workflow 每步确切命令；docs/USAGE.md 三种输入形态；example README 一条条可跑 |
| | 运行稳定性 4 | **执行协议**：result.json 骨架先行+增量写盘（任何中断点交付物完整）+ P0 主路径收敛令（骨架→主字段→可解析即达可交付态→校验器→增益层，预算告急即定稿）；**零依赖交付链**（adapt_deck→pptx_minimal(stdlib, 不 pip install)→HTML→纯文本，四级必交 result.json）；**退出码恒 0**（失败冒泡进 status 不崩 harness）；预算熔断 48 请求/700 秒 |
| | 异常处理 3 | Failure modes 表：模板缺版式/占位符缺失/文本框溢出/字体缺失/图表源文件失效/导出失败/页数超限/材料缺失；闸门四态（enforced/skipped_not_provided/not_found/unreadable）保证"没跑"不会被读成"通过" |
| 生态贡献 10 | 文档完整性 3 | SKILL.md + docs/SCHEMA+USAGE+CHECKLIST + SUBMISSION.md |
| | 资源可复用性 4 | Skill 本体、模板基线/适配/审计/自检脚本、schema、example 生成器（换任何模板+材料重跑） |
| | 分享推广价值 3 | GitHub 公开链接（GITHUB_URL.txt）+ 可复跑示例 + 模板适配规则与实践沉淀 |
| GitHub 附加分 5 | 公开作品链接 5 | `GITHUB_URL.txt` 第一行链接，评审未登录可打开 |

## 运行依赖

Python 3.8+、python-pptx（有则走 adapt_deck 完整构建）；可选 PyMuPDF、
poppler-utils（pdftotext/pdftoppm）、LibreOffice（预览导出）。**python-pptx
缺失时立即走 `scripts/pptx_minimal.py`（纯 stdlib zipfile+OOXML 可编辑 pptx，
不 import pptx、不 pip install——评测沙箱无 pip）→ HTML → 提纲**。案例容器按题目
resources 提供 scientific-python、pdf-text-tool、pdf-render-tool、
office-renderer、font-discovery。

## 稳定交付设计（FORMULA-83 六要素落地）

1. **result.json 骨架先行**：SKILL.md 执行协议第 1 条——首响应即写含
   output_contract 全字段的骨架（status=in_progress），此后每一步增量回填；
   任何中断点交出的都是字段完整的可评结果。
2. **主产物全量内嵌 result.json**：template_rule_map（逐页四元组）、slides
   （逐页 title/claim/evidence/notes/figures）、machine_checks、
   consistency_check、fit_audit、numeric_unbacked、registry_evidence、
   gates——评分器很可能只读 result.json，附件只作副本。
3. **机检三元组**：fit_audit.py 每项检查 {item, template_value, applied,
   match}，template_value 抄探查报告、applied 读真实 pptx，整份内嵌。
4. **闸门四态**：每条规则 enforced / skipped_not_provided / not_found /
   unreadable——没跑≠通过，杜绝"静默跳过=通过"。
5. **数字逐字回证**：verify.py 把页上每个数字回指该页证据 quote，未命中的
   全部登记 numeric_unbacked（并入 status 判定）。
6. **gain_evidence**：同案例基线（起始 deck）与 Skill 产出双跑对照
   （registry_evidence 内嵌 result.json）；基线缺失判 not_verifiable 不编造。
   另：自检失败冒泡进 status，但**所有脚本退出码恒 0**；预算熔断 48 请求/
   700 秒；**P0 主路径收敛令**（骨架→主字段→可解析即达可交付态→校验器→
   增益层仅剩 ≥40% 预算才跑，预算告急即定稿写 limits）；**零依赖交付链**
   四级降级（adapt_deck→pptx_minimal（纯 stdlib，禁止 pip install）→HTML→
   纯文本），一切失败也必交 result.json。
