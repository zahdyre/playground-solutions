# academic-slides-gen-edit 最小调用示例（示例，非正式案例答案）

本目录给出一组**合成输入**（示例论文、IR、规划、案例 JSON）与一个运行时输入
生成脚本，用于演示 Skill 的完整调用链（生成 + 编辑 + 版本）。所有内容均为
演示材料，**不是任何正式测试案例的答案**；正式案例由平台运行，本包不提交
预制答案。

## 0. 生成演示输入（运行时生成，不进入提交包）

```bash
python3 example/make_example_inputs.py --out-dir /tmp/ppt_example_gen
```

生成：`template_demo.pptx`（16:9 模板）、`start_deck_demo.pptx`（8 页旧骨架
起始 deck，含装饰矩形）、`figures/fig1.png`、`figures/fig2.png`（合成图，
非真实数据；matplotlib 缺失时自动跳过，走诚实占位路径）。

## 1. 材料提取与模板基线

```bash
GEN=/tmp/ppt_example_gen; OUT=/tmp/ppt_example_out; SK=.
mkdir -p $OUT/sources
cp example/example_paper.md $OUT/sources/
# 正式案例中：pdftotext -layout -enc UTF-8 <论文.pdf> $OUT/sources/<stem>.txt
# 模板/起始 deck 基线在 build_pptx.py 内部自动记录（source_baseline），无需单独脚本
```

## 2. 页级规划（模型直出，本示例给出示范文件）

`example/example_plan.json` 即模型按 SKILL.md 硬性规则 3-4 直出的规划
（8 页 + 1 备用页、12 分钟、组会、一页一主张 + role；每页 speak_seconds
（合计 690 秒 ≤ 720 秒）、tell 为本页 30 秒口语（what-to-say）、qa 3 条各带
30 秒应答骨架 direct/evidence_page/limit）。正式案例中由模型写
`/app/work/<case_id>/plan.json`，无规划脚本。

## 3. 生成 / 编辑（三种模式路径卡都演示）

```bash
# 编辑模式（模式 C）：起始 deck 原位改写，逐页 diff + 版本快照（本题核心场景）
python3 $SK/scripts/build_pptx.py --plan example/example_plan.json \
    --start-deck $GEN/start_deck_demo.pptx --images $GEN/figures --font auto \
    --version v2 --out $OUT/deck_edit.pptx --report $OUT/build_report_edit.json
# 生成模式（模式 B）：只用模板已有母版/版式
python3 $SK/scripts/build_pptx.py --plan example/example_plan.json \
    --template $GEN/template_demo.pptx --images $GEN/figures --font auto \
    --version v2 --out $OUT/deck_template.pptx --report $OUT/build_report_template.json
# 兜底模式（模式 A）：无模板无起始 deck，默认 16:9 建页
python3 $SK/scripts/build_pptx.py --plan example/example_plan.json \
    --images $GEN/figures --font auto \
    --out $OUT/deck_blank.pptx --report $OUT/build_report_blank.json
```

编辑模式的 build_report 应包含：`per_slide_diff`（每页 title_before/title_after/
text_before/text_after）、`untouched_slides`、`source_baseline`（母版/版式/
非文本形状/主题哈希）、`version_snapshot` 与 `versions/deck_v2.pptx`。

## 4. 导出预览

```bash
python3 $SK/scripts/render_preview.py $OUT/deck_edit.pptx --out-dir $OUT/preview
```

无 soffice/libreoffice/unoconv/office-renderer/PowerPoint 时 render_report.json
如实记录「无转换器」，result.json 相应给 partial 并写明 limits——**演示环境
允许，正式案例容器提供 office-renderer**。

## 5. 独立自检

```bash
python3 $SK/scripts/verify.py --ir example/example_ir.json \
    --plan example/example_plan.json --deck $OUT/deck_edit.pptx \
    --sources $OUT/sources --artifacts $OUT/preview \
    --build-report $OUT/build_report_edit.json \
    --contract example/example_case.json --report $OUT/verify_report.json
```

0 fail 即通过（warn 可接受并如实带进 result.json）。

## 6. 汇总 result.json（模型直出，本示例给出示范）

按 docs/SCHEMA.md 写 `/app/output/result.json`：case_id/status/mode/goal/
audience/narrative/slides/coverage 六要素（对象+根镜像）/evidence_map/sources/
uncertainty/change_records/verification/limits/outputs + output_contract 其余
字段。**编辑模式必须把改写页 before/after 逐页对照表（页号、改了什么、保留了
什么）写进 change_records 的 per_page**——主流程必产物，见
example/example_result.json 的 9 行对照表。正式案例中该文件由模型按自检
结果填写（success 只在 0 硬伤 fail + 预览齐全时写）。

## 期望的示意输出（示例）

- `plan.json`：8 页（title→problem→method→results×3→conclusion→qa）+ 1 备用
  页，一页一主张 + role，每页 speak_seconds（合计 690 秒 ≤ 12 分钟），tell
  为口语讲法，qa 带 30 秒应答骨架。
- `deck_edit.pptx`：8 页旧骨架全部原位改写；装饰矩形保留；fig1/fig2 有图有
  图注；每页有讲法型备注；`versions/deck_v2.pptx` 快照可回退。
- `build_report_edit.json`：8 条 rewrite diff + 1 条 add_slide + untouched
  列表 + source_baseline。
- `result.json`：change_records.per_page 9 行逐页对照表（页号/改了什么/
  保留了什么）。
- `verify_report.json`：硬伤项（页数超限/claim 无证据/结构 diff 异常）0
  fail；可降级项（转换器/字体）如实 warn——两类在报告里分节列出。
