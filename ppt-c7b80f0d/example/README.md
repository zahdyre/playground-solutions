# 示例（示例，非正式案例答案）

本目录只演示 `plan.json` / `result.json` 的完整字段与调用链，**不是**任何固定案例的答案，也不得当作正式结果提交。材料《低温等离子体种子处理对番茄幼苗耐盐性的影响》是**虚构示例**，数据、结论与图表编号均不对应真实论文。

## 文件

| 文件 | 说明 |
|---|---|
| `example_case.json` | 示例契约：`output_contract` 8 个键 + 虚构材料 `example_paper.md` |
| `example_paper.md` | 虚构论文（摘要/方法/结果/讨论/局限/图表题注），用于逐字 quote |
| `example_plan.json` | 10 页学术汇报计划：每页 role/layout/title/claim/bullets/notes/evidence；含图 1/2/3 的题注引用 |
| `example_result.json` | 用本目录 plan 在 16:9 模板上真跑出来的 result：10 页、18 条 quote、32 个数字、12/12 verify、10/10 渲染；**仅把绝对路径归一化为运行时布局**，数字与校验结果未改 |

## 本地复跑

需要任意一个 16:9 模板（示例使用 `deckkit/fixtures/template.pptx`，1 master / 3 layouts / ea 微软雅黑）：

```bash
S=scripts
python3 $S/result.py init --case example/example_case.json --out /tmp/result.json
python3 $S/result.py inspect --pptx /path/to/template.pptx --out /tmp/template.json --blank /tmp/blank.pptx
python3 $S/result.py lint --plan example/example_plan.json --inspect /tmp/template.json \
    --source example/example_paper.md
python3 $S/result.py build --template /path/to/template.pptx --plan example/example_plan.json \
    -o /tmp/deck.pptx --report /tmp/build.json
python3 $S/result.py render --pptx /tmp/deck.pptx --out-dir /tmp/preview --out /tmp/render.json
python3 $S/result.py finalize --case example/example_case.json --plan example/example_plan.json \
    --deck /tmp/deck.pptx --template /path/to/template.pptx --build /tmp/build.json \
    --render /tmp/render.json --inspect /tmp/template.json --lint /tmp/lint.json \
    --source example/example_paper.md --out /tmp/result.json
```

没有模板时：`python3 scripts/make_blank.py --out /tmp/blank.pptx`，第 2/4/6 步的模板参数换成 `/tmp/blank.pptx`，`template_fit.source` 会是 `generated_blank`。

## 这次示例的真跑数字

| 项 | 值 |
|---|---|
| 页数 | 10 |
| 内容页/总页 | 9 / 10（标题页无 evidence） |
| quote 逐字回证 | 18 / 18 |
| 页面数字回证 | 32 / 32 |
| plan 闸门 | pass（0 error / 0 warning） |
| deck verify | pass，12/12 checks，40/40 plan 子检查 |
| 模板保留 | 1 master + 3 layouts + 2 themes，6 个 part sha256 不变 |
| 渲染 | PowerPoint COM，PDF 10 页，PNG 10 张 |
| result.status | `complete` |

## 关于图片

提交包只收文本，**不包含** `.png/.jpg/.pptx/.pdf` 等二进制，所以 `example_plan.json` 不写 `image` 字段；图片嵌入能力在验证跑中用 `deckkit/fixtures/img/chart.png` 单独验证（2 页带图、10 页、PDF 10 页、PNG 10 张，详见根 `README.md` 的"验证证据"）。复跑时如需图片，在对应页加 `"image": "path/to/figure.png"` 与 `"image_box": [7.1, 4.35, 5.5, 2.2]`。

## 不要照抄

- 示例的 quote 只对 `example_paper.md` 成立；正式案例必须从实际论文重新提取。
- 示例的页序只适合这篇虚构材料；正式案例按论文贡献重排。
- 示例的 `example_result.json` 是字段样例，不是任何固定案例的白板或金标准。
