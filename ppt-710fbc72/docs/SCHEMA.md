# SCHEMA — plan.json / result.json / template_rule_map

版本 1.0.0。字段名区分大小写；未列出的字段会被忽略（不报错），但不会进入审计。
所有索引均为 **0 基**（与 `deck.py dump`、`python-pptx` 一致）；页码展示为 1 基（`slide01`）。

## 1. plan.json — 模型写的页计划

```json
{
  "schema_version": "1.0",
  "case_id": "case-xxx",
  "audience": "组会/答辩/评审",
  "minutes": 10,
  "max_slides": 9,
  "lang": "zh-CN",
  "font": null,
  "defaults": {"footer": "页脚文字", "slide_number": true},
  "type_scale": {"title": 44, "body": 32, "caption": 14},
  "tradeoffs": [
    {"dropped": "被砍内容", "reason": "为什么", "source": "start.pptx#slide7"}
  ],
  "slides": [
    {
      "layout": "Title and Content",
      "title": "关键指标",
      "subtitle": null,
      "body": ["第一行", "第二行"],
      "body2": null,
      "caption": "图 1 趋势（示意图）",
      "image": "img/chart.png",
      "images": [],
      "image_box": [7.6, 1.9, 5.0, 2.8],
      "image_alt": "chart",
      "footer": null,
      "slide_number": true,
      "sizes": {"body": 32, "caption": 14},
      "font": null,
      "font_size": null,
      "notes": "讲给听众的话，不复述页面文字",
      "claim": "本页唯一主张",
      "evidence": [{"quote": "逐字引文", "source_loc": "paper.pdf#p3"}],
      "figures": ["图 1"],
      "migrated_from": [2],
      "tradeoffs": []
    }
  ]
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `layout` | str \| int | 模板版式名（用 `inspect` 输出的 `layouts[].name`）或 0 基索引；**必填** |
| `title` / `subtitle` / `body` / `body2` / `caption` | str \| [str] | `body` 支持多段；`\n` 也分段；空串段会保留为空行 |
| `image` / `images` | str \| {path,box} | 路径相对 plan.json 所在目录（也接受绝对路径）；PNG/JPEG/GIF/BMP/SVG |
| `image_box` | [x,y,w,h] | 英寸；缺省用模板右侧 40%×60% 区域，按真实像素纵横比 contain |
| `footer` / `slide_number` | str / bool | 缺省取 `defaults`；`slide_number` 写活的 `<a:fld type="slidenum">` |
| `sizes` | {slot: pt} | 只用于**必要**的显式字号（如题注）；不写则继承版式 |
| `notes` | str | 每页必填；口语讲解，非正文复述 |
| `claim` | str | 本页唯一主张，进 `slides[].claim` |
| `evidence` | [{quote, source_loc}] | 逐字引文 + 定位；`audit.evidence_trace` 做归一化子串匹配 |
| `migrated_from` | [int] | 本页承接的起始 deck 页索引；`audit.deck.migration_coverage` 核对 |
| `tradeoffs` | [obj] | 本页级别的取舍；plan 级 `tradeoffs` 用于整册取舍 |

**题注落位规则（build 自动处理，无需模型判断）**：版式有 subTitle 或空闲 body 占位符 → 题注单独成形状；否则题注作为 `body`/`body2` 的最后一段，显式 caption 字号并去掉项目符号。

## 2. result.json — 契约镜像 + 内嵌证据

```json
{
  "schema_version": "1.0",
  "case_id": "case-xxx",
  "status": "complete | partial | failed",
  "status_level": "complete | partial | failed",
  "status_reason": "由脚本计算的原因",
  "task": "…",
  "output_contract": {…原样…},
  "contract_keys": ["case_id", "status", "..."],
  "contract_unresolved": [],
  "deliverable": {
    "pptx": "/app/output/deck.pptx", "bytes": 42311, "sha256": "…",
    "slides": 9, "masters": 1, "layouts": ["Title Slide", "..."],
    "notes_slides": 9, "pictures": 2,
    "template": "/input/template.pptx", "template_preserved": true,
    "slide_size": {"cx": 12192000, "cy": 6858000, "width_in": 13.3333, "height_in": 7.5}
  },
  "slides": [
    {"index": 1, "layout": "Title Slide", "layout_planned": "Title Slide", "title": "…",
     "claim": "…", "subtitle": null, "body": null, "body2": null, "caption": "",
     "notes": "…", "notes_chars": 72, "text_chars": 41,
     "pictures": 0, "evidence": [{"quote": "…", "source_loc": "…"}],
     "figures": [], "migrated_from": [0], "tradeoffs": []}
  ],
  "evidence_map": [
    {"slide": 1, "claim": "…", "quote": "…", "source_loc": "…", "verbatim": true,
     "numbers": [], "checked_against": "/input/start.pptx"}
  ],
  "template_rule_map": [{"slide": 1, "layout": "Title Slide", "items": [ …三元组… ]}],
  "consistency_check": {
    "verdict": "pass | fail | unknown",
    "summary": {"items": 115, "enforced": 101, "matched": 101, "failed": 0,
                "skipped": 14, "not_found": 0, "unreadable": 0},
    "pages": 9, "all_pages_audited": true, "max_slides": 9,
    "template_preserved": true, "gates": {…}, "audit_file": "/app/work/audit.json"
  },
  "verification": { …deck.py verify 的完整输出… },
  "audit": {"verdict": "pass", "summary": {…}, "limits": [], "file": "/app/work/audit.json"},
  "render": {"status": "ok", "renderer": "powerpoint_com", "pages": 9,
             "pdf": "/app/output/preview/deck.pdf", "pngs": ["…"], "png_count": 9,
             "attempts": [{"renderer": "soffice", "status": "not_found"}]},
  "gates": {"contract": "enforced", "template": "enforced", "plan": "enforced",
            "start_deck": "enforced", "source": "enforced", "render": "enforced",
            "audit": "enforced", "verify": "enforced"},
  "limits": [], "uncertainty": [], "change_log": [],
  "sources": ["/input/template.pptx", "/input/start.pptx"],
  "artifacts": ["/app/output/deck.pptx", "/app/output/preview/deck.pdf", "…"]
}
```

- **契约键**：`skeleton` 为 `output_contract` 的每个字段先落占位值（`null` / `[]` / `status:"in_progress"`）；`verify` 用别名表（`deck/pptx → deliverable.pptx`、`page_count → deliverable.slides`、`evidence → evidence_map`、`summary → consistency_check.summary` …）回填；仍为空的进 `contract_unresolved`。
  形状特殊的契约键会额外落一份便于阅读的副本：`checks` = `{audit: summary, verify: summary, render: status}`、`template`/`start_deck` = 路径、`constraints` = 听众/时长/页数/语言、`task` = 题面原文。
- **status**：`verify` 计算 `status_level`，再按契约 `status.enum` 映射（`complete→success/complete` 等）。规则见 §4。
- **artifacts**：可编辑 deck、PDF、逐页 PNG、audit/verify JSON 的绝对路径；模型可追加自己的中间产物。

## 3. template_rule_map — 逐页三元组

```json
[
  {
    "slide": 1,
    "layout": "Title Slide",
    "items": [
      {
        "item": "slide01.layout_inheritance",
        "template_value": "layout part exists in template and every ph (type,idx) matches it",
        "applied": {"layout": "Title Slide", "layout_part": "ppt/slideLayouts/slideLayout1.xml",
                    "in_template": true, "placeholders": 5, "unmatched": []},
        "match": true,
        "gate": "enforced"
      }
    ]
  }
]
```

`item` 命名：`slideNN.<check>`（页级）或 `deck.<check>`（册级）。`template_value` 是可以逐字抄进文档的**模板规范**（来自 layout/master/theme，或本 Skill 的固定预算规则）；`applied` 是**从产物里重新读出来的值**；`match` 只在 `gate=enforced` 时有意义。

### 四态 gate

| gate | 含义 | match |
|---|---|---|
| `enforced` | 输入齐备、检查真的跑了 | `true` / `false` |
| `skipped_not_provided` | 该项不适用（本页无图、未提供 source/start deck） | `null` |
| `not_found` | 需要的东西不存在（模板文件缺失、布局无页脚占位符） | `null` |
| `unreadable` | 输入存在但解析失败（坏 zip、坏 XML、坏 plan） | `null` |

**没跑 ≠ 通过**：`skipped/not_found/unreadable` 不计入 `matched`，但也不伪装成失败；它们各自计数并在 `limits` 里留痕。

## 4. 状态如何计算（`verify --embed-result`）

```
failed   : 没有可读的 deck（deliverable.pptx 为空）
partial  : verification != pass
           或 consistency_check.summary.failed > 0 / unreadable > 0
           或 gates.{template,start_deck,plan,source,contract} ∈ {not_found, unreadable}
           或 contract_unresolved 非空
complete : 以上都不成立（render=no_renderer 只记 limits，不降级）
```

- `render` 缺失是环境限制（容器无 soffice/PowerPoint），deck 仍可交付 → `complete` + `limits`。
- 模板本身没有页脚占位符这类 **item 级 not_found** 记在 audit 详情里，不算 deck 失败。
- 状态**不允许**手写；模型只能改 plan/输入再重跑。

## 5. 与 audit.json / verify.json 的关系

`result.consistency_check` 是 `audit.json` 的摘要；`result.verification` 是 `verify.json` 的全文；`result.template_rule_map` 是 `audit.pages[].checks` 的重组。三份文件都可单独交给复核者，互不依赖。
