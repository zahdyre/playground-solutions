# SCHEMA — spec.json 与 figure.map.json 格式

## spec.json（模型编写，脚本执行）

```json
{
  "case_id": "来自 case.json",
  "data": {"file": "主表路径", "sheet": null, "header_row": 1,
           "quote": "材料中定位该表的逐字引文（可空）"},
  "panels": [
    {
      "id": "a", "kind": "bar",
      "data": {"file": "本面板专用表（可选，缺省用顶层 data）", "header_row": 1},
      "x": "分类列名",
      "y": "数值列名（heatmap 为行分类列；另给 value=数值列）",
      "series": "分组列名" ,
      "series": {"columns": ["分组列"], "order": ["A","B"], "rename": {}},
      "error": {"type": "columns", "columns": ["SD (mV)"]},
      "error": {"type": "sd"},
      "error_meaning": "±1 SD",
      "error_quote": "材料中说明误差口径的逐字引文",
      "n": "样本量列名（或省略，box/聚合时自动按行数）",
      "aggregation": null,
      "x_order": ["Dry", "Wet"],
      "filters": [{"column": "Coating", "equals": "Coated"}],
      "xlabel": "Condition", "ylabel": "Mean Signal (mV)",
      "note": "Error bars: ±1 SD",
      "xlim": null, "ylim": [0, 8],
      "xscale": "linear", "yscale": "linear",
      "reference_y": [{"value": 0, "label": ""}],
      "significance": [{"a": "Dry", "b": "Wet", "label": "*",
                        "quote": "材料中显著性结论的逐字引文"}],
      "show_observations": false,
      "show_values": false
    }
  ],
  "panels_layout": {"ncols": 2},
  "style": {
    "preset": "nature",
    "width_in": 8.8, "height_in": 3.3,
    "font": null, "font_size_pt": 7,
    "series_colors": ["#176888", "#B25422"]
  },
  "entity_checks": ["Homo sapiens", "p53"],
  "exports": {"dpi": 300}
}
```

面板类型与必填列：

| kind | 说明 | 必填 |
|---|---|---|
| bar | 分组/单系列柱图（零基线） | x, y, [series] |
| line | 折线（按行顺序连线；分类轴按 x_order） | x, y, [series] |
| scatter | 散点（每点一个 glyph） | x, y, [series] |
| box | Tukey 1.5 IQR 箱线图（原始观测行） | x, y, [filters] |
| heatmap | 矩形热图（每格一个 glyph+色值回查） | x(行), y(列), value |
| diagram | 机制/流程示意图（节点+边，证据驱动） | nodes, edges |

diagram 面板：

```json
{"id": "d", "kind": "diagram",
 "nodes": [{"id": "n1", "label": "Receptor", "x": 0.2, "y": 0.5,
            "w": 0.22, "h": 0.1,
            "source": {"file": "paper.pdf", "locator": "p3 Fig.3",
                       "quote": "原文逐字句"}}],
 "edges": [{"id": "e1", "from": "n1", "to": "n2",
            "kind": "flow|activation|inhibition|association|hypothesis",
            "label": "phosphorylates", "bend": 0,
            "source": {"file": "paper.pdf", "locator": "p3 Fig.3",
                       "quote": "原文逐字句"}}]}
```

kind 语义：flow/activation 实线箭头；inhibition 平头箭头（图上不标 T 形，用
图例说明）；association 无箭头连线；hypothesis 虚线无箭头（图注须说明为假设）。

**硬规则：spec 中不出现任何数值**（quote 里引用的原文数字除外，且必须逐字）。
数值只存在于源表里，由 sc_render 读取。

## figure.map.json（render 产出，glyph↔源单元格双向映射）

```json
{
  "case_id": "...",
  "data_file": "源表路径",
  "data_sha256": "源表哈希",
  "marks": [
    {
      "glyph": "bar-a-s0-c1",
      "panel": "a", "kind": "bar",
      "series": "Coated", "category": "Wet",
      "value": 6.4,
      "error": {"lo": 0.5, "hi": 0.5, "meaning": "±1 SD"},
      "error_glyph": "bar-a-s0-c1-err",
      "error_device": {"lo": 5.9, "hi": 6.9},
      "group_rows": [24, 25, 26, 27, 28, 29, 30, 31, 32, 33],
      "n": 10,
      "color": "#B25422",
      "source": {
        "file": "example_statistics.csv", "sheet": null,
        "column": "C", "column_name": "Mean (mV)",
        "row": 4, "raw_value": "6.4",
        "locator": "example_statistics.csv!C4",
        "sha256": "632d..."
      }
    }
  ]
}
```

- 正向：glyph → source.locator（文件!工作表!列字母+物理行号）+ raw_value。
- 反向：verify 用 locator 重读源表，重算 value/error/箱统计/热图色值并与
  SVG 实际几何比对。柱顶、误差端点、箱四分位、散点/折线坐标全部按
  figure.render.json 记录的 data→device 变换矩阵独立换算。
- SVG 中每个图元元素同时带 `data-cell/data-value/data-series/data-panel`，
  图面本身即可溯源（例如 `data-cell="example_statistics.csv!C4"`）。

## 聚合与误差口径

- `aggregation: "mean"|"median"`：对分组内原始观测聚合，误差按
  `error.type`：`sd`（样本标准差 ddof=1）、`sem`（sd/√n）、`ci95`（1.96×sem）。
- `error.type: "columns"`：直接读误差列（汇总表），`error_meaning` 写 SD/SEM/
  95% CI 必须与材料口径一致，并附 `error_quote`。
- 箱线图固定 Tukey 1.5 IQR：须端=距 1.5×IQR 内最远观测（不画 fence 本身），
  与 matplotlib 默认一致；verify 用线性插值四分位独立重算。

## 导出约定

- SVG：文字全部 `<text>`（svg.fonttype=none），可编辑可搜索。
- PNG：宽×高 = 版面英寸 × dpi（默认 300），不透明 sRGB 白底。
- PDF：矢量，pdf.fonttype=42 嵌字体，页尺寸=版面英寸；verify 用 pdftotext
  确认轴标签在文本层（未转曲）。
- 编辑件 SVG→PNG/PDF 走 export-svg（inkscape/rsvg-convert/LibreOffice/cairosvg
  按序探测，实际用的转换器与失败原因记入 figure.export.json）。
