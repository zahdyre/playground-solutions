# example — slide-adapt 最小调用示例（示例，非正式案例答案）

本目录的 `example_paper.md` 是**合成科研材料（虚构内容）**，`example_case.json`
/`example_config.json`/`example_ir.json` 是配套的最小接口示例。它们只用于说明
「模板+起始 deck+材料 → 适配后 deck + 证据映射 + 导出件」的完整调用流程，
**不冒充任何正式案例的答案**。

## 可复现命令（容器内 /skills/weekly-skill，本地用 scripts/ 同路径）

```bash
cd /app
# 0) 生成示例输入（运行时产物，二进制不进提交包）
python3 /skills/weekly-skill/example/make_example_inputs.py --out-dir /app/work/demo/example_gen
# 1) 材料提取
python3 /skills/weekly-skill/scripts/pdf_extract.py /skills/weekly-skill/example/example_paper.md \
    --out /app/work/demo/sources
# 2) 模板 + 起始 deck 基线
python3 /skills/weekly-skill/scripts/template_inspect.py /app/work/demo/example_gen/target_template.pptx \
    --out /app/work/demo/template_report.json
python3 /skills/weekly-skill/scripts/template_inspect.py /app/work/demo/example_gen/start_deck_demo.pptx \
    --out /app/work/demo/startdeck_report.json
# 3) 示例图片就位（合成数据图）
mkdir -p /app/work/demo/sources/figures
cp /app/work/demo/example_gen/figures/fig1.png /app/work/demo/example_gen/figures/fig2.png /app/work/demo/sources/figures/
# 4) 规划
python3 /skills/weekly-skill/scripts/plan_deck.py \
    --ir /skills/weekly-skill/example/example_ir.json \
    --config /skills/weekly-skill/example/example_config.json \
    --out /app/work/demo/plan.json --md /app/work/demo/plan.md
# 5) 适配生成（输出从模板打开；起始 deck 图片导出并等比重放）
python3 /skills/weekly-skill/scripts/adapt_deck.py --plan /app/work/demo/plan.json \
    --template /app/work/demo/example_gen/target_template.pptx \
    --start-deck /app/work/demo/example_gen/start_deck_demo.pptx \
    --images /app/work/demo/sources --font auto \
    --footer-text "合成示例 · 示例，非正式案例答案" \
    --out /app/output/demo/deck.pptx --report /app/work/demo/adapt_report.json
# 6) 逐页批量一致性审计 + 机检三元组 + 基线对照
python3 /skills/weekly-skill/scripts/audit_deck.py \
    --deck /app/output/demo/deck.pptx --template /app/work/demo/example_gen/target_template.pptx \
    --template-report /app/work/demo/template_report.json \
    --adapt-report /app/work/demo/adapt_report.json \
    --plan /app/work/demo/plan.json --out /app/work/demo/audit_report.json
python3 /skills/weekly-skill/scripts/fit_audit.py \
    --deck /app/output/demo/deck.pptx --template /app/work/demo/example_gen/target_template.pptx \
    --template-report /app/work/demo/template_report.json \
    --adapt-report /app/work/demo/adapt_report.json \
    --plan /app/work/demo/plan.json --audit-report /app/work/demo/audit_report.json \
    --baseline-report /app/work/demo/startdeck_report.json \
    --out /app/work/demo/fit_audit.json
python3 /skills/weekly-skill/scripts/gain_evidence.py \
    --deck /app/output/demo/deck.pptx \
    --baseline-report /app/work/demo/startdeck_report.json \
    --audit-report /app/work/demo/audit_report.json \
    --fit-audit /app/work/demo/fit_audit.json \
    --verify-report /app/work/demo/verify_report.json \
    --out /app/work/demo/registry_evidence.json
# 7) 导出预览
python3 /skills/weekly-skill/scripts/render_preview.py /app/output/demo/deck.pptx \
    --out-dir /app/output/demo/preview
# 8) 自检 + 结果（verify 退出码恒 0，fail 冒泡进 result.json status）
python3 /skills/weekly-skill/scripts/verify.py \
    --ir /skills/weekly-skill/example/example_ir.json --plan /app/work/demo/plan.json \
    --deck /app/output/demo/deck.pptx --sources /app/work/demo/sources \
    --artifacts /app/output/demo/preview \
    --template-report /app/work/demo/template_report.json \
    --adapt-report /app/work/demo/adapt_report.json \
    --audit-report /app/work/demo/audit_report.json \
    --fit-audit /app/work/demo/fit_audit.json \
    --gain-evidence /app/work/demo/registry_evidence.json \
    --contract /skills/weekly-skill/example/example_case.json \
    --report /app/work/demo/verify_report.json
python3 /skills/weekly-skill/scripts/compose_result.py \
    --case /skills/weekly-skill/example/example_case.json \
    --ir /skills/weekly-skill/example/example_ir.json --plan /app/work/demo/plan.json \
    --verify /app/work/demo/verify_report.json \
    --render-report /app/output/demo/preview/render_report.json \
    --deck /app/output/demo/deck.pptx \
    --adapt-report /app/work/demo/adapt_report.json \
    --audit-report /app/work/demo/audit_report.json \
    --fit-audit /app/work/demo/fit_audit.json \
    --gain-evidence /app/work/demo/registry_evidence.json \
    --template-report /app/work/demo/template_report.json \
    --sources-dir /app/work/demo/sources \
    --evidence-map-out /app/output/demo/evidence_map.json \
    --out /app/output/result.json
```

## 期望的可核对结果

- `template_report.json`：模板母版/版式/占位符/主题 sha256 基线。
- `startdeck_report.json`：旧稿第 4 页图片 `distorted=true`
  （box_aspect=2.0 ≠ 真实纵横比 1.667）——被拉伸的旧图。
- `adapt_report.json`：逐页版式/占位符/字号/图适配参数（含旧图纠正）与截断。
- `audit_report.json`：`all_pages_audited=true`，每一页都有审计行，无 fail。
- `fit_audit.json`：逐页机检三元组 {item, template_value, applied, match} +
  闸门四态 gates + 整册一致性对账 summary（fit_match_rate）。
- `registry_evidence.json`：基线（起始 deck：distorted 旧图、无逐页审计）
  vs Skill 产出（0 变形图、all_pages_audited、版式全部来自模板）的机器对照。
- `verify_report.json`：引用逐字溯源 + **数字逐字回证**（numeric_unbacked
  为空）+ 机检/增益证据齐备性检查；**退出码恒 0**。
- `deck.pptx`：从目标模板生成（母版/版式/主题继承自模板），可打开可编辑；
  fig1/fig2 按真实纵横比 contain 放入版心；旧稿被拉伸的图片由脚本自动导出
  为 `deckfig-4-0.png`（`deck_pictures_migrated`），plan 中以该 id 引用时即按
  真实纵横比重放纠正，本示例将其记录进 tradeoffs 备问。
- `evidence_map.json` + `result.json`：每页证据引用（quote+source_loc）、
  coverage 六要素、output_contract 字段镜像，并**全量内嵌** template_rule_map
  （逐页四元组）/slides（逐页证据+备注+图）/machine_checks/consistency_check/
  fit_audit/numeric_unbacked/registry_evidence/gates；status 由自检决定。
