# CHECKLIST — 交付前逐项自检（19 项机器检查 + 人工 8 条）

`deck.py audit` 固定 19 项检查：**每页 12 项 × N 页 + 册级 7 项**。本机示例 9 页 → 115 项，其中 101 项 `enforced` 且全部 `match=true`。
下表的「规范」列就是 `template_rule_map[].template_value` 的原文，可直接抄进交付说明。

## A. 页级 12 项（逐页）

| # | item | 模板规范（template_value） | 判定 |
|---|---|---|---|
| 1 | `layout_inheritance` | 版式 part 在模板中存在，且 slide 上每个 `p:ph` 的 (type, idx) 都能在版式里找到 | `unmatched` 为空 |
| 2 | `no_xfrm_override` | 占位符 `<p:spPr>` 不含 `<a:xfrm>`（几何完全继承） | `explicit_xfrm` 为空 |
| 3 | `font_ladder` | 标题 ≥ 正文 ≥ 标注，且都 ≥ 模板下限（由 layout/master `defRPr@sz` 推导） | `violations` 为空 |
| 4 | `text_fit` | 字数 × 字号 的预算能放进继承来的框（不溢出、不悄悄缩字号） | `overflow` 为空 |
| 5 | `image_aspect` | 显示纵横比与原始像素纵横比偏差 ≤ 2% | `max_deviation ≤ 0.02` |
| 6 | `footer` | 版式页脚占位符被带到 slide 上且有文字 | `on_slide && text` |
| 7 | `slide_number` | 版式页码占位符带活的 `slidenum` 域 | `fields` 含 `slidenum` |
| 8 | `caption_ref` | 每个图表题注的编号在正文中被引用 | `unreferenced` 为空 |
| 9 | `notes` | 备注页存在且非空 | `chars > 0` |
| 10 | `notes_not_repeat` | 正文中 ≥10 字的段落不得逐字出现在备注里 | `repeated` 为空 |
| 11 | `evidence_trace` | `evidence[].quote` 在来源语料中逐字存在；页面里的 ≥2 位数字（或 %）都要有引文支撑 | `verbatim == quotes` 且 `unbacked`、`missing_quotes` 为空 |
| 12 | `plan_layout` | deck 实际版式 = plan 声明版式 | `planned == applied` |

## B. 册级 7 项

| # | item | 规范 | 判定 |
|---|---|---|---|
| 13 | `deck.file` | 产物是能打开的 OPC 包 | 可枚举 part |
| 14 | `deck.template_parts` | 模板的 master / layout / theme part 逐字节不变（sha256） | 6/6 相同 |
| 15 | `deck.slide_count` | 页数 ≤ `max_slides`（并 ≥ 1） | `slides ≤ max_slides` |
| 16 | `deck.plan_pages` | plan 页数 = deck 页数 | 相等 |
| 17 | `deck.migration_coverage` | 起始 deck 每页都被某页 `migrated_from` 或写进 `tradeoffs`，且原标题逐字保留 | `missing`、`title_lost` 为空 |
| 18 | `deck.figure_refs` | 每个图号在正文有引用，且图片数与声明一致 | `unmatched` 为空 |
| 19 | `deck.notes_coverage` | 每页都有备注 | `without_notes` 为空 |

## C. 四态 gate（关键：没跑 ≠ 通过）

| gate | 何时 | match | 计入 matched |
|---|---|---|---|
| `enforced` | 输入齐备、检查真的执行了 | true/false | 是 |
| `skipped_not_provided` | 本页无图 / 未提供 source / 未提供起始 deck | null | 否 |
| `not_found` | 模板文件缺失、版式无页脚占位符、plan 页缺失 | null | 否 |
| `unreadable` | 坏 zip / 坏 XML / 坏 plan | null | 否 |

`verdict`：`fail`（有 failed 或 unreadable）/ `unknown`（模板未 enforced、enforced=0、或 plan/start/source 显式传入却 not_found/unreadable）/ `pass`（其余）。
**只有 `pass` 才允许 `status=complete`。**

## D. 人工 8 条（机器查不出，模型必须自己看）

1. **主张唯一**：每页 `claim` 一句话，正文是它的证据，不是素材堆叠。
2. **迁移无损**：起始 deck 的关键数据/结论都还在（或已在 tradeoffs 里写明为什么砍）。
3. **备注像人话**：读一遍备注，是否像讲给听众的话（为什么看这页、要多久、可能被问什么），而不是正文缩写。
4. **数字可回证**：页面上的每个数字都能在 `evidence_map` 找到逐字引文；没有来源的数字删掉或标注「示意」。
5. **图表不撒谎**：题注「示意图」只用于占位图；真实数据图不得写「示意」。
6. **版式节奏**：封面/目录/正文/收尾版式有变化，不连续 6 页同一版式（示例：Title Slide ×2、Title and Content ×6、Two Content ×1）。
7. **时间匹配**：页数 ÷ 时长 ≤ 1.5 页/分钟（示例 9 页 / 10 分钟）。
8. **PDF 目检**：打开 `preview/deck.pdf` 看有没有文字出框、图片拉伸、页脚压字。

## E. 交付前 30 秒命令

```bash
S=/skills/weekly-skill/scripts/deck.py
python3 $S verify --pptx /app/output/deck.pptx --plan /app/work/plan.json \
    --template /input/template.pptx --case /input/case.json | python3 -c \
  "import json,sys;d=json.load(sys.stdin);print(d['verdict'],d['summary']);print([c['item'] for c in d['checks'] if c['match'] is False])"
python3 -c "import json;d=json.load(open('/app/output/result.json'));print(d['status'],d['status_reason'],d['limits'],d['contract_unresolved'])"
ls -l /app/output /app/output/preview | head -20
```

通过标准：`verify.verdict=pass`、`result.status` ∈ {complete, partial}、`limits` 每条都有真实原因、`contract_unresolved` 为空（或已在 limits 说明）、`/app/output/deck.pptx` 与 `preview/deck.pdf` 都存在。

## F. 负例（本机实测，均为退出码 0 的诚实降级）

| 场景 | 命令 | 观测 |
|---|---|---|
| 模板不存在 | `build --template nope.pptx` | `ok=false, error=template_not_found`，不产出文件 |
| 同上 + 兜底 | `make_blank.py --out blank.pptx` → `build --template blank.pptx` | `ok=true, pages=9`（1 master + 3 layouts） |
| 模板不存在时审计 | `audit --template nope.pptx` | `verdict=unknown, ok=false`，`gates.template=not_found` |
| 起始 deck 不存在 | `audit --start-deck nope.pptx` | `verdict=unknown`，`deck.migration_coverage=not_found` |
| 版式名不存在 | `build --plan bad_layout.json` | `ok=false, error=layout_not_found` + `available[]` |
| 同上 + 兜底 | `--allow-layout-fallback` | `ok=true, pages=9`，`warnings=[layout_remapped]`；audit `plan_layout` fail → `partial` |
| plan 超页数 | `audit --max-slides 8` | `verdict=fail`，`deck.slide_count` fail → `partial` |
| 图片缺失 | `build --plan bad_image.json` | `ok=false, error=image_not_found` |
| 同上 + 兜底 | `--skip-missing-images` | `ok=true, pages=9`，`warnings=[image_missing]`；`verify.slide2_images` fail → `partial` |
| 无渲染器 | `DECKKIT_DISABLE_RENDERERS=1 render` | `status=no_renderer, ok=false`；整链 `complete` + `limits: render no_renderer` |
| deck 损坏 | `audit --pptx fake.pptx` | `verdict=fail`，`gates.deck=unreadable` |
| case 不存在 | `skeleton --case nope.json` | `ok=false, error=case_not_found` |
