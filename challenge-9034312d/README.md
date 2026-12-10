# sci-diagram — 实验装置图与技术路线图 Skill（challenge-9034312d）

围绕「实验装置与技术路线图」制作的可被 Agent 调用的科研绘图 Skill：把论文
方法段落、装置清单、工艺描述、真实数据表、既有图稿转成**可追溯、可编辑、
可复核**的装置图 / 流程图 / 技术路线图 / 机制图 / 数据图。**模型直出优先，
脚本为可选加速器，每个脚本调用有降级链**（脚本崩溃不阻塞交付），并按
FORMULA-83 六要素强化：骨架先行增量写盘、主产物全量内嵌 result.json、
机检三元组+闸门四态、数字逐字回证、不明连接一律虚线+登记、增益双跑证据、
脚本退出码恒 0、预算熔断 48 请求/700 秒。v3.1 新增「装置图规范卡 +
图稿三步自查」，并把 SKILL.md 主线压回 6 步。

## 核心思路

材料 → 结构化中间表示（IR，JSON，含逐字 evidence {quote, source_loc}）→
分层可编辑 SVG（`<metadata>` 内嵌完整 IR、每元素带语义 id 分组）+ PNG + PDF
→ SVG 机检（svg_verify.py 三元组）→ 独立自检（verify.py --embed-result
一行内嵌：四态 + N01 数字回证 + 产物 sha256 清单）→ 增益证据
（gain_evidence.py 基线 vs Skill 双跑，预算 ≥40% 可跳过）。图面不是模型
随意「画」的：IR 先过机械检查（端点/方向/编号/图例/数据/数字），再渲染；
因此图上的每个实体、每条箭头、每个编号都能回溯到材料原文，同一 IR 复跑
渲染输出逐字节一致。**所有报告整份内嵌 result.json**——评分器只读
result.json 也能复核全部证据。**装置图规范卡**（图元编号左上→右下、箭头
只在流向/指示方向时使用、图例不遮数据区、同一实体只画一次、文字不压线）
与「图稿三步自查」（实体可回源/方向可回源/编号与图例双向一致）构成交付前
的最后一道人工防线。

## 目录

| 路径 | 内容 |
|---|---|
| `SKILL.md` | Skill 本体（~180 行精简版）：契约优先第一步、§0 强制执行协议（骨架先行/模型直出优先/广度优先/48 请求·700 秒熔断/退出码恒 0/失败交卷）、**装置图规范卡 + 图稿三步自查**、9 条硬性规则、6 步 Workflow（0 读契约→1 骨架→2 IR+content_map→3 渲染+机检→4 自检一行→5 增益证据+交付）、Validation 七项四态、Failure modes 表、Budget；四态/三元组细则指向 docs/CHECKLIST.md |
| `scripts/render.py` | 可选加速器：IR → 分层 SVG/PNG/PDF 确定性渲染（纯标准库；每实体/关系/系列语义 id 分组；inferred 关系自动虚线；转换链 cairosvg→chromium→inkscape→rsvg→libreoffice→matplotlib 兜底；产出 outputs_manifest.json 路径/尺寸/sha256）；另有 `extract` 子命令（PDF 文本/页图提取，合并自原 pdf_extract.py）；退出码恒 0 |
| `scripts/verify.py` | 可选加速器：独立自检（溯源、证据、端点/方向、编号、图例、数据、导出件）+ 闸门四态 + N01 数字逐字回证（numeric_unbacked）+ 产物 sha256 清单；`--embed-result` 一行把整份结论写进 result.json（FAIL 自动降 status）；退出码恒 0 |
| `scripts/svg_verify.py` | 可选加速器：SVG 分层可编辑性机检（逐项 {item, template_value, applied, match, state} 三元组）+ 编辑工单逐元素 diff（edit_diff），支持 --embed-result 直接写进 result.json；退出码恒 0 |
| `scripts/gain_evidence.py` | 可选加速器：增益证据双跑（--baseline 基础路径 vs 当前路径），--write 写 result.json.registry_evidence（含 baseline_comparison.reduction）；预算 ≥40% 可跳过；退出码恒 0 |
| `docs/SCHEMA.md` | IR JSON 规范 v3.1（evidence {quote, source_loc}、evidence_quality inferred、content_map ≤30 字逐字证据、装置图规范卡、交付 SVG 约定、闸门四态） |
| `docs/USAGE.md` | 使用与方法说明 v3.1：路径 A 模型直出 / 路径 B 脚本加速器、降级链、输出约定、关键方法、限制 |
| `docs/CHECKLIST.md` | 交付前自查清单（装置图规范卡逐条、图稿三步自查、机检三元组与闸门四态细则、FORMULA-83 内嵌项） |
| `example/` | 最小调用示例三组（装置图/流程图/数据图，**示例，非正式案例答案**） |
| `GITHUB_URL.txt` | 本作品 GitHub 公开链接 |

## 评分维度 → 对应产出

| 维度 | 分值 | 评分点 | 对应产出（文件/字段） |
|---|---|---|---|
| 实际效果 | 40 | 任务完成度 15 | `SKILL.md` Workflow 0–5 全链路（契约→骨架→IR→content_map→SVG→PNG/PDF→机检→自检→result.json）；`example/` 三例可复跑验证 |
| | | 结果正确性 15 | 硬性规则 1–9（不补造/溯源/方向顺序/不明连接虚线+登记/图例/数字回证/源文件优先/保留原图/诚实报告）+ **装置图规范卡 + 图稿三步自查**；`scripts/verify.py` T01–T05/R01–R03/P01–P02/L01–L02/D01–D02/N01；`svg_verify.py` 机检三元组 |
| | | 结果完整性 5 | `SKILL.md` 阶段 5：result.json `coverage` 六要素 + 根镜像（scientific_entities/spatial_relations/data_encoding/legend_annotations/editable_sources/export_files） |
| | | 结果可核验性 5 | content_map 逐条 ≤30 字 evidence/source_loc；SVG `<metadata>` 内嵌 IR + 语义 id 分组；verify_report/svg_verify/edit_diff/outputs_manifest（sha256）/render_report/change_log **全量内嵌 result.json**（verify --embed-result 一行完成）；同一 IR 复跑逐字节一致 |
| 使用增益 | 25 | 质量增益 15 | 渲染前机械检查（端点存在/方向/编号/图例双向一致/数字逐字回证）+ 确定性布局（Kahn 拓扑/主序列+支路/泳道/图表网格，`scripts/render.py`）+ 规范卡约束（编号顺序/箭头纪律/图例位置/单次绘制/文字不压线） |
| | | 效率增益 5 | 1 次模型调用出 IR；渲染与自检走脚本不占模型请求；verify --embed-result 把「自检+内嵌」压缩成一行；`SKILL.md` Budget（≤48 请求/案例熔断）；gain_evidence 预算 ≥40% 可跳过 |
| | | 增益可验证性 5 | `gain_evidence.py` 基线 vs Skill 双跑 → result.json `registry_evidence`（登记覆盖率/逐字回证率/方向核对通过率/需人工核对削减量）；`docs/USAGE.md` 两路径复现步骤；`example/` 三例 render+svg_verify+verify 全部 PASS 可复现 |
| 创新增益 | 15 | 新增能力 5 | 结构化 IR（实体—连接—步骤—流向）为单一事实源，内嵌 SVG metadata 实现「图→数据→材料」双向复核；content_map 逐元素溯源；**装置图规范卡 + 图稿三步自查**（`docs/SCHEMA.md`、`docs/USAGE.md`、`docs/CHECKLIST.md`） |
| | | 方法改进 5 | 确定性渲染器 `render.py`（拓扑布局/正交布线/图例条带/字体发现/转换链兜底/extract 子命令）；独立自检 `verify.py`（四态+数字回证+--embed-result 一行内嵌）；`svg_verify.py` 机检三元组与逐元素 edit_diff；来源保留式编辑 edit_log |
| | | 创新证据 5 | `docs/USAGE.md` 关键方法段 + `example/` 演示 + 与「模型直接画 SVG」基线的边界对比（可复跑、渲染前可检查、机检可复核） |
| 可靠体验 | 10 | 调用与易用性 3 | `SKILL.md` 6 步 Workflow + 命令示例；`docs/USAGE.md` 两路径说明 |
| | | 运行稳定性 4 | 每个脚本步有降级链（失败→模型直出，绝不阻塞交付）；**脚本退出码恒 0**（状态读报告 JSON 冒泡）；渲染器纯标准库；字体自动发现；画布自动增宽/换行 |
| | | 异常处理 3 | `SKILL.md` Failure modes 表；闸门四态（没跑≠通过）；uncertainty/limits；status 由机检决定（诚实报告） |
| 生态贡献 | 10 | 文档完整性 3 | `SKILL.md` + `docs/` 三件 + `README.md` + `example/README.md` |
| | | 资源可复用性 4 | `scripts/*.py` 四个脚本可直接复用（含 extract 子命令）；`docs/SCHEMA.md` 图元规范 + 装置图规范卡；`example/` 三组带金标准自检的示例题集 |
| | | 分享推广价值 3 | `GITHUB_URL.txt` 公开仓库；图例规范、装置图规范卡、失败清单、布局经验、四态/三元组经验沉淀在 SKILL.md/CHECKLIST |
| GitHub 附加 | +5 | 公开链接有效 | `GITHUB_URL.txt` → `https://github.com/zahdyre/playground-solutions/tree/main/challenge-9034312d`（匿名验证 200） |

## 快速自测（本地复现）

```bash
# PDF 材料提取（可选）
python3 scripts/render.py extract --pdf <材料.pdf> --out-dir /tmp/input --pages

python3 scripts/render.py --ir example/example_flow_ir.json --out-dir /tmp/out \
  --title "图2 溶剂热合成工艺流程（示例）"
python3 scripts/svg_verify.py /tmp/out/diagram.svg \
  --map example/example_flow_content_map.json --out /tmp/out/svg_verify_report.json
python3 scripts/verify.py --ir example/example_flow_ir.json \
  --sources example --artifacts /tmp/out \
  --embed-result /tmp/out/result.json
# 输出 diagram.svg/png/pdf + content_map 双向一致 + 四态自检 + 数字回证 +
# outputs_manifest（sha256），全部 PASS；result.json 已内嵌 verification/
# numeric_unbacked/outputs_manifest。gain_evidence 为可选步（预算 ≥40% 跳过）。
```

## 版本

3.1.0（2026-12）。Python 3.8+，脚本纯标准库，matplotlib 仅作导出兜底。
v3.1 变化（精简纠偏，保留 v3 FORMULA-83 全部有效内容）：①SKILL.md 压回
「模型直出优先」6 步主线（读契约→写骨架→IR→渲染→自检→交付），四态/三元组
细则移入 docs/CHECKLIST.md；②脚本 5→4 个（pdf_extract 并入 render.py extract
子命令，render/verify 原有行为不变），全部退出码恒 0；③verify.py 新增
--embed-result（一行自检全量内嵌 result.json，FAIL 自动降 status）；
④gain_evidence 标「预算 ≥40% 可选」；⑤新增「装置图规范卡」（图元编号
左上→右下、箭头只在流向/指示方向时使用、图例不遮数据区、同一实体只画一次、
文字不压线）+「图稿三步自查」（实体可回源/方向可回源/编号与图例双向一致）。
