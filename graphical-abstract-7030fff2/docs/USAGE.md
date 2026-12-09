# sci-graphical-abstract 使用与方法说明 v1.0

## 这是什么

一个可被 Agent 调用的图形摘要 Skill：把论文、研究描述、实验记录、真实数据表、
既有图稿等科研材料，压成**一页之内、可追溯、可编辑、可复核**的图形摘要
（研究问题 Q → 方法 M → 核心结果 R → 结论 C），并交付分层可编辑 SVG + PNG +
PDF 与溯源记录。核心思路是「材料 → 结构化 IR → 图稿 → 独立自检」，图面优先
由 Agent 直接产出，脚本只是可选加速器：

- 图上的每个实体、每条因果箭头、每个数值都能回溯到材料原文（evidence +
  source_loc），关键图面可核验；
- 图稿是可编辑的分层 SVG 源文件（含内嵌 IR），同时交付 PNG（≥200 dpi）与
  PDF（矢量、字体嵌入）；
- 同一 IR 经 `render.py` 复跑输出逐字节一致，他人可独立复核。

## 调用方式（两条路径，脚本失败绝不阻塞交付）

1. 将本目录作为 Skill 安装（平台会安装到 `/skills/weekly-skill/`）。
2. Agent 读取 `/input/case.json` 与材料后，执行 `SKILL.md` 的阶段 0–4：

**路径 A（主路径，模型直出）**：阶段 1 模型按 `docs/SCHEMA.md` 直接写
`/app/work/<case_id>/ir.json`；阶段 2 直接写分层 `diagram.svg`（含 metadata
IR），再用手边转换器导出 PNG/PDF；阶段 3 手工按 SKILL.md Validation 八项
核对并把逐项 pass/fail 写进 result.json；阶段 4 直接写 result.json。

**路径 B（脚本加速器）**：同一 IR，用三个脚本完成渲染与自检（每个脚本失败
都有降级链，见 SKILL.md 阶段 0–3）：

```bash
# PDF 提取（失败则直接 pdftotext -layout / pdftoppm+OCR）
python3 /skills/weekly-skill/scripts/pdf_extract.py --pdf <f> \
  --out-dir /app/work/<case_id>/ --pages

# 渲染（SVG 生成纯标准库；graphical_abstract=面板行布局：4 面板各占一行，
#       面板内容经 containment 排在同行；PNG/PDF 转换链 cairosvg→chromium→
#       inkscape→rsvg-convert→libreoffice→matplotlib 兜底；失败则模型直写 SVG）
python3 /skills/weekly-skill/scripts/render.py \
  --ir /app/work/<case_id>/ir.json \
  --out-dir /app/output/<case_id>/ --title "<图题>" --font auto

# 自检（失败则修 IR 重跑 ≤2 轮；脚本不可用则手工核对八项）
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
| `verify_report.json/.md` | 自检结论：面板角色、溯源、端点、图例、数据、导出件 |
| `ir.json` | 中间表示，与 SVG metadata 一致 |
| `change_log.md` | 修改记录（修了什么、为什么、依据） |
| `result.json` | case_id、status、outputs、editable_sources / exports / provenance_records（题面三交付组镜像到根）、coverage 六要素（+根镜像）、evidence、sources、uncertainty、change_records、verification、limits |

## 关键方法

- **面板—要点映射**：先把材料压成 Q/M/R/C 四面板、每面板 1-3 条要点，只上图面
  关键信息、其余进图注；图面元素逐条对应要点，防止「热闹信息图」。
- **结构化中间表示（IR）**：实体/关系/编码/图例 + 证据定位，是布图、自检与
  重绘的单一事实源。创新点：图面正确性（面板齐全、端点存在、因果方向、图例
  双向一致、编码数值有出处）在渲染前即可机械检查，而不是渲染后靠人看。
- **数据编码规则**：结果数值经视觉通道（颜色/长度/面积/亮度）编码时，每条
  编码带 {value, unit, source_loc}；色觉差异用蓝橙替代红绿、灰度靠明度拉开；
  图例样式与编码含义双向绑定。
- **确定性渲染**：面板布局固定（面板各占一行、内容随 containment 排同行），
  同一 IR 复跑必得同一 SVG。
- **独立自检**：verify.py 与 render.py 相互独立；面板实体（category=panel）
  是结构件、豁免标签溯源，但其要点证据仍被检查。
- **来源保留式编辑**：生物来源原图先转位图逐区查看，按原图坐标逐元素重绘，
  仅做任务要求的改动，每项改动进 edit_log，未要求内容一律保留。

## 适用场景与限制

适用：论文/基金申请单页图形摘要、机制图、结果数据编码面板、图表（真实源数
据）、既有图稿（含生物来源原图）的来源保留式编辑/重绘。

限制：不做论文正文写作与统计分析；不判断实验方案科学性；不负责期刊排版与
投稿格式适配。材料缺失的信息不补造（图上标「?」+ uncertainty）。图面美观度
不是本 Skill 的优化目标，正确性、单页可读性与可复核性才是。

## 失败处理与自查

- 脚本失败：按 SKILL.md 阶段 0–3 的降级链由 Agent 手工完成，绝不阻塞交付。
- 运行失败：按真实状态写 result.json（failed/partial），写明失败点，已产出的
  中间件照常保留。
- 自检失败：优先修 IR（最多 2 轮），每轮记 change_log；修不动就按真实状态交付。
- 自查清单见 `docs/CHECKLIST.md`。

## 版本与依赖

- 需要 Python 3.8+；`render.py`/`verify.py`/`pdf_extract.py` 纯标准库；仅当
  SVG 转换器全部缺失时使用 matplotlib 兜底（平台 scientific-python 预装）。
- 中文字体：运行时自动发现（fc-list / 常见路径）；找不到时 SVG 仍可交付并在
  render_report 中记录告警。
- 本作品版本：1.0.0（2026-12）。从同组 sci-diagram（challenge-9034312d）v2
  架构派生：模型直出优先、脚本可选加速器、每步降级链；新增图形摘要专属的
  面板—要点映射、视觉编码溯源、单页版式约束与生物原图来源保留式重绘规则。
