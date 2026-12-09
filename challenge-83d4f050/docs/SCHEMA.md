# 生物机制/通路图中间表示（IR）Schema v1.0

IR 是材料与图稿之间的唯一中间层：Agent **按本 schema 直接写出 IR JSON**（模型
直出，1 次调用）；`render.py`（确定性渲染）与 `verify.py`（独立自检）只是可选
加速器。IR 同时写入 SVG 的 `<metadata>`，保证「图 → IR → 材料」可双向复核。

## 顶层结构

```jsonc
{
  "schema_version": "1.0",
  "meta": {
    "case_id": "来自 /input/case.json",
    "figure_kind": "pathway | redraw | chart",   // 机制/通路图 | 来源保留式重绘 | 数据图表
    "title": "图题",
    "language": "zh | en",
    "source_files": ["材料文件路径清单"],
    "canvas": {"width_mm": 180, "height_mm": 150},  // 缺省自动
    "notation": "SBGN Process Description 风格箭头图元约定",
    "original_figure": {"file": "...", "source": "P1.pdf:第7页", "layout": "..."}  // redraw 必填
  },
  "compartments": [ ... ],  // 区室（结构件，豁免溯源）
  "entities": [ ... ],
  "relations": [ ... ],
  "data": { ... },          // chart 用
  "encodings": [ ... ],     // 视觉通道→数据变量映射
  "legend": [ ... ],
  "edit_log": [ ... ],      // redraw 必填
  "uncertainty": [ ... ],
  "figure_caption": "..."
}
```

## compartments（区室容器）

```jsonc
{"id": "c3", "label": "细胞质", "class": "extracellular | membrane | cytosol |
 nucleus | organelle | tissue | generic"}
```

规则：按材料描述的顺序从上到下排列（典型：细胞外→细胞膜→细胞质→细胞核），
顺序本身传达机制层级；膜受体实体放在 membrane 区室（跨膜），转录因子进核后
放在 nucleus 区室，配体放 extracellular。区室 label 是结构件，不逐字溯源，
但区室划分必须能在材料中找到依据（写进实体 evidence 或 uncertainty）。

## entities（生物实体）

```jsonc
{
  "id": "e1",                       // 唯一，全 IR 内引用
  "label": "EGFR",                  // 图面文字，用材料原文用词（规范名）
  "class": "gene | mrna | protein | complex | family | cell_type | ligand |
            metabolite | state | note",
  "compartment": "c2",              // 必填（区室 id）
  "aliases": ["ErbB1", "HER1"],     // 同义名/旧名；图面只画规范 label
  "detail": "受体酪氨酸激酶",        // 小字副标注（可选）
  "state": "P",                     // 修饰状态徽标：P/Ub/Me/Ac…（可选）
  "quantity": 1,
  "style": {"fill": "#dbe9f6", "shape": "rounded", "italic": false},  // 可选
  "uncertain": false,               // true 时虚线框 + 「?」
  "evidence": "材料原文（逐字）",
  "source_loc": "文件:页码/段落/表格行列"
}
```

### 实体命名规范（硬规则）

1. **基因/蛋白书写**：基因符号斜体（class=gene，style.italic=true 或渲染器自动
   斜体），mRNA = 基因符号斜体 + 「mRNA」，蛋白正体（class=protein）。人源基因
   大写斜体（*TP53*）、蛋白正体（TP53/p53）。
2. **同名异义消歧**：先看上下文再定 class（如 ER=雌激素受体还是内质网）；材料
   本身歧义 → `uncertain: true`，图上标「?」并写 uncertainty 条目。
3. **同义名/旧名**：图面只画材料使用的主名（label），aliases 存同义名与旧名，
   避免异名同义画成两个实体。
4. **复合物与家族**：复合物 = 多亚基组装体（class=complex，双线边框，成员用
   containment 关系或 detail 列出）；家族 = 一组相关成员（class=family，虚线
   边框分组框），成员是各自独立的实体，不合并。
5. **物种前缀**：材料给定物种前缀（如 HsRAS）时保留。
6. 每个实体带 evidence（逐字引用）与 source_loc；数字必须出现在引用里。

## relations（相互作用与调控）

```jsonc
{
  "id": "r1", "from": "e1", "to": "e2",
  "kind": "activation | inhibition | binding | catalysis | modification |
           recruitment | transport | conversion | sequence | feedback | containment",
  "sign": "+1 | -1",       // feedback 必填
  "mod": "P | Ub | Me | Ac",  // modification 的修饰类型
  "strength": "direct | indirect | inferred",  // 实线/虚线/点线
  "label": "磷酸化",        // 可选，画在连线旁
  "uncertain": false,
  "evidence": "材料原文（逐字）",
  "source_loc": "文件:位置"
}
```

### 箭头图元约定（SBGN Process Description 风格，渲染器与图例自动一致）

| kind | 图元 | 颜色 | 语义 |
|---|---|---|---|
| activation | 开口箭头 → | 绿 | 激活/促进/上调 |
| inhibition | T-bar ⊣ | 红 | 抑制/阻断/下调 |
| binding | 圆点 ● | 灰 | 结合（无方向箭头） |
| catalysis | 酶端圆圈 ○→ | 紫 | 酶促催化 |
| modification | 酶端圆圈 + 靶点状态徽标（P/Ub/Me/Ac） | 棕 | 磷酸化/泛素化等共价修饰 |
| recruitment | 虚线开口箭头 | 蓝 | 募集/招募 |
| transport | 实心箭头（跨区室边界） | 橙 | 转运/转位 |
| conversion | 边上小方块 + 实心箭头 | 灰 | 前体→活性形式等转化 |
| sequence | 普通实心箭头 | 灰 | 顺序/先后 |
| feedback | 绕行回环 + ± 符号（− 为 T-bar） | 品红 | 正/负反馈（指回上游节点） |
| containment | 点线（无箭头） | 棕 | 包含/成员关系 |

strength → 线型：direct=实线、indirect=虚线、inferred=点线。**图例自动按实际
使用的 kind/线型生成，legend 字段只补自动图例无法表达的内容（如颜色编码含义）**。

### 方向与拓扑硬规则

1. **主语→宾语**：方向以 from→to 表示因果/流向；「X 激活 Y」= X→Y；先把材料中
   每个调控动词的主语宾语写清再连线。方向画反 = 错误论断。
2. **区室层级**：受体跨膜放 membrane、配体放 extracellular、胞内中介放
   cytosol、核因子进核后放 nucleus；上游→下游自左向右、自上向下。
3. **反馈**：指回编号/层级更早的节点，用 feedback + sign；删除 feedback 边后
   通路有向图必须无环（verify.py R05 机械检查）。
4. 分支从共享节点分出；转运边连接不同区室。

## relation_table（关系方向三列核对表，全量内嵌 result.json）

每条关系一行，与 IR 的 relations 一一对应；verify.py RT 检查逐条回证：

```jsonc
{"id": "r2", "source": "RecR", "kind": "activation", "target": "KinK",
 "direction": "RecR → KinK", "glyph": "line_open",
 "evidence": "…原文逐字…", "source_loc": "P1.pdf:第3页"}
```

- source/target = 起点/终点实体的图面 label；direction = 「起点 → 终点」文字
  （feedback 附 sign）；kind/evidence/source_loc 与 IR 一致；evidence 必须逐字
  命中来源材料。
- 方向核对方法：每条边写成「原文句子 → 判定 kind → 方向 A→B」三列，与原文
  逐条比对；拿不准取最保守解释（虚线“关联”）并登记 exceptions。

## result.json 的 FORMULA-83 内嵌槽位（评分器可能只读 result.json）

| 槽位 | 内容 | 写入时机 |
|---|---|---|
| `relation_table` | 关系方向三列核对表全量（上节） | 步骤 2（模型直写） |
| `content_map` | 实体/关系清单 + 证据（IR 副本） | 步骤 2 |
| `exports` | 导出四元组 {item, template_value, applied, match}：editable_svg/png_export/pdf_export | render.py --result-update |
| `render_evidence` | png_pixels/pdf_bytes/svg_bytes/转换器/字体/dpi | render.py --result-update |
| `machine_checks` | 五机检 V1–V5 + IR 组 S/N/C/T/R/L/D/E + NB 全部四元组 {item, template_value, applied, match} + gate | verify.py --result-update |
| `relation_checks` | 每条关系的方向核对四元组（RT 逐条） | verify.py --result-update |
| `gates` | 每条规则的四态登记（enforced/skipped_not_provided/not_found/unreadable → 检查项列表） | verify.py --result-update |
| `numeric_unbacked` | 数字逐字回证未命中清单 {number, where, evidence_matches}（须为空或已登记 limits） | verify.py / gain_evidence.py |
| `verification` | 自检汇总（summary、fail 数、报告路径） | verify.py --result-update |
| `registry_evidence` | gain_evidence 双跑：baseline_run / skill_run / baseline_comparison.reduction / efficiency | gain_evidence.py --write |
| `status` / `limits` | 机检 fail>0 自动冒泡 partial + limits 记录 | verify.py --result-update |

四元组口径：`item`=检查项 id；`template_value`=规则要求（如「data-from→data-to
与 IR 一致、glyph 匹配 kind」）；`applied`=实测值；`match`=true/false/null
（null 仅出现在 skipped_not_provided）。闸门四态：enforced（跑了，match 记
真伪）/ skipped_not_provided（输入未提供）/ not_found（文件缺失，fail 级）/
unreadable（解析失败，fail 级）。没跑 ≠ 通过。

## encodings（视觉通道→数据变量映射）

```jsonc
{"id": "c1", "channel": "color | width | size | shape", "glyph": "node | bar | dot",
 "value": "31.0", "unit": "", "target": "基因 A 24 h 表达量",
 "style": {"color": "#1f77b4"}, "evidence": "材料原文（含该数字）",
 "source_loc": "文件:表格行列/段落"}
```

规则：图上每种颜色/线宽/大小/形状若编码数据（表达量、显著性、置信度、时间
点），必须有 encodings 条目（value+unit+evidence+source_loc）且进图例；数值只
来自实际数据文件；蓝橙优先于红绿（色觉差异），明度拉开（灰度打印可读）。

## data（chart 图表）

```jsonc
{"chart": "bar | line", "axes": {"x_label": "时间", "x_unit": "h",
 "y_label": "mRNA 相对表达量", "y_unit": ""},
 "series": [{"id": "d1", "name": "基因 A", "x": [0,6,12,24], "y": [12.4,18.7,25.3,31.0],
  "style": {"color": "#1f77b4"}, "evidence": "…", "source_loc": "…"}]}
```

数值必须来自**实际数据文件**（CSV/XLSX/TXT）；没有误差列就不填 yerr（不画误差棒）。

## edit_log（redraw/来源保留式编辑）

```jsonc
{"change_id": 1, "target": "原图元件（精确定位）",
 "action": "relabeled | changed arrow | added | removed | kept",
 "before": "原标注/原图元", "after": "新标注/新图元",
 "reason": "任务要求…", "evidence": "任务书/正文原文"}
```

规则：先把原图转位图（pdf-render/OCR，≥300 dpi）逐区查看，记下原图全部元素、
标注、图例与坐标作为重绘基准；按原图布局逐元素重绘；**只做任务要求的改动**，
删除/增补必须有任务依据；未改动元素也要在 edit_log 记 kept。

## uncertainty

```jsonc
{"item": "实体/关系/编码", "issue": "材料缺失/歧义/冲突", "decision": "图上标「?」/不画/按数据文件"}
```

## 交付 SVG 约定（模型直写时也必须遵守，保证 verify.py 五机检可查）

- 分层组 id：`layer-frame`（区室/标题）/ `layer-relations` / `layer-entities` /
  `layer-labels` / `layer-legend` / `layer-annotations`；图表用
  `layer-chart-frame` / `layer-chart-series` / `layer-chart-legend`。
- **语义 id + data 属性（五机检依赖）**：每个区室 `<g id="compartment-<cid>">`
  （带内先画矩形表示区室带）；每个实体 `<g id="entity-<eid>"
  data-compartment="<cid>" data-class="<class>">`（几何画在该区室带的 y 区间
  内）；每条边 `<g id="edge-<rid>" data-from="<eid>" data-to="<eid>"
  data-kind="<kind>" data-glyph="<line_open|line_bar|line_dot|line_circle|
  line_square|line_filled>">`。
- `<metadata id="ir-metadata">` 内嵌完整 IR JSON（可解析）。
- 文字为真文字（text 元素，可编辑可替换字体），不用描边/路径化；`width`/`height`
  用 mm 并给 `viewBox`；`font-family` 含 CJK 回退；正文字号 ≥7pt（2.5 mm）。
- 导出件与 SVG 内容一致；PNG ≥200 dpi；PDF 矢量且字体嵌入（转换器不支持时如实
  记 limits）。
