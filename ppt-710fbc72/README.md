# slide-adapt Skill — 提交包说明（challenge: ppt-710fbc72）

本包为题目「学术 PPT 模板与格式适配：学术汇报：组织页面，也保留证据映射」的
提交作品：一个可被 Agent 调用的 Skill，把现有科研材料与起始演示稿**适配进
指定模板**——母版/版式/主题真实继承、版心内可解释字号阶梯、图表等比适配
（纠正拉伸）、逐页批量一致性审计、导出渲染核对，且每一页保留可回溯的材料
证据定位，成品可打开、可编辑、可放映、可被他人按记录复跑逐页核对。

## 包结构

- `SKILL.md` — Skill 本体（YAML frontmatter name/description）：适用条件、
  硬性规则 9 条、阶段 0–7 Workflow（含每步确切命令）、Validation 七项、
  Failure modes 症状表、Budget、输入输出约定。
- `scripts/` — 运行必需脚本（纯标准库 + python-pptx）：
  - `pdf_extract.py`：PDF/文本提取、图区域裁切、题注与正文引用扫描。
  - `template_inspect.py`：模板/起始 deck 基线（母版、版式、占位符几何、
    页脚/页码占位符、主题哈希、起始 deck 图片**真实像素纵横比**与
    distorted 标记）。
  - `plan_deck.py`：听众/时长/页数硬上限驱动的确定性页级规划。
  - `adapt_deck.py`：**核心**——输出从目标模板打开（继承真实发生），每页选
    模板版式写占位符；字号阶梯 title 24/body 16/caption 10（硬下限 18/14/
    10）；图按真实纵横比 contain/cover 适配（占位符框不符时等比重放，裁剪
    记录）；起始 deck 图片自动导出迁移（deckfig id）；页脚写入 FOOTER 占位
    符；溢出截断逐条记录；**逐页偏差记录**（版式/占位符/字号/图参数/截断）。
  - `audit_deck.py`：**批量一致性**——对**每一页**审计版式继承、母版数、
    主题 clrScheme/fontScheme、占位符使用、字号阶梯、标题溢出、图纵横比
    （≤2% 偏差）、图号与题注一致、页脚继承、备注覆盖，输出
    all_pages_audited 标志与逐页 page_rows。
  - `render_preview.py`：PPTX → PDF/PNG 预览（soffice→libreoffice→unoconv→
    PowerPoint 转换链，缺失如实记录，绝不伪造预览）。
  - `verify.py`：独立自检（引用逐字溯源、图绑定、页数/时长/叙事顺序、备注
    分离、模板继承双向校验、占位符使用、字号阶梯、图纵横比、批量审计、
    溢出诚实、导出件、result.json 契约与状态诚实）。
  - `compose_result.py`：result.json + evidence_map.json；coverage 六要素
    （含结果根镜像）；adaptation + per_page_deviation 块；output_contract
    字段镜像；status 由 verify/渲染证据决定。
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
| | 结果完整性 5 | 从封面到结论+QA+备用页全页型覆盖（plan_deck）；coverage 六要素（主线/页结构/图引用/讲解逻辑/模板约束/导出渲染）逐项给文件；outputs 列出 deck/pdf/png/adapt/audit |
| | 结果可核验性 5 | `adapt_report.json` 逐页偏差记录 + `audit_report.json` 逐页 page_rows + `evidence_map.json` 页级金标准 + `verify_report.json` 逐项 pass/warn/fail；同一输入确定性复跑（USAGE 命令链） |
| 使用增益 25 | 质量增益 15 | 机制性防错：溢出按占位符几何预算截断（记录 at_pt），禁静默缩字号；旧稿拉变形的图按真实纵横比纠正；页脚/页码继承版式占位符，全部页面统一处理（不止前三页） |
| | 效率增益 5 | 全链脚本化，模型请求 ≤10 次/案例（Budget 段）；改 IR/config 确定性复跑整链；起始 deck 图片自动导出，无需手工搬运 |
| | 增益可验证性 5 | `docs/USAGE.md` + `example/README.md` 可复跑命令链；平台同案例对照由组织方白板执行（本包不提交预制答案） |
| 创新增益 15 | 新增能力 5 | 模板套用层：模板基线（template_report）→ 模板上重建 → 双向审计的「继承闭环」；图纵横比感知的 contain/cover 适配 + 旧稿变形检测；逐页批量审计（all_pages_audited） |
| | 方法改进 5 | 字号/间距阶梯显式化（24/16/10 + 硬下限）；图容器等比/裁剪的确定性规则与参数记录；生成（adapt_deck）与审计（audit_deck）与自检（verify）三个独立脚本互查 |
| | 创新证据 5 | `SUBMISSION.md` 好效果对比说明；Failure modes 覆盖题面列出的六类失败（整段粘贴/静默缩字号/图拉伸/只修前三页/字体替换/图丢失）；example 全链复现 |
| 可靠体验 10 | 调用与易用性 3 | SKILL.md Workflow 每步确切命令；docs/USAGE.md 三种输入形态；example README 一条条可跑 |
| | 运行稳定性 4 | 全部脚本降级路径明确（无 fitz/无 soffice/无字体）；重复运行确定性；verify 独立复检 |
| | 异常处理 3 | Failure modes 表：模板缺版式/占位符缺失/文本框溢出/字体缺失/图表源文件失效/导出失败/页数超限/材料缺失 |
| 生态贡献 10 | 文档完整性 3 | SKILL.md + docs/SCHEMA+USAGE+CHECKLIST + SUBMISSION.md |
| | 资源可复用性 4 | Skill 本体、模板基线/适配/审计/自检脚本、schema、example 生成器（换任何模板+材料重跑） |
| | 分享推广价值 3 | GitHub 公开链接（GITHUB_URL.txt）+ 可复跑示例 + 模板适配规则与实践沉淀 |
| GitHub 附加分 5 | 公开作品链接 5 | `GITHUB_URL.txt` 第一行链接，评审未登录可打开 |

## 运行依赖

Python 3.8+、python-pptx（`pip install python-pptx`）；可选 PyMuPDF、
poppler-utils（pdftotext/pdftoppm）、LibreOffice（预览导出）。案例容器按题目
resources 提供 scientific-python、pdf-text-tool、pdf-render-tool、
office-renderer、font-discovery。
