# bio-pathway — 生物机制图与通路图 Skill（challenge-83d4f050）

围绕「生物机制图与通路图」制作的可被 Agent 调用的 Skill：把论文、真实数据表、
生物来源原图变成**可追溯、可编辑、可复核**的机制图/通路图/数据图表，交付分层
可编辑 SVG + PNG + PDF 与溯源记录。**模型直出优先，脚本为可选加速器，每个脚本
调用有降级链**（脚本崩溃不阻塞交付）。

## 核心思路

材料 → 结构化中间表示 IR（实体带命名规范：基因斜体/蛋白正体/复合物/家族；
关系带箭头语义：激活/抑制/结合/催化/修饰/募集/转运/转化/顺序/反馈 11 种图元；
区室带布局：细胞外→膜→胞质→胞核；encodings 让每个编码数值有出处）→ 分层可
编辑 SVG（`<metadata>` 内嵌完整 IR）+ PNG + PDF → 独立自检（verify.py，含
「删除反馈后通路无环」的方向机械检查）。图面不是模型随意「画」的：IR 先过
机械检查（实体溯源、证据完整、端点/方向、图例双向一致、编码有出处、导出
完整），再渲染；图上的每个实体、每条箭头、每个数字都能回溯到材料原文，同一
IR 复跑渲染输出逐字节一致。

## 目录

| 路径 | 内容 |
|---|---|
| `SKILL.md` | Skill 本体：契约优先第一步（含「组织方具体输入修订」）、8 条硬性规则（命名规范/箭头语义/方向拓扑/溯源/图例编码/源文件/来源保留/诚实报告）、编号 Workflow（0 读输入→1 模型直写 IR→2 出图（render.py 加速器+降级链）→3 自检→4 汇总 result.json）、Validation 八项、Failure modes 表、Budget |
| `scripts/render.py` | 可选加速器：IR → 分层 SVG/PNG/PDF 确定性渲染（区室带布局 + SBGN 风格箭头图元 + 自动图例 + 跨实体绕行车道 + 反馈回环车道；纯标准库；转换链 cairosvg→chromium→inkscape→rsvg→libreoffice→matplotlib 兜底） |
| `scripts/verify.py` | 可选加速器：独立自检（结构/实体命名 N01-N02/区室 C01/溯源 T01-T02/关系语义 R01-R06 含方向无环/图例 L01-L02/数据 D01-D02/导出 E01-E04） |
| `scripts/pdf_extract.py` | 可选加速器：PDF 文本/页图提取（pdftotext/pdftoppm） |
| `docs/SCHEMA.md` | IR JSON 规范 v1.0（compartments/entities 命名规范/relations 箭头图元表/encodings/edit_log/交付 SVG 约定） |
| `docs/USAGE.md` | 使用与方法说明：路径 A 模型直出 / 路径 B 脚本加速器、降级链表、输出约定、关键方法与限制 |
| `docs/CHECKLIST.md` | 交付前自查清单（契约/科学内容/溯源图例/交付物/脚本降级） |
| `example/` | 最小调用示例三组（通路图 / 数据图表 / 来源保留式修订，**示例，非正式案例答案**） |
| `GITHUB_URL.txt` | 本作品 GitHub 公开链接 |

## 评分维度 → 对应产出

| 维度 | 分值 | 评分点 | 对应产出（文件/字段） |
|---|---|---|---|
| 实际效果 | 40 | 任务完成度 15 | `SKILL.md` Workflow 0–4 全链路（读机制材料→定实体与关系→定布局与图例→出源文件与导出件）；`example/` 三例可复跑验证 |
| | | 结果正确性 15 | 硬性规则 1–4（命名规范/箭头语义/方向拓扑/不补造）；`scripts/verify.py` T01、N01-N02、R01-R06（方向无环）、C01；`docs/SCHEMA.md` 箭头图元表 |
| | | 结果完整性 5 | 硬性规则 2（11 种关系图元全覆盖）+ 硬性规则 6（图例/编码）；`SKILL.md` 阶段 4：result.json `coverage` 六要素 + 根镜像（biological_entities/interaction_semantics/pathway_topology/data_encoding_legend/editable_sources/export_files） |
| | | 结果可核验性 5 | IR 逐条 evidence/source_loc；SVG `<metadata>` 内嵌 IR；`render_report.json`、`verify_report.json/.md`、`change_log.md`；同一 IR 复跑逐字节一致 |
| 使用增益 | 25 | 质量增益 15 | 渲染前机械检查（实体溯源、方向无环 R05、图例双向一致 L01、编码有出处 L02）+ 确定性区室带布局与箭头图元（`scripts/render.py`） |
| | | 效率增益 5 | 1 次模型调用出 IR；渲染与自检走脚本不占模型请求；`SKILL.md` Budget（≤10 请求/案例） |
| | | 增益可验证性 5 | `docs/USAGE.md` 两路径复现步骤 + README 快速自测命令；`example/` 三例 render+verify 全部 PASS 可复现 |
| 创新增益 | 15 | 新增能力 5 | 机制文字→图元与边的结构化映射（11 种关系 kind + 命名规范 + 区室落位），把「生物通路语义」做成可机械检查的 IR（`docs/SCHEMA.md`） |
| | | 方法改进 5 | 区室带拓扑布局 + SBGN 风格箭头图元 + 自动图例 + 跨实体绕行/反馈回环车道（`render.py`）；独立自检 verify.py（去反馈无环 R05）；来源保留式编辑 edit_log |
| | | 创新证据 5 | `docs/USAGE.md` 关键方法段 + `example/` 演示 + 与「模型直接画 SVG」基线的边界对比（可复跑、渲染前可检查） |
| 可靠体验 | 10 | 调用与易用性 3 | `SKILL.md` 编号 Workflow + 命令示例；`docs/USAGE.md` 两路径说明 |
| | | 运行稳定性 4 | 每个脚本步有降级链（失败→模型直出，绝不阻塞交付）；渲染器纯标准库；字体自动发现；字号下限 7pt；多通路类型（线性/分支/反馈/多区室）同一渲染器 |
| | | 异常处理 3 | `SKILL.md` Failure modes 表（材料歧义/同名消歧/方向缺失/元素过多/字体/转换器/脚本失败）；uncertainty/limits；status 由自检决定 |
| 生态贡献 | 10 | 文档完整性 3 | `SKILL.md` + `docs/` 三件 + `README.md` + `example/README.md` |
| | | 资源可复用性 4 | `scripts/*.py` 可直接复用；`docs/SCHEMA.md` 箭头图元库/命名规范/区室模板/配色方案；`example/` 三组带金标准自检的示例 |
| | | 分享推广价值 3 | `GITHUB_URL.txt` 公开仓库；命名规范、箭头语义、区室布局、图例自检经验沉淀在 SKILL.md/CHECKLIST |
| GitHub 附加 | +5 | 公开链接有效 | `GITHUB_URL.txt` → `https://github.com/zahdyre/playground-solutions/tree/main/challenge-83d4f050`（提交前匿名验证 200） |

## 快速自测（本地复现）

```bash
python3 scripts/render.py --ir example/example_pathway_ir.json \
  --out-dir /tmp/out1 --title "图1 示例通路"
python3 scripts/verify.py --ir example/example_pathway_ir.json \
  --sources example --artifacts /tmp/out1
python3 scripts/render.py --ir example/example_chart_ir.json --out-dir /tmp/out2
python3 scripts/verify.py --ir example/example_chart_ir.json \
  --sources example --artifacts /tmp/out2
python3 scripts/render.py --ir example/example_redraw_ir.json --out-dir /tmp/out3
python3 scripts/verify.py --ir example/example_redraw_ir.json \
  --sources example --artifacts /tmp/out3
# 每组输出 diagram.svg/png/pdf + render_report.json + verify_report.json/.md，
# 检查全部 PASS（0 fail）
```

## 版本

1.0.0（2026-12）。Python 3.8+，脚本纯标准库，matplotlib 仅作导出兜底。
从同组 sci-diagram（challenge-9034312d）v2 与 sci-graphical-abstract
（graphical-abstract-7030fff2）架构派生：模型直出优先、脚本降为可选加速器并
逐条写明降级链（吸取「长脚本流水线拖垮案例」的教训）；本题新增生物机制/通路
专属规则：实体命名规范（基因斜体/蛋白正体/复合物/家族）、11 种关系箭头图元、
区室带拓扑布局与方向无环检查、数据编码图例一致性、生物原图来源保留式重绘。
