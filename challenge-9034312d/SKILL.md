---
name: sci-diagram
description: "Turn scientific materials into traceable, editable and re-verifiable apparatus, flow, technical-route, mechanism or data-chart figures. Extract entities, relations, steps, flows and data with verbatim evidence and source locations into a structured JSON intermediate representation (IR), then produce a layered editable SVG with the full IR embedded in metadata plus PNG and PDF exports, and self-verify entity traceability, endpoint existence and direction, step ordering, legend mapping, data consistency and export integrity. Produce deliverables directly first (model-written IR, SVG and result.json); the bundled scripts render.py, verify.py and pdf_extract.py are optional accelerators and every script call has a documented degradation chain."
---

# sci-diagram — 科研装置图 / 流程图 / 技术路线图 Skill

把科研材料变成**可追溯、可编辑、可复核**的图稿。**先直接产出交付物，脚本
只是可选加速器**：每一步都有降级链，脚本失败绝不阻塞交付。判断做没做对看
三件事：图上每个实体能否追溯到输入材料；连接方向与先后顺序是否成立；交付
物能否被别人打开、修改并复跑出同一张图。

**第一步永远是：逐条读 `/input/case.json` 与 task.md 的 output_contract，
抠出确切要求的文件名、JSON 字段、导出格式与证据范围；再读全部材料文件的
实际内容（PDF 先提取文本，图表读实际数据文件，原图任务先看原图），绝不凭
文件名或领域标签猜内容。题面「组织方具体输入修订」优先于任何习惯假设。**

## 适用条件

- 输入要求装置图/装配图、步骤流程图、材料流向图、技术路线图、机制示意图、
  数据图表，或对已有图稿的编辑/重绘，且要求交付「可编辑源文件 + 导出件」。
- 材料可能是：论文方法段落/正文、装置清单、工艺描述、PDF（含图）、真实数据
  文件（CSV/XLSX/TXT）、既有图稿。**不适用**：纯数据分析与拟合、实验方案
  合理性评审、期刊排版。

## 硬性规则

1. **不凭空造内容**。实体名称、数量、数值必须来自输入材料；材料未给出的
   连接、部件、参数不得补造。不确定处写入 `uncertainty`，图上标「?」或
   虚线框。
2. **逐项溯源**。IR 中每个实体、每条连接、每个步骤带 `evidence`（材料原文
   逐字引用）与 `source_loc`（文件:页码/章节/表格行列）；数字必须出现在
   引用里。
3. **方向与顺序**。箭头方向与材料的物料/能量/信息流向一致；步骤编号与正文
   顺序逐条对应；循环回流指回编号更小的步骤。
4. **图例一致**。图例每种线型/颜色/形状必须被图内使用；图内每种样式必须
   对上图例条目。
5. **源文件优先**。主交付物是分层可编辑 SVG（`<metadata>` 内嵌完整 IR），
   再交付 PNG（≥200 dpi）与 PDF（矢量、字体嵌入）；三者内容一致。
6. **重绘/编辑保留原图**。先完整提取原图全部元素（pdf-render/OCR 转位图
   逐区查看），只做任务要求的改动，每项改动记 `edit_log`（前/后/理由/依据）。
7. **诚实报告**。运行状态由自检结果决定，不由乐观决定；部分完成写
   `partial` + limits，绝不伪装成 `success`。

## Workflow（每案例；模型直出优先）

### 0. 读输入（工具/脚本，不占模型请求）

读 `/input/case.json`、task.md、全部材料文件。PDF 优先用
`python3 /skills/weekly-skill/scripts/pdf_extract.py --pdf <f> --out-dir
/app/work/<case_id>/ --pages`（可选加速器；失败直接 `pdftotext -layout
<f> out.txt`，纯扫描件才 OCR）。图表任务读实际数据文件并记行列来源。编辑
既有图任务：先用 pdf-render/OCR 把原图转成位图逐区查看，记下原图全部元素、
标注、图例与坐标，作为重绘基准。原始提取文本落盘 `/app/work/<case_id>/`。

### 1. 模型直写 IR（1 次模型调用，产出 JSON）

按 `docs/SCHEMA.md` 写 `/app/work/<case_id>/ir.json`。要点：

- 实体 `label` 用材料原文用词；同类部件（1#泵/2#泵）为不同实体 +
  `quantity`/编号，不合并成模糊的「泵」。
- 关系 `kind` ∈ {material_flow, energy_flow, signal_flow, sequence,
  dependency, loop_back, containment}，每条有方向与依据。
- 步骤按正文顺序编号 1..N；并行支路 `parallel_with`；循环 `loop_to` 指回更
  小步骤号；终止条件单独标出。
- 图例 `legend` 的键必须与实体/关系/系列的样式实际取值一致。
- 图表任务数值全部来自实际数据文件；没有误差列就不填 yerr（不画误差棒）。
- 每条 evidence={quote, source_loc}，quote 逐字来自材料。

### 2. 产出图稿（脚本加速器优先，失败或不适配就模型直写）

- 常规盒式布局（apparatus/process/route/chart）先试确定性渲染器：

  ```bash
  python3 /skills/weekly-skill/scripts/render.py \
    --ir /app/work/<case_id>/ir.json \
    --out-dir /app/output/<case_id>/ --title "<图题>" --font auto
  ```

  产出分层 SVG + PNG + PDF + `render_report.json`（转换链 cairosvg →
  chromium → inkscape → rsvg-convert → libreoffice → matplotlib 兜底；
  SVG 生成纯标准库，几乎不会失败）。同一 IR 复跑输出逐字节一致，可复核。

- **降级链（脚本失败绝不阻塞交付）**：render.py 失败 → 模型直接写
  `diagram.svg`（分层组 layer-frame / layer-relations / layer-entities /
  layer-labels / layer-legend / layer-annotations，图表用 layer-chart-*，
  `<metadata>` 内嵌完整 IR、真文字不用描边字、width/height 用 mm 并给
  viewBox、font-family 含 CJK 回退）；PNG/PDF 缺失 → 按上面转换链逐个试
  （chromium headless --screenshot/--print-to-pdf、inkscape、rsvg-convert、
  cairosvg）→ matplotlib 最小脚本兜底 → 全失败只交付 SVG 并在 limits 说明
  「容器无 SVG→PNG/PDF 转换器」。
- 重绘/编辑任务（要保留原图布局）或装置图需要真实形状时：**模型直接写
  diagram.svg**（按原图元素坐标手工布图），render.py 只作备选。
- 产出后必查：打开 SVG/PNG 检查布局、中文无方框、箭头方向、图例；发现问题
  改 IR 重跑或直接改 SVG，改动记 `change_log.md`。

### 3. 自检（脚本优先，失败就手工逐项核对）

```bash
python3 /skills/weekly-skill/scripts/verify.py \
  --ir /app/work/<case_id>/ir.json \
  --sources <材料目录> --artifacts /app/output/<case_id>/
```

产出 `verify_report.json/.md`。任一 FAIL → 修 IR/图稿后重跑阶段 2–3（≤2 轮，
每轮改动记 change_log.md）；仍失败按真实状态交付并写 limits。脚本不可用 →
手工按下方 Validation 七项核对，把逐项 pass/fail 写进 result.json 的
`verification`。PASS 才算 PASS，禁止伪造通过记录。

### 4. 汇总 result.json（模型直写，1 次调用）

写 `/app/output/result.json`，字段：

- `case_id`、`status`（success/partial/failed，由自检结果决定）、
  `task_summary`、`figure_kind`、`outputs`（文件路径清单）。
- `coverage` 六要素，逐项列文件或说明：scientific_entities /
  spatial_relations / data_encoding / legend_annotations /
  editable_sources / export_files——**同时把这六项在 result 根上镜像一份**。
- `evidence`（实体/关系/步骤 → {quote, source_loc} 对照，可指向 IR）、
  `sources`（输入材料清单与版本）、`uncertainty`、`change_records`。
- `verification`：实际执行的每项检查逐条 pass/fail；`limits`。
- output_contract 的其余字段全部带上；答不出的写 `missing_information`
  并说明，不静默留空。

文件放 `/app/output/<case_id>/`（diagram.svg/png/pdf、ir.json、
render_report.json、verify_report.json/.md、change_log.md）；根上放带
`<case_id>_` 前缀的主图副本与 result.json；多案例时根 result.json 含
`cases` 汇总。

## Validation（每案例七项自检）

1. **实体溯源**：每个实体 label 逐字/分词命中材料原文，未命中即 FAIL。
2. **证据完整**：每个实体有 evidence（quote）与 source_loc；关系/步骤缺
   证据记 warn。
3. **端点与方向**：每条关系两端点存在、无自环；loop_back 指回更小步骤号。
4. **编号顺序**：步骤号恰为 1..N 且与正文顺序一致；parallel/loop 引用有效。
5. **图例一致**：图例条目在图内被使用；图内每种颜色/线型都有图例条目。
6. **数据一致**：图表 series 的 x/y/yerr 长度一致且数值合法；来源行列齐全。
7. **导出件**：SVG 可解析、分层组齐全、metadata 含合法 IR；PNG/PDF 存在且
   头合法；render_report 存在（无转换器时此项如实记 fail + limits）。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 材料缺失/歧义/冲突 | 不补造；采用最直接读法，图上标「?」+ uncertainty，冲突以数据文件/原图为准 |
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 中文字体缺失 | 自动发现系统 CJK 字体（fc-list/常见路径）；仍失败 SVG 照常交付并记告警 |
| 无 SVG→PNG/PDF 转换器 | 按转换链逐个试 → matplotlib 兜底 → 只交付 SVG 并记 limits |
| 画布溢出 | 自动增宽/换行，仍溢出缩小字号（≥7pt）或分栏；记 change_log |
| 脚本失败 | 按阶段 0–3 降级链由模型手工完成（直写 IR/SVG/手工核对），绝不阻塞交付 |
| 自检 FAIL | 修 IR 重跑（≤2 轮），每轮记 change_log；修不动按真实状态交付 |

## Budget（严格遵守）

每案例模型请求 ≤ **10 次**（上限 64 次）、总运行 ≤ **900 秒**、单次响应 ≤
**16384 tokens**。提取、渲染、自检优先走脚本；中间产物尽早落盘；预算不足
时交付已完成的 partial（写 limits），不放弃。

## 输入 / 输出约定

- 输入：`/input/case.json`（case_id、任务、材料路径、output_contract）。
- 工作区：`/app/work/<case_id>/`（提取文本、IR、笔记）。
- 输出：`/app/output/` 根（result.json + 主图副本）与
  `/app/output/<case_id>/`（完整交付集）。
- 脚本（提交包内，容器中位于 `/skills/weekly-skill/scripts/`，均为可选
  加速器）：`render.py`（IR→SVG/PNG/PDF）、`verify.py`（独立自检）、
  `pdf_extract.py`（PDF 提取辅助）。
