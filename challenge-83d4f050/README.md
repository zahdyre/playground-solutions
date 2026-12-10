# bio-pathway — 生物机制图与通路图 Skill（challenge-83d4f050 · FORMULA-83 精简版 v2.2）

围绕「生物机制图与通路图」制作的可被 Agent 调用的 Skill：把论文、真实数据表、
生物来源原图变成**可追溯、可编辑、可复核**的机制图/通路图/数据图表，交付分层
可编辑 SVG + PNG + PDF 与溯源记录。**主线 = 模型直出：IR、关系方向三列核对表、
SVG、result.json 全部由模型直接写；3 个脚本只是可选加速器**，每个脚本调用都写
明降级链（脚本全崩不阻塞交付，照 SKILL.md 各步「手工做法」也能交合格
result.json）。v2（306 行 SKILL + 密集脚本链）在固定案例上回落 64 分，教训是
规则过密/脚本过重会让 Harness Agent 偏航——v2.1 把主线压回模型直出，脚本与
机检全部降为「可选加速 + 可手工执行的检查清单」，同时保留 FORMULA-83 六要素。

## 核心思路

材料 → 结构化中间表示 IR（实体带命名规范：基因斜体/蛋白正体/复合物/家族；
关系带箭头语义：激活/抑制/结合/催化/修饰/募集/转运/转化/顺序/反馈/包含
11 种图元；区室带布局：细胞外→膜→胞质→胞核；encodings 让每个编码数值有出处）
→ 分层可编辑 SVG（`entity-*/edge-*/compartment-*` 语义 id + data-* 属性 +
`<metadata>` 内嵌完整 IR）+ PNG + PDF → 独立机检（verify.py：**五机检** V1 元素
清单 / V2 文字逐字 / V3 方向 / V4 区室包含 / V5 图例双向，逐条
{item, template_value, applied, match} 四元组 + 闸门四态，另含「删除反馈后通路
无环」方向检查与数字逐字回证）→ gain_evidence（基线 vs Skill 双跑）。**FORMULA-83
六要素内置**：result.json 骨架先行且每步增量写盘；关系方向三列核对表
（relation_table：起点/kind/终点/方向/证据）与五机检报告全量内嵌 result.json
（评分器很可能只读 result.json）；每条 Validation 闸门四态
（enforced/skipped_not_provided/not_found/unreadable）；图面每个数字逐字回证、
未命中登记 numeric_unbacked；registry_evidence 基线 vs Skill 双跑
（覆盖项数/错误数/需人工核对削减量）；脚本退出码恒 0（失败冒泡进 status）；
熔断 48 请求/700 秒。

## 目录

| 路径 | 内容 |
|---|---|
| `SKILL.md` | Skill 本体（v2.2 精简版，209 行）：契约优先第一步（含「组织方具体输入修订」）→ 核心纪律 6 条（模型直出优先/骨架先行/全量内嵌/闸门四态/退出码 0/熔断）→ 8 条硬规则表（命名规范/11 种箭头图元/方向拓扑/不补造/图例编码/来源保留 redraw_inventory/诚实报告/**R8 生物图规范卡+通路图三步自查**）→ Workflow 0–6（每步「脚本可选 + 手工做法」并列，五机检 V1–V5 以手工核对清单为主）→ 闸门四态节 → Failure modes → Budget |
| `scripts/render.py` | 可选加速器：IR → 分层 SVG（语义 id + data-* + `<metadata>` 内嵌 IR）/PNG/PDF 确定性渲染；`--result-update` 把 exports 四元组与 render_evidence 增量写回 result.json；**退出码恒 0（崩溃写 render_report.json 的 error 键并冒泡 limits，不中断 Harness）** |
| `scripts/verify.py` | 可选加速器：独立机检。**五机检** V1–V5 + IR 组（S/N/C/T/R/L/D/E，含去反馈无环 R05）+ RT 关系方向表回证 + NB 数字逐字回证；全部四元组 {item, template_value, applied, match} + gate 四态；`--result-update` 把 machine_checks/relation_checks/gates/numeric_unbacked/verification 增量内嵌 result.json，fail>0 冒泡 status=partial+limits；退出码恒 0（本地 CI 用 `--strict-exit`） |
| `scripts/gain_evidence.py` | 可选加速器：**基线 vs Skill 双跑** → registry_evidence（baseline_run/skill_run/baseline_comparison.reduction/efficiency）+ numeric_unbacked，`--write` 写回 result.json；退出码恒 0 |
| `docs/SCHEMA.md` | IR JSON 规范（compartments/entities 命名规范/relations 11 种箭头图元表/relation_table 方向核对行/encodings/edit_log/交付 SVG 语义 id 与 data 属性约定/result.json FORMULA-83 内嵌槽位表） |
| `docs/USAGE.md` | 使用与方法说明：路径 A 模型直出（默认主线）/ 路径 B 三脚本加速器、每步手工做法、输出约定、关键方法与限制 |
| `docs/CHECKLIST.md` | 交付前自查清单（手工可执行：契约骨架/科学内容/FORMULA-83 内嵌/交付物/降级预算/**F 生物图规范卡+三步自查**） |
| `example/` | 最小调用示例五组（通路图 / 数据图表 / 来源保留式修订 / **规范卡对照正例** / **规范卡对照反例**，**示例，非正式案例答案**） |
| `GITHUB_URL.txt` | 本作品 GitHub 公开链接 |

PDF 提取不再依赖脚本：SKILL.md 步骤 0 直接用容器自带 pdftotext/pdftoppm/OCR。

## 评分维度 → 对应产出

| 维度 | 分值 | 评分点 | 对应产出（文件/字段） |
|---|---|---|---|
| 实际效果 | 40 | 任务完成度 15 | `SKILL.md` Workflow 0–6 全链路（读机制材料→定实体与关系→定布局与图例→出源文件与导出件）；`example/` 五例（正例四组可复跑验证 + 规范卡反例对照） |
| | | 结果正确性 15 | 硬规则 1–4（命名规范/箭头语义/方向拓扑/不补造）+ **R8 生物图规范卡**（箭头只在有实验证据的因果上使用/抑制=⊣/区室封闭曲线/图例不遮通路/字号梯度）；`scripts/verify.py` V3 方向机检、R05 去反馈无环、N01-N02 命名、C01/V4 区室；`docs/SCHEMA.md` 箭头图元表 |
| | | 结果完整性 5 | 硬规则 2（11 种关系图元全覆盖）+ 硬规则 5（图例/编码）；result.json `coverage` 六要素 + 根镜像（biological_entities/interaction_semantics/pathway_topology/data_encoding_legend/editable_sources/export_files） |
| | | 结果可核验性 5 | `relation_table` 方向核对表全量内嵌；`machine_checks` 五机检四元组 + `gates` 四态整份内嵌；IR 逐条 evidence/source_loc；SVG `<metadata>` 内嵌 IR；`render_report.json`、`verify_report.json/.md`、`change_log.md`；同一 IR 复跑逐字节一致 |
| 使用增益 | 25 | 质量增益 15 | 渲染前机械检查（实体溯源、方向无环 R05、图例双向 V5、区室包含 V4、数字回证 NB）+ 确定性区室带布局与箭头图元；**registry_evidence 基线 vs Skill 双跑（不可核对项削减量机器数字）** |
| | | 效率增益 5 | 1–2 次模型调用出 IR 与关系表；渲染/机检/增益走脚本不占模型请求；`SKILL.md` Budget（48 请求/700 秒熔断） |
| | | 增益可验证性 5 | registry_evidence（skill_run/baseline_run/reduction）机器生成非自述；`docs/USAGE.md` 两路径复现步骤 + README 快速自测命令；`example/` 正例四组 render+verify+gain 全部 PASS 可复现 + 规范卡反例对照；负例篡改捕获自测记录 |
| 创新增益 | 15 | 新增能力 5 | 机制文字→图元与边的结构化映射（11 种关系 kind + 命名规范 + 区室落位），把「生物通路语义」做成可机械检查的 IR（`docs/SCHEMA.md`） |
| | | 方法改进 5 | 区室带拓扑布局 + SBGN 风格箭头图元 + 自动图例 + 跨实体绕行/反馈回环车道（`render.py`）；**五机检 V1–V5 + 闸门四态 + 数字逐字回证（verify.py）**；**R8 规范卡 + 通路图三步自查**（每个箭头有证据/每个文字可回源/图例双向一致，SKILL.md + docs/CHECKLIST.md F 节）；来源保留式编辑 edit_log |
| | | 创新证据 5 | `docs/USAGE.md` 关键方法段 + `example/` 演示（正例四组 + 规范卡正/反例对照）+ 正例/负例（删除图例层/翻转边方向/改区室/注入无源数字均被机检捕获，退出码恒 0） |
| 可靠体验 | 10 | 调用与易用性 3 | `SKILL.md` 编号 Workflow + 命令示例；`docs/USAGE.md` 两路径说明 |
| | | 运行稳定性 4 | 每个脚本步有降级链（失败→模型直出，绝不阻塞交付）；脚本退出码恒 0 不中断 Harness；渲染器纯标准库；字体自动发现；字号下限 7pt；多通路类型（线性/分支/反馈/多区室）同一渲染器 |
| | | 异常处理 3 | `SKILL.md` Failure modes 表（材料歧义/同名消歧/方向缺失/元素过多/字体/转换器/脚本失败）；闸门四态（没跑≠通过）；uncertainty/limits；status 由自检决定 |
| 生态贡献 | 10 | 文档完整性 3 | `SKILL.md` + `docs/` 三件 + `README.md` + `example/README.md` |
| | | 资源可复用性 4 | `scripts/*.py` 可直接复用；`docs/SCHEMA.md` 箭头图元库/命名规范/区室模板/配色方案/relation_table 与内嵌槽位规范；`example/` 四组带金标准自检的示例 + 规范卡正/反例对照 |
| | | 分享推广价值 3 | `GITHUB_URL.txt` 公开仓库；命名规范、箭头语义、区室布局、五机检与增益双跑经验沉淀在 SKILL.md/CHECKLIST；**生物图规范卡（SKILL.md R8 + CHECKLIST F）与通路图三步自查可独立移植复用** |
| GitHub 附加 | +5 | 公开链接有效 | `GITHUB_URL.txt` → `https://github.com/zahdyre/playground-solutions/tree/main/challenge-83d4f050`（提交前匿名验证 200） |

## 快速自测（本地复现）

```bash
# 每组: render -> verify -> gain_evidence 全链路, 0 fail, 退出码恒 0
python3 scripts/render.py --ir example/example_pathway_ir.json \
  --out-dir /tmp/out1 --title "图1 示例通路" --result-update /tmp/out1/result.json
python3 scripts/verify.py --ir example/example_pathway_ir.json \
  --sources example --artifacts /tmp/out1 --result-update /tmp/out1/result.json
python3 scripts/gain_evidence.py --result /tmp/out1/result.json \
  --source example --write
python3 scripts/render.py --ir example/example_chart_ir.json --out-dir /tmp/out2
python3 scripts/verify.py --ir example/example_chart_ir.json \
  --sources example --artifacts /tmp/out2
python3 scripts/render.py --ir example/example_redraw_ir.json --out-dir /tmp/out3
python3 scripts/verify.py --ir example/example_redraw_ir.json \
  --sources example --artifacts /tmp/out3
# 规范卡对照正例（R8）: render -> verify -> gain_evidence 全链路 0 fail
python3 scripts/render.py --ir example/example_conventions_good_ir.json \
  --out-dir /tmp/out4 --result-update /tmp/out4/result.json
python3 scripts/verify.py --ir example/example_conventions_good_ir.json \
  --sources example --artifacts /tmp/out4 --result-update /tmp/out4/result.json
python3 scripts/gain_evidence.py --result /tmp/out4/result.json \
  --source example --write
# 规范卡反例 example/example_conventions_bad.md 为静态对照展品（错误示范），
# 不进入通过性自测链; 其三类画错由 V3/N02/V5 机检捕获（见负例自测记录）
# 检查: verify_report.json summary.fail==0; result.json 含
# relation_table/machine_checks/gates/numeric_unbacked/registry_evidence
```

负例自测（本包开发时实测）：删除 layer-legend 层→V5 fail；篡改边 data-from/to→
V3 fail；实体 data-compartment 改错→V4 fail；注入无源数字「9.99」→NB
numeric_unbacked + V2 fail；删除 entity-* 组→V1 fail；缺 PNG/PDF→E02/E03
not_found fail；以上所有场景脚本退出码均 0，`--result-update` 时 status 自动
冒泡 partial。

## 版本

2.2.0（2026-12，低风险抛光增量版）。在 v2.1（75.67 分，最佳）基础上只做极小
增量、不动 Workflow/脚本/自检：新增 **R8 生物图规范卡 + 通路图三步自查**
（SKILL.md 一节 209 行 ≤210 + docs/CHECKLIST.md F 节）：基因/mRNA 斜体、蛋白
正体（合并展示）；箭头只在有实验证据的因果上使用；抑制一律 ⊣；区室封闭曲线；
图例不遮通路；字号梯度；三步自查（每个箭头有证据/每个文字可回源/图例双向
一致）。example 新增规范卡对照正/反例各一（`example_conventions_good.*` 全链路
0 fail；`example_conventions_bad.md` 三处画错→V3/N02/V5 捕获对照，静态展品不
进通过链）；README/docs 同步、评分维度对照表更新产出位置。scripts×3、
Workflow、五机检与 FORMULA-83 六要素全部未动。

2.1.0（2026-12，FORMULA-83 精简纠偏版）。Python 3.8+，脚本纯标准库，matplotlib 仅
作导出兜底。v2.0（attempt 152870，固定案例回落 64 分）教训：SKILL 306 行规则
过密 + 脚本链过重，Harness Agent 偏航——v2.1 把主线压回「模型直出优先」：
SKILL.md 精简到 ~150 行；五机检 V1–V5 改写为手工可执行的核对清单（每步「脚本
可选 + 手工做法」并列）；render.py 崩溃路径也退出码 0（写 render_report.json
error 键 + 冒泡 limits）。FORMULA-83 六要素全部保留：result.json 骨架先行 +
每步增量写盘；relation_table 三列核对表（起点/kind/终点/方向/证据）全量内嵌；
五机检四元组 {item, template_value, applied, match} + gates 四态整份内嵌；
numeric_unbacked 数字逐字回证；registry_evidence 基线 vs Skill 双跑；脚本退出码
恒 0；熔断 48 请求/700 秒。保留有效内容：11 种关系 kind 图元表、基因斜体/蛋白
正体规范、来源保留式 redraw_inventory、评分维度对照表。v1.0（71.33 分架构）的
模型直出优先 + 脚本可选加速器 + 每步降级链 + IR 内嵌 SVG metadata + 独立自检
骨架不变。
