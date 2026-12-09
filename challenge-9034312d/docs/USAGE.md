# sci-diagram 使用与方法说明 v2.0

## 这是什么

一个可被 Agent 调用的科研绘图 Skill：把论文方法段落、装置清单、工艺描述、
数据表、既有图稿等科研材料，转成**可追溯、可编辑、可复核**的装置图/流程
图/技术路线图/机制图/数据图。核心思路是「材料 → 结构化 IR → 图稿 → 独立
自检」，图面优先由 Agent 直接产出，脚本只是可选加速器：

- 图上的每个实体、每条连线、每个编号都能回溯到材料原文（evidence +
  source_loc），关键图面可核验；
- 图稿是可编辑的分层 SVG 源文件（含内嵌 IR），同时交付 PNG（≥200 dpi）与
  PDF（矢量、字体嵌入）；
- 同一 IR 经 `render.py` 复跑输出逐字节一致，他人可独立复核。

## 调用方式（两条路径，脚本失败绝不阻塞交付）

1. 将本目录作为 Skill 安装（平台会安装到 `/skills/weekly-skill/`）。
2. Agent 读取 `/input/case.json` 与材料后，执行 `SKILL.md` 的阶段 0–4：

**路径 A（主路径，模型直出）**：阶段 1 模型按 `docs/SCHEMA.md` 直接写
`/app/work/<case_id>/ir.json`；阶段 2 直接写分层 `diagram.svg`（含 metadata
IR），再用手边转换器导出 PNG/PDF；阶段 3 手工按 SKILL.md Validation 七项
核对并把逐项 pass/fail 写进 result.json；阶段 4 直接写 result.json。

**路径 B（脚本加速器）**：同一 IR，用三个脚本完成渲染与自检（每个脚本失败
都有降级链，见 SKILL.md 阶段 0–3）：

```bash
# PDF 提取（失败则直接 pdftotext -layout / pdftoppm+OCR）
python3 /skills/weekly-skill/scripts/pdf_extract.py --pdf <f> \
  --out-dir /app/work/<case_id>/ --pages

# 渲染（SVG 生成纯标准库；PNG/PDF 转换链 cairosvg→chromium→inkscape→
#        rsvg-convert→libreoffice→matplotlib 兜底；失败则模型直写 SVG）
python3 /skills/weekly-skill/scripts/render.py \
  --ir /app/work/<case_id>/ir.json \
  --out-dir /app/output/<case_id>/ --title "<图题>" --font auto

# 自检（失败则修 IR 重跑 ≤2 轮；脚本不可用则手工核对七项）
python3 /skills/weekly-skill/scripts/verify.py \
  --ir /app/work/<case_id>/ir.json \
  --sources <材料目录> --artifacts /app/output/<case_id>/
```

## 输出约定

| 文件 | 说明 |
|---|---|
| `diagram.svg` | 分层可编辑源文件：layer-frame / layer-relations / layer-entities / layer-labels / layer-legend / layer-annotations（图表为 layer-chart-*），`<metadata>` 内嵌完整 IR |
| `diagram.png` | ≥200 dpi 栅格预览 |
| `diagram.pdf` | 矢量导出（字体嵌入） |
| `render_report.json` | 渲染记录：文件、尺寸、转换器、字体、告警 |
| `verify_report.json/.md` | 自检结论：溯源、端点、编号、图例、数据、导出件 |
| `ir.json` | 中间表示，与 SVG metadata 一致 |
| `change_log.md` | 修改记录（修了什么、为什么、依据） |
| `result.json` | case_id、status、coverage 六要素（+根镜像）、evidence、sources、uncertainty、change_records、verification、limits、outputs |

## 关键方法

- **结构化中间表示（IR）**：实体/关系/步骤/流向/数据五要素 + 证据定位，
  是布图、自检与重绘的单一事实源。创新点：图面正确性在渲染前即可机械检查
  （端点存在性、方向、编号、图例双向一致），而不是渲染后靠人看。
- **确定性渲染**：布局算法固定（装置链 Kahn 拓扑序、流程主序列+支路行、
  路线泳道、图表网格），同一 IR 复跑必得同一 SVG。
- **独立自检**：verify.py 与 render.py 相互独立，逐项核对溯源与导出。
- **来源保留式编辑**：对既有图稿先提取全部元素为 IR，仅做任务要求的改动，
  每项改动进 edit_log，未要求内容一律保留。

## 适用场景与限制

适用：实验装置/装配图、工艺步骤流程图（含并行支路与循环回流）、技术路线
（阶段/里程碑）、机制示意图、数据图表、已有图稿的改标注/重绘（含生物来源
原图按原布局重绘）。

限制：不做数据分析与拟合；不判断实验方案科学性；不负责期刊排版与投稿
格式适配。材料缺失的信息不补造（图上标「?」+ uncertainty）。图面美观度
不是本 Skill 的优化目标，正确性与可复核性才是。

## 失败处理与自查

- 脚本失败：按 SKILL.md 阶段 0–3 的降级链由 Agent 手工完成，绝不阻塞交付。
- 运行失败：按真实状态写 result.json（failed/partial），写明失败点，已产出
  的中间件照常保留。
- 自检失败：优先修 IR（最多 2 轮），每轮记 change_log；修不动就按真实状态
  交付。
- 自查清单见 `docs/CHECKLIST.md`。

## 版本与依赖

- 需要 Python 3.8+；`render.py`/`verify.py`/`pdf_extract.py` 纯标准库；
  仅当 SVG 转换器全部缺失时使用 matplotlib 兜底（平台 scientific-python
  预装）。
- 中文字体：运行时自动发现（fc-list / 常见路径）；找不到时 SVG 仍可交付并
  在 render_report 中记录告警。
- 本作品版本：2.0.0（2026-12）。v2 变化：模型直出优先，脚本降为可选加速器，
  每个脚本调用写明降级链。
