# paper2slides — 使用说明（USAGE）

## 一句话

论文 PDF（+模板/起始演示文稿 + 听众/时长/页数约束）→ 内容 IR → 确定性页级
规划 → 可编辑 PPTX（沿用模板母版与版式，或原位改写既有演示文稿）→ PDF/PNG
预览 → 独立自检 → result.json（含全部 output_contract 字段）。

## 完整调用流程（容器内，路径按 runtime contract）

```bash
SK=/skills/weekly-skill
python3 $SK/scripts/pdf_extract.py      <论文pdf> --out /app/work/<case_id>/sources
python3 $SK/scripts/template_inspect.py <模板.pptx|起始deck.pptx> \
    --out /app/work/<case_id>/template_report.json
# 第 1 次模型调用：按 docs/SCHEMA.md 写 /app/work/<case_id>/ir.json
#   （逐字引用+source_loc；图/表题注+kind；uncertainty 逐条）
# 写 /app/work/<case_id>/config.json（听众/时长/max_slides 来自 case.json）
python3 $SK/scripts/plan_deck.py --ir /app/work/<case_id>/ir.json \
    --config /app/work/<case_id>/config.json \
    --out /app/work/<case_id>/plan.json --md /app/work/<case_id>/plan.md
# 读 plan.md 复核（第 2 次模型调用），不合理就改 config/IR 重跑并记 change_log
python3 $SK/scripts/build_pptx.py --plan /app/work/<case_id>/plan.json \
    [--template <模板> | --start-deck <起始deck>] \
    --images /app/work/<case_id>/sources --font auto \
    --out /app/output/<case_id>/deck.pptx \
    --report /app/work/<case_id>/build_report.json
python3 $SK/scripts/render_preview.py /app/output/<case_id>/deck.pptx \
    --out-dir /app/output/<case_id>/preview
python3 $SK/scripts/verify.py --ir ir.json --plan plan.json --deck deck.pptx \
    --sources /app/work/<case_id>/sources --artifacts /app/output/<case_id>/preview \
    --template-report template_report.json --build-report build_report.json \
    --contract /input/case.json --report /app/work/<case_id>/verify_report.json
# 有 FAIL：修 IR/plan/config 重跑（≤2 轮，每轮记 change_log.md）；修不动按真实状态交付
python3 $SK/scripts/compose_result.py --case /input/case.json --ir ir.json \
    --plan plan.json --verify verify_report.json \
    --render-report /app/output/<case_id>/preview/render_report.json \
    --deck /app/output/<case_id>/deck.pptx --build-report build_report.json \
    --template-report template_report.json --change-log change_log.md \
    --sources-dir /app/work/<case_id>/sources \
    --evidence-map-out /app/output/<case_id>/evidence_map.json \
    --out /app/output/result.json
# 第 3 次模型调用：复核 result.json——output_contract 字段全部有值；
#   contract_unresolved 字段按实际结果填写或写明 missing_information 原因
# 根目录放带 <case_id>_ 前缀的主交付副本（deck.pptx 等）
```

## 两种生成模式

- **模板模式**（案例给了模板 .pptx）：`--template`。只使用模板已有的母版/版式
  新建页面，不新建母版、不改主题；标题/正文/图片写进模板占位符；页脚、配色、
  字体继承模板。模板文件本身绝不修改。
- **起始演示文稿模式**（案例给了需要改写的 deck）：`--start-deck`。原位改写：
  保留每页版式与非文本形状（图、Logo、装饰），只重写标题/正文/备注；页数不足
  用模板版式补页、超出则删除末尾页；改写前基线记入 build_report。

## 输入 / 输出

- 输入：`/input/case.json`（case_id、任务、材料路径、听众/时长/页数、模板或
  起始 deck、output_contract）与 `/input/task.md`；材料按 case.json 路径读取。
- 工作区：`/app/work/<case_id>/`（提取文本、页图、图裁切、IR、config、plan、
  报告、change_log）。
- 输出：`/app/output/` 根（result.json + 带 case_id 前缀的主文件副本）与
  `/app/output/<case_id>/`（deck.pptx、preview/（deck.pdf + page-*.png +
  render_report.json）、evidence_map.json、plan.json、ir.json、verify_report、
  change_log.md）。
- 多案例：每个案例一份 result.json（根文件带 case 汇总或按题面 output_contract
  要求组织）。

## 依赖与来源

- 运行依赖：Python 3.8+、python-pptx（`python3 -m pip install python-pptx`）；
  可选：PyMuPDF（图区域裁切）、poppler-utils（pdftotext/pdftoppm）、LibreOffice
  soffice（预览导出）。缺失时各脚本如实降级并记录，绝不伪造产物。
- 案例容器按题目 resources 提供 scientific-python、pdf-text-tool、
  pdf-render-tool、office-renderer、font-discovery。

## 边界与维护

- 只做「论文/材料 → 可讲页面」的结构重写与交付；不做论文精读结论的生产、科研
  绘图美化与学术写作润色。
- 每个数字、单位、方法名、结论表述必须能在材料原文找到；找不到就写
  uncertainty，不得补造。
- 修改脚本后必须：跑 example/README.md 的全链路 → 自检 0 fail → 提交包校验
  （UTF-8、≤50 文件、≤500KB/个、≤2MB 总、无符号链接、无二进制文档）。
