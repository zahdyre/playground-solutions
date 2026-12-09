# 使用与方法说明（USAGE）

## 适用场景

输入为科研材料（论文 PDF、数据文件 CSV/XLSX/TXT、生物来源原图）+ 任务说明，
要求产出**生物机制图/通路图/数据图表**或对既有图稿做**来源保留式编辑**，并交付
「可编辑源文件 + 导出件 + 溯源记录」。**不适用**：数值统计与分析结论、实验方案
设计、论文写作与版式美化。

## 调用方式（Agent 视角，模型直出优先）

每个案例两条路径等价，脚本一律是可选项：

- **路径 A（默认，模型直出）**：模型直接写 IR JSON → 直接写/改分层 SVG → 手工
  按 Validation 八项核对 → 写 result.json。任何脚本调用失败都不要停。
- **路径 B（脚本加速器）**：`scripts/render.py`（IR→SVG/PNG/PDF）、
  `scripts/verify.py`（独立自检）、`scripts/pdf_extract.py`（PDF 提取）。全部
  Python 3 标准库，容器中位于 `/skills/weekly-skill/scripts/`。

```bash
# 0. 读输入（可选加速器）
python3 scripts/pdf_extract.py --pdf 材料.pdf --out-dir /app/work/<case_id>/ --pages
# 失败降级：pdftotext -layout 材料.pdf out.txt；纯扫描件再 pdftoppm + OCR

# 1. 模型直写 IR（1 次模型调用）
#    /app/work/<case_id>/ir.json（按 docs/SCHEMA.md）

# 2. 出图（可选加速器，失败绝不阻塞）
python3 scripts/render.py --ir /app/work/<case_id>/ir.json \
  --out-dir /app/output/<case_id>/ --title "<图题>" --font auto
# 产出 diagram.svg（分层+<metadata> 内嵌 IR）+ diagram.png + diagram.pdf
# + render_report.json（记录转换链 cairosvg→chromium→inkscape→rsvg-convert
#   →libreoffice→matplotlib 兜底）

# 3. 自检（可选加速器，与生成器相互独立）
python3 scripts/verify.py --ir /app/work/<case_id>/ir.json \
  --sources <材料目录> --artifacts /app/output/<case_id>/
# 产出 verify_report.json/.md，任一 FAIL 修 IR/图稿后重跑 ≤2 轮

# 4. 汇总（模型直写）
#    /app/output/result.json
```

## 降级链（脚本失败时的替代路径，写入 SKILL.md 硬规则）

| 步骤 | 脚本失败 → 替代 |
|---|---|
| PDF 提取 | pdftotext → `python3 -c "import fitz..."` → pdftoppm 转页图 + OCR |
| 渲染 SVG | render.py 失败或不适配（重绘保布局/非盒式版式）→ **模型直接写 diagram.svg**（分层组与 metadata 约定见 docs/SCHEMA.md） |
| PNG/PDF 导出 | cairosvg→chromium→inkscape→rsvg-convert→libreoffice→matplotlib 兜底 → 全失败只交 SVG 并在 limits 说明「容器无 SVG→PNG/PDF 转换器」 |
| 自检 | verify.py 不可用 → 手工按 SKILL.md Validation 八项逐条核对，逐项 pass/fail 写进 result.json 的 verification |
| 中文/西文字体 | 自动发现 CJK 字体（fc-list/常见路径）；仍缺 → SVG 仍交付（font-family 含回退），记告警 |

## 输出约定

- 完整交付集：`/app/output/<case_id>/`（diagram.svg/png/pdf、ir.json、
  render_report.json、verify_report.json/.md、change_log.md）。
- 根：`/app/output/result.json`（含 case_id、status、outputs、coverage 六要素
  及根镜像、evidence、sources、uncertainty、change_records、verification、
  limits）+ 带 `<case_id>_` 前缀的主图副本。多案例时根 result.json 含 `cases`
  汇总。
- result.json 同时镜像题面「Skill 运行后的输出要求」三组：
  `editable_sources`（可编辑源文件及完成标准自评）、`exports`（目标格式/尺寸/
  分辨率/字体/色彩检查）、`provenance_records`（元素来源、版本、数据映射、
  人工确认）。
- 状态：status 由自检结果决定（success/partial/failed），自检不过就 partial/
  failed + limits，绝不伪装 success。

## 关键方法（与基线 Agent 的差别）

1. **命名归一**：基因斜体/蛋白正体/复合物/家族分 class，aliases 消歧，同名异义
   标 uncertain（基线 Agent 常把名词平铺成同质节点）。
2. **箭头语义映射**：调控动词 → 11 种带图元的 relation kind（激活/抑制/结合/
   修饰/募集/转运…），strength 编码证据强度；基线 Agent 常只有一种箭头。
3. **区室与方向**：区室带 + 拓扑排序布局（上游→下游），跨膜/入核按区室落位，
   反馈指回上游并用 verify.py R05 机械检查「去反馈后无环」。
4. **图例与数据编码**：渲染器自动生成与图面双向一致的图例；encodings 让每个
   编码数值带 value/unit/evidence/source_loc。
5. **可编辑源文件**：分层 SVG + `<metadata>` 内嵌完整 IR，同一 IR 复跑逐字节
   一致；导出链自动兜底。

## 限制（已知边界）

- 渲染器只做确定性盒式/区室带布局；需要分子卡通、器官形状等自由版式时由模型
  直写 SVG（render.py 仅备选）。
- 容器无 SVG→PNG/PDF 转换器时只交付 SVG（如实记 limits）。
- 材料缺失/歧义处不补造，图上标「?」+ uncertainty。
