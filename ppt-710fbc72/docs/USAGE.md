# USAGE — slide-adapt 完整调用流程

## 依赖

Python 3.8+、python-pptx（有则走 adapt_deck 完整构建，缺失**立即**走
`scripts/pptx_minimal.py` 纯 stdlib 兜底；评测沙箱无 pip，**禁止 pip install**）；
可选 PyMuPDF（图裁切）、
poppler-utils（pdftotext/pdftoppm）、LibreOffice/PowerPoint（导出预览）。
案例容器按题目 resources 提供 scientific-python、pdf-text-tool、
pdf-render-tool、office-renderer、font-discovery。脚本位于
`/skills/weekly-skill/scripts/`（提交包内同路径 `scripts/`）。

## 一次完整适配（单案例，全部命令）

```bash
C=/app/work/<case_id>; O=/app/output/<case_id>
mkdir -p $C/sources $O

# 0) 材料提取
python3 /skills/weekly-skill/scripts/pdf_extract.py <论文.pdf> --out $C/sources
# 1) 模板 + 起始 deck 基线（构建前记录）
python3 /skills/weekly-skill/scripts/template_inspect.py <模板.pptx> \
    --out $C/template_report.json
python3 /skills/weekly-skill/scripts/template_inspect.py <起始deck.pptx> \
    --out $C/startdeck_report.json          # 仅当案例给了起始 deck
# 2) 内容 IR（Agent 按 docs/SCHEMA.md 产出，1 次模型调用）
#    写入 $C/ir.json
# 3) 页级规划（确定性脚本）
python3 /skills/weekly-skill/scripts/plan_deck.py \
    --ir $C/ir.json --config $C/config.json --out $C/plan.json --md $C/plan.md
# 4) 适配生成（输出从模板打开 → 继承真实发生）
python3 /skills/weekly-skill/scripts/adapt_deck.py \
    --plan $C/plan.json --template <模板.pptx> --start-deck <起始deck.pptx> \
    --images $C/sources --font auto --out $O/deck.pptx \
    --report $C/adapt_report.json
# 5) 逐页批量一致性审计 + 机检三元组 + 基线对照
python3 /skills/weekly-skill/scripts/audit_deck.py \
    --deck $O/deck.pptx --template <模板.pptx> \
    --template-report $C/template_report.json --adapt-report $C/adapt_report.json \
    --plan $C/plan.json --out $C/audit_report.json
python3 /skills/weekly-skill/scripts/fit_audit.py \
    --deck $O/deck.pptx --template <模板.pptx> \
    --template-report $C/template_report.json --adapt-report $C/adapt_report.json \
    --plan $C/plan.json --audit-report $C/audit_report.json \
    --baseline-report $C/startdeck_report.json --out $C/fit_audit.json
python3 /skills/weekly-skill/scripts/gain_evidence.py \
    --deck $O/deck.pptx --baseline-report $C/startdeck_report.json \
    --audit-report $C/audit_report.json --fit-audit $C/fit_audit.json \
    --verify-report $C/verify_report.json --out $C/registry_evidence.json
# 6) 导出 PDF/PNG 预览
python3 /skills/weekly-skill/scripts/render_preview.py $O/deck.pptx --out-dir $O/preview
# 7) 独立自检 + 结果汇总（脚本退出码全部恒 0，fail 冒泡进 status）
python3 /skills/weekly-skill/scripts/verify.py \
    --ir $C/ir.json --plan $C/plan.json --deck $O/deck.pptx --sources $C/sources \
    --artifacts $O/preview --template-report $C/template_report.json \
    --adapt-report $C/adapt_report.json --audit-report $C/audit_report.json \
    --fit-audit $C/fit_audit.json --gain-evidence $C/registry_evidence.json \
    --contract /input/case.json --report $C/verify_report.json
python3 /skills/weekly-skill/scripts/compose_result.py \
    --case /input/case.json --ir $C/ir.json --plan $C/plan.json \
    --verify $C/verify_report.json --render-report $O/preview/render_report.json \
    --deck $O/deck.pptx --adapt-report $C/adapt_report.json \
    --audit-report $C/audit_report.json --fit-audit $C/fit_audit.json \
    --gain-evidence $C/registry_evidence.json \
    --template-report $C/template_report.json \
    --change-log $C/change_log.md --sources-dir $C/sources \
    --evidence-map-out $O/evidence_map.json --out /app/output/result.json
```

## 三种输入形态

1. **模板 + 论文**：`--template` 给定、无 `--start-deck`；内容全部来自材料
   IR/plan。
2. **模板 + 论文 + 起始 deck**（本任务固定案例形态）：起始 deck 内容/图片
   是迁移来源；plan 中用 `deckfig-<起始页>-<序号>` 引用旧图，脚本自动导出
   并等比重放；`--start-deck` 传入即可。
3. **仅起始 deck 无模板**：以起始 deck 自身为 `--template`（其母版/版式即
   目标版式），内容在版式内改写；审计照常。

## 关键规则提醒

- 输出 PPTX **从模板文件打开生成**：模板文件本身绝不修改；母版/版式/主题
  全部继承自模板，构建后由 audit_deck.py + verify.py 双向校验。
- 字号阶梯 title 24 / body 16 / caption 10（硬下限 18/14/10）；装不下 →
  截断并记 adapt_report.overflows（含 at_pt），**不静默缩字号**。
- 图等比适配：contain（默认）或 cover（plan 显式指定），放置框与真实像素
  纵横比偏差 ≤2%，裁剪比例记录在案；旧稿拉变形的图按真实纵横比纠正。
- 批量一致性：audit_deck.py 审计**每一页**（all_pages_audited），页脚写入
  版式 FOOTER 占位符、页码继承版式 SLIDE_NUMBER 占位符。
- 机检三元组：fit_audit.py 逐页产出 {item, template_value, applied, match}
  （template_value 抄模板探查报告、applied 读真实 pptx）+ 闸门四态。
- 状态诚实：verify 全过 + PDF/PNG 齐全 + 无 unbacked 数字 + fit 全 match =
  success；缺预览/任一 FAIL/有 unbacked = partial + limits；核心无法完成 =
  failed；模板/材料缺失无法开始 = blocked。
- 零依赖交付链：python-pptx 缺失 → **立即**走 pptx_minimal.py（纯 stdlib
  可编辑 pptx，不 import pptx、不 pip install——评测沙箱无 pip）→ 手写 HTML
  → 纯文本纲要；一切失败也必交 result.json。
- 执行协议：result.json 骨架先行+增量写盘；P0 主路径收敛令（骨架→主字段→
  可解析即达可交付态→校验器→增益层仅剩 ≥40% 预算才跑，预算告急即定稿写
  limits）；预算熔断 48 请求/700 秒；
  **所有脚本退出码恒 0**（失败只进报告与 status）。

## 边界与限制

- 不负责论文精读结论生产、科研绘图美化、学术写作润色。
- 无 LibreOffice/PowerPoint 的机器只交付可编辑 pptx（render_report 如实
  记录），预览缺失时 result.json 状态为 partial 并在 limits 说明。
- 图裁切依赖 PyMuPDF；缺失时图以「讲时指材料原文」占位处理。
- 复用本 Skill：换模板/材料重跑整链即可，同一输入必得同一版式。
