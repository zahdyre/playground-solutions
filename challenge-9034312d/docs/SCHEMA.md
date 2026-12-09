# 中间表示（IR）Schema v2.0

IR 是材料与图稿之间的唯一中间层：Agent **按本 schema 直接写出 IR JSON**
（模型直出，1 次调用）；`render.py`（确定性渲染）与 `verify.py`（独立自检）
只是可选加速器。IR 同时写入 `<metadata>` 内嵌在 SVG 中，保证
「图 → 数据 → 材料」可双向复核。

## 顶层结构

```jsonc
{
  "schema_version": "2.0",
  "meta": {
    "case_id": "字符串，来自 /input/case.json",
    "figure_kind": "apparatus | process | route | chart | redraw",
    "title": "图题",
    "language": "zh | en",
    "source_files": ["材料文件路径清单"],
    "canvas": {"width_mm": 180, "height_mm": 160}   // 可选，缺省自动
  },
  "entities": [ ... ],
  "relations": [ ... ],
  "steps": [ ... ],          // process/redraw 必填
  "phases": [ ... ],         // route 必填
  "data": { ... },           // chart 必填
  "legend": [ ... ],
  "edit_log": [ ... ],       // redraw/编辑任务必填
  "uncertainty": [ ... ],
  "layout": { "flow": "TB|LR", "branch_offset_mm": 30 }  // 可选
}
```

## entities

每个图上可见单元一条：

```jsonc
{
  "id": "e1",                      // 唯一，全 IR 内引用
  "label": "恒压滴液漏斗",           // 图面文字，用材料原文用词
  "detail": "500 mL, 含氮气入口",   // 可选副标注（参数、规格）
  "category": "unit | vessel | reagent | material | feed | waste | port |
               step | decision | start | stop | phase | milestone | series | note",
  "quantity": 1,                    // 可选，>1 时图面显示 ×N
  "no": 2,                          // 可选，步骤/阶段编号徽标
  "ports": [{"side": "right", "label": "A"}],  // 可选接口
  "style": {"fill": "#dbe9f6"},     // 可选，缺省按 category 取色
  "row": 1, "col": 2,               // 可选显式网格位；缺省自动布局
  "uncertain": false,               // true 时画虚线框 + 「?」
  "evidence": "材料原文片段（逐字）",
  "source_loc": "文件名:页码/段落/表格行列"
}
```

规则：label 必须能溯源；同类部件（1#泵/2#泵）为不同实体 + quantity 或编号；
材料未给出的内容不得出现在 label/detail。

## relations

```jsonc
{
  "id": "r1", "from": "e1", "to": "e2",
  "kind": "material_flow | energy_flow | signal_flow | sequence | dependency |
           loop_back | containment",
  "label": "原料液",                 // 可选，画在连线中点
  "style": {"color": "#1f77b4", "dash": "", "arrow": true},  // 可选
  "evidence": "材料原文片段",
  "source_loc": "文件名:位置"
}
```

- 方向以 `from → to` 表示；`loop_back` 必须指回编号更小的步骤（自环禁止）。
- 线型/颜色默认值：material_flow 蓝实线、energy_flow 红实线、signal_flow
  绿实线、sequence 灰实线、dependency 灰虚线、loop_back 紫虚线、containment
  棕点线。图例必须覆盖实际使用的每种样式。

## steps（process）

```jsonc
{
  "no": 3,                 // 1..N 与正文顺序一致
  "id": "s3",
  "entity_id": "e5",       // 对应实体（可选，自动布局时共用 id 更稳）
  "title": "回流 6 h",
  "text": "加热至 110 °C 回流 6 h",
  "kind": "action | condition | parallel | loop | stop",
  "parallel_with": 2,      // 与步骤 2 并行（可选）
  "loop_to": 1,            // 循环回到步骤 1（可选，必须 < no）
  "evidence": "…", "source_loc": "…"
}
```

## phases（route 技术路线）

```jsonc
{
  "no": 1, "id": "p1",
  "title": "第一阶段：材料合成",
  "goal": "得到 3 种前驱体",
  "methods": ["溶剂热合成", "共沉淀"],
  "milestone": "M1: 前驱体表征合格",
  "evidence": "…", "source_loc": "…"
}
```

## data（chart）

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
{"key": "物料流", "style": {"color": "#1f77b4", "dash": ""},
 "glyph": "line | box | diamond", "kind": "material_flow", "meaning": "物料流向"}
```

## edit_log（redraw/编辑）

```jsonc
{"change_id": 1, "target": "原图元件 e3（冷凝管标注）",
 "action": "relabeled | added | removed | redrawn",
 "before": "原标注", "after": "新标注",
 "reason": "任务要求…", "evidence": "任务书原文"}
```

未要求改动的内容一律保留；删除必须有任务依据。生物来源图（如 figure03）按
原图逐元素重绘：先转位图查看原图，再按原图坐标手工布图。

## uncertainty

```jsonc
{"item": "泵出口压力", "issue": "材料未给出", "decision": "图上标「?」，不画数值"}
```

## 交付 SVG 约定（模型直写时也必须遵守，保证 verify.py 可检查）

- 分层组 id：非图表用 `layer-frame / layer-relations / layer-entities /
  layer-labels / layer-legend / layer-annotations`；图表用
  `layer-chart-frame / layer-chart-series / layer-chart-legend`。
- `<metadata id="ir-metadata">` 内嵌完整 IR JSON（可解析）。
- 文字为真文字（text 元素），不用描边/路径化；`width`/`height` 用 mm 并给
  `viewBox`；`font-family` 含 CJK 回退。
