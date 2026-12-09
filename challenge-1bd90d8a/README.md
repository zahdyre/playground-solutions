# scichart-sourcebound — 科研数据图表生成与编辑 Skill

Agentic Science Playground `challenge-1bd90d8a`（科研数据图表生成与编辑）作品。
围绕“读源数据—出图—按规范调样式—校验标注—交付可编辑文件”全链路：

- **零抄写数据绑定**：spec 只写列名，所有数值由脚本从源表读出；
- **图元级溯源**：每个图元带 `data-cell`（文件!工作表!列字母行号）与双向
  映射 figure.map.json，图⇄数据双向可查；
- **可编辑源 + 投稿导出**：文字可编辑的 SVG + 300 dpi 不透明 PNG + 嵌字体
  矢量 PDF，导出参数可配置并回读校验（尺寸/dpi/页尺寸/文本层）；
- **独立自检**：verify 用独立读取器重读源表、重算每个值并解析 SVG 实际
  几何（柱顶与零基线、误差端点、箱四分位与 Tukey 须端、折线/散点坐标、
  热图色值、图例）与重算值比对；
- **六类标注检查**：轴与单位、刻度量级与裁切、图例与系列、误差含义、显著性
  来源、样本量；实体名逐字校验、CJK 字体自动回退、quote 逐字回查材料；
- **保源编辑**：sc_edit 按对象 ID 做 before/after 精确匹配的 SVG 编辑，
  未命中即拒绝，记录改动台账与结构 diff，原文件只读；
- **期刊样式预设**：nature / science / ieee / default + 尺寸/字号/配色覆盖。

## 目录

```
SKILL.md            本体（前端规则、Workflow、Validation、Failure modes、Budget）
scripts/
  sc_ingest.py      输入清单、表 profile、PDF 提取、工具探测、骨架 result、auto spec
  sc_render.py      spec→可编辑 SVG/PNG/PDF + 图元映射 + 导出转换
  sc_verify.py      独立自检（重算+几何+六类标注+导出回读）
  sc_edit.py        既有 SVG 保源编辑（before/after 匹配、结构 diff）
  sc_result.py      result.json 装配（status 由 checks 决定，合同字段根镜像）
docs/
  SCHEMA.md         spec 与 map 格式
  USAGE.md          依赖、流程、适用范围、失败报告
  CHECKLIST.md      提交前检查单
example/            合成示例（明确标注非正式案例答案）
GITHUB_URL.txt      本作品 GitHub 链接
```

## 快速验证

```sh
python3 scripts/sc_render.py render --spec example/example_spec.json --out /tmp/sc_example_out
python3 scripts/sc_verify.py --spec example/example_spec.json --out /tmp/sc_example_out \
      --report /tmp/sc_example_out/checks.json
```

预期 exit=0（全部检查 pass），详见 `example/README.md`。

## 限制

- 不做统计方法选择与显著性检验本身（只照抄材料已有结论并核对来源）。
- 不从此位图曲线目测取数；无数值来源时如实标 missing_information。
- 不支持饼图/双 Y 轴（改为 bar 或拆面板并说明）。
- 依赖 numpy/matplotlib（容器 scientific-python 已含）；xlsx 需 openpyxl。
