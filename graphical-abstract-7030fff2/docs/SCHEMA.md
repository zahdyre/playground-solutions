# 图形摘要中间表示（IR）Schema v1.0

IR 是材料与图稿之间的唯一中间层：Agent **按本 schema 直接写出 IR JSON**
（模型直出，1 次调用）；`render.py`（确定性渲染）与 `verify.py`（独立自检）
只是可选加速器。IR 同时写入 `<metadata>` 内嵌在 SVG 中，保证
「图 → 数据 → 材料」可双向复核。

## 顶层结构

```jsonc
{
  "schema_version": "1.0",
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
  "edit_log": [ ... ],       // redraw/编辑任务必填
  "uncertainty": [ ... ],
  "figure_caption": "进图注的内容（不占图面）"
}
```

## phases（图形摘要面板，graphical_abstract 必填）

```jsonc
{
  "no": 1, "id": "p1", "role": "question",      // question|methods|results|conclusion
  "title": "研究问题",
  "points": ["要点句 1", "要点句 2"],
  "point_evidence": [{"quote": "材料原文", "source_loc": "文件名:段落"}],
  "caption": "进图注的补充（缩写、条件、样本量）",
  "evidence": "材料原文片段", "source_loc": "文件名:页码/章节"
}
```

规则：四个 role（question/methods/results/conclusion）都要有；每个要点句
逐字/分词命中材料；只上图面的关键信息，其余进 caption。**对应的 entities 里
放 4 个 category="panel" 的结构实体**（id 与 phase.id 相同或对应，label 取
面板标题），实体与面板用 containment 关系连接（style.arrow=false），这样
render.py 会把面板各占一行、面板内容排在同一行。

## entities

```jsonc
{
  "id": "e1",                     // 唯一，全 IR 内引用
  "label": "Fe-N-C 催化剂",        // 图面文字，用材料原文用词
  "detail": "单原子位点",           // 可选副标注
  "category": "panel | molecule | cell | tissue | material | device | sample |
               step | decision | note | series",   // panel=结构面板，豁免溯源
  "panel_role": "results",        // panel 实体的面板角色
  "quantity": 1,                   // 可选，>1 时图面显示 ×N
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

## edit_log（redraw/编辑）

```jsonc
{"change_id": 1, "target": "原图元件 e3（通路标注）",
 "action": "relabeled | added | removed | redrawn",
 "before": "原标注", "after": "新标注",
 "reason": "任务要求…", "evidence": "任务书原文"}
```

未要求改动的内容一律保留；删除必须有任务依据。生物来源图（figure03 类）按
原图逐元素重绘：先转位图查看原图，再按原图坐标手工布图，编辑前后对比保留。

## uncertainty

```jsonc
{"item": "对照组数量", "issue": "材料未给出", "decision": "图上标「?」，不画数值"}
```

## 交付 SVG 约定（模型直写时也必须遵守，保证 verify.py 可检查）

- 分层组 id：非图表用 `layer-frame / layer-relations / layer-entities /
  layer-labels / layer-legend / layer-annotations`；图表用
  `layer-chart-frame / layer-chart-series / layer-chart-legend`。
- `<metadata id="ir-metadata">` 内嵌完整 IR JSON（可解析）。
- 文字为真文字（text 元素），不用描边/路径化；`width`/`height` 用 mm 并给
  `viewBox`；`font-family` 含 CJK 回退。
- 单页约束：宽 ≤210 mm、高 ≤280 mm；正文字号 ≥7pt；Q/M/R/C 面板按阅读顺序
  从上到下或从左到右排列。
