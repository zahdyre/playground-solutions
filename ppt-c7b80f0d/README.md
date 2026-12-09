# paper2slides Skill — 提交包说明（challenge: ppt-c7b80f0d）

本包为题目「论文转学术 PPT：学术汇报：组织页面，也保留证据映射」的提交作品：
一个可被 Agent 调用的 Skill，把论文/科研材料组织成主线成立、页序可讲、证据
可回溯、模板合规、可编辑可放映的学术汇报产物。

核心机制（FORMULA-83）：**result.json 骨架先行+增量写盘**；**主产物全量内嵌**
（deliverable.slides 逐页 title/claim/bullets/figures/notes/evidence，机器
生成，评审不开附件即可核对）；**构建前 PLAN 闸门**（quote 逐字回证 + 数字回证
numeric_unbacked + 证据覆盖，fail 必修才准构建）；**机检三元组** {item,
template_value, applied, match}；**闸门四态**（enforced/skipped_not_provided/
not_found/unreadable，未跑 ≠ 通过）；**gain_evidence 基线 vs Skill 双跑**
（registry_evidence 内嵌）；**零依赖 4 级交付链**（脚本→pptx_minimal.py 纯
stdlib 兜底（zipfile+OOXML 可编辑 pptx，不 import pptx、不 pip install）→HTML→
纯文本提纲，一切失败也必交 result.json）；**脚本退出码恒 0**、熔断 48 请求/
700 秒。

## 包结构

- `SKILL.md` — Skill 本体（YAML frontmatter name/description）：执行协议置顶
  （含 P0 主路径收敛令）、零依赖交付链（pptx_minimal.py stdlib 兜底为主预案）、
  6 步 Workflow（每步确切
  命令）、result.json 终稿 schema、闸门四态、异常处置/降级链表、最小示例、
  交付自查清单、最小可运行自检清单（5 条复制即跑）。
- `scripts/` — 运行必需脚本（纯标准库 + python-pptx，全部退出码恒 0）：
  - `pdf_extract.py`：PDF 文本/页图提取、图区域裁切（PyMuPDF bbox）、题注与
    正文引用扫描（captions.json），工具缺失如实降级。
  - `template_inspect.py`：模板/起始 deck 基线（母版、版式、占位符几何、
    主题字体 major/minor latin+ea、accent 配色、主题哈希、既有页面基线）；
    python-pptx 缺失时仍用标准库输出主题部分（ok:false，退出码 0）。
  - `plan_deck.py`：听众/时长/页数硬上限驱动的确定性页级规划（一页一主张、
    图绑定、讲法型备注、预期问答、取舍记录、时间分配；限制页在主线）。
  - `verify.py`：**双模式闸门中枢**——PLAN 构建前闸门（quote 逐字回证 +
    数字回证 + 证据覆盖 + 页面卫生，四态输出，slides_embed 机器生成）与
    构建后校验（页数/文本/备注/图/几何、模板合规、导出件、契约镜像、
    template_fit 三元组）；退出码恒 0。
  - `build_pptx.py`：规划 → 可编辑 PPTX；模板模式（只用模板母版/版式/占位符，
    主题真实继承 font_mode=theme_inherit）与起始 deck 原位改写模式；图插入+
    图注/诚实占位；溢出几何预算与逐条记录。
  - `render_preview.py`：PPTX → PDF/PNG 预览（soffice→libreoffice→unoconv→
    PowerPoint 转换链，缺失如实记录 no_renderer）。
  - `compose_result.py`：result.json + evidence_map.json 汇总；deliverable.
    slides 全量内嵌；gates/template_fit/registry_evidence/degrade_chain 内嵌；
    output_contract 字段镜像；coverage 六要素落 coverage 并在结果根镜像；
    answer 块；status 由 verify/渲染证据决定。
  - `gain_evidence.py`：基线（无证据映射）vs Skill 双跑，quote 逐字可回证率、
    数值有据率、相对基线人工核对削减量，写 registry_evidence。
  - `pptx_minimal.py`：**主兜底预案**——纯 stdlib（zipfile+手写 OOXML，不
    import pptx、不 pip install）可编辑 pptx 写入器；`--plan`/`--outline`/
    无参数三种模式（无参数=内置 12 页示例 deck）；每页标题+主张+要点+图注/
    证据行+整页备注，退出码恒 0，报告记 inheritance=standalone_minimal_fallback。
- `docs/` — `SCHEMA.md`（IR/配置/规划/证据映射/结果/gate/模板/构建报告
  schema）、`USAGE.md`（完整调用流程、两种生成模式、降级链、依赖与边界）、
  `CHECKLIST.md`（包卫生 + 正例负例功能自测检查单）。
- `example/` — 最小调用示例（合成材料，**示例，非正式案例答案**）：示例论文、
  IR、配置、输入生成脚本（运行时生成演示模板与起始 deck），README 给可复现
  命令（含闸门负例与降级链自测）。
- `GITHUB_URL.txt` — 作品公开链接（提交包根，第一行）。
- `SUBMISSION.md` — 好任务/好作品/好效果三段说明。

## 评分维度 → 对应产出（对照表）

| 评分维度 | 评分点（分值） | 本包对应产出（文件/字段） |
|---|---|---|
| 实际效果 40 | 任务完成度 15 | `scripts/plan_deck.py` 节权重+一页一主张+限制页主线（不按段落搬运）；result.json `narrative`/`deliverable.slides` 逐页 claim |
| | 结果正确性 15 | `scripts/verify.py` PLAN 闸门 quote 逐字回证（改写即 fail）+ 数字回证（numeric_unbacked 登记）+ 图绑定（引用图必须存在且有逐字题注）+ IR `figures[].kind` 防示意图当数据 |
| | 结果完整性 5 | result.json `coverage` 六要素逐项给文件；`deliverable.slides` 全量内嵌；`evidence_map.json` 页级映射；`outputs` 列出 pptx/pdf/png |
| | 结果可核验性 5 | `docs/SCHEMA.md` 页级金标准 schema；`gate_report/verify_report` 逐项四态/三元组；`change_log.md` 取舍记录；导出件 deck.pdf+PNG |
| 使用增益 25 | 质量增益 15 | 引用先行约束 + 模板双向校验（template_inspect 基线 vs 构建后 template_fit 三元组 + 主题哈希）；备注由讲法规则生成 |
| | 效率增益 5 | 全链脚本化，模型请求 ≤10 次/案例；改 IR/config 确定性复跑，同一输入同一版式 |
| | 增益可验证性 5 | `scripts/gain_evidence.py` 同输入基线 vs Skill 双跑（registry_evidence：quote 可回证率、数值有据率、人工核对削减率）；`example/README.md` 端到端可复跑 |
| 创新增益 15 | 新增能力 5 | 论文图表定位+页级引用；模板占位符约束排版+主题真实继承（font_mode）；备注与页面内容分离生成；零依赖 4 级交付链 |
| | 方法改进 5 | IR→规划→闸门→生成→自检五段分离，生成/自检两个独立脚本；溢出按占位符几何预算而非静默缩字号；机检三元组 |
| | 创新证据 5 | `SUBMISSION.md` 好效果对比说明；Failure modes 覆盖通用工具盲区；example 复现+负例 |
| 可靠体验 10 | 调用与易用性 3 | `SKILL.md` Workflow 每步确切命令；`docs/USAGE.md`；example README 一条条可跑 |
| | 运行稳定性 4 | 全部脚本降级路径明确（无 fitz/无 soffice/无 python-pptx/无字体）；脚本退出码恒 0；重复运行确定性 |
| | 异常处理 3 | Failure modes 表：无文本层/图无法定位/公式为图片/占位符不足/字体缺失/无转换器/页数超限/材料缺失 |
| 生态贡献 10 | 文档完整性 3 | SKILL.md + docs/SCHEMA+USAGE+CHECKLIST + SUBMISSION.md |
| | 资源可复用性 4 | Skill 本体、schema、规划/闸门/生成/自检/增益脚本、example 生成器（可换任何论文重跑）；verify PLAN 可独立复用于任意「计划→闸门」场景 |
| | 分享推广价值 3 | GitHub 公开链接（GITHUB_URL.txt）+ 可复跑示例 + 真实汇报流程经验沉淀 |
| GitHub 附加分 5 | 公开作品链接 5 | `GITHUB_URL.txt` 第一行链接，评审未登录可打开 |

## 运行依赖

Python 3.8+、python-pptx（有则走 L1 完整构建）；可选 PyMuPDF、
poppler-utils（pdftotext/pdftoppm）、LibreOffice（预览导出）。**python-pptx
缺失时立即走 `scripts/pptx_minimal.py`（纯 stdlib zipfile+OOXML 可编辑 pptx，
不 import pptx、不 pip install——评测沙箱无 pip）→ HTML → 提纲，result.json
永远交付**。案例
容器按题目 resources 提供 scientific-python、pdf-text-tool、pdf-render-tool、
office-renderer、font-discovery。
