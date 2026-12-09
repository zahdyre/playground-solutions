# paper2slides Skill — 提交包说明（challenge: ppt-c7b80f0d）

本包为题目「论文转学术 PPT：学术汇报：组织页面，也保留证据映射」的提交作品：
一个可被 Agent 调用的 Skill，把论文/科研材料组织成主线成立、页序可讲、证据
可回溯、模板合规、可编辑可放映的学术汇报产物。

## 包结构

- `SKILL.md` — Skill 本体（YAML frontmatter name/description）：适用条件、
  硬性规则、阶段 0–5 Workflow（含每步确切命令）、Validation 七项、Failure
  modes 症状表、Budget、输入输出约定。
- `scripts/` — 运行必需脚本（纯标准库 + python-pptx）：
  - `pdf_extract.py`：PDF 文本/页图提取、图区域裁切（PyMuPDF bbox）、题注与
    正文引用扫描（captions.json），工具缺失如实降级。
  - `template_inspect.py`：模板/起始 deck 基线（母版、版式、占位符几何、
    默认字体、主题哈希、既有页面基线）。
  - `plan_deck.py`：听众/时长/页数硬上限驱动的确定性页级规划（一页一主张、
    图绑定、讲法型备注、预期问答、取舍记录、时间分配）。
  - `build_pptx.py`：规划 → 可编辑 PPTX；模板模式（只用模板母版/版式/占位符）
    与起始 deck 原位改写模式；图插入+图注/诚实占位；溢出预算与逐条记录；
    CJK 字体 latin+ea。
  - `render_preview.py`：PPTX → PDF/PNG 预览（soffice→libreoffice→unoconv→
    PowerPoint 转换链，缺失如实记录）。
  - `verify.py`：独立自检（引用逐字溯源、图绑定与题注、页数/时长/叙事顺序、
    备注分离、模板合规（母版数/版式名/主题哈希）、溢出诚实、导出件、
    result.json 契约与状态诚实）。
  - `compose_result.py`：result.json + evidence_map.json 汇总；output_contract
    字段镜像；coverage 六要素落 coverage 并在结果根镜像；answer 块；status
    由 verify/渲染证据决定。
- `docs/` — `SCHEMA.md`（IR/配置/规划/证据映射/结果/模板报告 schema）、
  `USAGE.md`（完整调用流程、两种生成模式、依赖与边界）、`CHECKLIST.md`
  （包卫生 + 功能自测检查单）。
- `example/` — 最小调用示例（合成材料，**示例，非正式案例答案**）：示例论文、
  IR、配置、输入生成脚本（运行时生成演示模板与起始 deck），README 给可复现
  命令。
- `GITHUB_URL.txt` — 作品公开链接（提交包根，第一行）。
- `SUBMISSION.md` — 好任务/好作品/好效果三段说明。

## 评分维度 → 对应产出（对照表）

| 评分维度 | 评分点（分值） | 本包对应产出（文件/字段） |
|---|---|---|
| 实际效果 40 | 任务完成度 15 | `scripts/plan_deck.py` 节权重+一页一主张（不按段落搬运）；`example/example_ir.json`→`plan.json` 主线重组示范；result.json `narrative`/`slides` 逐页 claim |
| | 结果正确性 15 | `scripts/verify.py` 引用逐字溯源（quote 未命中源文即 FAIL）+ 图绑定（引用图必须存在于材料且有逐字题注）+ 数字出现在 quote；IR `figures[].kind` 防示意图当数据 |
| | 结果完整性 5 | result.json `coverage` 六要素逐项给文件；`evidence_map.json` 页级映射；`outputs` 列出 pptx/pdf/png |
| | 结果可核验性 5 | `docs/SCHEMA.md` evidence_map 页级金标准 schema；`change_log.md` 取舍记录；`verify_report.json` 逐项 pass/warn/fail；导出件 deck.pdf+PNG |
| 使用增益 25 | 质量增益 15 | 引用先行约束 + 模板合规双向校验（template_report 基线 vs 构建后母版数/版式名/主题哈希比对）；备注由讲法规则生成 |
| | 效率增益 5 | 全链脚本化，模型请求 ≤10 次/案例（Budget 段）；改 IR/config 确定性复跑，同一输入同一版式 |
| | 增益可验证性 5 | `docs/USAGE.md` 完整命令链可复跑；`example/README.md` 端到端示例；平台同案例对照由组织方白板执行（本包不提交预制答案） |
| 创新增益 15 | 新增能力 5 | 论文图表定位+页级引用（pdf_extract 图裁切+captions.json+figure_manifest）；模板占位符约束排版；备注与页面内容分离生成 |
| | 方法改进 5 | IR→规划→生成→自检四段分离，生成/自检两个独立脚本；溢出按占位符几何预算而非静默缩字号 |
| | 创新证据 5 | `SUBMISSION.md` 好效果对比说明；Failure modes 覆盖通用工具盲区；example 复现 |
| 可靠体验 10 | 调用与易用性 3 | `SKILL.md` Workflow 每步确切命令；`docs/USAGE.md`；example README 一条条可跑 |
| | 运行稳定性 4 | 全部脚本降级路径明确（无 fitz/无 soffice/无字体）；重复运行确定性；verify 独立复检 |
| | 异常处理 3 | Failure modes 表：无文本层/图无法定位/公式为图片/占位符不足/字体缺失/无转换器/页数超限/材料缺失 |
| 生态贡献 10 | 文档完整性 3 | SKILL.md + docs/SCHEMA+USAGE+CHECKLIST + SUBMISSION.md |
| | 资源可复用性 4 | Skill 本体、schema、规划/生成/自检脚本、example 生成器（可换任何论文重跑） |
| | 分享推广价值 3 | GitHub 公开链接（GITHUB_URL.txt）+ 可复跑示例 + 真实汇报流程经验沉淀 |
| GitHub 附加分 5 | 公开作品链接 5 | `GITHUB_URL.txt` 第一行链接，评审未登录可打开 |

## 运行依赖

Python 3.8+、python-pptx（`pip install python-pptx`）；可选 PyMuPDF、
poppler-utils（pdftotext/pdftoppm）、LibreOffice（预览导出）。案例容器按题目
resources 提供 scientific-python、pdf-text-tool、pdf-render-tool、
office-renderer、font-discovery。
