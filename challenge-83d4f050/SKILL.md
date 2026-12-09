---
name: bio-pathway
description: "Turn biological source materials (papers, data files, biological figures) into traceable, editable, re-verifiable mechanism and pathway diagrams. Extract biological entities with naming discipline (gene italic vs protein roman, synonyms, complexes vs families), interactions with explicit arrow semantics (activation, inhibition, binding, catalysis, modification, recruitment, transport, conversion, sequence, feedback), compartmental topology (extracellular/membrane/cytosol/nucleus), legend and data encoding consistency, then produce a layered editable SVG with the full IR embedded in metadata plus PNG and PDF exports, and self-verify entity traceability, interaction semantics, pathway direction (acyclic after removing feedback), legend bidirectionality and export integrity. Produce deliverables directly first (model-written IR, SVG and result.json); the bundled scripts render.py, verify.py and pdf_extract.py are optional accelerators and every script call has a documented degradation chain."
---

# bio-pathway — 生物机制图与通路图 Skill

把科研材料变成**可追溯、可编辑、可复核**的生物机制图/通路图/数据图表。
**先直接产出交付物，脚本只是可选加速器**：每一步都有降级链，脚本失败绝不阻塞
交付。判断做没做对看三件事：图上每个实体和每条边能否回溯到材料原文或权威
命名；箭头语义、区室落位与通路方向是否与材料一致；别人能否打开源文件改掉
一个标签并重新导出。

**第一步永远是：逐条读 `/input/case.json` 与 task.md 的 output_contract，
抠出确切要求的文件名、JSON 字段、导出格式与证据范围；再读全部材料文件的
实际内容（PDF 先提取文本，图表读实际数据文件，原图任务先看原图），绝不凭
文件名或领域标签猜内容。题面「组织方具体输入修订」优先于任何习惯假设：本题
是 biological_mechanism_pathway 工作单——figure03 类生物来源原图按来源保留式
重绘/编辑（先看原图、按原布局重绘、只做任务要求的改动），图表数值必须来自
实际源数据，交付真实可编辑 SVG/PNG/PDF；科学判断由评委按科学正确性评，不是
逐字引用或导出通过就得分——箭头画反、区室画错、图例与配色不一致都是科学
错误，必须像错误论断一样对待。**

## 适用条件

- 输入要求把生物材料画成机制图/通路图/流程图/图表，或对既有生物图稿做
  来源保留式编辑，且交付「可编辑源文件 + 导出件 + 溯源记录」。
- 材料可能是：论文 PDF（含 figure03 类原图）、真实数据文件（CSV/XLSX/TXT）、
  任务书规定的修订要求。**不适用**：统计分析结论、实验方案设计、论文写作与
  版式美化。

## 硬性规则

1. **生物实体命名规范**：基因符号斜体（class=gene，如 *TP53*）、mRNA=基因斜体
   +「mRNA」、蛋白正体（class=protein）；复合物（class=complex，多亚基组装）
   与家族（class=family，成员是各自独立的实体）不混用；同义名/旧名进 aliases，
   图面只画材料使用的主名；同名异义（如 ER=雌激素受体还是内质网）按材料上下文
   判定，材料歧义 → uncertain + 图上「?」；材料给定的物种前缀/实体 ID 保留。
2. **相互作用语义显式化**：把材料的调控动词映射为 kind（表见 docs/SCHEMA.md）：
   促进/上调=activation、抑制/阻断=inhibition、结合=binding、酶促=catalysis、
   磷酸化/泛素化等=modification（mod=P/Ub/Me/Ac 徽标）、募集=recruitment、
   转运/入核=transport、前体转化=conversion、正负反馈=feedback（sign=±1）、
   包含=containment。strength（direct/indirect/inferred）= 实线/虚线/点线。
   不把「抑制」画成激活箭头，不把所有关系画成同一种箭头。
3. **方向与拓扑**：每条边方向 = 材料的主语→宾语（先写清每个调控动词的主语
   宾语再连线）；受体跨膜放 membrane 区室、配体放 extracellular、胞内中介放
   cytosol、入核后的转录因子放 nucleus；上游→下游从左到右/从上到下；分支从
   共享节点分出；反馈指回层级更早的节点；删除 feedback 边后通路有向图必须
   无环（verify.py R05）。**方向画反是最严重的科学错误。**
4. **不凭空造内容**：实体名称、数量、数值、修饰、通路连接必须来自输入材料；
   材料未给出的连接不补画。不确定处写 `uncertainty`，图上标「?」或虚线框。
5. **逐项溯源**：IR 中每个实体、每条关系、每个编码数值带 `evidence`（材料原文
   逐字引用）与 `source_loc`（文件:页码/章节/表格行列）；数字必须出现在引用里。
6. **图例与数据编码自洽**：图内每种颜色/线型/线宽/形状/箭头图元都有图例条目，
   图例每条都被图内使用（双向一致）；用颜色/大小/线宽编码数据（表达量、
   显著性、置信度、时间点）时每条 encodings 带 value/unit/evidence/source_loc；
   蓝橙优先于红绿（色觉差异），明度拉开（灰度可读）；图表数值只来自实际数据
   文件，没有误差列就不画误差棒。
7. **源文件优先 + 来源保留**：主交付物是分层可编辑 SVG（`<metadata>` 内嵌完整
   IR、真文字、mm+viewBox、font-family 含 CJK 回退），再交付 PNG（≥200 dpi）
   与 PDF（矢量、字体嵌入），三者内容一致。重绘/编辑原图任务：先把原图转
   位图（≥300 dpi）逐区查看，记下原图全部元素、标注、图例与坐标作为重绘基准，
   按原图布局逐元素重绘，**只做任务要求的改动**，每项改动记 `edit_log`
   （before/after/reason/evidence），未改元素记 kept。
8. **诚实报告**：运行状态由自检结果决定，不由乐观决定；部分完成写 `partial` +
   limits，绝不伪装成 `success`；答不出的契约字段写 `missing_information` 并
   说明，不静默留空。

## Workflow（每案例；模型直出优先）

### 0. 读输入（工具/脚本，不占模型请求）

读 `/input/case.json`、task.md、全部材料文件。PDF 优先用
`python3 /skills/weekly-skill/scripts/pdf_extract.py --pdf <f> --out-dir
/app/work/<case_id>/ --pages`（可选加速器；失败直接 `pdftotext -layout <f>
out.txt`，纯扫描件才 pdftoppm + OCR）。图表任务读实际数据文件（CSV/XLSX）并
记行列来源。原图任务：先用 pdf-render/OCR 把原图转位图逐区查看，记下原图全部
元素、标注、图例与坐标。原始提取文本落盘 `/app/work/<case_id>/`。

### 1. 模型直写 IR（1 次模型调用，产出 JSON）

按 `docs/SCHEMA.md` 写 `/app/work/<case_id>/ir.json`。要点：

- `meta.figure_kind = "pathway"`（机制/通路图）/ `"redraw"`（来源保留式重绘，
  生物原图用这个，`meta.original_figure` 记原图出处与布局）/
  `"chart"`（纯数据图表）。
- `compartments` 按材料层级从上到下：细胞外→细胞膜→细胞质→细胞核；每个实体
  必须落在正确区室（硬规则 3）。
- 实体：class 按硬规则 1；同类同名（如胞质 TFN 与核内 TFN）是两个实体 + 相同
  label + detail 区分，中间用 transport 边连接。
- 关系：kind 按硬规则 2 的语义表；每条带 strength、evidence、source_loc；
  修饰边带 mod；反馈边带 sign 并指回上游节点。
- 图例由渲染器按实际使用的 kind/线型自动生成；legend 字段只补自动图例无法
  表达的内容（颜色编码含义等）。
- 每条 evidence 逐字来自材料；数字出现在引用里。

### 2. 产出图稿（脚本加速器优先，失败或不适配就模型直写）

- 盒式通路/区室带布局先试确定性渲染器：

  ```bash
  python3 /skills/weekly-skill/scripts/render.py \
    --ir /app/work/<case_id>/ir.json \
    --out-dir /app/output/<case_id>/ --title "<图题>" --font auto
  ```

  产出分层 SVG + PNG + PDF + `render_report.json`（转换链 cairosvg → chromium
  → inkscape → rsvg-convert → libreoffice → matplotlib 兜底；SVG 生成纯标准库，
  几乎不会失败；自动图例与图面双向一致；跨实体连线自动绕行、反馈边走回环
  车道）。同一 IR 复跑输出逐字节一致，可复核。

- **降级链（脚本失败绝不阻塞交付）**：render.py 失败 → 模型直接写
  `diagram.svg`（分层组 layer-frame / layer-relations / layer-entities /
  layer-labels / layer-legend / layer-annotations，图表用 layer-chart-*，
  `<metadata id="ir-metadata">` 内嵌完整 IR、真文字不用描边字、width/height
  用 mm 并给 viewBox、font-family 含 CJK 回退）；PNG/PDF 缺失 → 按上面转换链
  逐个试（chromium headless --screenshot/--print-to-pdf、inkscape、rsvg-convert、
  cairosvg）→ matplotlib 最小脚本兜底 → 全失败只交付 SVG 并在 limits 说明
  「容器无 SVG→PNG/PDF 转换器」。
- 重绘/编辑任务（要保留原图布局）或需要分子卡通、器官形状等自由版式时：
  **模型直接写 diagram.svg**（按原图元素坐标手工布图），render.py 只作备选。
- 产出后必查：打开 SVG/PNG 检查区室落位、箭头图元与语义一致（抑制是 T-bar、
  修饰有 P 徽标）、通路方向、图例、中文无方框、字号 ≥7pt；发现问题改 IR 重跑
  或直接改 SVG，改动记 `change_log.md`。

### 3. 自检（脚本优先，失败就手工逐项核对）

```bash
python3 /skills/weekly-skill/scripts/verify.py \
  --ir /app/work/<case_id>/ir.json \
  --sources <材料目录> --artifacts /app/output/<case_id>/
```

产出 `verify_report.json/.md`。任一 FAIL → 修 IR/图稿后重跑阶段 2–3（≤2 轮，
每轮改动记 change_log.md）；仍失败按真实状态交付并写 limits。脚本不可用 →
手工按下方 Validation 八项核对，把逐项 pass/fail 写进 result.json 的
`verification`。PASS 才算 PASS，禁止伪造通过记录。**机械自检只查形式正确性；
科学正确性（箭头语义、区室、方向）靠你对照材料逐条复核（见硬规则 1–3）。**

### 4. 汇总 result.json（模型直写，1 次调用）

写 `/app/output/result.json`，字段：

- `case_id`、`status`（success/partial/failed，由自检结果决定）、`task_summary`、
  `figure_kind`、`outputs`（文件路径清单）、`figure_caption`。
- 题面「Skill 运行后的输出要求」三个交付组镜像到根：`editable_sources`
  （分层源文件及完成标准自评）、`exports`（目标格式/尺寸/分辨率/字体/色彩
  检查逐项）、`provenance_records`（元素来源、版本、数据映射、人工确认）。
- `coverage` 六要素，逐项列文件或说明：biological_entities /
  interaction_semantics / pathway_topology / data_encoding_legend /
  editable_sources / export_files——**同时把这六项在 result 根上镜像一份**。
- `evidence`（实体/关系/编码数值 → quote+source_loc 对照，可指向 IR）、
  `sources`（输入材料清单与版本）、`uncertainty`、`change_records`。
- `verification`：实际执行的每项检查逐条 pass/fail；`limits`。
- output_contract 的其余字段全部带上；答不出的写 `missing_information` 并说明。

文件放 `/app/output/<case_id>/`（diagram.svg/png/pdf、ir.json、
render_report.json、verify_report.json/.md、change_log.md）；根上放带
`<case_id>_` 前缀的主图副本与 result.json；多案例时根 result.json 含 `cases`
汇总。

## Validation（每案例八项自检）

1. **实体溯源与命名**：每个实体 label 逐字/分词命中材料原文；class 合法；
   基因/mRNA 斜体、蛋白正体；区室存在且实体落位正确（受体跨膜、核因子入核）。
2. **证据完整**：每个实体/关系有 evidence（quote）与 source_loc；数字出现在
   引用里。
3. **相互作用语义**：kind 合法且与材料调控动词一致（抑制=T-bar、磷酸化=
   modification+P、募集=虚线箭头、入核=transport）；strength 合法。
4. **方向与拓扑**：端点存在、无自环；方向=材料主语→宾语；删除 feedback 后
   无环（R05）；feedback 带 sign 且指回上游；上下游顺序与材料一致。
5. **区室一致性**：每个实体有区室且区室在 compartments 中；转运边跨区室。
6. **图例与数据编码**：图例与图内样式双向一致；encodings 有
   value/unit/evidence/source_loc；图表 series 长度一致、数值来自数据文件。
7. **来源保留（redraw）**：原图元素清单与重绘基准在 IR 中；edit_log 逐条
   before/after/reason/evidence；未要求改动的元素记 kept。
8. **导出与契约**：SVG 可解析、分层组齐全、metadata 含合法 IR；PNG/PDF 存在
   且头合法；render_report 存在（无转换器时如实记 fail+limits）；output_contract
   字段齐全（缺的写 missing_information）。

## Failure modes（症状 → 动作）

| 症状 | 动作 |
|---|---|
| 材料缺失/歧义/冲突 | 不补造；采用最直接读法，图上标「?」+ uncertainty；冲突以数据文件/原图为准 |
| 同名基因/蛋白歧义 | 按材料上下文定 class；仍歧义标 uncertain 并在 uncertainty 说明 |
| PDF 无文本层 | pdftoppm 转页图 + OCR；不确定处标 uncertainty |
| 原图看不清细节 | 转 300 dpi 位图逐区放大查看；仍看不清标「?」，不猜画 |
| 通路方向信息缺失 | 只连材料明确的边；推断边用 inferred 线型并标「?」 |
| 图面元素过多不可读 | 精简到关键实体与边、增大画布、字号下限 7pt；次要内容进图注 |
| 中文字体缺失 | 自动发现系统 CJK 字体（fc-list/常见路径）；仍失败 SVG 照常交付并记告警 |
| 无 SVG→PNG/PDF 转换器 | 按转换链逐个试 → matplotlib 兜底 → 只交付 SVG 并记 limits |
| 脚本失败 | 按阶段 0–3 降级链由模型手工完成（直写 IR/SVG/手工核对），绝不阻塞交付 |
| 自检 FAIL | 修 IR 重跑（≤2 轮），每轮记 change_log；修不动按真实状态交付 |

## Budget（严格遵守）

每案例模型请求 ≤ **10 次**（上限 64 次）、总运行 ≤ **900 秒**、单次响应 ≤
**16384 tokens**。提取、渲染、自检优先走脚本；中间产物尽早落盘；预算不足时
交付已完成的 partial（写 limits），不放弃。

## 输入 / 输出约定

- 输入：`/input/case.json`（case_id、任务、材料路径、output_contract）。
- 工作区：`/app/work/<case_id>/`（提取文本、IR、笔记）。
- 输出：`/app/output/` 根（result.json + 主图副本）与 `/app/output/<case_id>/`
  （完整交付集）。
- 脚本（提交包内，容器中位于 `/skills/weekly-skill/scripts/`，均为可选
  加速器）：`render.py`（IR→分层 SVG/PNG/PDF，区室带布局 + 箭头图元 + 自动
  图例 + 跨实体绕行 + 反馈回环车道）、`verify.py`（独立自检：溯源/命名/语义/
  方向无环/图例/编码/导出）、`pdf_extract.py`（PDF 提取辅助）。
