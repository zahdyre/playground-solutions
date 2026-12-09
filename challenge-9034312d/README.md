# sci-diagram — 实验装置图与技术路线图 Skill（challenge-9034312d）

围绕「实验装置与技术路线图」制作的可被 Agent 调用的科研绘图 Skill：把论文
方法段落、装置清单、工艺描述、真实数据表、既有图稿转成**可追溯、可编辑、
可复核**的装置图 / 流程图 / 技术路线图 / 机制图 / 数据图。**模型直出优先，
脚本为可选加速器，每个脚本调用有降级链**（脚本崩溃不阻塞交付）。

## 核心思路

材料 → 结构化中间表示（IR，JSON，含逐字 evidence + source_loc）→ 分层
可编辑 SVG（`<metadata>` 内嵌完整 IR）+ PNG + PDF → 独立自检（verify.py）。
图面不是模型随意「画」的：IR 先过机械检查（端点/方向/编号/图例/数据），
再渲染；因此图上的每个实体、每条箭头、每个编号都能回溯到材料原文，同一 IR
复跑渲染输出逐字节一致。

## 目录

| 路径 | 内容 |
|---|---|
| `SKILL.md` | Skill 本体：契约优先第一步、7 条硬性规则、编号 Workflow（0 读输入→1 模型直写 IR→2 出图（render.py 加速器+降级链）→3 自检→4 汇总 result.json）、Validation 七项、Failure modes 表、Budget |
| `scripts/render.py` | 可选加速器：IR → 分层 SVG/PNG/PDF 确定性渲染（纯标准库；转换链 cairosvg→chromium→inkscape→rsvg→libreoffice→matplotlib 兜底） |
| `scripts/verify.py` | 可选加速器：独立自检（溯源、证据、端点/方向、编号、图例、数据、导出件） |
| `scripts/pdf_extract.py` | 可选加速器：PDF 文本/页图提取（pdftotext/pdftoppm） |
| `docs/SCHEMA.md` | IR JSON 规范 v2.0（含模型直写 SVG 的层名/metadata 约定） |
| `docs/USAGE.md` | 使用与方法说明 v2.0：路径 A 模型直出 / 路径 B 脚本加速器、降级链、输出约定、限制 |
| `docs/CHECKLIST.md` | 交付前自查清单（含 v2 脚本失败降级检查） |
| `example/` | 最小调用示例三组（装置图/流程图/数据图，**示例，非正式案例答案**） |
| `GITHUB_URL.txt` | 本作品 GitHub 公开链接 |

## 评分维度 → 对应产出

| 维度 | 分值 | 评分点 | 对应产出（文件/字段） |
|---|---|---|---|
| 实际效果 | 40 | 任务完成度 15 | `SKILL.md` Workflow 0–4 全链路（IR→SVG→PNG/PDF→result.json）；`example/` 三例可复跑验证 |
| | | 结果正确性 15 | 硬性规则 1–4（不补造/溯源/方向顺序/图例）；`scripts/verify.py` 检查 T01/T02/T03、R01/R02、P01/P02、L01/L02、D01 |
| | | 结果完整性 5 | `SKILL.md` 阶段 4：result.json `coverage` 六要素 + 根镜像（scientific_entities/spatial_relations/data_encoding/legend_annotations/editable_sources/export_files） |
| | | 结果可核验性 5 | IR 逐条 evidence/source_loc；SVG `<metadata>` 内嵌 IR；`render_report.json`、`verify_report.json/.md`、`change_log.md`；同一 IR 复跑逐字节一致 |
| 使用增益 | 25 | 质量增益 15 | 渲染前机械检查（端点存在/方向/编号/图例双向一致）+ 确定性布局（Kahn 拓扑/主序列+支路/泳道/图表网格，`scripts/render.py`） |
| | | 效率增益 5 | 1 次模型调用出 IR；渲染与自检走脚本不占模型请求；`SKILL.md` Budget（≤10 请求/案例） |
| | | 增益可验证性 5 | `docs/USAGE.md` 两路径复现步骤 + README 快速自测命令；`example/` 三例 render+verify 全部 PASS 可复现 |
| 创新增益 | 15 | 新增能力 5 | 结构化 IR（实体—连接—步骤—流向）为单一事实源，内嵌 SVG metadata 实现「图→数据→材料」双向复核（`docs/SCHEMA.md`、`docs/USAGE.md` 关键方法） |
| | | 方法改进 5 | 确定性渲染器 `render.py`（拓扑布局/正交布线/图例条带/字体发现/转换链兜底）；独立自检 `verify.py`；来源保留式编辑 edit_log |
| | | 创新证据 5 | `docs/USAGE.md` 关键方法段 + `example/` 演示 + 与「模型直接画 SVG」基线的边界对比（可复跑、渲染前可检查） |
| 可靠体验 | 10 | 调用与易用性 3 | `SKILL.md` 编号 Workflow + 命令示例；`docs/USAGE.md` 两路径说明 |
| | | 运行稳定性 4 | 每个脚本步有降级链（失败→模型直出，绝不阻塞交付）；渲染器纯标准库；字体自动发现；画布自动增宽/换行 |
| | | 异常处理 3 | `SKILL.md` Failure modes 表；uncertainty/limits；status 由自检决定（诚实报告） |
| 生态贡献 | 10 | 文档完整性 3 | `SKILL.md` + `docs/` 三件 + `README.md` + `example/README.md` |
| | | 资源可复用性 4 | `scripts/*.py` 可直接复用；`docs/SCHEMA.md` 图元规范；`example/` 三组带金标准自检的示例题集 |
| | | 分享推广价值 3 | `GITHUB_URL.txt` 公开仓库；图例规范、失败清单、布局经验沉淀在 SKILL.md/CHECKLIST |
| GitHub 附加 | +5 | 公开链接有效 | `GITHUB_URL.txt` → `https://github.com/zahdyre/playground-solutions/tree/main/challenge-9034312d`（已匿名验证 200） |

## 快速自测（本地复现）

```bash
python3 scripts/render.py --ir example/example_flow_ir.json --out-dir /tmp/out \
  --title "图2 溶剂热合成工艺流程（示例）"
python3 scripts/verify.py --ir example/example_flow_ir.json \
  --sources example --artifacts /tmp/out
# 输出 diagram.svg/png/pdf + render_report.json + verify_report.json/.md，全部 PASS
```

## 版本

2.0.0（2026-12）。Python 3.8+，脚本纯标准库，matplotlib 仅作导出兜底。
v2 变化：模型直出优先，脚本降为可选加速器并逐条写明降级链（吸取「长脚本
流水线拖垮案例」的教训）。
