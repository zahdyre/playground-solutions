# paper2slides 最小调用示例（示例，非正式案例答案）

本目录给出一组**合成输入**（示例论文、IR、听众配置、案例 JSON）与一个运行时
输入生成脚本，用于演示 Skill 的完整调用链。所有内容均为演示材料，**不是任何
正式测试案例的答案**；正式案例由平台运行，本包不提交预制答案。

## 0. 生成演示输入（运行时生成，不进入提交包）

```bash
python3 example/make_example_inputs.py --out-dir /tmp/ppt_example_gen
```

生成：`template_demo.pptx`（16:9 模板）、`start_deck_demo.pptx`（3 页起始
deck，含装饰矩形）、`figures/fig1.png`、`figures/fig2.png`（合成图，非真实
数据；matplotlib 缺失时自动跳过，走诚实占位路径）。

## 1. 材料提取与模板基线

```bash
GEN=/tmp/ppt_example_gen; OUT=/tmp/ppt_example_out; SK=.
python3 $SK/scripts/pdf_extract.py example/example_paper.md --out $OUT/sources
python3 $SK/scripts/template_inspect.py $GEN/template_demo.pptx --out $OUT/template_report.json
# → 主题 fonts/colors/hash + 版式占位符几何 + 母版基线
```

## 2. 页级规划（确定性脚本）

```bash
python3 $SK/scripts/plan_deck.py --ir example/example_ir.json \
    --config example/example_config.json --out $OUT/plan.json --md $OUT/plan.md
# → title→intro→method→results→limitation(主线)→conclusion→qa，≤10 页硬上限
```

## 3. 构建前 PLAN 闸门（fail 必须修完才准构建）

```bash
python3 $SK/scripts/verify.py PLAN $OUT/plan.json --paper $OUT/sources \
    --out $OUT/gate_report.json
# → verdict:pass, quote_gate:enforced, coverage_gate:enforced, numeric_unbacked:{}
# 负例自测：把 plan.json 任一 evidence quote 改成不存在的文字 → verdict:fail +
# quote_not_found_in_paper，退出码恒 0
```

## 4. 生成（两种模式都演示）

```bash
# 模板模式：只用模板已有母版/版式；主题继承（font_mode 记入报告）
python3 $SK/scripts/build_pptx.py --plan $OUT/plan.json \
    --template $GEN/template_demo.pptx --images $GEN/figures --font auto \
    --out $OUT/deck_template.pptx --report $OUT/build_report_template.json
# 起始 deck 原位改写：保留版式与非文本形状
python3 $SK/scripts/build_pptx.py --plan $OUT/plan.json \
    --start-deck $GEN/start_deck_demo.pptx --images $GEN/figures --font auto \
    --out $OUT/deck_edit.pptx --report $OUT/build_report_edit.json
```

## 5. 导出预览

```bash
python3 $SK/scripts/render_preview.py $OUT/deck_template.pptx --out-dir $OUT/preview
```

无 soffice/libreoffice/PowerPoint 时 render_report.json 如实记录「无转换器」，
result.json 相应给 partial 并写明 limits——**演示环境允许，正式案例容器提供
office-renderer**。

## 6. 构建后自检

```bash
python3 $SK/scripts/verify.py $OUT/deck_template.pptx $OUT/plan.json \
    --paper $OUT/sources --ir example/example_ir.json --sources $OUT/sources \
    --artifacts $OUT/preview --template-report $OUT/template_report.json \
    --build-report $OUT/build_report_template.json \
    --contract example/example_case.json --report $OUT/verify_report.json
# → verdict:pass、template_fit 三元组 match_all:true、slides_embed 机器生成
```

## 7. 汇总 result.json + 增益双跑

```bash
python3 $SK/scripts/compose_result.py --case example/example_case.json \
    --ir example/example_ir.json --plan $OUT/plan.json \
    --verify $OUT/verify_report.json --gate-report $OUT/gate_report.json \
    --paper $OUT/sources --render-report $OUT/preview/render_report.json \
    --deck $OUT/deck_template.pptx --build-report $OUT/build_report_template.json \
    --template-report $OUT/template_report.json --sources-dir $OUT/sources \
    --evidence-map-out $OUT/evidence_map.json --out $OUT/result.json
python3 $SK/scripts/gain_evidence.py --result $OUT/result.json --paper $OUT/sources --baseline
python3 $SK/scripts/gain_evidence.py --result $OUT/result.json --paper $OUT/sources --write
```

检查：`result.json` 中 case_id/status/deck/evidence_map/preview_pdf/slides/
coverage/uncertainty（output_contract 字段）全部有值或写明
missing_information；`deliverable.slides` 全量内嵌（每页 title/claim/bullets/
figures/notes/evidence）；gates 四态；registry_evidence 基线 vs Skill 双跑
（quote 逐字可回证率、数值有据率、相对基线人工核对削减量）；coverage 六要素
在 coverage 与结果根各一份；verify 0 fail。

## 零依赖降级链自测（示例）

```bash
# L1 失败模拟：把 SKILL.md 里内嵌的最小构建代码直抄成 min_build.py 运行
python3 min_build.py $OUT/plan.json $OUT/deck_l2.pptx $GEN/template_demo.pptx
# → 产出可打开、含备注的 pptx（L2 成立）；python-pptx 也缺失时按 SKILL.md
#   第 1 节写 deck.html（L3）或 deck_outline.txt（L4），result.json 始终交付。
```

## 期望的示意输出（示例）

- `plan.json`：10 页内（title→intro→method→results→limitation→conclusion→qa→
  backup），一页一主张；`plan.md` 含取舍记录与预期问答。
- `deck_template.pptx`：用模板版式生成，母版数不变；fig1/fig2 有图有图注；
  tab1 无图片 → 占位注明「讲时指材料原文」；每页有讲法型备注。
- `evidence_map.json`：逐页 quote + source_loc（页级金标准）。
- `gate_report.json`/`verify_report.json`：引用逐字溯源、数字回证、图绑定、
  页数、模板合规（主题哈希、font_mode 三元组）、导出件等逐项四态/三元组。
