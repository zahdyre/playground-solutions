# Schema：内容 IR / 配置 / 页级规划 / 证据映射 / 结果（paper2slides v1.0）

全部为 UTF-8 JSON。凡涉及材料内容的字段（quote、claim、数字、单位）必须逐字
来自输入材料；`evidence.quote` 是材料原文片段，`evidence.source_loc` 形如
`paper.pdf:第4页`、`methods 第2段`、`data.csv:第12行`。数字必须出现在 quote 里。

## 1. 内容 IR（ir.json）

```json
{
  "schema": "paper2slides_ir/1.0",
  "case_id": "<case_id>",
  "source_id": "<材料文件名>",
  "title": "<汇报标题，来自论文题目>",
  "objective": {"text": "...", "evidence": {"quote": "...", "source_loc": "..."}},
  "methods": [
    {"id": "m1", "label": "<步骤名>", "claim": "<一句话方法主张>", "detail": "<细节>",
     "evidence": {"quote": "...", "source_loc": "..."}}
  ],
  "results": [
    {"id": "r1", "claim": "<结论性结果一句话>", "value": "<关键数字或空>",
     "figures": ["fig1"], "tables": ["tab1"], "strength": "direct|indirect|inferred|unreported",
     "evidence": {"quote": "...", "source_loc": "..."}}
  ],
  "limits": [{"id": "l1", "text": "...", "evidence": {"quote": "...", "source_loc": "..."}}],
  "conclusions": [{"id": "c1", "claim": "...", "strength": "direct|...",
                   "evidence": {"quote": "...", "source_loc": "..."}}],
  "figures": [
    {"id": "fig1", "caption": "<题注逐字原文>", "source_loc": "paper.pdf:第4页",
     "kind": "data|schematic|photo|unknown"}
  ],
  "tables": [{"id": "tab1", "caption": "<表题原文>", "source_loc": "..."}],
  "terms": [{"term": "...", "explain": "...", "evidence": {"quote": "...", "source_loc": "..."}}],
  "qa_extra": [{"question": "...", "answer": "...", "page_ref": 3}],
  "uncertainty": ["<无法确定的点与处置，如 图 2 的区域无法定位，按整页截图处理>"]
}
```

- `strength` 四档：direct=直接数据/原文支持；indirect=邻近段落/间接支持；
  inferred=基于材料合理推断；unreported=材料未报告（claim 只能转述材料已有内容）。
- `figures[].kind` 必填：示意图（schematic）在页面上会标注
  「示意图，非实验数据」，防止被当作实验证据。
- `uncertainty`：材料缺失、歧义、图无法定位等不确定点及处置，逐条写清。

## 2. 案例/听众配置（config.json）

```json
{
  "audience_type": "group_meeting|defense|review",
  "audience_prior": "high|medium|low",
  "audience_concerns": ["创新性", "统计口径"],
  "goal": "<本次汇报要达成的可检查目标>",
  "time_minutes": 15,
  "max_slides": 10,
  "pace_min_per_slide": 1.4
}
```

`max_slides` 是**硬上限**（含标题页与问答页）；规划脚本按
`(time_minutes-1)/pace` 折算内容页预算后取两者的较小值。

## 3. 页级规划（plan.json，plan_deck.py 输出）

```json
{
  "schema": "paper2slides_plan/1.0",
  "goal": "...", "audience_type": "...", "audience_prior": "...",
  "audience_concerns": ["..."], "time_minutes": 15, "max_slides": 10,
  "content_budget": 8, "narrative": ["title","intro","method","results","conclusion","qa","backup"],
  "slides": [
    {"section": "results", "title": "...", "claim": "<一页一句话结论>",
     "claim_strength": "direct", "claim_strength_label": "直接证据",
     "bullets": ["..."], "figure_refs": ["fig1"],
     "figure_notes": [{"id": "fig1", "caption": "<题注原文>", "source_loc": "...", "kind": "data"}],
     "evidence_refs": [{"id": "r1", "evidence": {"quote": "...", "source_loc": "..."}}],
     "result_ids": ["r1"],
     "speaker_notes": {"takeaway": "...", "strength": "direct", "tell": "<讲法>",
                       "emphasis": "<指哪里>", "transition": "<从上一页如何过渡>",
                       "expect_question": "<可能追问>", "backup": "<备用证据>"}}
  ],
  "backup_slides": ["同结构"],
  "tradeoffs": [{"item": "<被砍内容>", "reason": "time|audience|redundant", "moved_to": "backup"}],
  "qa": [{"question": "...", "answer": "...", "page_ref": 3}],
  "timing": {"title_minutes": 0.5, "per_content_slide": 1.5, "total": 12.5, "backup_minutes": 0}
}
```

讲解备注（speaker_notes）是**讲法**而不是页面文字的复读：tell/emphasis/transition
说明怎么讲、指哪里、怎么过渡；页面文字只放结论与证据要点。

## 4. 页级证据映射（evidence_map.json，compose_result.py 输出）

```json
{
  "schema": "paper2slides_evidence_map/1.0",
  "case_id": "...",
  "pages": [
    {"slide": 3, "section": "results", "title": "...", "claim": "...", "strength": "direct",
     "evidence": [{"quote": "...", "source_loc": "paper.pdf:第4页"}],
     "figures": [{"id": "fig1", "caption": "...", "source_loc": "...", "kind": "data"}]}
  ]
}
```

这是页级金标准：每页内容都能按 quote + source_loc 回溯到材料。

## 5. 案例结果（result.json）

必含字段（不足项如实写，不静默留空）：

```json
{
  "case_id": "...", "status": "success|partial|failed",
  "task_summary": "...", "goal": "...",
  "audience": {"type": "...", "prior": "...", "concerns": ["..."],
               "time_minutes": 15, "max_slides": 10},
  "narrative": ["title","intro","method","results","conclusion","qa"],
  "slides": [{"index": 1, "title": "...", "claim": "...", "strength": "direct",
              "figure_refs": ["fig1"], "notes_file": "deck.pptx#notes"}],
  "coverage": {"thread": {"status": "ok", "file": "..."}, "page_structure": {...},
               "figure_binding": {...}, "narrative_logic": {...},
               "template_compliance": {...}, "export_rendering": {...}},
  "evidence_map": "<path>",
  "sources": [{"path": "...", "status": "read"}],
  "uncertainty": ["..."], "change_records": [{"record": "..."}],
  "verification": {"checks": [...], "warnings": [...], "failures": [...],
                   "passed": 0, "warned": 0, "failed": 0},
  "limits": ["..."],
  "outputs": {"deck": "...", "plan": "...", "ir": "...", "evidence_map": "...",
              "pdf": "...", "pngs": ["..."]},
  "answer": {"deck": "...", "evidence_map": "...", "preview_pdf": "...",
             "previews": ["..."], "narrative": [...], "slides": [...]}
}
```

- **coverage 六要素同时镜像在结果根**（thread/page_structure/figure_binding/
  narrative_logic/template_compliance/export_rendering），评委按根字段取值即可。
- **case.json 的 output_contract 字段必须全部出现在结果根**；脚本算不出的字段
  置 `missing_information` 并列入 `contract_unresolved`，由 Agent 复核时按实际
  结果填写或说明原因，禁止静默留空。
- `status` 由 verify/渲染证据决定：deck 或 IR 缺失 → `failed`；任何 verify
  FAIL 或缺少 PDF/PNG 预览 → `partial`；全部通过 → `success`。

## 6. 模板/起始演示文稿检查报告（template_inspect.py）

```json
{
  "slide_size": {"w_in": 13.33, "h_in": 7.5},
  "n_masters": 1, "masters": [{"name": "..."}],
  "layouts": [{"index": 0, "name": "Title Slide",
               "placeholders": [{"idx": 0, "type": "CENTER_TITLE (3)", "name": "...",
                                 "x_in": 0.5, "y_in": 0.5, "w_in": 12.3, "h_in": 6.5}]}],
  "default_fonts_seen": ["..."],
  "slides": [{"index": 1, "title": "...", "notes_len": 0, "pictures": 0, "texts": ["..."]}],
  "theme": {"part": "ppt/theme/theme1.xml", "sha256": "...", "bytes": 12345}
}
```

用于在生成前后核对：母版数量不变、所用版式全部来自模板、主题 XML 哈希不变
（= 配色/字体/页脚未被覆盖）。

## 7. 构建报告（build_pptx.py --report）

```json
{
  "mode": "template|edit", "font": "Microsoft YaHei",
  "slides": [{"index": 1, "section": "...", "title": "...", "layout": "...",
              "pictures": ["fig1"], "figure_placeholders": ["fig2"]}],
  "overflows": [{"slide_title": "...", "box": "body", "what": "bullet",
                 "truncated_to": 60, "orig_len": 96}],
  "layouts_used": ["..."], "warnings": [], "saved_slides": 10,
  "original_slide_titles": ["..."]  // 仅 edit 模式：改写前的基线
}
```

任何文本截断都必须出现在 `overflows` 里（可复核的取舍），不允许静默缩字号。
