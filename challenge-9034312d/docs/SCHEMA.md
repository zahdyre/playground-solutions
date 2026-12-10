# 中间表示（IR）Schema v3.1

IR 是材料与图稿之间的唯一中间层：Agent **按本 schema 直接写出 IR JSON**
（模型直出，1 次调用）；`render.py`（确定性渲染 + `extract` 子命令做 PDF
提取）、`verify.py`（独立自检，四态闸门 + 数字逐字回证，`--embed-result`
一行内嵌 result.json）、`svg_verify.py`（SVG 机检三元组）、
`gain_evidence.py`（基线 vs Skill 增益证据，预算 ≥40% 可选）都是可选
加速器。IR 同时写入 `<metadata>` 内嵌在 SVG 中，保证「图 → 数据 → 材料」
可双向复核。

v3.1 新增：装置图规范卡（图元编号顺序/箭头纪律/图例位置/单次绘制/文字不
压线）+ 图稿三步自查（实体可回源/方向可回源/编号与图例双向一致）；四态与
三元组细则见 docs/CHECKLIST.md。v3.0 保留：evidence 统一为
`{quote, source_loc}`；关系 `evidence_quality:"inferred"`（不明连接虚线 +
uncertainty 登记）；content_map 规范（≤30 字逐字证据，整份内嵌 result.json）；
闸门四态；数字逐字回证（numeric_unbacked）。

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
  "evidence": {"quote": "材料原文片段", "source_loc": "文件名:位置"},
  "source_loc": "文件名:位置",
  "evidence_quality": "explicit | inferred"  // 默认 explicit；
        // inferred=来源未明示该连接/方向，渲染器自动画虚线箭头，
        // 且必须在 uncertainty 中登记（verify.py R03 机械检查）
}
```

- 方向以 `from → to` 表示；`loop_back` 必须指回编号更小的步骤（自环禁止）。
- 线型/颜色默认值：material_flow 蓝实线、energy_flow 红实线、signal_flow
  绿实线、sequence 灰实线、dependency 灰虚线、loop_back 紫虚线、containment
  棕点线。图例必须覆盖实际使用的每种样式。
- evidence 为 `{"quote", "source_loc"}` 或字符串；quote 逐字来自材料，数字
  必须出现在 quote 里（verify.py N01 逐字回证）。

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
{"item": "泵出口压力", "issue": "材料未给出", "decision": "图上标「?」，不画数值",
 "refs": ["r3"]}   // 可选：相关实体/关系 id（inferred 关系必须带关系 id）
```

- `evidence_quality:"inferred"` 的每条关系必须在 uncertainty 有一条 item 含其
  关系 id（verify.py R03 检查）。

## content_map（result.json 内嵌，可核验性核心）

图上每个元素一条记录，与 SVG 内语义 id 一一对应，**整份内嵌 result.json**：

```jsonc
{"element_id": "e1 | r1 | s1 | p1 | d1",   // 与 SVG <g id> 一一对应
 "text": "名称或 A→B(介质)",                // 图面文字
 "source": "文件名:页/段落",
 "evidence": "≤30字逐字摘录（含名称/方向词/数字）",
 "quote": "≤30字逐字摘录",                  // 与 evidence 相同口径
 "source_loc": "文件名:位置"}
```

规则：凡 content_map 中找不到证据条目的元素一律不画；数字必须出现在摘录里
（数字逐字回证）；`svg_verify.py --map` 机械检查 content_map ↔ SVG id 双向一致。

## 装置图规范卡（v3.1；IR 与模型直写 SVG 都必须遵守）

1. **图元编号顺序**：编号按左上→右下排列，同图唯一；正文与图例引用同一编号。
2. **箭头只在流向或指示方向时使用**：无流向的连接用无箭头线；禁用装饰箭头
   （IR 中 `style.arrow` 只对 material_flow/energy_flow/signal_flow/
   sequence/loop_back 取 true）。
3. **图例不遮数据区**：图例放图区外或空白角，不压实体/连线/图表数据
   （render.py 自动把图例放在画布底部条带，不覆盖数据区）。
4. **同一实体只画一次**：复用处以编号引用（如「同①」），IR 中每个实体只有
   一个节点；不得为同一部件建多个实体。
5. **文字不压线**：标注文字与连线/边框保持间距（render.py 自动留行距；
   模型直写时人工检查）。

**图稿三步自查**（交付前，任一不过 → 改 IR 重来 ≤2 轮）：
①实体可回源（content_map 每条元素指回材料原文）；②方向可回源（每条箭头
from→to 有依据，未明示的一律 `evidence_quality:"inferred"` 虚线 + uncertainty
登记）；③编号与图例双向一致（图内编号/样式 ↔ 图例/正文一一对应）。

## 交付 SVG 约定（模型直写时也必须遵守，保证 verify.py / svg_verify.py 可检查）

- 分层组 id：非图表用 `layer-frame / layer-relations / layer-entities /
  layer-labels / layer-legend / layer-annotations`；图表用
  `layer-chart-frame / layer-chart-series / layer-chart-legend`。
- 每个实体/关系/系列包在 `<g id="<ir id>">` 语义分组内（render.py 自动产生；
  模型直写同样必须给语义 id，与 content_map 的 element_id 一致）。
- `<metadata id="ir-metadata">` 内嵌完整 IR JSON（可解析）。
- 文字为真文字（text 元素），不用描边/路径化；`width`/`height` 用 mm 并给
  `viewBox`；`font-family` 含 CJK 回退。

## 闸门四态（所有 Validation / 机检条目）

每条检查登记 state：`enforced`（真跑了且有数据）/ `skipped_not_provided`
（输入未提供该节）/ `not_found`（所需文件不存在）/ `unreadable`（文件在但
解析不了）。没跑 ≠ 通过；只有 enforced 且 pass 才算通过。机检三元组
{item, template_value, applied, match, state} 与四态细则见
docs/CHECKLIST.md D1 节。
