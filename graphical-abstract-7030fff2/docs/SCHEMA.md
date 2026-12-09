# 图形摘要中间表示（IR）Schema v1.2

IR 是材料与图稿之间的唯一中间层：Agent **按本 schema 直接写出 IR JSON**
（模型直出，1 次调用）；`render.py`（确定性渲染）与 `verify.py`（独立自检）
只是可选加速器。IR 同时写入 `<metadata>` 内嵌在 SVG 中，保证
「图 → 数据 → 材料」可双向复核。

v1.1 增量：phases 要点带证据强度四档（direct/indirect/inferred/unreported）；
新增 `redraw_inventory`（来源保留式重绘的原图元素清单，figure_kind=redraw
必填，verify.py 机械检查 RI1-RI4）。

v1.2 增量（FORMULA-83）：交付 SVG 约定新增 **data-zone 四分区**（Q/M/R/C
面板要点落在对应分区组，svg_audit.py 机检）；新增「result.json 内嵌
Schema」——svg_audit 七项机检三元组、evidence_map、numeric_unbacked、
panels、registry_evidence 全量内嵌 result.json 本体。

## 顶层结构

```jsonc
{
  "schema_version": "1.1",
  "meta": {
    "case_id": "字符串，来自 /input/case.json",
    "figure_kind": "graphical_abstract | chart | redraw | process | route | apparatus",
    "title": "图题",
    "language": "zh | en",
    "source_files": ["材料文件路径清单"],
    "canvas": {"width_mm": 180, "height_mm": 220}   // 单页上限 ≤210×280，缺省自动
  },
  "entities": [ ... ],       // 面板实体 + 内容实体
  "relations": [ ... ],
  "phases": [ ... ],         // 面板 = phase；graphical_abstract 必填 4 条
  "steps": [ ... ],          // process 用；graphical_abstract 可不填
  "data": { ... },           // chart 面板用
  "encodings": [ ... ],      // 结果面板的视觉编码条目
  "legend": [ ... ],
  "redraw_inventory": [ ... ],  // redraw 必填：原图元素清单（见下）
  "edit_log": [ ... ],       // redraw/编辑任务必填
  "uncertainty": [ ... ],
  "figure_caption": "进图注的内容（不占图面）"
}
```

## 证据强度四档（points / 实体 / 关系 / 编码通用）

| strength | 含义 | 图面处置 |
|---|---|---|
| direct | 材料直接给出（数据表数值、原文原句、原图原标注） | 正常上图 |
| indirect | 由材料间接支持（换算、合并多个出处） | 正常上图，source_loc 列全出处 |
| inferred | 模型推断，材料未直接给出 | 虚线框 + 标「推断」，仅限方法解释类 |
| unreported | 材料未报告 | **不得上图面**，只进 caption/uncertainty |

强度必须与证据匹配：拿摘要性文字（「本研究系统研究了…」）当 direct 支撑
一个具体数字是败笔；数字的 direct 证据必须含该数字。

## phases（图形摘要面板，graphical_abstract 必填）

```jsonc
{
  "no": 1, "id": "p1", "role": "question",      // question|methods|results|conclusion
  "title": "研究问题",
  "points": ["要点句 1", "要点句 2"],           // 1-3 条，按 SKILL.md 叙事配方写
  "point_evidence": [
    {"quote": "材料原文", "strength": "direct", "source_loc": "文件名:段落"}
  ],                                            // 与 points 一一对应（≥points 条数）
  "caption": "进图注的补充（缩写、条件、样本量）",
  "evidence": "材料原文片段", "source_loc": "文件名:页码/章节"
}
```

规则：四个 role（question/methods/results/conclusion）都要有；每个要点句
逐字/分词命中材料；只上图面的关键信息，其余进 caption；每条 point_evidence
带 strength 四档（unreported 的要点不进 points、进 caption/uncertainty）。
**对应的 entities 里放 4 个 category="panel" 的结构实体**（id 与 phase.id 相同
或对应，label 取面板标题），实体与面板用 containment 关系连接
（style.arrow=false），这样 render.py 会把面板各占一行、面板内容排在同一行。

## entities

```jsonc
{
  "id": "e1",                     // 唯一，全 IR 内引用
  "label": "Fe-N-C 催化剂",        // 图面文字，用材料原文用词
  "detail": "单原子位点",           // 可选副标注
  "category": "panel | molecule | cell | tissue | compartment | material | device |
               sample | step | decision | note | series",  // panel=结构面板，豁免溯源
  "panel_role": "results",        // panel 实体的面板角色
  "strength": "direct",           // 可选，证据强度四档
  "quantity": 1,                   // 可选，>1 时图面显示 ×N
  "row": 0, "col": 2,              // 可选，显式行列（redraw 按原图布局时用）
  "style": {"fill": "#dbe9f6"},    // 可选；编码用色必须进 legend
  "uncertain": false,              // true 时画虚线框 + 「?」
  "evidence": "材料原文片段（逐字）",
  "source_loc": "文件名:页码/段落/表格行列"
}
```

规则：label 必须能溯源（panel 结构实体豁免，但其 phase 要点必须有证据）；
研究对象层级（分子→细胞→组织、器件→模块→系统）用 containment 关系表达，
不写进单个 label；材料未给出的内容不得出现在 label/detail。

## relations

```jsonc
{
  "id": "r1", "from": "e1", "to": "e2",
  "kind": "material_flow | energy_flow | signal_flow | sequence | dependency |
           loop_back | containment",
  "label": "电子转移",             // 可选，画在连线中点
  "strength": "direct",           // 可选，证据强度四档
  "style": {"color": "#1f77b4", "dash": "", "arrow": false},  // containment 用 arrow:false
  "evidence": "材料原文片段", "source_loc": "文件名:位置"
}
```

- 方向以 `from → to` 表示因果/流向；loop_back 必须指回编号更小的步骤（自环禁止）。
- 线型/颜色默认值：material_flow 蓝实线、energy_flow 红实线、signal_flow 绿实线、
  sequence 灰实线、dependency 灰虚线、loop_back 紫虚线、containment 棕点线。
  图例必须覆盖实际使用的每种样式。

## encodings（结果面板视觉编码）

```jsonc
{
  "id": "c1",
  "channel": "color | length | area | brightness | shape",  // 视觉通道
  "glyph": "bar | dot | box | swatch",                        // 图面载体
  "value": "96", "unit": "%",                                 // 数值+单位必须出现在引用里
  "target": "法拉第效率 FE",
  "strength": "direct",                                       // 数字的 direct 证据必须含该数字
  "style": {"color": "#1f77b4"},
  "evidence": "材料原文（含该数字）", "source_loc": "文件名:表格行列/段落"
}
```

规则：图面出现的每个数字都要有对应 encodings 条目；色觉差异用蓝橙替代红绿，
灰度打印靠亮度/明度拉开；legend 把 style→target 双向绑定。

## data（chart 面板）

```jsonc
{
  "chart": "bar | line | scatter",
  "axes": {"x_label": "温度", "x_unit": "°C", "y_label": "转化率", "y_unit": "%"},
  "series": [
    {"id": "d1", "name": "催化剂A", "x": [100,110,120], "y": [12.3, 30.1, 41.2],
     "yerr": [1.2, 2.0, 1.8],
     "style": {"color": "#1f77b4"},
     "evidence": "数据表文件名", "source_loc": "sheet/行列范围"}
  ]
}
```

数值必须来自**实际数据文件**（组织方修订：图表用真实源数据）；没有误差列就
不填 yerr（不画误差棒）。

## legend

```jsonc
{"key": "电子转移", "style": {"color": "#1f77b4", "dash": ""},
 "glyph": "line | box | diamond | swatch", "kind": "material_flow",
 "meaning": "催化路径"}
```

## redraw_inventory（来源保留式重绘的原图元素清单，redraw 必填）

**先写清单再动笔**：转位图逐区查看原图后，把原图全部元素（区室/实体/箭头/
文字）逐项登记，作为重绘的唯一基准；脚本不可用时由模型直写。verify.py 机械
检查：元素数量与 IR 一致（RI1）、文字逐字一致（RI2）、箭头方向一致（RI3）、
fidelity 标签合法（RI4）。

```jsonc
{
  "id": "iv1",
  "kind": "compartment | entity | arrow | text",   // 元素类型
  "src_label": "受体 R",            // 原图文字/标注（逐字）
  "src_pos": "原图 (34,22)mm / 页内区域描述",
  "dst_pos": "diagram.svg e2（显式 row/col 或坐标）",
  "fidelity": "exact | equivalent | changed",  // 保真判定
  "from": "e1", "to": "e2",        // kind=arrow 时：方向，须与 IR relations 一致
  "evidence": "原图标注文字：受体 R", "source_loc": "材料文件名:位置"
}
```

- fidelity：exact=逐字/同形保留；equivalent=等价重绘（看不清但可辨）；changed=
  按任务要求改动（必须对应 edit_log 条目）。
- 数量一致性：inventory 的 entity/arrow 条目数 = IR 非面板实体数 / 非
  containment 关系数（RI1）；文字条目 src_label 必须逐字出现在 IR 实体
  label/detail 或成图文字中（RI2）；箭头 from→to 与 IR 关系方向一致（RI3）。

## edit_log（redraw/编辑）

```jsonc
{"change_id": 1, "target": "原图元件 e3（通路标注）",
 "action": "relabeled | added | removed | redrawn",
 "before": "原标注", "after": "新标注",
 "reason": "任务要求…", "evidence": "任务书原文"}
```

未要求改动的内容一律保留；删除必须有任务依据。生物来源图（figure03 类）按
原图逐元素重绘：先写 redraw_inventory 元素清单，再按原图坐标手工布图，编辑
前后对比保留。

## uncertainty

```jsonc
{"item": "对照组数量", "issue": "材料未给出", "decision": "图上标「?」，不画数值"}
```

## 交付 SVG 约定（模型直写时也必须遵守，保证 verify.py / svg_audit.py 可检查）

- 分层组 id：非图表用 `layer-frame / layer-relations / layer-entities /
  layer-labels / layer-legend / layer-annotations`；图表用
  `layer-chart-frame / layer-chart-series / layer-chart-legend`。
- **data-zone 四分区（graphical_abstract 必做，FORMULA-83）**：每个面板行
  用一个语义组包住面板盒与该面板全部内容实体：
  `<g id="zone-question" data-zone="question">`、
  `<g id="zone-methods" data-zone="methods">`、
  `<g id="zone-results" data-zone="results">`、
  `<g id="zone-conclusion" data-zone="conclusion">`
  （层内嵌套在 layer-entities / layer-labels 下各一份）；**该面板的要点文字
  必须写在对应分区组内**，svg_audit.py 会机检「每个要点落在对应分区」。
  无面板归属的实体用 `data-zone="note"`。
- `<metadata id="ir-metadata">` 内嵌完整 IR JSON（可解析）。
- 文字为真文字（text 元素），不用描边/路径化；`width`/`height` 用 mm 并给
  `viewBox`；`font-family` 含 CJK 回退。
- 单页约束：宽 ≤210 mm、高 ≤280 mm；正文字号 ≥7pt；Q/M/R/C 面板按阅读顺序
  从上到下或从左到右排列。
- 连线布线（模型直写时与 render.py v2 同规则）：同行边纵向错位（每条约
  ±1.5 mm 级差）防重叠；同行走线被中间盒子阻挡时绕行行间隙；跨多行边走
  列间隙走廊，任何线段不得穿过实体盒；无面板归属的实体放面板下方的独立行。

## result.json 内嵌 Schema（FORMULA-83：评分器只读 result.json）

骨架先行（scripts/result_init.py），此后每阶段增量回写；以下键必须**全量
内嵌在 result.json 本体**（附件只是副本）：

```jsonc
{
  "case_id": "case.json 抄录",
  "status": "complete | partial | failed | blocked（由自检决定）",
  "svg_audit": {                  // svg_audit.py 整份原样内嵌（七项）
    "checks": {
      "canvas": {"item": "...", "template_value": "...", "applied": "...",
                 "match": true, "gate": "enforced"},
      "font_floor": {"item": "...", "template_value": "...",
                     "applied": {"text_nodes": 33, "violations": []},
                     "match": true, "gate": "enforced"}
      // text_edit / layers / panel_zones / overflow / edit_diff 同构
    },
    "summary": {"fail": 0, "gates": {"canvas": "enforced", "...": "..."}}
  },
  "evidence_map": [               // 实体/关系/编码/面板要点逐条全量
    {"element": "Fe-N-C 单原子催化剂", "quote": "材料原文逐字",
     "source_loc": "文件名:段落", "strength": "direct"}
  ],
  "numeric_unbacked": [           // 数字回证未命中清单（须为空或已登记）
    {"number": "88", "where": "encodings.cB", "evidence_matches": false}
  ],
  "panels": {                     // Q/M/R/C 面板要点与强度四档全量
    "question": {"title": "研究问题", "points": ["..."],
      "point_evidence": [{"quote": "...", "source_loc": "...",
                          "strength": "direct"}]}
    // methods / results / conclusion 同构
  },
  "registry_evidence": {          // gain_evidence.py 双跑写回
    "baseline": {"manual_review_items": 180, "...": "..."},
    "skill": {"registry_items_total": 30, "evidence_verbatim_rate": 0.9,
              "numeric_backcheck_rate": 1.0, "manual_review_items": 4},
    "baseline_comparison": {"reduction": 176, "reduction_rate": 0.978},
    "efficiency": {"registered_items": 30, "mechanical_check_items": 36,
                   "manual_review_items": 4}
  },
  "verification": [               // 每条检查 {check, status, gate}
    {"check": "V01 叙事配方", "status": "pass", "gate": "enforced"},
    {"check": "T01 实体溯源", "status": "skip",
     "gate": "skipped_not_provided", "gate_note": "材料目录为空"}
  ]
}
```

gate 四态：`enforced`=跑了且出结论 / `skipped_not_provided`=所需输入未提供未跑
/ `not_found`=检查对象缺失 / `unreadable`=不可解析。**没跑 = 登记 ≠ 通过**；
非 enforced 项必须带 gate_note。全部脚本退出码恒 0，fail 只冒泡进 JSON 与
status。
