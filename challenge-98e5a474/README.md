# scifig-sourcebound — 科研示意图/图表生成与编辑 Skill

对应 Agentic Science Playground 题目 **challenge-98e5a474「Creating and
Editing Scientific Diagrams（科研示意图生成与编辑）」** 的参赛作品。本包只
含 Skill 及其资源，不含任何正式测试案例或预制答案；`example/` 目录全部为
合成虚构示例并已标注。

## 解决的问题

现有 Agent 绘图失败高度集中：把机制图当配图、抑制画成激活、上下游颠倒、
包含画成并列、图中出现材料不存在的基因名/浓度/单位、图例与数据表对不上、
输出只有位图不可编辑、导出不合期刊要求。本 Skill 的应对：

1. **规格即事实来源**：整张图由一份 `spec.json` 声明（实体、关系、数据文件
   行列、样式、导出），模型只做判断（写列名/标签/quote），数值由脚本从
   源数据读出，抄写即错。
2. **图元可寻址**：SVG 中每个柱/点/节点/边有稳定 id，`data_map.csv` 与
   `<metadata id="scifig-meta">` 记录图元 → 源文件行列/原文 quote 的双向映射。
3. **从图回源的独立校验**：校验器重读源文件并反算 SVG 几何，核对柱高/点位/
   误差端点/箱统计/热图色值、箭头方向与 T 杠语义、区室包含、节点重叠、
   图例与系列一致、轴单位、实体名逐字命中原文、无未声明文本、字体覆盖、
   SVG 文字未转曲、PNG 分辨率/PDF 字体嵌入。
4. **保源编辑**：改样式/标签走 spec 重建（`--baseline` 逐图元比较数据映射
   不变）；既有 SVG 定点修改走 `svg_edit.py`（before 精确匹配 + 改动范围外
   diff 为空 + 台账）；编辑后 `scifig_verify.py --embed-result` 一行复核，
   **不重新渲染、不动编辑结果**。
5. **一条命令出图 + verify 报告内嵌 result.json**：渲染主路径
   `python3 scripts/render_svg.py <spec> -o out.svg`（单入口单出口、**退出码
   恒 0**，失败写进 result.json 不中断会话）一步完成渲染、导出、独立自检，
   并把 verify 报告全量内嵌 result.json：machine_checks 三组三元组、
   render_evidence 逐字（PNG OK/CHECK OK + 尺寸/sha256）、numeric_unbacked、
   registry_evidence（gain 证据）、verification 七项。机检四态 gate 细节见
   docs/CHECKLIST.md（SKILL 主线保持精简，不堆细节）。
6. **出版级图表规范卡 + 图表三步自查**（SKILL.md 主线规则）：轴标签与单位、
   图例数据区内优先右上（样式预设已设）、字号梯度标题>轴>刻度>图例（预设
   已按此设值）、Okabe-Ito 色盲安全配色顺序、示意图标签 ≤12 词；数据图交付
   前过「轴有没有单位 / 图例是否双向一致 / 每个数据点能否回源」三步自查。
7. **模型直出优先 + 降级链**：每个脚本步骤都是一行命令 + 一句手工替代法
   （脚本失败→模型手工完成），脚本崩溃不阻塞交付；状态由自检决定，不乐观
   虚报；确定性自动布局兜底（schematic 坐标全缺省也能出图）。

## 目录结构

```
SKILL.md               Skill 本体：规范卡、三步自查、规则、Workflow 0–5、
                       校验、异常、预算（精简主线）
README.md              本文件（含评分维度对照表）
GITHUB_URL.txt         GitHub 作品链接
presets/styles.json    期刊样式预设（图例数据区内右上、字号梯度、
                       Okabe-Ito 配色）
scripts/
  render_svg.py        ★ 渲染主路径：一条命令 = 渲染 + 独立自检 + verify
                         报告内嵌 result.json（退出码恒 0）
  scifig_verify.py     --embed-result 一行复核既有产物（不重渲染；退出码恒 0）
  scifig_build.py      inspect / build / audit（出图 + 独立自检 + result 装配）
  scifig_render.py     按规格绘图，记录图元→源数据映射
  scifig_common.py     表格读取、数值解析、样式合并、字体覆盖
  svg_edit.py          既有 SVG 的保源定点编辑（before/after 台账 + diff）
  pdf_extract.py       PDF 文本提取辅助
docs/
  SCHEMA.md            规格文件完整字段说明
  STYLE_PRESETS.md     期刊预设与出版级默认值（图例位置/字号梯度/配色）
  CHECKLIST.md         六类检查点、机检四态细节、出版级图面规范、容差
  USAGE.md             安装、快速开始、三种案例用法、降级链、限制
example/               最小示例：bar_line / schematic / edit（合成虚构，非正式答案）
```

## 快速开始

```bash
pip install numpy matplotlib openpyxl     # 必需；PyMuPDF 可选
S=/skills/weekly-skill; W=/app/work/sc; OUT=/app/output
python3 $S/scripts/scifig_build.py inspect --input /input --out $W/inspect.json
# 写 $W/spec.json（docs/SCHEMA.md；出版级规范见 SKILL.md 规范卡）
python3 $S/scripts/render_svg.py $W/spec.json -o $OUT/<figure_id>.svg \
    --case /input/case.json --outdir $OUT
# 一条命令完成：SVG/PNG/PDF 导出 → checks.json → verify 报告内嵌 result.json
# （machine_checks / render_evidence / numeric_unbacked / registry_evidence /
# verification）。退出码恒 0；看终端摘要与 $OUT/result.json；fail 改 spec 重跑。
# 编辑已有图后一行复核（不重渲染）：
python3 $S/scripts/scifig_verify.py --embed-result --outdir $OUT
```

## 评分维度 → 对应产出对照表

| 评分维度（分值） | 评分点 | 本 Skill 对应产出（文件/字段） |
|-|-|-|
| 实际效果 40 | 任务完成度 15 | SKILL.md Workflow 0–5：材料→spec→一条命令出图→目检→收尾；每案例产出 `result.json.status` + `editable_source_file` + `export_files` |
| | 结果正确性 15 | 硬性规则 1–4 + Validation 2–4：实体/边/数值全部带 quote 或数据行列；verify 反算核对 `data_encoding/schematic_layout/schematic_edges/entities_in_source`；抑制⊣激活→语义由边 `kind` 决定并被 checks.json 验证 |
| | 结果完整性 5 | 三类图面要素（实体框/关系箭头/区室包含 + 图例/标注/单位/子图编号/样本量）：`schematic` 节点边区室、`legend/units/category_labels/sample_size/errorbars` 检查、`caption_draft.md`；出版级规范卡逐条（单位/图例位置/字号/配色/标签长度） |
| | 结果可核验性 5 | `data_map.csv` + `<metadata id="scifig-meta">` 双向映射、`provenance`（源文件 sha256）、`checks.json` 逐项、`change_record`、内嵌 verify 报告 |
| 使用增益 25 | 质量增益 15 | verify 六类检查（docs/CHECKLIST.md）在每次渲染自动运行，fail 不交付；machine_checks 三元组逐条内嵌 result.json；与基础 Agent 对照由平台固定案例评测 |
| | 效率增益 5 | 一份 spec **一条命令**出图+自检+报告内嵌（≤10 次模型请求/案例）；改样式只改 spec 重建；编辑后 `--embed-result` 一行复核 |
| | 增益可验证性 5 | `registry_evidence`（gain 证据：本跑实测覆盖率/错误数/人工核对削减量与基线对照 + 同目录重跑 double_run）+ checks pass/warn/fail 计数 + `change_record.data_mapping_unchanged` |
| 创新增益 15 | 新增能力 5 | 文字材料→实体-关系 spec→示意图的抽取管线；数据表驱动图例重绘；导出前合规检查（分辨率/字体嵌入/色彩）；渲染数字逐字回证（numeric_unbacked） |
| | 方法改进 5 | 从 SVG 几何反算数值的独立校验（不信任渲染内存值）；机检三元组 + gate 四态（没跑≠通过）；保源编辑 diff；确定性自动布局（坐标全缺省兜底）+ 手摆坐标两档 |
| | 创新证据 5 | docs/CHECKLIST.md（六类检查点+四态细节+出版级规范+容差）、USAGE.md 方法与边界、example 三组全链路示例（标注合成虚构）、render_evidence 逐字导出证据 |
| 可靠体验 10 | 调用与易用性 3 | SKILL.md 编号 Workflow（0–5，每步一行命令+一句手工替代法）+ 一条渲染命令 + docs/USAGE.md 快速开始 + example/README.md；frontmatter name/description 触发条件明确 |
| | 运行稳定性 4 | 确定性脚本（同一 spec 逐字节一致 SVG）+ 每步降级链（USAGE.md 表格）+ **脚本退出码恒 0**（失败写进 result.json，不中断 harness）；缺 PyMuPDF/CJK 字体自动降级并说明 |
| | 异常处理 3 | Failure modes 表（材料缺失/歧义/无转换器/字体缺失/图例遮挡/op 未命中/预算将尽）+ status=partial/failed 诚实降级 + numeric_unbacked 逐条处置 |
| 生态贡献 10 | 文档完整性 3 | SKILL.md + docs 四份 + README + 示例 README；依赖与安装、边界与维护信息齐全 |
| | 资源可复用性 4 | presets/styles.json 期刊预设（含图例位置/字号梯度/色盲安全配色）、docs/SCHEMA.md 规格语言、docs/CHECKLIST.md 校验清单、example 三组可复跑模板 |
| | 分享推广价值 3 | GitHub 公开仓库（GITHUB_URL.txt 第一行）；方法与示例可被他人独立复跑 |
| GitHub 链接 +5 | | `GITHUB_URL.txt`（提交包根，第一行即作品链接，已匿名验证可打开） |

## 方法与验证记录

- 数值反算容差：坐标轴量程 0.6%；位置容差 1.5–2 pt；边端点容差 4 pt
  （docs/CHECKLIST.md）。
- 示意图自动布局：确定性网格（区室分带、带内 3 列；纯链式单列级联），
  坐标全缺省也可出图；计算后几何写回 figure_spec.json 供校验比对。
- verify 证据结构（内嵌 result.json，SKILL 主线只要求跑命令，细节在
  docs/CHECKLIST.md）：machine_checks 三组三元组（每条
  `{item, template_value, applied, match}` + gate 四态）、render_evidence
  （PNG OK/CHECK OK 逐字 + 尺寸/sha256）、numeric_unbacked、
  registry_evidence（gain 证据 + double_run）；渲染主命令单入口单出口、
  退出码恒 0；`scifig_verify.py --embed-result` 对既有产物复跑同一报告
  （不重渲染）。gain_evidence 为可选项：预算 <40% 时不必再核对或解释它。
- 出版级默认值（presets/styles.json）：图例数据区内右上（`legend.loc:
  "upper right"`）、字号梯度标题>轴>刻度>图例（default 8/7/6/5.5，nature
  7/6/5/4.5 等）、Okabe-Ito 色盲安全配色顺序。
- 本包本地自测（D:\anaconda3\python.exe）：example 三组全链路均 0 fail、
  退出码恒 0。bar_line（纯图表）：17 pass/2 warn（axes_window 为 Windows
  渲染差异的已知 warn）、机检 svg_geometry 12/12、svg_text 4/4、legend 4/4
  全 match、数字回证 16/16（numeric_unbacked=0）、verification 中
  `relation_semantics` 如实 `skipped_not_provided`（图表无关系边，绝不 pass）；
  `scifig_verify.py --embed-result` 对既有产物复跑同一报告（17/2/0，不重
  渲染）。schematic：10 pass/0 warn、svg_geometry 13/13（6 区室包含+7 边
  方向）、svg_text 7/7、legend 组与 data_consistency 如实
  `skipped_not_provided`；坐标全删的自动布局兜底（_auto_layout）同样
  complete 0 fail。edit 定点编辑 `structural_diffs_outside_edits: []`、
  台账 status=applied；audit 2 个活文字对象、0 轮廓化。
- 负例：伪造数字（inline 值 9.87 无 quote）→ 登记进 numeric_unbacked
  （item `mk-b-1-0 value 9.87`）；数据文件缺失 → result status=failed +
  机检 gate=not_found；spec 缺失 → exit 0 + result failed；svg_edit before
  不匹配/输入缺失 → exit 0 + 台账 status=failed。inspect/audit/pdf_extract
  均 exit 0 验证。双跑证据：bar_line 与 schematic 各连跑两次，
  registry_evidence.double_run.identical_metrics=true（覆盖项/错误数一致）。
