# 数据格式（SCHEMA）

本文件定义 Skill 实际读写的两种 JSON：`plan.json`（模型写、引擎读）与 `result.json`（`result.py finalize` 写、评审读）。所有字段名区分大小写；未知字段会被 `deck.py build` 忽略，但 `result.py lint/finalize` 会读取其中约定的页级证据字段。

## 1. plan.json

### 1.1 顶层

```json
{
  "meta": {
    "title": "论文标题",
    "case_id": "案例 id（可省略，result.json 以 case.json 为准）",
    "audience": "听众",
    "duration_min": 15,
    "slide_limit": 12
  },
  "source": {"text_path": "paper.txt", "note": "来源说明"},
  "font": null,
  "slides": []
}
```

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `meta.title` | string | 否 | 汇报标题；deck 不读，result 记录 |
| `meta.slide_limit` | int | 否 | 页数上限；`lint` 用它检查 |
| `source.text_path` | string | 否 | 论文提取文本路径（相对 plan 目录或绝对）；`finalize` 用它做逐字回证 |
| `font` | string/null | 否 | 全册显式字体；**建议 null**，交给模板主题的 ea 字体 |
| `slides` | array | 是 | 页数组，顺序即页序 |

### 1.2 每页字段

| 字段 | 类型 | 引擎是否渲染 | 说明 |
|---|---|---|---|
| `role` | enum | 否 | `title/question/background/method/result/evidence/limitation/conclusion/qa`；`lint` 据此判断内容页是否必须有证据 |
| `layout` | string/int | 是 | **必须逐字等于 `template.json.summary.layout_names` 中的名字**，或 0 基索引；`body2` 需要两栏版式（如 Two Content） |
| `title` | string | 是 | 一页一主张；≤80 字符最好 |
| `claim` | string | 否 | 一句话说明本页要证明什么；`lint` 检查内容页必填 |
| `body` | string/array | 是 | 左栏/正文 bullets；数组每项一段；≤5 条 |
| `body2` | string/array | 是 | 右栏 bullets；仅两栏版式 |
| `caption` | string | 是 | 图/表题注；**在 Two Content 上会占用右栏 body 占位符**，若同页有图，把 `image_box` 放到右下方（如 `[7.1,4.35,5.5,2.2]`）避免压字 |
| `footer` | string | 是 | 页脚；需版式有 `ftr` 占位符 |
| `slide_number` | bool | 是 | 是否写页码域；需版式有 `sldNum` 占位符 |
| `notes` | string/array | 是（notesSlide） | 讲稿；40–800 字，不得整句复述标题/bullet |
| `image` | string | 是 | 单图路径（相对 plan 目录或绝对）；PNG/JPEG/GIF/SVG |
| `images` | array | 是 | 多图：`["a.png", {"path":"b.png","box":[x,y,w,h]}]`；`box` 单位为英寸 |
| `image_box` | [x,y,w,h] | 是 | 第一张图的框（英寸）；默认右侧 40% 宽、60% 高 |
| `image_alt` | string | 是（alt） | 图片替代文本 |
| `evidence` | array | 否 | 页级证据，见 1.3 |
| `numbers` | array | 否 | 可选的显式数字声明 `[{"value":"23%"}]`；`lint` 会额外核对 |

### 1.3 evidence 条目

```json
{
  "kind": "quote | figure | table | schematic",
  "quote": "论文原句，逐字，不改写/不取整/不翻译",
  "source_loc": "p.7 §3.2 图 2",
  "supports": "这条证据支持本页哪个 claim"
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `quote` | 是 | 逐字原文；`lint` 在 `--source` 文本里做空白归一化后的子串匹配；不命中即 error |
| `source_loc` | 是 | 图/表/节/页码；`lint` 检查非空；图号与 `caption` 交叉检查 |
| `kind` | 否 | `schematic` 表示示意图，**不是实验数据**；`lint` 对示意图题注给出提醒 |
| `supports` | 否 | 与 claim 的对应关系，便于评审复核 |

规则：

1. 内容页（`role` ∈ question/background/method/result/evidence/limitation/conclusion/discussion/implication，或省略 role 的非标题页）至少 1 条 evidence。
2. 页面上的百分数、小数、带单位数、3 位以上数字，必须在该页某条 `quote` 里逐字出现；`lint` 会把未回证的数字逐条列为 error。
3. 派生数字（如由两个均值算出的“降 33%”）不得出现，除非论文原句写了该数字。
4. 示意图/流程图只作 `kind:"schematic"`，不得从图里读数或当实验数据。

### 1.4 最小 plan 示例

```json
{
  "meta": {"slide_limit": 3},
  "font": null,
  "slides": [
    {"role": "title", "layout": "Title Slide", "title": "论文标题", "subtitle": "组会汇报", "notes": "开场说明研究问题与汇报范围，提醒听众本页不涉及数据。"},
    {"role": "result", "layout": "Title and Content", "title": "处理组发芽率提高到 84.6%",
     "claim": "等离子体处理显著缓解盐胁迫对发芽的抑制，但未恢复到对照水平。",
     "body": ["SS 71.3%", "NT+SS 84.6%", "CK 92.4%"],
     "evidence": [{"kind": "quote", "quote": "NT+SS 的发芽率为 84.6%，显著高于 SS，但仍低于 CK。", "source_loc": "p.4 §3.1"}],
     "notes": "先让听众看 SS 与 NT+SS 的差距，再补一句仍低于 CK，为结论页的边界埋伏笔。"}
  ]
}
```

## 2. result.json

`result.py init` 先写骨架；`build/render` 增量回填；`finalize` 定稿。所有路径字段为绝对路径（运行期布局）。

### 2.1 顶层

| 字段 | 类型 | 说明 |
|---|---|---|
| `schema_version` | string | `paper-to-deck/1.0` |
| `case_id` | string | 来自 `case.json` 的 `case_id/caseId/id` |
| `status` | enum | `in_progress / complete / partial / failed`；最终只允许后三者 |
| `status_reason` | string | 为什么不是 complete；complete 时为通过说明 |
| `task` | string | 题面摘要 |
| `output_contract` | object/array | 原样保留 case.json 的契约 |
| `output_contract_path` | string | 契约在 case.json 中的位置 |
| `contract_keys` | array | 契约要求的全部键（含 case_id/status） |
| `contract_unresolved` | array | 算不出、仍为 null 的契约键；complete 时必须为空 |
| `deliverable` | object | 见 2.2 |
| `deck` | object | `deliverable` 的镜像，便于读短字段的评审 |
| `evidence_map` | array | 见 2.3 |
| `evidence_coverage` | object | `pages_total/pages_with_evidence/quotes/quotes_verbatim/numbers/numbers_supported/gate` |
| `template_fit` | object | 见 2.4 |
| `render` | object | 见 2.5 |
| `verification` | object | 见 2.6 |
| `preview` | object | `status/pdf/pdf_pages/png_count` 镜像 |
| `gates` | object | contract/template/plan/build/render/verify 六道闸门四态 |
| `artifacts` | array | deck + PDF + PNG 的绝对路径 |
| `sources` | array | 材料名 + 提取文本路径 |
| `limits` | array<string> | 降级与限制（模板缺失、图片删除、无渲染器、quote 未回证等） |
| `uncertainty` | array<string> | 无法判断/未验证的点（OCR、机制、来源缺失等） |
| `change_log` | array<object> | 每步做了什么、闸门结果、渲染页数 |
| `runtime` | object | skill/engine 版本、Python 版本、平台 |

契约键在顶层**必须有同名镜像**：`artifacts/sources/evidence/checks/uncertainty/change_log/...`。算不出的键写 null 并进 `contract_unresolved`，禁止静默缺失。

### 2.2 deliverable

```json
{
  "format": "pptx",
  "path": "/app/output/deck.pptx",
  "editable": true,
  "slide_count": 10,
  "source_plan": "/app/work/plan.json",
  "page_limit_ok": true,
  "slides": [
    {
      "index": 0,
      "role": "title",
      "layout": "Title Slide",
      "title": "…",
      "claim": null,
      "bullets": [],
      "bullets_right": [],
      "caption": null,
      "footer": null,
      "slide_number": false,
      "notes": "…",
      "image": null,
      "evidence": [],
      "status": "verified"
    }
  ]
}
```

`slides[].status`：`verified`（该页 plan 子检查全过）/ `built`（deck 有该页但未逐页比对）/ `planned`（只有 plan，deck 未构建）。

### 2.3 evidence_map

```json
{
  "page": 2,
  "index": 1,
  "title": "…",
  "claim": "…",
  "role": "question",
  "quotes": [
    {"quote": "…", "source_loc": "p.2 §1", "kind": "quote", "supports": "…", "verbatim": true}
  ],
  "numbers": [{"value": "150 mM", "supported": true}]
}
```

`verbatim`：`true` 在 `source` 文本中逐字命中；`false` 未命中；`null` 未提供原文（gate=skipped_not_provided），**不得**宣称已核对。

### 2.4 template_fit

| 字段 | 说明 |
|---|---|
| `gate` | `enforced/skipped_not_provided/not_found/unreadable` |
| `source` | `provided` / `generated_blank` / `provided_unreadable` / `not_provided` |
| `masters` | 母版数 |
| `layout_count` / `layouts` | 版式数与 `{name, placeholders}` |
| `theme` | major/minor latin+ea、accent1-6 |
| `footer_placeholder` / `slide_number_placeholder` | 版式是否有页脚/页码占位符 |
| `template_parts_unchanged` | 母版/版式/主题 sha256 是否全部不变 |
| `parts_checked` | 例如 `"6 master/layout/theme parts"` |

### 2.5 render

| 字段 | 说明 |
|---|---|
| `status` | `rendered` / `no_renderer` / `failed` / `not_run` |
| `renderer` | `powerpoint_com` / `soffice` / `libreoffice` / `unoconv` / `inferred_from_artifacts` |
| `pdf` / `pdf_pages` | PDF 路径与页数 |
| `png_count` / `pngs` | 逐页 PNG 数与路径 |
| `slide_count` | deck 页数 |
| `matches_slides` | `pdf_pages == slide_count` |
| `attempts` | 每个渲染器的尝试记录 |

### 2.6 verification

与 `deck.py verify` 完全一致：

```json
{
  "ok": true, "verdict": "pass",
  "checks": [{"item": "zip_integrity", "template_value": "…", "applied": "…", "match": true, "gate": "enforced"}],
  "summary": {"total": 12, "matched": 12, "failed": 0, "skipped": 0, "not_found": 0, "unreadable": 0},
  "plan_checks": [{"item": "slide0_text", "match": true, "template_value": {}, "applied": {}}],
  "slide_count": 10, "masters": 1, "layouts": 3
}
```

12 项检查：`zip_integrity`、`xml_wellformed`、`content_types_cover_parts`、`sldIdLst_count`、`no_orphan_rels`、`slide_layout_links`、`placeholder_in_layout`、`placeholder_no_xfrm`、`image_embed_valid`、`cjk_no_replacement_char`、`plan_conformance`、`template_parts_unchanged`。

### 2.7 gates 四态

| 值 | 含义 |
|---|---|
| `enforced` | 已执行并计入总账 |
| `skipped_not_provided` | 参数/材料未提供 |
| `not_found` | 路径不存在 |
| `unreadable` | 存在但解析失败 |

未运行的闸门**不等于**通过；`finalize` 会在 `gates` 与 `limits/uncertainty` 里显式登记。

### 2.8 最小 result 骨架

```json
{
  "schema_version": "paper-to-deck/1.0",
  "case_id": "case-001",
  "status": "in_progress",
  "output_contract": ["case_id", "status", "artifacts", "sources", "evidence", "checks", "uncertainty"],
  "contract_keys": ["case_id", "status", "artifacts", "sources", "evidence", "checks", "uncertainty"],
  "deliverable": {"format": "pptx", "path": null, "editable": null, "slide_count": 0, "slides": []},
  "evidence_map": [],
  "template_fit": {"gate": "skipped_not_provided"},
  "render": {"status": "not_run"},
  "verification": null,
  "gates": {},
  "artifacts": [],
  "sources": [],
  "limits": [],
  "uncertainty": [],
  "change_log": []
}
```

## 3. 版本与兼容

- `schema_version` 目前为 `paper-to-deck/1.0`；新增字段只增不改，旧 result 仍可读。
- `plan.json` 的 `deck.py` 兼容子集：`layout/title/subtitle/body/body2/caption/footer/slide_number/notes/image/images/image_box/font/font_size`。`role/claim/evidence/numbers` 只被 `result.py` 使用，`deck.py build` 忽略。
- `deck.py edit` 的 `edits.json` 独立于 plan：`[{"slide_index":0,"match_title":"…","old":"…","new":"…"}]`；`slide_index` 0 基。
