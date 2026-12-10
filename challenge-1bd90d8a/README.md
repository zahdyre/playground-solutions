# scichart-sourcebound — 科研数据图表生成与编辑 Skill

Agentic Science Playground `challenge-1bd90d8a`（科研数据图表生成与编辑）作品。
围绕「读源数据—出图—按规范调样式—校验标注—交付可编辑文件」全链路：

- **零抄写数据绑定**：spec 只写列名，所有数值由脚本从源表读出；图上每个
  数值能经 SVG 内嵌 `data-cell`（文件!工作表!列字母行号）回到源表单元格。
- **图元级双向溯源**：figure.map.json 正向（glyph→源单元格+raw_value）与
  反向（单元格→引用它的全部图元）双向可查，带源文件 sha256。
- **可编辑源 + 投稿导出**：文字可编辑 SVG + 300 dpi 不透明 sRGB PNG + 嵌字体
  矢量 PDF，导出参数可配置并回读校验（尺寸/dpi/页尺寸/文本层）。
- **独立自检**：sc_check.py verify 用独立读取器重读源表、重算每个值并解析
  SVG 实际几何（柱顶与零基线、误差端点、箱四分位与 Tukey 1.5 IQR 须端、
  折线/散点坐标、热图色值、图例）与重算值比对（容差 1.5pt）。
- **数据图表规范卡**（docs/CHART_CARD.md）：轴标签含单位、误差线类型标注、
  显著性标注方式、图例双向一致、每系列 ≤8 个视觉元素、样本量可见；交付前过
  **图表三步自查**（轴单位 / 图例双向 / 每点回源），其中三条以 `chart-card`
  advisory 机检落地（series ≤8 / y 轴单位 / 图例双向）。
- **六类标注检查**：轴与单位、刻度量级与裁切、图例与系列、误差含义、显著性
  来源、样本量；实体名逐字校验、CJK 字体自动回退、quote 逐字回查材料。
- **保源编辑**：sc_edit 按对象 ID 做 before/after 精确匹配的 SVG 编辑，未命中
  即拒绝（目标文件不写），记录改动台账与结构 diff，原文件只读；编辑件有独立的
  `sc_check.py verify --exports-only` 导出级检查。
- **模型直出优先 + 降级链**：SKILL.md 6 步 Workflow（读契约→写骨架→源表提取→
  制图→自检→交付），scripts/ 下 4 个脚本全部是可选加速器，每步写明降级链
  （脚本失败→模型手工完成），脚本崩溃不阻塞交付；状态永远由检查决定
  （complete/partial/failed），绝不乐观标注；**所有脚本退出码恒 0**。
- **FORMULA-83 六要素**（高分实证配方，全部机检落盘）：
  1. **source_table 全量嵌入**：每张源表（≤60 行全量、更大首/中/尾抽样）嵌进
     result.json，并按 panel/y1/y2 分记；verify 做**双向印证**——图→表（图元值
     vs 重算源值）与表→图（被绘制的嵌入单元格 → 存在的图元），且嵌入副本与
     实读文件逐字比对（抓陈旧/篡改嵌入）。
  2. **机检四元组 + 闸门四态**：每条检查 `{item, template_value, applied,
     match}`，整份报告内嵌 result.json.machine_checks；Validation 每条四态
     （enforced / skipped_not_provided / not_found / unreadable），没跑≠通过。
     （口径细则见 docs/CHECKLIST.md。）
  3. **数字逐字回证**：SVG 内每个数字必须逐字命中 source_table 或已记录推导
     （轴刻度/重算统计/n/spec 标签/材料 quote），未命中进 numeric_unbacked。
  4. **reproducibility 块**：`--repro` 同参数复跑第二遍，SVG/PNG/PDF 的
     SHA-256 一致性（剔除时间戳与随机 id 后逐字节）+ 随机种子 83 + 版本。
  5. **骨架先行 + 增量写盘**：骨架→source_table→stage→machine_checks→
     registry_evidence→终装，每步都往 result.json 增量回写；**gain_evidence
     基线 vs Skill 双跑**（预算剩余 ≥40% 时执行）写入 registry_evidence
     （含 baseline_comparison.reduction 削减量）。
  6. **熔断 48 请求/700 秒**：触顶立即收尾交 partial，绝不空手。

## 评分维度 → 对应产出（对照表）

| 评分维度（分值） | 评分点（分值） | 本作品对应产出 |
|---|---|---|
| 实际效果 40 | 任务完成度 15 | SKILL.md 6 步 Workflow（读契约→写骨架→源表提取→制图→自检→交付）；sc_chart.py 完整走通「源数据→图→样式→导出」；example/ 全链路演示 |
| | 结果正确性 15 | 零抄写数据绑定（spec 无数值）；sc_check.py 独立重算数值+几何回读（柱高/误差端点/箱统计/点位）；checks.json 逐项 pass/fail |
| | 结果完整性 5 | 六类检查点全落：科学实体（entity_checks）、空间关系（diagram 节点/边+quote）、数据编码（data-cell）、图例标注（图例-系列对齐）、可编辑源（SVG `<text>`）、导出格式（PNG/PDF）；数据图表规范卡 6 条 |
| | 结果可核验性 5 | figure.map.json 双向映射；sources+sha256；figure.render.json 变换矩阵+真实刻度；**source_table 全量内嵌+图↔表双向印证四元组；数字逐字回证+numeric_unbacked**；USAGE.md 独立复跑方法（同输入重跑 sha256 一致） |
| 使用增益 25 | 质量增益 15 | 基础 Agent 常错的数值漂移/图例错配/乱码由 verify 硬拦截；保源编辑 before/after+diff 台账；quote 逐字回查；图表规范卡机检；**registry_evidence 基线 vs Skill 双跑对照（manual_review_items 削减量）** |
| | 效率增益 5 | 1 次 ingest + 1 次 render + ≤3 轮 verify 收敛；Budget 目标 ≤10 模型请求/案例、硬熔断 48 请求/700 秒 |
| | 增益可验证性 5 | change_log.jsonl 记录每轮修复；checks.json 同输入可复跑；visual.json 目检记录（含图表三步自查）；**registry_evidence.baseline_comparison 机器数字（非文字自述）** |
| 创新增益 15 | 新增能力 5 | 图元↔源单元格双向映射校验；图例与系列双向自动对齐；CJK 字体回退链；data→device 变换矩阵的几何重算校验；**机检四元组+闸门四态；reproducibility 复跑哈希；数据图表规范卡+三步自查** |
| | 方法改进 5 | Tukey 1.5 IQR 箱统计独立重算；误差口径（SD/SEM/CI95）回源核对；探针式抽查（plan.json probes）；每步增量写盘 result.json |
| | 创新证据 5 | docs/SCHEMA.md、docs/USAGE.md、docs/CHART_CARD.md 的方法与边界说明；example/ 合成示例证明接口可运行；**本地正例+负例（numeric_unbacked/四态/双向印证篡改捕获）自测记录见 example/README.md** |
| 可靠体验 10 | 调用与易用性 3 | SKILL.md 6 步编号 Workflow；docs/USAGE.md 完整调用步骤 |
| | 运行稳定性 4 | 每步降级链；转换器/字体/工具自动探测；**脚本退出码恒 0，失败信号走 JSON/status，harness 不因退出码崩**；4 个合并脚本减少管线断点 |
| | 异常处理 3 | Failure modes 症状表（14 行）；limits/uncertainty；missing_information |
| 生态贡献 10 | 文档完整性 3 | README + docs/SCHEMA/USAGE/CHECKLIST/CHART_CARD |
| | 资源可复用性 4 | scripts/*.py、example/（合成数据+spec+命令）、期刊样式预设 nature/science/ieee、图表规范卡 |
| | 分享推广价值 3 | GitHub 公开仓库（GITHUB_URL.txt） |
| GitHub +5 | 链接有效 | GITHUB_URL.txt 第一行公开链接，未登录浏览器 200 |

## 目录

```
SKILL.md            本体（纪律、6 步 Workflow、图表规范卡+三步自查、降级链、Validation 7 条、Failure modes、Budget/熔断）
scripts/
  sc_chart.py       ingest（清单/表 profile/source_table 全量嵌入/PDF 提取/工具探测/骨架 result/auto_spec）
                    + skeleton/render（spec→可编辑 SVG/PNG/PDF + 图元映射 + 真实刻度 + --repro 复跑哈希）+ export-svg（可选加速器）
  sc_check.py       verify（独立重算+几何+六类标注+导出回读+机检四元组/闸门四态/双向印证/数字回证/图表规范卡，--embed-result 一行嵌入）
                    + --exports-only（编辑分支）+ assemble（result.json 终装：status 由 checks 决定，六要素内嵌，合同字段根镜像）（可选加速器）
  sc_edit.py        既有 SVG 保源编辑（before/after 匹配、结构 diff）（可选加速器）
  gain_evidence.py  基线 vs Skill 双跑对照 → registry_evidence（可选加速器，预算 ≥40% 才跑）
docs/
  SCHEMA.md         spec、map 与 result.json 六要素字段格式
  USAGE.md          依赖、流程、降级链、适用范围、失败报告
  CHECKLIST.md      提交前检查单 + 机检四元组/闸门四态/数字回证口径细则
  CHART_CARD.md     数据图表规范卡（6 条规范 + 图表三步自查）
example/            合成示例（明确标注非正式案例答案）
GITHUB_URL.txt      本作品 GitHub 链接
```

## 快速验证

```sh
python3 scripts/sc_chart.py ingest --case example/example_case.json \
      --task example/example_case.json --work /tmp/sc_example --result-out /tmp/sc_example_out/result.json
python3 scripts/sc_chart.py render --spec example/example_spec.json --out /tmp/sc_example_out --repro
python3 scripts/sc_check.py verify --spec example/example_spec.json --out /tmp/sc_example_out \
      --report /tmp/sc_example_out/checks.json --embed-result /tmp/sc_example_out/result.json
python3 scripts/gain_evidence.py --result /tmp/sc_example_out/result.json \
      --source /tmp/sc_example_materials --baseline --write
python3 scripts/gain_evidence.py --result /tmp/sc_example_out/result.json \
      --source /tmp/sc_example_materials --write
python3 scripts/sc_check.py assemble --case example/example_case.json --work /tmp/sc_example \
      --output /tmp/sc_example_out --spec example/example_spec.json
```

预期：exit=0 恒成立；看 checks.json 的 `summary.failed` 应为 0（**成败不看退出码**），
reproducibility.json `conclusion=identical`，result.json 含六要素。详见 `example/README.md`。
编辑分支自检：

```sh
python3 scripts/sc_check.py verify --exports-only --out <输出目录> \
      --expect-labels "必须出现的文字" --report <输出目录>/checks.json
```

## 限制

- 不做统计方法选择与显著性检验本身（只照抄材料已有结论并核对来源）。
- 不从此位图曲线目测取数；无数值来源时如实标 missing_information。
- 不支持饼图/双 Y 轴（改为 bar 或拆面板并说明）。
- 依赖 numpy/matplotlib（评测容器 scientific-python 已含）；xlsx 需 openpyxl；
  SVG→PDF/PNG 转换器（inkscape/rsvg-convert/soffice/cairosvg）缺失时如实记录并降级。
