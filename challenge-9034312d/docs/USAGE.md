# sci-diagram 使用与方法说明 v3.1

## 这是什么

一个可被 Agent 调用的科研绘图 Skill：把论文方法段落、装置清单、工艺描述、
数据表、既有图稿等科研材料，转成**可追溯、可编辑、可复核**的装置图/流程
图/技术路线图/机制图/数据图。核心思路是「材料 → 结构化 IR → 图稿 → 独立
自检 → 增益证据」，图面优先由 Agent 直接产出，脚本只是可选加速器：

- 图上的每个实体、每条连线、每个编号都能回溯到材料原文（content_map 逐条
  ≤30 字 evidence + source_loc），关键图面可核验；
- 图稿是可编辑的分层 SVG 源文件（含内嵌 IR），同时交付 PNG（≥200 dpi）与
  PDF（矢量、字体嵌入）；
- 同一 IR 经 `render.py` 复跑输出逐字节一致，他人可独立复核；
- **装置图规范卡**：图元编号左上→右下、箭头只在流向/指示方向时使用、图例
  不遮数据区、同一实体只画一次、文字不压线；配套「图稿三步自查」（实体可
  回源/方向可回源/编号与图例双向一致），见 `docs/CHECKLIST.md` B 节；
- **FORMULA-83**：result.json 骨架先行、增量写盘；机检三元组
  {item, template_value, applied, match}、闸门四态、数字逐字回证
  （numeric_unbacked）、产物 sha256 清单、增益双跑（registry_evidence）
  **全部整份内嵌 result.json**；脚本退出码恒 0，状态从报告 JSON 冒泡。

## 调用方式（两条路径，脚本失败绝不阻塞交付）

1. 将本目录作为 Skill 安装（平台会安装到 `/skills/weekly-skill/`）。
2. Agent 读取 `/input/case.json` 与材料后，执行 `SKILL.md` 的阶段 0–6。

**路径 A（主路径，模型直出）**：阶段 1 先写 result.json 骨架；阶段 2 模型按
`docs/SCHEMA.md` 直接写 `/app/work/<case_id>/ir.json` + content_map.json；
阶段 3 直接写分层 `diagram.svg`（含 metadata IR、语义 id 分组），再用手边
转换器导出 PNG/PDF，并过一遍「装置图规范卡 + 图稿三步自查」；阶段 4 手工按
SKILL.md Validation 七项核对并把逐项 pass/fail + 四态写进 result.json；
阶段 5 预算 ≥40% 时跳过 gain_evidence，直接写全量 result.json。

**路径 B（脚本加速器）**：同一 IR，用脚本完成渲染与自检（每个脚本失败都有
降级链，见 SKILL.md 阶段 0–5；所有脚本退出码恒 0，真实状态读报告 JSON）：

```bash
# PDF 提取（render.py 的 extract 子命令；失败则直接 pdftotext -layout /
#        pdftoppm + OCR）
python3 /skills/weekly-skill/scripts/render.py extract --pdf <f> \
  --out-dir /app/work/<case_id>/ --pages

# 渲染（SVG 生成纯标准库；PNG/PDF 转换链 cairosvg→chromium→inkscape→
#        rsvg-convert→libreoffice→matplotlib 兜底；失败则模型直写 SVG）
python3 /skills/weekly-skill/scripts/render.py \
  --ir /app/work/<case_id>/ir.json \
  --out-dir /app/output/<case_id>/ --title "<图题>" --font auto

# SVG 机检（分层/语义id/文字/图例/content_map↔SVG 双向；报告内嵌 result.json）
python3 /skills/weekly-skill/scripts/svg_verify.py \
  /app/output/<case_id>/diagram.svg \
  --map /app/output/<case_id>/content_map.json \
  --out /app/output/<case_id>/svg_verify_report.json \
  --embed-result /app/output/result.json

# 编辑工单逐元素 diff（source-preserving 证据；整份 edit_diff 内嵌）
python3 /skills/weekly-skill/scripts/svg_verify.py \
  /app/output/<case_id>/diagram_edited.svg \
  --diff /app/output/<case_id>/diagram_original.svg \
  --out /app/output/<case_id>/edit_diff.json \
  --embed-result /app/output/result.json

# 自检（一行：四态 + 数字逐字回证 + 产物 sha256 清单，全量内嵌 result.json
#       的 verification/numeric_unbacked/outputs_manifest；失败则修 IR 重跑 ≤2 轮）
python3 /skills/weekly-skill/scripts/verify.py \
  --ir /app/work/<case_id>/ir.json \
  --sources <材料目录> --artifacts /app/output/<case_id>/ \
  --embed-result /app/output/result.json

# 增益证据双跑（预算 ≥40% 可选，可跳过；--write 写回 registry_evidence）
python3 /skills/weekly-skill/scripts/gain_evidence.py \
  --result /app/output/result.json --source <材料目录> --baseline
python3 /skills/weekly-skill/scripts/gain_evidence.py \
  --result /app/output/result.json --source <材料目录> --write
```

## 输出约定

| 文件 | 说明 |
|---|---|
| `diagram.svg` | 分层可编辑源文件：layer-frame / layer-relations / layer-entities / layer-labels / layer-legend / layer-annotations（图表为 layer-chart-*），每个实体/关系/系列带语义 id 分组，`<metadata>` 内嵌完整 IR |
| `diagram.png` | ≥200 dpi 栅格预览 |
| `diagram.pdf` | 矢量导出（字体嵌入） |
| `content_map.json` | 逐元素溯源登记表（element_id + ≤30 字逐字 evidence + source_loc），整份内嵌 result.json |
| `render_report.json` | 渲染记录：文件、尺寸、sha256、转换器、字体、告警、degraded |
| `outputs_manifest.json` | 每图产出清单：路径 + 尺寸 + sha256（整份内嵌 result.json） |
| `verify_report.json/.md` | 自检结论：溯源、端点、编号、图例、数据、导出件 + 四态 + numeric_unbacked |
| `ir.json` | 中间表示，与 SVG metadata 一致 |
| `change_log.md` | 修改记录（修了什么、为什么、依据） |
| `result.json` | case_id、status、coverage 六要素（+根镜像）、content_map、svg_verify、edit_diff、verification（四态）、numeric_unbacked、outputs_manifest、registry_evidence、render_evidence、evidence、sources、uncertainty、change_records、limits、outputs |

## 关键方法

- **结构化中间表示（IR）**：实体/关系/步骤/流向/数据五要素 + 证据定位，
  是布图、自检与重绘的单一事实源。创新点：图面正确性在渲染前即可机械检查
  （端点存在性、方向、编号、图例双向一致、数字逐字回证），而不是渲染后靠
  人看。
- **确定性渲染**：布局算法固定（装置链 Kahn 拓扑序、流程主序列+支路行、
  路线泳道、图表网格），同一 IR 复跑必得同一 SVG。
- **独立自检 + 闸门四态**：verify.py 与 render.py 相互独立；每条检查登记
  enforced / skipped_not_provided / not_found / unreadable，没跑 ≠ 通过。
- **不明连接虚线化**：来源未明示的连接 `evidence_quality:"inferred"` →
  渲染器自动画虚线箭头，并在 uncertainty 登记（R03 机械检查）。
- **装置图规范卡（v3.1 新增）**：图元编号左上→右下、箭头只在流向/指示方向
  时使用、图例不遮数据区、同一实体只画一次、文字不压线；配套「图稿三步自
  查」（实体可回源/方向可回源/编号与图例双向一致），与机检（svg_verify 三元
  组、verify 四态）形成「规则卡 → 人工自查 → 机械复核」三层防线。
- **来源保留式编辑**：对既有图稿先提取全部元素为 IR，仅做任务要求的改动，
  每项改动进 edit_log，未要求内容一律保留；svg_verify --diff 逐元素
  changed/before/after 提供机械证据。
- **增益证据双跑**：同源材料下「基础 Agent 不登记证据」路径 vs 本 Skill
  实际路径的可核对规模对照，写进 result.json.registry_evidence（预算 ≥40%
  可跳过，不阻塞交付）。

## 适用场景与限制

适用：实验装置/装配图、工艺步骤流程图（含并行支路与循环回流）、技术路线
（阶段/里程碑）、机制示意图、数据图表、已有图稿的改标注/重绘（含生物来源
原图按原布局重绘）。

限制：不做数据分析与拟合；不判断实验方案科学性；不负责期刊排版与投稿
格式适配。材料缺失的信息不补造（图上标「?」+ uncertainty）。图面美观度
不是本 Skill 的优化目标，正确性与可复核性才是。

## 失败处理与自查

- 脚本失败：退出码恒 0；按 SKILL.md 阶段 0–5 的降级链由 Agent 手工完成，
  绝不阻塞交付；状态从报告 JSON 冒泡进 result.json。
- 运行失败：按真实状态写 result.json（failed/partial），写明失败点，已产出
  的中间件照常保留。
- 自检失败：优先修 IR（最多 2 轮），每轮记 change_log；修不动就按真实状态
  交付。
- 自查清单见 `docs/CHECKLIST.md`。

## 版本与依赖

- 需要 Python 3.8+；`render.py`（含 extract 子命令）/`verify.py`/
  `svg_verify.py`/`gain_evidence.py` 纯标准库；仅当 SVG 转换器全部缺失时使用
  matplotlib 兜底（平台 scientific-python 预装）。
- 中文字体：运行时自动发现（fc-list / 常见路径）；找不到时 SVG 仍可交付并
  在 render_report 中记录告警。
- 本作品版本：3.1.0（2026-12）。v3.1 变化（在 v3 FORMULA-83 基础上做精简
  纠偏）：①SKILL.md 压回「模型直出优先」6 步主线（读契约→写骨架→IR→渲染→
  自检→交付），四态/三元组细则移入 docs/CHECKLIST.md；②脚本合并为 4 个
  （pdf_extract 并入 render.py extract 子命令，render/verify 原行为不变），
  全部退出码恒 0；③verify.py 新增 --embed-result（一行自检全量内嵌
  result.json，FAIL 自动降 status）；④gain_evidence 标为「预算 ≥40% 可选」；
  ⑤新增「装置图规范卡」（编号顺序/箭头纪律/图例位置/单次绘制/文字不压线）
  +「图稿三步自查」。
