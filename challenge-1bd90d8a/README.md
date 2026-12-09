# scichart-sourcebound — 科研数据图表生成与编辑 Skill

Agentic Science Playground `challenge-1bd90d8a`（科研数据图表生成与编辑）作品。
围绕「读源数据—出图—按规范调样式—校验标注—交付可编辑文件」全链路：

- **零抄写数据绑定**：spec 只写列名，所有数值由脚本从源表读出；图上每个
  数值能经 SVG 内嵌 `data-cell`（文件!工作表!列字母行号）回到源表单元格。
- **图元级双向溯源**：figure.map.json 正向（glyph→源单元格+raw_value）与
  反向（单元格→引用它的全部图元）双向可查，带源文件 sha256。
- **可编辑源 + 投稿导出**：文字可编辑 SVG + 300 dpi 不透明 sRGB PNG + 嵌字体
  矢量 PDF，导出参数可配置并回读校验（尺寸/dpi/页尺寸/文本层）。
- **独立自检**：sc_verify 用独立读取器重读源表、重算每个值并解析 SVG 实际
  几何（柱顶与零基线、误差端点、箱四分位与 Tukey 1.5 IQR 须端、折线/散点
  坐标、热图色值、图例）与重算值比对（容差 1.5pt）。
- **六类标注检查**：轴与单位、刻度量级与裁切、图例与系列、误差含义、显著性
  来源、样本量；实体名逐字校验、CJK 字体自动回退、quote 逐字回查材料。
- **保源编辑**：sc_edit 按对象 ID 做 before/after 精确匹配的 SVG 编辑，未命中
  即拒绝，记录改动台账与结构 diff，原文件只读；编辑件有独立的
  `sc_verify --exports-only` 导出级检查。
- **模型直出优先 + 降级链**：scripts/ 下 5 个脚本全部是可选加速器，SKILL.md
  每步写明降级链（脚本失败→模型手工完成），脚本崩溃不阻塞交付；状态永远由
  检查决定（complete/partial/failed），绝不乐观标注。

## 评分维度 → 对应产出（对照表）

| 评分维度（分值） | 评分点（分值） | 本作品对应产出 |
|---|---|---|
| 实际效果 40 | 任务完成度 15 | SKILL.md 编号 Workflow（读合同→spec→出图→编辑→自检→result）；sc_render.py 完整走通「源数据→图→样式→导出」；example/ 全链路演示 |
| | 结果正确性 15 | 零抄写数据绑定（spec 无数值）；sc_verify.py 独立重算数值+几何回读（柱高/误差端点/箱统计/点位）；checks.json 逐项 pass/fail |
| | 结果完整性 5 | 六类检查点全落：科学实体（entity_checks）、空间关系（diagram 节点/边+quote）、数据编码（data-cell）、图例标注（图例-系列对齐）、可编辑源（SVG `<text>`）、导出格式（PNG/PDF） |
| | 结果可核验性 5 | figure.map.json 双向映射；sources+sha256；figure.render.json 变换矩阵；USAGE.md 独立复跑方法（同输入重跑 sha256 一致） |
| 使用增益 25 | 质量增益 15 | 基础 Agent 常错的数值漂移/图例错配/乱码由 verify 硬拦截；保源编辑 before/after+diff 台账；quote 逐字回查 |
| | 效率增益 5 | 1 次 ingest + 1–2 次 spec + ≤3 轮 verify 收敛；Budget ≤10 模型请求/案例 |
| | 增益可验证性 5 | change_log.jsonl 记录每轮修复；checks.json 同输入可复跑；visual.json 目检记录 |
| 创新增益 15 | 新增能力 5 | 图元↔源单元格双向映射校验；图例与系列自动对齐；CJK 字体回退链；data→device 变换矩阵的几何重算校验 |
| | 方法改进 5 | Tukey 1.5 IQR 箱统计独立重算；误差口径（SD/SEM/CI95）回源核对；探针式抽查（plan.json probes） |
| | 创新证据 5 | docs/SCHEMA.md、docs/USAGE.md 的方法与边界说明；example/ 合成示例证明接口可运行 |
| 可靠体验 10 | 调用与易用性 3 | SKILL.md 编号 Workflow；docs/USAGE.md 完整调用步骤 |
| | 运行稳定性 4 | 每步降级链；转换器/字体/工具自动探测；脚本失败不阻塞交付 |
| | 异常处理 3 | Failure modes 症状表（11 行）；limits/uncertainty；missing_information |
| 生态贡献 10 | 文档完整性 3 | README + docs/SCHEMA/USAGE/CHECKLIST |
| | 资源可复用性 4 | scripts/*.py、example/（合成数据+spec+命令）、期刊样式预设 nature/science/ieee |
| | 分享推广价值 3 | GitHub 公开仓库（GITHUB_URL.txt） |
| GitHub +5 | 链接有效 | GITHUB_URL.txt 第一行公开链接，未登录浏览器 200 |

## 目录

```
SKILL.md            本体（纪律、编号 Workflow、降级链、Validation 7 条、Failure modes、Budget）
scripts/
  sc_ingest.py      输入清单、表 profile、PDF 提取、工具探测、骨架 result、auto spec（可选加速器）
  sc_render.py      spec→可编辑 SVG/PNG/PDF + 图元映射 + 导出转换（可选加速器）
  sc_verify.py      独立自检（重算+几何+六类标注+导出回读）；--exports-only 编辑分支（可选加速器）
  sc_edit.py        既有 SVG 保源编辑（before/after 匹配、结构 diff）（可选加速器）
  sc_result.py      result.json 装配（status 由 checks 决定，合同字段根镜像）（可选加速器）
docs/
  SCHEMA.md         spec 与 map 格式
  USAGE.md          依赖、流程、降级链、适用范围、失败报告
  CHECKLIST.md      提交前检查单
example/            合成示例（明确标注非正式案例答案）
GITHUB_URL.txt      本作品 GitHub 链接
```

## 快速验证

```sh
python3 scripts/sc_render.py render --spec example/example_spec.json --out /tmp/sc_example_out
python3 scripts/sc_verify.py --spec example/example_spec.json --out /tmp/sc_example_out \
      --report /tmp/sc_example_out/checks.json
python3 scripts/sc_result.py --case example/example_case.json --work /tmp/sc_example \
      --output /tmp/sc_example_out
```

预期 exit=0（全部检查 pass），详见 `example/README.md`。编辑分支自检：

```sh
python3 scripts/sc_verify.py --exports-only --out <输出目录> \
      --expect-labels "必须出现的文字" --report <输出目录>/checks.json
```

## 限制

- 不做统计方法选择与显著性检验本身（只照抄材料已有结论并核对来源）。
- 不从此位图曲线目测取数；无数值来源时如实标 missing_information。
- 不支持饼图/双 Y 轴（改为 bar 或拆面板并说明）。
- 依赖 numpy/matplotlib（评测容器 scientific-python 已含）；xlsx 需 openpyxl；
  SVG→PDF/PNG 转换器（inkscape/rsvg-convert/soffice/cairosvg）缺失时如实记录并降级。
