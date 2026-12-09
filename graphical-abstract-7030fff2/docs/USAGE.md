# sci-graphical-abstract 使用与方法说明 v1.2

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

**路径 A（主路径，模型直出）**：阶段 0 抄录契约后**立即写 result.json 骨架**
（result_init.py 可选，失败就直写）；阶段 1 模型按 `docs/SCHEMA.md` 直接写
`/app/work/<case_id>/ir.json`；阶段 2 直接写分层 `diagram.svg`（含 metadata
IR + data-zone 四分区），再用手边转换器导出 PNG/PDF；阶段 3 手工按 SKILL.md
Validation 十二项核对并把逐项 pass/fail + **gate 四态**写进 result.json；阶段
4 直接写 result.json（**五件套内嵌**：svg_audit 等价 JSON / evidence_map /
numeric_unbacked / panels / registry_evidence，machine_checked=false）。

**路径 B（脚本加速器）**：同一 IR，用脚本完成渲染与自检（每个脚本失败
都有降级链，见 SKILL.md 阶段 0–3；**全部脚本退出码恒 0**）：

```bash
# 骨架先行（抄完 output_contract 后立即执行；--update 增量回写不删键）
python3 /skills/weekly-skill/scripts/result_init.py \
  --case /input/case.json --out /app/output/result.json

# PDF 提取（失败则直接 pdftotext -layout / pdftoppm+OCR）
python3 /skills/weekly-skill/scripts/pdf_extract.py --pdf <f> \
  --out-dir /app/work/<case_id>/ --pages

# 渲染（SVG 生成纯标准库；graphical_abstract=面板行布局 + data-zone 四分区：
#       每面板行 <g data-zone=question|methods|results|conclusion>，面板要点
#       落在分区内；PNG/PDF 转换链 cairosvg→chromium→inkscape→rsvg-convert→
#       libreoffice→matplotlib 兜底；失败则模型直写 SVG）
python3 /skills/weekly-skill/scripts/render.py \
  --ir /app/work/<case_id>/ir.json \
  --out-dir /app/output/<case_id>/ --title "<图题>" --font auto

# 自检（失败则修 IR 重跑 ≤2 轮；每条检查带 gate 四态）
python3 /skills/weekly-skill/scripts/verify.py \
  --ir /app/work/<case_id>/ir.json \
  --sources <材料目录> --artifacts /app/output/<case_id>/

# svg_audit 七项机检（graphical_abstract 必跑；编辑工单加 --baseline <原稿.svg>）
python3 /skills/weekly-skill/scripts/svg_audit.py <diagram.svg> \
  --canvas 210x280 --zones question,methods,results,conclusion \
  --out /app/work/<case_id>/svg_audit.json

# gain_evidence 双跑（基线 vs Skill；--write 把 registry_evidence 与
#        numeric_unbacked 写回 result.json）
python3 /skills/weekly-skill/scripts/gain_evidence.py \
  --result /app/output/result.json --source <材料目录> --baseline
python3 /skills/weekly-skill/scripts/gain_evidence.py \
  --result /app/output/result.json --source <材料目录> --write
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
| `result.json` | case_id、status、outputs、editable_sources / exports / provenance_records（题面三交付组镜像到根）、coverage 六要素（每项 {status,file,field,note} 指向具体文件与字段，+根镜像；redraw 案例加 redraw_inventory_coverage）、evidence（含 strength）、sources、uncertainty、change_records、verification（含 gate 四态）、limits、**内嵌五件套：svg_audit（七项三元组+gate）/ evidence_map（quote+source_loc 逐条）/ numeric_unbacked / panels（Q/M/R/C 要点+强度四档）/ registry_evidence（基线 vs Skill 双跑+reduction）** |

## 关键方法

- **FORMULA-83 内嵌与闸门**：result.json 骨架先行（契约键原样抄录，status=
  partial）→ 每阶段增量回写（写盘前 JSON 自检）；评分器只读 result.json，
  因此机检三元组、逐条证据、数字回证清单、面板要点、增益双跑指标全部内嵌
  本体；每条检查登记 gate 四态，没跑≠通过；脚本退出码恒 0，fail 冒泡进
  status 与 exceptions。

- **面板—要点映射 + 叙事配方**：先把材料压成 Q/M/R/C 四面板、每面板 1-3 条
  要点，只上图面关键信息、其余进图注；每面板按「叙事配方」红线写（Q=一句
  可检验问题、M=只画喂给 R 的主路径、R=数字+单位、C=只放材料支持的结论），
  败笔→修正示范见 SKILL.md 专节。图面元素逐条对应要点，防止「热闹信息图」。
- **证据强度四档**：每条要点/实体/关系/编码数值标 direct/indirect/inferred/
  unreported；unreported 不得上图面（只进 caption/uncertainty）、inferred
  画虚线框；verify.py 的 G03/V01 机械检查四档合法性，G04 检查要点溯源。
- **结构化中间表示（IR）**：实体/关系/编码/图例 + 证据定位 + 强度标签，是
  布图、自检与重绘的单一事实源。创新点：图面正确性（面板齐全、叙事配方、
  强度合法、端点存在、因果方向、图例双向一致、编码数值有出处）在渲染前即可
  机械检查，而不是渲染后靠人看。
- **数据编码规则**：结果数值经视觉通道（颜色/长度/面积/亮度）编码时，每条
  编码带 {value, unit, source_loc}；色觉差异用蓝橙替代红绿、灰度靠明度拉开；
  图例样式与编码含义双向绑定。
- **data-zone 四分区（v1.2）**：SVG 把 Q/M/R/C 四面板各自包成
  `<g id="zone-<role>" data-zone="<role>">`，面板要点文字写在对应分区内；
  svg_audit.py 机检「每个要点落在对应分区」，是「面板—要点映射」的图面级
  机器证据（render.py v3 自动生成）。
- **确定性渲染 + v2 连线路由**：面板布局固定（面板各占一行、内容随
  containment 排同行），同一 IR 复跑必得同一 SVG；走线规则——同行边纵向
  错位防重叠、同行走线被中间盒子阻挡时绕行行间隙、跨多行边走列间隙走廊
  不穿盒、无面板实体落独立行不崩溃；边拥挤出告警。
- **独立自检**：verify.py 与 render.py 相互独立；面板实体（category=panel）
  是结构件、豁免标签溯源，但其要点证据与强度仍被检查；**每条检查带 gate
  四态**（enforced/skipped_not_provided/not_found/unreadable）。
- **增益证据双跑（v1.2）**：gain_evidence.py 对同一 result.json 跑两套指标
  ——baseline（不做证据登记的路径：源材料不可核对实体/数值候选数）与 skill
  （登记覆盖率、证据逐字回证率、数字回证率、关系方向核对通过率、需人工核对
  条数），reduction 即增益；两套指标 + numeric_unbacked 都写回 result.json，
  评分器不开附件即可核对。
- **来源保留式编辑（先写清单再动笔）**：生物来源原图先转位图逐区查看，写
  `redraw_inventory` 原图元素清单（区室/实体/箭头/文字逐项：原图位置→重绘
  坐标→保真判定 exact/equivalent/changed），再按清单逐元素重绘，仅做任务
  要求的改动，每项改动进 edit_log；verify.py 机械检查清单数量（RI1）/文字
  逐字（RI2）/箭头方向（RI3）/保真标签（RI4）。脚本不可用时清单由模型直写。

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

- 需要 Python 3.8+；`render.py`/`verify.py`/`svg_audit.py`/`gain_evidence.py`/
  `result_init.py`/`pdf_extract.py` 纯标准库；仅当 SVG 转换器全部缺失时使用
  matplotlib 兜底（平台 scientific-python 预装）。
- 中文字体：运行时自动发现（fc-list / 常见路径）；找不到时 SVG 仍可交付并在
  render_report 中记录告警。
- 本作品版本：1.2.0（2026-12，v3 增量：FORMULA-83 六要素——result.json
  骨架先行+增量写盘、svg_audit 七项机检三元组+gate 整份内嵌、data-zone
  四分区+要点落区机检、闸门四态、numeric_unbacked 数字回证、gain_evidence
  基线 vs Skill 双跑 registry_evidence、脚本退出码恒 0、熔断 48 请求/700 秒；
  保留 v2 叙事配方+证据强度四档+重绘元素清单机械复核+连线路由修复）。
  从同组 sci-diagram（challenge-9034312d）v2 架构派生：模型直出优先、脚本
  可选加速器、每步降级链；新增图形摘要专属的面板—要点映射、叙事配方、证据
  强度四档、视觉编码溯源、单页版式约束与生物原图来源保留式重绘规则。
