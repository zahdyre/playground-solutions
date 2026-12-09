# academic-slides-gen-edit — 学术 PPT 生成与编辑 Skill（ppt-6ad93034）

把科研材料组织成可讲、可核验、可编辑、可迭代回退的学术汇报。与同组兄弟题
（c7b80f0d 论文转 PPT、710fbc72 模板格式适配）的差异定位：**本题同时覆盖
「生成」与「编辑」两条链**——既能按实际母版/版式模板生成整册，也能原位改写
既有起始演示文稿，并交付逐页 before/after diff、版本快照与回退记录、以及
固定的听众/时长/页数约束下的页级规划（每页叙事角色）。

## 目录结构

```
SKILL.md               Skill 本体（frontmatter + FORMULA-83 执行协议 + 三模式
                       最小路径卡 + 听众速查表 + 硬性规则 + Workflow +
                       Validation 硬伤/可降级分层 + Failure modes + Budget）
scripts/build_pptx.py  生成（--template）/编辑（--start-deck）/兜底（blank）构建器：
                       逐页 diff、版本快照、versions.jsonl（diff 内嵌）、溢出守护、
                       CJK 字体、图绑定（可选加速器，有降级链，退出码恒 0）
scripts/render_preview.py   PPTX→PDF/PNG 预览（soffice→libreoffice→unoconv→
                        office-renderer→PowerPoint COM；失败不阻塞，退出码恒 0）
scripts/verify.py      独立自检：硬伤项 fail（页数超限/claim 无证据/结构 diff
                       异常/契约缺字段/status 不诚实/slides 未全量内嵌/
                       numeric_unbacked 非空）+ 可降级项 warn；机检三元组
                       machine_checks + 闸门四态 gates；退出码恒 0
scripts/evidence_check.py   双闸门证据校验（计划期闸门 1 + 交付期闸门 2）：
                       quote 逐字命中 + 页上数字逐字回证 → numeric_unbacked
scripts/result_update.py    result.json 骨架先行（--init 抄契约字段）+ 每步
                       增量写盘（result_write_log），写盘前后 JSON 自检
scripts/gain_metrics.py     registry_evidence：页数合规/证据覆盖/逐字命中率/
                       自检通过/请求数/用时（使用增益双跑对照的 Skill 侧机器证据）
scripts/selfcheck.py   提交包自检：包规则硬伤 fail（文件数/体积/UTF-8/JSON/
                       frontmatter/GITHUB_URL）+ 环境探测 warn（python-pptx/
                       转换器/字体，可降级）；退出码恒 0
docs/SCHEMA.md         ir/plan/result JSON 结构（speak_seconds、30 秒应答骨架、
                       change_records.per_page 逐页对照表、versions.jsonl、
                       machine_checks/gates/numeric_unbacked/registry_evidence）
docs/USAGE.md          调用步骤、输入输出、限制、失败处理
docs/CHECKLIST.md      每案例交付前逐项核对
example/               合成示例（示例，非正式案例答案）+ 运行时输入生成脚本
README.md              本文件（评分维度对照表见下）
SUBMISSION.md          好任务/好作品/好效果
GITHUB_URL.txt         GitHub 公开链接
```

## 本轮增量（v4，FORMULA-83 改造：主产物全量内嵌 + 机器证据）

v3 已有三模式最小路径卡、per_page 逐页对照表、what-to-say/speak_seconds/qa
骨架、硬伤/可降级两级自检（全部保留）。v4 按 FORMULA-83 六要素强化：

1. **result.json 骨架先行 + 增量写盘**（SKILL.md §0 第 2 条 + result_update.py）：
   第 1 步抄 output_contract 全字段写骨架（status=in_progress），此后每步
   merge 写回并留 result_write_log——中途超时也有合法 result.json。
2. **主产物全量内嵌 result.json**（评分器主要读 result.json）：slides 每页
   内嵌 title/claim/evidence/bullets/notes/figures；evidence_map 内嵌数组；
   change_records 内嵌 versions.jsonl 逐行（before/after diff+哈希）+ per_page
   逐页对照表；verify.py 把「slides 未全量内嵌」列为硬伤 fail。
3. **机检三元组 + 闸门四态**（verify.py）：machine_checks 每条
   {item, template_value, applied, match} 整份内嵌；Validation 九项每条登记
   enforced / skipped_not_provided / not_found / unreadable——没跑≠通过。
4. **数字逐字回证 + numeric_unbacked**（evidence_check.py 双闸门）：页面上
   每个数字必须逐字出现在该页证据 quote 里，未命中登记 numeric_unbacked
   （非空 = 硬伤 fail）。
5. **gain_evidence**（gain_metrics.py → registry_evidence）：页数合规/证据
   覆盖/逐字命中率/自检通过/请求数/用时机器计数内嵌 result.json，供平台
   基础 Agent vs Skill 同案例双跑对照（机器证据，非自述）。
6. **退出码恒 0**：全部脚本失败冒泡进 JSON/status，不因退出码崩 harness；
   verify 看 verdict 不看退出码。预算熔断 48 请求/700 秒。

## 评分维度 → 对应产出（对照表）

| 题面评分维度/评分点 | 分值 | 本包对应产出 |
|---|---|---|
| 实际效果 · 任务完成度（可打开的学术演示稿：页数、页序、每页叙事角色、备注、导出件） | 15 | SKILL.md 三模式最小路径卡（30 秒知道下一步）+ 硬性规则 3/4/7；每页 speak_seconds 时间演练、what-to-say 口语备注；build_pptx.py（页序/role/备注写入）；render_preview.py（PDF/PNG）；docs/CHECKLIST.md |
| 实际效果 · 结果正确性（数字/图表/图注/引用编号与原文一致，无编造取整） | 15 | SKILL.md 硬性规则 1/2/5；verify.py「引用逐字溯源 + 图绑定 + caption 校验」；ir.json 的 evidence{quote,source_loc} 强制数字在 quote 里；claim 无证据 = 硬伤 fail |
| 实际效果 · 结果完整性（论文主线、页结构、图表引用、讲解逻辑、模板约束、导出渲染六要素） | 5 | result.json 的 coverage 六要素（对象+根镜像）；听众速查表（节比重）+ qa 30 秒应答骨架；verify.py check_result |
| 实际效果 · 结果可核验性（源文件、页级金标准、导出件、逐页 diff、运行日志、版本记录） | 5 | change_records.per_page 逐页对照表 + **versions.jsonl 逐行内嵌（ts/op/前后值/哈希）**；result.json 骨架先行+增量写盘（result_write_log）；build_report.json 的 per_slide_diff/untouched_slides/overflows；versions/ 快照；evidence_map.json；preview/；**verify_report 机检三元组+gates 四态整份内嵌 result.json（v4 增量）** |
| 使用增益 · 质量增益（同输入同模板下页面质量提升） | 15 | 硬性规则 1-8（不补造/逐页溯源/一页一主张/图绑定/口语备注分离）；verify.py 硬伤/可降级分层独立把关；**evidence_check 双闸门 quote 逐字+数字回证（numeric_unbacked 空才可交，v4 增量）**；SUBMISSION.md「好效果」说明对照方式 |
| 使用增益 · 效率增益（减少返工/重排/导出复查轮次） | 5 | 版本快照+回退（改坏一键恢复）；逐页对照表让评委/作者只复查改动页；溢出守护减少导出后返工；三模式路径卡减少 Harness 试错；**evidence_check 计划期闸门把返工从交付期提前到规划期（v4 增量）** |
| 使用增益 · 增益可验证性（公平对照） | 5 | 可复跑：全部脚本参数化、报告落盘；**registry_evidence 机器指标（页数合规/证据覆盖/逐字命中率/自检通过/请求数/用时）内嵌 result.json，与基础 Agent 同案例双跑同口径可对比（v4 增量）** |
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
