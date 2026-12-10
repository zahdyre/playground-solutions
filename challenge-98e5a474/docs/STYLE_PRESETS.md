# 期刊样式预设

预设文件：`presets/styles.json`。用法：`"style": {"preset": "nature", "overrides": {"font.size": 7, "palette": {"colors": ["#0072B2", "#D55E00"]}}}`。`overrides` 会与预设深度合并，可覆盖任何条目。

预设中的数值是对各期刊公开投稿指南的近似汇总，便于快速接近目标格式；投稿前请以期刊最新指南为准并按需覆盖。

| 预设 | 单栏宽 | 字号（轴标签 / 刻度） | 线宽 | 配色 | 适用 |
|-|-|-|-|-|-|
| `default` | 120 mm | 7 / 6 pt | 0.6 pt | Okabe-Ito 色盲友好色 | 通用 |
| `nature` | 89 mm | 6 / 5 pt | 0.5 pt | Okabe-Ito | Nature Portfolio 系列期刊；要求无衬线、5–7 pt、0.25–1 pt 线宽、RGB、线图 600 dpi |
| `science` | 123 mm | 7 / 6 pt | 0.6 pt | Okabe-Ito | Science 系列；单栏 55 mm、双栏 123 mm，缩放后字号不低于 6 pt |
| `cell-press` | 85 mm | 7 / 6 pt | 0.6 pt | Okabe-Ito | Cell Press；Arial/Helvetica 6–8 pt，RGB |
| `plos` | 132 mm | 9 / 8 pt | 0.8 pt | Okabe-Ito | PLOS 系列；宽 132 mm，Arial/Times 8–12 pt，线图线条 ≥ 1 pt |
| `ieee` | 89 mm | 8 / 7 pt | 0.75 pt | Okabe-Ito | IEEE；单栏 88.9 mm，8–10 pt |
| `cn-journal` | 80 mm | 7 / 6 pt | 0.6 pt | Okabe-Ito | 中文期刊常用版式（单栏 80 mm、双栏 160 mm，中文 7 pt） |

双栏图：把 `size_mm` 改为对应宽度，例如 Nature 双栏 `"size_mm": [183, 120]`。

## 可覆盖的主要条目

```json
{
  "figure": {"size_mm": [89, 60], "pad_pt": 3, "wspace": 0.04, "hspace": 0.06},
  "font": {"mode": "sans", "sans": ["Arial", "Helvetica", "DejaVu Sans"],
           "serif": ["Times New Roman", "Times", "DejaVu Serif"],
           "cjk": ["Noto Sans CJK SC", "Source Han Sans SC", "SimHei", "Microsoft YaHei"]},
  "rc": {"font.size": 7, "axes.linewidth": 0.6, "lines.linewidth": 1.0,
         "axes.spines.top": false, "axes.spines.right": false},
  "palette": {"colors": ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#F0E442", "#000000"],
              "sequential": "viridis"},
  "lines": {"lw": 1.0, "marker": "o", "markersize": 3, "error_lw": 0.7,
            "cap_frac": 0.25, "cap_range_frac": 0.012, "band_alpha": 0.18},
  "heatmap": {"cmap": "viridis", "edge_color": "#ffffff", "edge_lw": 0.3, "na_color": "#d9d9d9"},
  "export": {"formats": ["svg", "pdf", "png"], "png_dpi": 600, "tiff_dpi": 600}
}
```

`rc` 中的键即 matplotlib 的 `rcParams`；`font.sans-serif` / `font.serif` 由脚本按实际可用字体自动填充，无需手工指定。

## 出版级默认值（SKILL.md 规范卡的预设落点）

- **图例位置**：所有预设 `legend.loc = "upper right"`（图例放数据区内右上；
  遮挡数据时在面板上写 `legend.loc` 覆盖为左上/右下）。`frame=false` 无边框。
- **字号梯度**：标题 > 轴标签 > 刻度 > 图例，各预设严格保持（default
  8/7/6/5.5，nature 7/6/5/4.5，plos 9/9/8/7.5，ieee 9/8/7/6.5 等）；覆盖
  字号时不要打乱该层级。
- **配色顺序**：`palette.colors` 为 Okabe-Ito 色盲安全顺序（蓝 #0072B2、
  橙 #D55E00、绿 #009E73、紫 #CC79A7、黄 #E69F00、天蓝 #56B4E9…），多系列
  按顺序取色并建议配合形状/线型双编码。

## 字体选择规则

1. 脚本收集图中将出现的全部文字，检查候选字体的字符覆盖。
2. 优先选择能覆盖全部字符的字体；没有单一字体能覆盖时，按覆盖度组成字体列表交给 matplotlib 逐字符回退。
3. 仍无法覆盖的字符会在校验报告中列为 `font_coverage` 失败，并给出具体字符；此时应改用来源中的英文标签或如实说明，不能让方框字进入交付件。
4. 中文与英文混排时，`cjk` 列表中的字体（如 Noto Sans CJK SC）同时包含拉丁字形，可保证风格一致。

## 导出设置

- SVG：`svg.fonttype = none`，文字保持为 `<text>`，可在 Illustrator、Inkscape、浏览器中直接编辑。
- PDF：`pdf.fonttype = 42`，TrueType 字体嵌入，文字可检索、可再编辑。
- PNG / TIFF：600 dpi，保存后转换为 RGB 模式（TIFF 使用 LZW 压缩）。
- 所有输出由 matplotlib 直接以 RGB 生成，不输出 CMYK；如期刊要求 CMYK，需在排版软件中转换。
