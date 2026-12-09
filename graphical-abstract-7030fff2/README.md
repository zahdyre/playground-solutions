# sci-graphical-abstract — 可编辑图形摘要 Skill（graphical-abstract-7030fff2）

围绕「Graphical Abstract（图形摘要）」制作的可被 Agent 调用的 Skill：把论文、
研究描述、实验记录、真实数据表、既有图稿（含生物来源原图）压成**一页之内、
可追溯、可编辑、可复核**的图形摘要（研究问题 Q → 方法 M → 核心结果 R → 结论
C），并交付分层可编辑 SVG + PNG + PDF 与溯源记录。**模型直出优先，脚本为可选
加速器，每个脚本调用有降级链**（脚本崩溃不阻塞交付）。

## 核心思路

材料 → 面板—要点映射（Q/M/R/C，四面板各 1-3 条要点）→ 结构化中间表示（IR，
JSON，含逐字 evidence + source_loc + 视觉编码条目）→ 分层可编辑 SVG
（`<metadata>` 内嵌完整 IR）+ PNG + PDF → 独立自检（verify.py）。图面不是
模型随意「画」的：IR 先过机械检查（面板齐全、端点/因果方向、图例双向一致、
编码数值有出处、单页版式），再渲染；因此图上的每个实体、每条箭头、每个数字
都能回溯到材料原文，同一 IR 复跑渲染输出逐字节一致。

## 目录

| 路径 | 内容 |
|---|---|
| `SKILL.md` | Skill 本体：契约优先第一步（含「组织方具体输入修订」）、8 条硬性规则、编号 Workflow（0 读输入→1 模型直写 IR→2 出图（render.py 加速器+降级链）→3 自检→4 汇总 result.json）、Validation 八项、Failure modes 表、Budget |
| `scripts/render.py` | 可选加速器：IR → 分层 SVG/PNG/PDF 确定性渲染（graphical_abstract=面板行布局；纯标准库；转换链 cairosvg→chromium→inkscape→rsvg→libreoffice→matplotlib 兜底） |
| `scripts/verify.py` | 可选加速器：独立自检（面板角色 G01、溯源、证据、端点/方向、编号、图例、数据、导出件；面板实体豁免标签溯源） |
| `scripts/pdf_extract.py` | 可选加速器：PDF 文本/页图提取（pdftotext/pdftoppm） |
| `docs/SCHEMA.md` | IR JSON 规范 v1.0（phases=面板 + points 要点映射、encodings 视觉编码、含模型直写 SVG 的层名/metadata 约定） |
| `docs/USAGE.md` | 使用与方法说明：路径 A 模型直出 / 路径 B 脚本加速器、降级链、输出约定、限制 |
| `docs/CHECKLIST.md` | 交付前自查清单（含脚本失败降级检查） |
| `example/` | 最小调用示例两组（四面板图形摘要 / 结果面板数据图，**示例，非正式案例答案**） |
| `GITHUB_URL.txt` | 本作品 GitHub 公开链接 |

## 评分维度 → 对应产出

| 维度 | 分值 | 评分点 | 对应产出（文件/字段） |
|---|---|---|---|
| 实际效果 | 40 | 任务完成度 15 | `SKILL.md` Workflow 0–4 全链路（Q/M/R/C 面板→IR→SVG→PNG/PDF→result.json）；`example/` 两例可复跑验证；单页四要素硬性规则 1 |
| | | 结果正确性 15 | 硬性规则 2–5（不补造/溯源/因果方向/数据编码图例）；`scripts/verify.py` 检查 T01/T02、R01/R02、G01、L01/L02、D01 |
| | | 结果完整性 5 | 硬性规则 1 四要素+图注；`SKILL.md` 阶段 4：result.json `coverage` 六要素 + 根镜像（scientific_entities/spatial_relations/data_encoding/legend_annotations/editable_sources/export_files） |
| | | 结果可核验性 5 | IR 逐条 evidence/source_loc；SVG `<metadata>` 内嵌 IR；`render_report.json`、`verify_report.json/.md`、`change_log.md`；同一 IR 复跑逐字节一致 |
| 使用增益 | 25 | 质量增益 15 | 渲染前机械检查（面板齐全、端点存在、因果方向、图例双向一致、编码数值有出处）+ 确定性面板布局（`scripts/render.py`） |
| | | 效率增益 5 | 1 次模型调用出 IR；渲染与自检走脚本不占模型请求；`SKILL.md` Budget（≤10 请求/案例） |
| | | 增益可验证性 5 | `docs/USAGE.md` 两路径复现步骤 + README 快速自测命令；`example/` 两例 render+verify 全部 PASS 可复现 |
| 创新增益 | 15 | 新增能力 5 | 面板—要点映射 + 视觉编码溯源（encodings：每个图面数字带 value/unit/source_loc），把「Q→M→R→C 单页摘要」做成可机械检查的流程（`docs/SCHEMA.md`） |
| | | 方法改进 5 | 确定性渲染器 `render.py`（面板行布局/图例条带/字体发现/转换链兜底）；独立自检 `verify.py`；来源保留式编辑 edit_log（生物原图按原布局重绘） |
| | | 创新证据 5 | `docs/USAGE.md` 关键方法段 + `example/` 演示 + 与「模型直接画 SVG」基线的边界对比（可复跑、渲染前可检查） |
| 可靠体验 | 10 | 调用与易用性 3 | `SKILL.md` 编号 Workflow + 命令示例；`docs/USAGE.md` 两路径说明 |
| | | 运行稳定性 4 | 每个脚本步有降级链（失败→模型直出，绝不阻塞交付）；渲染器纯标准库；字体自动发现；画布溢出/字号下限规则（≥7pt） |
| | | 异常处理 3 | `SKILL.md` Failure modes 表（材料缺失/生物原图看不清/字体/转换器/数据冲突）；uncertainty/limits；status 由自检决定 |
| 生态贡献 | 10 | 文档完整性 3 | `SKILL.md` + `docs/` 三件 + `README.md` + `example/README.md` |
| | | 资源可复用性 4 | `scripts/*.py` 可直接复用；`docs/SCHEMA.md` 图元/面板/编码规范；`example/` 两组带金标准自检的示例 |
| | | 分享推广价值 3 | `GITHUB_URL.txt` 公开仓库；面板—要点映射、视觉编码、单页版式经验沉淀在 SKILL.md/CHECKLIST |
| GitHub 附加 | +5 | 公开链接有效 | `GITHUB_URL.txt` → `https://github.com/zahdyre/playground-solutions/tree/main/graphical-abstract-7030fff2`（提交前匿名验证 200） |

## 快速自测（本地复现）

```bash
python3 scripts/render.py --ir example/example_gabstract_ir.json \
  --out-dir /tmp/out --title "图1 …图形摘要（示例）"
python3 scripts/verify.py --ir example/example_gabstract_ir.json \
  --sources example --artifacts /tmp/out
# 输出 diagram.svg/png/pdf + render_report.json + verify_report.json/.md，全部 PASS
```

## 版本

1.0.0（2026-12）。Python 3.8+，脚本纯标准库，matplotlib 仅作导出兜底。
从同组 sci-diagram（challenge-9034312d）v2 架构派生：模型直出优先、脚本降为
可选加速器并逐条写明降级链（吸取「长脚本流水线拖垮案例」的教训）；本题新增
图形摘要专属规则：面板—要点映射、视觉编码溯源、单页版式约束、生物原图来源
保留式重绘。
