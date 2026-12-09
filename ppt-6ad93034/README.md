# academic-slides-gen-edit — 学术 PPT 生成与编辑 Skill（ppt-6ad93034）

把科研材料组织成可讲、可核验、可编辑、可迭代回退的学术汇报。与同组兄弟题
（c7b80f0d 论文转 PPT、710fbc72 模板格式适配）的差异定位：**本题同时覆盖
「生成」与「编辑」两条链**——既能按实际母版/版式模板生成整册，也能原位改写
既有起始演示文稿，并交付逐页 before/after diff、版本快照与回退记录、以及
固定的听众/时长/页数约束下的页级规划（每页叙事角色）。

## 目录结构

```
SKILL.md               Skill 本体（frontmatter + 三模式最小路径卡 + 听众速查表 +
                       硬性规则 + Workflow + Validation 硬伤/可降级分层 +
                       Failure modes + Budget）
scripts/build_pptx.py  生成（--template）/编辑（--start-deck）/兜底（blank）构建器：
                       逐页 diff、版本快照、溢出守护、CJK 字体、图绑定
                       （可选加速器，有降级链）
scripts/render_preview.py   PPTX→PDF/PNG 预览（soffice→libreoffice→unoconv→
                        office-renderer→PowerPoint COM；失败不阻塞）
scripts/verify.py      独立自检：硬伤项 fail（页数超限/claim 无证据/结构 diff
                       异常/契约缺字段/status 不诚实）+ 可降级项 warn（转换器/
                       字体/备注轻度不合规）；edit 模式检查 result.json
                       change_records 的 per_page 逐页对照表
scripts/selfcheck.py   提交包自检：包规则硬伤 fail（文件数/体积/UTF-8/JSON/
                       frontmatter/GITHUB_URL）+ 环境探测 warn（python-pptx/
                       转换器/字体，可降级）
docs/SCHEMA.md         ir/plan/result JSON 结构（speak_seconds、30 秒应答骨架、
                       change_records.per_page 逐页对照表）
docs/USAGE.md          调用步骤、输入输出、限制、失败处理
docs/CHECKLIST.md      每案例交付前逐项核对
example/               合成示例（示例，非正式案例答案）+ 运行时输入生成脚本
README.md              本文件（评分维度对照表见下）
SUBMISSION.md          好任务/好作品/好效果
GITHUB_URL.txt         GitHub 公开链接
```

## 本轮增量（v3，针对「实际效果 40 分」）

1. **三模式最小路径卡**（SKILL.md）：blank/template/start-deck 各一张 5 步卡，
   每步「做什么 → 产物 → 失败去哪」，Harness Agent 任何模式下 30 秒内知道
   下一步 → 任务完成度（固定案例实际跑通率）。
2. **edit 模式改写页 before/after 逐页对照表升为主流程必产物**：result.json
   change_records.per_page 逐页写页号/改了什么/保留了什么，verify.py 缺表即
   硬伤 fail → 结果可核验性 + 质量增益（可核验的编辑过程）。
3. **吸收兄弟题评委偏好**（与 skill-20870c35 v3 对齐）：每页备注 what-to-say
   口语规范 + speak_seconds 时间演练（正页合计 ≤ 时限×60 秒）+ 三种听众速查表
   + 问答 30 秒应答骨架 {direct,evidence_page,limit} → 任务完成度/讲解逻辑。
4. **自检分层**：verify.py 把「硬伤项」（fail 即 status 不得 success）与
   「可降级项」（环境/质量 warn，记 limits）分开，报告 JSON 加
   hard_failures/degradable_warnings 两键；selfcheck.py 加环境探测 warn →
   运行稳定性 + 异常处理。

## 评分维度 → 对应产出（对照表）

| 题面评分维度/评分点 | 分值 | 本包对应产出 |
|---|---|---|
| 实际效果 · 任务完成度（可打开的学术演示稿：页数、页序、每页叙事角色、备注、导出件） | 15 | SKILL.md 三模式最小路径卡（30 秒知道下一步）+ 硬性规则 3/4/7；每页 speak_seconds 时间演练、what-to-say 口语备注；build_pptx.py（页序/role/备注写入）；render_preview.py（PDF/PNG）；docs/CHECKLIST.md |
| 实际效果 · 结果正确性（数字/图表/图注/引用编号与原文一致，无编造取整） | 15 | SKILL.md 硬性规则 1/2/5；verify.py「引用逐字溯源 + 图绑定 + caption 校验」；ir.json 的 evidence{quote,source_loc} 强制数字在 quote 里；claim 无证据 = 硬伤 fail |
| 实际效果 · 结果完整性（论文主线、页结构、图表引用、讲解逻辑、模板约束、导出渲染六要素） | 5 | result.json 的 coverage 六要素（对象+根镜像）；听众速查表（节比重）+ qa 30 秒应答骨架；verify.py check_result |
| 实际效果 · 结果可核验性（源文件、页级金标准、导出件、逐页 diff、运行日志、版本记录） | 5 | **change_records.per_page 逐页对照表（edit 模式主流程必产物，v3 增量）**；build_report.json 的 per_slide_diff/untouched_slides/overflows；versions/ 快照 + versions.json；change_log.md；evidence_map.json；preview/ |
| 使用增益 · 质量增益（同输入同模板下页面质量提升） | 15 | 硬性规则 1-8（不补造/逐页溯源/一页一主张/图绑定/口语备注分离）；verify.py 硬伤/可降级分层独立把关；SUBMISSION.md「好效果」说明对照方式 |
| 使用增益 · 效率增益（减少返工/重排/导出复查轮次） | 5 | 版本快照+回退（改坏一键恢复）；逐页对照表让评委/作者只复查改动页；溢出守护减少导出后返工；三模式路径卡减少 Harness 试错 |
| 使用增益 · 增益可验证性（公平对照） | 5 | 可复跑：全部脚本参数化、报告落盘；verify_report 逐项 pass/warn/fail 分硬伤/可降级两节可复核 |
| 创新增益 · 新增能力（页序规划、模板槽位填充、图表数据绑定、局部编辑） | 5 | build_pptx.py 槽位填充+图绑定+edit 模式局部改写（未涉及页不动） |
| 创新增益 · 方法改进（内容取舍、槽位约束、编辑定位、导出校验） | 5 | 叙事角色规划 + speak_seconds 时间演练、tradeoffs 取舍记录、逐页 diff 编辑定位、导出完整性检查 |
| 创新增益 · 创新证据（相对基础 Agent/现有方案的边界与价值） | 5 | SUBMISSION.md「好效果」+ README 差异定位（生成+编辑+版本回退是基础 Agent 不稳定实现的环节） |
| 可靠体验 · 调用与易用性（正确触发，按说明跑通） | 3 | SKILL.md frontmatter（name/description）+ 三模式最小路径卡 + Workflow 编号步骤 + docs/USAGE.md |
| 可靠体验 · 运行稳定性（不同论文类型/模板/重复运行不塌版） | 4 | 溢出守护、字体自动发现、模板只读不改、降级链（脚本失败→模型手工）；自检硬伤/可降级分层让环境缺口不误判为交付失败 |
| 可靠体验 · 异常处理（缺图/位图无法取数/模板槽位不足/字体缺失/页数超限/导出失败） | 3 | SKILL.md Failure modes 症状→动作表（页数超限=硬伤必须修；转换器/字体=warn 记 limits） |
| 生态贡献 · 文档完整性（使用说明/依赖/参数/示例/限制/已知问题） | 3 | docs/USAGE.md + docs/SCHEMA.md + docs/CHECKLIST.md + example/README.md |
| 生态贡献 · 资源可复用性（作品本体、模板、页级骨架、脚本、金标准） | 4 | scripts/ 四脚本可直接复用；SCHEMA 提供页级骨架（含 per_page 对照表模板）；example 提供完整调用链 |
| 生态贡献 · 分享推广价值（案例、方法沉淀） | 3 | GitHub 公开仓库目录 + SUBMISSION.md 方法说明 |
| GitHub 公开作品链接 | +5 | GITHUB_URL.txt 第一行 |

## 依赖与运行环境

- python-pptx（`python3 -m pip install python-pptx`）；Python ≥ 3.8。
- PDF 提取：pdftotext / PyMuPDF / pdftoppm+OCR（容器工具 pdf-text-tool/
  pdf-render-tool/ocr-tool 可替）。
- 预览：soffice/libreoffice/unoconv/office-renderer/PowerPoint COM 任一。
- 平台运行时约定见 SKILL.md「输入 / 输出约定」；正式案例由平台固定运行，
  本包不含预制答案。
