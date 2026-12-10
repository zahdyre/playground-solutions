# 使用与方法说明（USAGE）

## 适用场景

输入为科研材料（论文 PDF、数据文件 CSV/XLSX/TXT、生物来源原图）+ 任务说明，
要求产出**生物机制图/通路图/数据图表**或对既有图稿做**来源保留式编辑**，并交付
「可编辑源文件 + 导出件 + 溯源记录」。**不适用**：数值统计与分析结论、实验方案
设计、论文写作与版式美化。

## 调用方式（Agent 视角）

**主线 = 模型直出（默认路径）**：模型直接写 result.json 骨架（含 relation_table
槽位）→ 写 IR → 直接写/改分层 SVG → 按五机检清单手工核对（四元组手写进
result.json）→ 手工计数写 registry_evidence → 终装 result.json。任何脚本失败
都不要停——每一步的「手工做法」都写在 SKILL.md 对应步骤里。

**脚本是可选加速器（共 3 个，退出码恒 0）**：`scripts/render.py`（IR→SVG/PNG/PDF
+ exports 四元组）、`scripts/verify.py`（五机检 + IR 组 + RT + NB）、
`scripts/gain_evidence.py`（基线 vs Skill 双跑）。全部 Python 3 标准库，容器中
位于 `/skills/weekly-skill/scripts/`；成败看 JSON 报告（render_report.json 的
files/error、verify_report.json 的 summary.failed、gain_evidence 输出的
registry_evidence），**绝不看退出码**（恒 0，防止 Harness 中断）。

## 完整流程（模型直出主线 + 脚本备选）

```bash
# 0. 读输入（直接用容器自带工具，无脚本依赖）
pdftotext -layout 材料.pdf /app/work/<case_id>/extracted.txt
#    纯扫描件: pdftoppm -r 300 材料.pdf /app/work/<case_id>/page + OCR
#    原图任务: 转 300dpi 位图逐区查看, 记 redraw_inventory

# 1. 模型直写 /app/output/result.json 骨架（SKILL.md 步骤 1 模板;
#    含 output_contract 全键 + relation_table/machine_checks/gates/
#    numeric_unbacked/registry_evidence/verification 槽位, status:"partial"）

# 2. 模型直写 content_map（实体/关系+证据）与 relation_table（每条:
#    起点/kind/终点/方向/证据）直接内嵌 result.json（SKILL.md 步骤 2）

# 3. 出图：模型直写 diagram.svg（SKILL.md 步骤 3 的 id/data 约定, 见
#    docs/SCHEMA.md）；盒式通路可用脚本备选（失败就回到模型直写）：
python3 scripts/render.py --ir /app/work/<case_id>/ir.json \
  --out-dir /app/output/<case_id>/ --title "<图题>" --font auto \
  --result-update /app/output/result.json

# 4. 自检：手工按 SKILL.md 步骤 4 的 V1-V5/R05/RT/NB 清单逐条核对, 四元组
#    {item,template_value,applied,match}+gate 手写进 result.json.machine_checks;
#    脚本备选（独立于生成器; 退出码恒 0, 看 summary.failed）:
python3 scripts/verify.py --ir /app/work/<case_id>/ir.json \
  --sources <材料目录> --artifacts /app/output/<case_id>/ \
  --result-update /app/output/result.json
# 任一 match:false 修 IR/图稿后重查 <=2 轮（change_log.md）

# 5. 数字回证 + 增益：手工计数写 registry_evidence（SKILL.md 步骤 5 口径）;
#    脚本备选:
python3 scripts/gain_evidence.py --result /app/output/result.json \
  --source <材料目录> --write

# 6. 模型终装 result.json（SKILL.md 步骤 6 字段清单; JSON 可解析自检）
```

## 手工降级表（脚本失败时的替代路径，与 SKILL.md 各步一致）

| 步骤 | 脚本失败/不适配 → 手工替代 |
|---|---|
| PDF 提取 | 无脚本：直接 pdftotext → pdftoppm 转页图 + OCR |
| 渲染 SVG | render.py 失败或不适配（重绘保布局/自由版式）→ **模型直接写 diagram.svg**（id/data 属性与 metadata 约定见 docs/SCHEMA.md） |
| PNG/PDF 导出 | chromium headless → inkscape → rsvg-convert → cairosvg → matplotlib 兜底 → 全失败只交 SVG 并在 limits 说明 |
| 五机检自检 | verify.py 不可用 → 手工按 SKILL.md 步骤 4 的 V1–V5 清单逐条核对，四元组手写进 result.json.machine_checks（同样含 gate 四态与 numeric_unbacked） |
| 增益证据 | gain_evidence.py 不可用 → 手工计数：登记项数/证据逐字回证率/未回证数字清单/关系方向核对通过率/需人工核对条数，写等价 registry_evidence（machine_checked:false） |
| 中文/西文字体 | 自动发现 CJK 字体（fc-list/常见路径）；仍缺 → SVG 仍交付（font-family 含回退），记告警 |

## 输出约定

- 完整交付集：`/app/output/<case_id>/`（diagram.svg/png/pdf、ir.json、
  render_report.json、verify_report.json/.md、change_log.md）。
- 根：`/app/output/result.json`。除 case_id、status、outputs、coverage 六要素
  与根镜像外，**FORMULA-83 六要素整份内嵌**：relation_table（关系方向三列
  核对表）、machine_checks + relation_checks（四元组 {item, template_value,
  applied, match}）、gates（四态登记）、numeric_unbacked、verification、
  registry_evidence（基线 vs Skill 双跑 + reduction）；另镜像题面三组：
  editable_sources / exports / provenance_records。多案例时根 result.json 含
  `cases` 汇总。
- 状态：status 由自检结果决定（success/partial/failed）；机检 fail>0 冒泡
  partial + limits；绝不伪装 success。

## 关键方法（与基线 Agent 的差别）

1. **命名归一**：基因斜体/蛋白正体/复合物/家族分 class，aliases 消歧，同名异义
   标 uncertain（基线 Agent 常把名词平铺成同质节点）。
2. **箭头语义映射**：调控动词 → 11 种带图元的 relation kind（激活/抑制/结合/
   修饰/募集/转运…），strength 编码证据强度；基线 Agent 常只有一种箭头。
3. **区室与方向**：区室带 + 拓扑排序布局（上游→下游），跨膜/入核按区室落位，
   反馈指回上游并用 R05 机械检查「去反馈后无环」；V3 逐边核对 data-from→data-to
   与图元。
4. **图例与数据编码**：图例与图面双向一致（V5 机检）；encodings 让每个编码数值
   带 value/unit/evidence/source_loc。
5. **可编辑源文件**：分层 SVG + entity-/edge-/compartment- 语义 id + data-*
   属性 + `<metadata>` 内嵌完整 IR，同一 IR 复跑逐字节一致；V1/V2 机检保证
   元素清单与文字逐字可复核。
6. **结果可核验**：数字逐字回证（numeric_unbacked）、关系方向表逐条回证（RT）、
   增益双跑机器数字（registry_evidence.reduction）——全部内嵌 result.json。
7. **生物图规范卡 + 三步自查**（SKILL.md R8 / docs/CHECKLIST.md F 节）：画图前
   照卡（基因/mRNA 斜体、蛋白正体；箭头只在有实验证据的因果上使用；抑制=⊣；
   区室封闭曲线；图例不遮通路；字号梯度），交付前做三步自查（每个箭头有证据/
   每个文字可回源/图例双向一致）；正/反例对照见 example 示例 4/5。

## 限制（已知边界）

- 渲染器只做确定性盒式/区室带布局；需要分子卡通、器官形状等自由版式时由模型
  直写 SVG（render.py 仅备选）。
- 容器无 SVG→PNG/PDF 转换器时只交付 SVG（如实记 limits）。
- 材料缺失/歧义处不补造，图上标「?」+ uncertainty。
- 增益双跑的 baseline_run 是本包定义的「不做证据登记」路径模拟（源材料中未
  被登记/回证的实体候选词与数值 = 不可核对项），非平台白板；平台白板由组织方
  提供。
