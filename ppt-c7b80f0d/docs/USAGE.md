# paper2slides — 使用说明（USAGE）

## 一句话

论文 PDF（+模板/起始演示文稿 + 听众/时长/页数约束）→ 内容 IR → 确定性页级
规划 → **构建前 PLAN 闸门**（quote 逐字回证 + 数字回证 + 证据覆盖，fail 必修）
→ 可编辑 PPTX（模板主题真实继承 / 原位改写既有演示文稿）→ PDF/PNG 预览 →
构建后校验（机检三元组 template_fit）→ result.json（slides 全量内嵌 + gates +
registry_evidence + degrade_chain）。

**零依赖交付链**：脚本不可用时按 SKILL.md 第 1 节逐级降级（pptx_minimal.py
纯 stdlib → HTML → 纯文本提纲），任何情况 result.json 骨架先行、增量写盘、必交付。

## 完整调用流程（容器内，路径按 runtime contract）

```bash
SK=/skills/weekly-skill; W=/app/work/<case_id>; O=/app/output/<case_id>
# 0) 首个响应内：读 /input/case.json 抄 output_contract 全字段 + case_id；
#    立即写 /app/output/result.json 骨架（全字段 null，status:in_progress），
#    此后每步回填（字段只增不减）。
python3 $SK/scripts/pdf_extract.py      <论文pdf> --out $W/sources
python3 $SK/scripts/template_inspect.py <模板.pptx|起始deck.pptx> --out $W/template_report.json
# 第 1 次模型调用：按 docs/SCHEMA.md 写 $W/ir.json（逐字 quote+source_loc；
#   图/表题注+kind；uncertainty 逐条）；写 $W/config.json（听众/时长/max_slides）
python3 $SK/scripts/plan_deck.py --ir $W/ir.json --config $W/config.json \
    --out $W/plan.json --md $W/plan.md
# 读 plan.md 复核（第 2 次模型调用），不合理就改 config/IR 重跑并记 change_log
python3 $SK/scripts/verify.py PLAN $W/plan.json --paper $W/sources --out $W/gate_report.json
# → verdict 必须 pass（quote_gate/coverage_gate 均 enforced、numeric_unbacked 为空或已登 uncertainty）；
#   fail 就修页面/补 quote 重跑闸门；闸门退出码恒 0
python3 $SK/scripts/build_pptx.py --plan $W/plan.json \
    [--template <模板> | --start-deck <起始deck>] --images $W/sources --font auto \
    --out $O/deck.pptx --report $W/build_report.json
python3 $SK/scripts/render_preview.py $O/deck.pptx --out-dir $O/preview
python3 $SK/scripts/verify.py $O/deck.pptx $W/plan.json --paper $W/sources \
    --ir $W/ir.json --sources $W/sources --artifacts $O/preview \
    --contract /input/case.json --template-report $W/template_report.json \
    --build-report $W/build_report.json --out $W/verify_report.json
# 有 FAIL：修 IR/plan/config 重跑（≤2 轮，每轮记 change_log.md）；修不动按真实状态交付
python3 $SK/scripts/compose_result.py --case /input/case.json --ir $W/ir.json \
    --plan $W/plan.json --verify $W/verify_report.json --gate-report $W/gate_report.json \
    --paper $W/sources --render-report $O/preview/render_report.json \
    --deck $O/deck.pptx --build-report $W/build_report.json \
    --template-report $W/template_report.json --change-log $W/change_log.md \
    --sources-dir $W/sources --evidence-map-out $O/evidence_map.json \
    --out /app/output/result.json
# registry_evidence（基线 vs Skill 双跑）由 compose 内嵌；也可独立复跑：
python3 $SK/scripts/gain_evidence.py --result /app/output/result.json --paper $W/sources --baseline
python3 $SK/scripts/gain_evidence.py --result /app/output/result.json --paper $W/sources --write
# 第 3 次模型调用：复核 result.json——output_contract 字段全部有值；
#   contract_unresolved 字段按实际结果填写或写明 missing_information 原因
# 根目录放带 <case_id>_ 前缀的主交付副本（deck.pptx 等）
```

## 两种生成模式

- **模板模式**（案例给了模板 .pptx）：`--template`。只使用模板已有的母版/版式
  新建页面，不新建母版、不改主题；标题/正文/图片写进模板占位符；页脚、配色、
  字体继承模板。模板文件本身绝不修改。主题含 ea 字体 → `font_mode=theme_inherit`
  （全册不写显式字体/颜色）；否则 `cjk_explicit`（探测实存 CJK 字体，latin+ea
  双写）。
- **起始演示文稿模式**（案例给了需要改写的 deck）：`--start-deck`。原位改写：
  保留每页版式与非文本形状（图、Logo、装饰），只重写标题/正文/备注；页数不足
  用模板版式补页、超出则删除末尾页；改写前基线记入 build_report。

## 输入 / 输出

- 输入：`/input/case.json`（case_id、任务、材料路径、听众/时长/页数、模板或
  起始 deck、output_contract）与 `/input/task.md`；材料按 case.json 路径读取。
- 工作区：`/app/work/<case_id>/`（提取文本、页图、图裁切、IR、config、plan、
  gate_report、build_report、verify_report、change_log）。
- 输出：`/app/output/` 根（result.json + 带 case_id 前缀的主文件副本）与
  `/app/output/<case_id>/`（deck.pptx、preview/（deck.pdf + page-*.png +
  render_report.json）、evidence_map.json、plan.json、ir.json、verify_report、
  change_log.md）。
- result.json 主产物全量内嵌：`deliverable.slides`（每页 no/section/role/
  title/claim/bullets/figures/notes/evidence，机器生成 slides_embed，评审不开
  附件即可逐页核对）；`gates`（quote_gate/coverage_gate 四态 + numeric_unbacked
  + 闸门 verdict）、`template_fit`（{item, template_value, applied, match} 三元组
  整份内嵌）、`registry_evidence`、`degrade_chain`、coverage 六要素镜像、answer
  块。
- 多案例：每个案例一份 result.json（根文件带 case 汇总或按题面 output_contract
  要求组织）。

## 依赖与来源

- 运行依赖：Python 3.8+、python-pptx（有则走 L1 完整构建，缺失**立即**走
  `scripts/pptx_minimal.py` 纯 stdlib 兜底；评测沙箱无 pip，**禁止 pip install**）；
  可选：PyMuPDF（图区域裁切）、poppler-utils（pdftotext/pdftoppm）、LibreOffice
  soffice（预览导出）。缺失时各脚本如实降级并记录（template_inspect 在无
  python-pptx 时仍用标准库取主题字体/配色/哈希），绝不伪造产物。
- 脚本全部缺失/崩溃时：SKILL.md 第 1 节零依赖链（pptx_minimal.py → HTML → 提纲），
  result.json 永远交付。
- 案例容器按题目 resources 提供 scientific-python、pdf-text-tool、
  pdf-render-tool、office-renderer、font-discovery。

## 边界与维护

- 只做「论文/材料 → 可讲页面」的结构重写与交付；不做论文精读结论的生产、科研
  绘图美化与学术写作润色。
- 每个数字、单位、方法名、结论表述必须能在材料原文找到；找不到就写
  uncertainty，不得补造。
- 修改脚本后必须：跑 example/README.md 的全链路 → 自检 0 fail → 提交包校验
  （UTF-8、≤50 文件、≤500KB/个、≤2MB 总、无符号链接、无二进制文档）。
