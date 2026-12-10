# scifig-sourcebound 使用与方法说明

## 安装与依赖

```bash
pip install numpy matplotlib openpyxl   # 必需：Python 3.8+，matplotlib>=3.5
pip install pymupdf                     # 可选：PDF 字体嵌入检查与 PDF 文本读取
```

无 PyMuPDF 时 PDF 检查自动降级（按 `/FontFile` 字节串判断字体嵌入）并在报告
中说明，不影响出图。中文字体：脚本自动在系统查找 Noto Sans CJK SC / 思源
黑体 / 文泉驿 / 微软雅黑等（Linux 可 `apt install fonts-noto-cjk`），找不到
时逐字符回退并在校验报告中列出缺失字符。

提交包结构（评测环境安装于 `/skills/weekly-skill`）：

```
SKILL.md            Skill 本体（Workflow 0–5；出版级图表规范卡 + 图表三步自查）
presets/styles.json 期刊样式预设（含图例右上、字号梯度、Okabe-Ito 配色）
scripts/            render_svg.py（渲染主路径：一条命令 = 出图 + 独立自检 +
                    verify 报告内嵌 result.json，退出码恒 0）、
                    scifig_verify.py（--embed-result 一行复核既有产物，不重渲染）、
                    scifig_build.py（inspect/build/audit）、svg_edit.py、
                    pdf_extract.py（全部为可选加速器）
docs/               SCHEMA.md（spec 字段）、STYLE_PRESETS.md、CHECKLIST.md
                    （六类检查点 + 机检四态细节 + 出版级图面规范）
example/            最小示例（合成虚构数据，标明「示例，非正式案例答案」）
```

## 快速开始（一次从材料到图稿的完整链路）

```bash
S=/skills/weekly-skill; W=/app/work/sc; OUT=/app/output
# 1. 勘察输入：contract 字段、表格 profile、PDF 页数、可用中文字体
python3 $S/scripts/scifig_build.py inspect --input /input --out $W/inspect.json
# 2. 写 result.json 骨架（output_contract 全部字段 + case_id + status partial）
# 3. 写 spec.json（唯一模型判断步骤；字段见 docs/SCHEMA.md，规范见
#    SKILL.md「出版级图表规范卡」）
# 4. 一条命令：出图 + 独立自检 + verify 报告内嵌 result.json
python3 $S/scripts/render_svg.py $W/spec.json -o $OUT/<figure_id>.svg \
    --case /input/case.json --outdir $OUT
# 5. 打开 $OUT/<figure_id>.png 目检 + 图表三步自查；有 fail 改 spec 重跑（≤3 轮）
# 6. 核对 $OUT/result.json：output_contract 全字段、checks、内嵌 verify 报告
```

`render_svg.py` 单入口单出口、**退出码恒 0**：任何失败都写进 result.json 的
status/stage/traceback，绝不以非零码中断会话。result.json 每步增量写盘
（骨架 → 渲染 → 机检 → 证据 → 数字回证 → 增益 → 终稿），任意时刻中断盘内
都是可评分状态。

## 三种案例类型的用法要点

### A. 关系示意图 / 机制图（论文图重绘，如 Figure 3）

1. `pdf_extract.py` 提取论文文本；pdf-render/OCR 把原图转位图逐区查看，记下
   原图全部实体、箭头方向、区室与图例。
2. spec 用 `type:"schematic"` 面板：`nodes`（kind 配色、基因斜体）、
   `edges`（kind 决定箭头/T 杠语义、label、source.quote）、`compartments`
   （节点 `in` 声明包含关系）；顶层 `entities` 声明关键实体名。
3. 坐标可全部省略（脚本自动网格布局兜底）；要精确复刻原图布局时给全坐标。
4. verify 自动检查：节点位置/无重叠/区室包含、边端点与方向、实体名逐字在
   引用原文中命中、无未声明文本（图上每个文字都来自 spec）。
5. 节点/边标签 ≤ 12 词（中文 ≤ 20 字），写不下的放图注解释。

### B. 数据图表（真实源数据文件）

1. `mapping` 只写列名，数值由脚本从数据文件读出；错误列名会在报错中列出
   可用列。
2. 误差含义（`error_type`）与任务口径一致；`n` 列画样本量；轴标签带单位；
   面板图例放数据区内右上（`legend.loc`，遮挡数据改左上/右下）。
3. verify 从 SVG 几何反算每个图元的数值，与重读的源表行列比对（容差 0.6%
   量程）——柱高/点位/误差端点/箱四分位/热图色值逐项核对。
4. 数值只存在于正文/图注时用 `data.inline` + `_row` 位置，并且**必须附
   行级 `_quote`（该行数值所在原文的逐字引文）让数字逐字命中**；回证不上的
   数字会被机检登记进 `result.json.numeric_unbacked`，需在 uncertainty 说明
   处置。
5. 交付前过「图表三步自查」：轴有没有单位、图例是否双向一致、每个数据点
   能否回源。

### C. 既有图编辑（保源编辑）

1. 改样式/标签/尺寸：只改 spec 的 style/size/labels，`--baseline` 用上次的
   `figure_spec.json`，change_record 确认 `data_mapping_unchanged: true`。
2. 对既有 SVG 定点修改：`svg_edit.py apply`，ops 的 `before` 必须与现状精确
   一致，未命中整体拒绝；台账记录 before/after、两端 sha256、改动范围外
   结构 diff（必须为空）。
3. **编辑后复核（一行，不重新渲染、不动编辑结果）**：

   ```bash
   python3 $S/scripts/scifig_verify.py --embed-result --outdir $OUT
   ```

   重跑独立自检并把 verify 报告写回 result.json（checks.json 同步更新），
   退出码恒 0。

4. 禁止截图重制可编辑源图；数据映射要改就改 spec 重跑（重绘即新版本）。

## 降级链（脚本失败绝不阻塞交付）

| 步骤 | 主路径 | 降级 |
|-|-|-|
| 提取 | pdf_extract.py / inspect | pdftotext -layout；扫描件 pdftoppm+OCR |
| 出图+机检 | render_svg.py（一条命令） | 模型直写分层 SVG（layer-* 分组、
  真文字、metadata 内嵌溯源）→ cairosvg/chromium/inkscape/rsvg-convert/
  matplotlib 逐个试导出 PNG/PDF → 全失败只交付 SVG + limits |
| 自检 | render_svg 内置 verify + verify 报告内嵌 result.json | 手工按 SKILL.md
  Validation 七项核对，逐项 pass/fail 写进 result.json verification |
| 数字回证 | render_svg 内置 numeric_unbacked | 手工逐个数对回材料，未回证的
  写进 numeric_unbacked + uncertainty |
| 编辑后复核 | scifig_verify.py --embed-result（一行） | 手工按 Validation 七项
  核对写进 result.json |
| 定点编辑 | svg_edit.py | 模型手工改 SVG 文本 + diff 核对 + change_log |

## 出版级图面规范（写 spec 时逐条执行）

1. 数值轴标签 `量 (单位)`，无量纲声明 dimensionless。
2. 图例放数据区内、优先右上（面板 `legend.loc`）；遮挡数据改左上/右下。
3. 字号梯度：标题 > 轴标签 > 刻度 > 图例（预设已按此设值）。
4. 多系列按 Okabe-Ito 色盲安全顺序取色，并辅以形状/线型双编码。
5. 示意图节点/边标签 ≤ 12 词（中文 ≤ 20 字）。

## 适用范围与限制

- 适用：关系示意图、机制图、流程图，柱/横条/折线/散点/箱线/热图与多面板
  组合，以及既有图的重绘与保源编辑。
- 不做：统计检验与显著性计算、实验设计、三维图、地图、位图描改、海报封面
  版式。
- 箱线图统计量与可选趋势线由脚本从源数据计算并在报告中标注；其余数值全部
  来自源数据。
- 期刊预设是公开投稿要求的近似汇总，投稿前请核对期刊最新指南。

## 可复现性

同一 spec 重复渲染得到逐字节一致的 SVG（build 会验证同一运行内两次导出
一致）；源文件 sha256 记录在 provenance，校验器对照同一版本数据。渲染与机检
证据全部内嵌 result.json（machine_checks 三元组 + gate 四态、render_evidence
逐字、numeric_unbacked、registry_evidence），评分器不开附件即可核对；
`scifig_verify.py --embed-result` 可对任意既有产物复跑同一报告。示例见
`example/`（bar_line、schematic、edit 三组，全部为合成虚构数据，已标注
「示例，非正式案例答案」）。
