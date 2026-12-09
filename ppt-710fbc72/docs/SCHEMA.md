# Schema：内容 IR / 配置 / 页级规划 / 适配报告 / 审计报告 / 证据映射 / 结果（slide-adapt v1.0）

全部为 UTF-8 JSON。凡涉及材料内容的字段（quote、claim、数字、单位）必须逐字
来自输入材料；`evidence.quote` 是材料原文片段，`evidence.source_loc` 形如
`paper.pdf:第4页`、`methods 第2段`、`data.csv:第12行`。数字必须出现在 quote 里。

## 1. 内容 IR（ir.json）

```json
{
  "schema": "slideadapt_ir/1.0",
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
  "migration": [
    {"from_start_slide": 3, "keep": ["title", "notes"], "deckfig": "deckfig-3-0",
     "note": "<起始 deck 中要迁移进新模板的内容>"}
  ],
  "qa_extra": [{"question": "...", "answer": "...", "page_ref": 3}],
  "uncertainty": ["<无法确定的点与处置>"]
}
```

- `strength` 四档：direct=直接数据/原文支持；indirect=邻近段落/间接支持；
  inferred=基于材料合理推断；unreported=材料未报告。
- `figures[].kind` 必填：schematic 在页面上标注「示意图，非实验数据」。
- `migration`：起始 deck 内容迁移清单；其图片以 `deckfig-<页>-<序号>` 作为
  图 id 在 plan 中引用（adapt_deck.py 自动导出为文件）。

## 2. 案例/听众配置（config.json）

```json
{
  "audience_type": "group_meeting|defense|review",
  "audience_prior": "high|medium|low",
  "audience_concerns": ["创新性", "统计口径"],
  "goal": "<本次汇报要达成的可检查目标>",
  "time_minutes": 15,
  "max_slides": 10,
  "pace_min_per_slide": 1.4,
  "footer_text": "<页脚文本，来自案例/模板，可空>"
}
```

`max_slides` 是**硬上限**（含标题页与问答页）。

## 3. 页级规划（plan.json，plan_deck.py 输出）

```json
{
  "schema": "slideadapt_plan/1.0",
  "goal": "...", "audience_type": "...", "audience_prior": "...",
  "audience_concerns": ["..."], "time_minutes": 15, "max_slides": 10,
  "footer_text": "...",
  "content_budget": 8, "narrative": ["title","intro","method","results","conclusion","qa","backup"],
  "slides": [
    {"section": "results", "title": "...", "claim": "<一页一句话结论>",
     "claim_strength": "direct", "claim_strength_label": "直接证据",
     "bullets": ["..."], "figure_refs": ["fig1"],
     "figure_placement": {"fig1": {"mode": "contain|cover"}},
     "figure_notes": [{"id": "fig1", "caption": "<题注原文>", "source_loc": "...", "kind": "data"}],
     "evidence_refs": [{"id": "r1", "evidence": {"quote": "...", "source_loc": "..."}}],
     "result_ids": ["r1"],
     "speaker_notes": {"takeaway": "...", "strength": "direct", "tell": "<讲法>",
                       "emphasis": "<指哪里>", "transition": "...",
                       "expect_question": "...", "backup": "..."}}
  ],
  "backup_slides": ["同结构"],
  "tradeoffs": [{"item": "...", "reason": "time|audience|redundant", "moved_to": "backup"}],
  "qa": [{"question": "...", "answer": "...", "page_ref": 3}],
  "timing": {"title_minutes": 0.5, "per_content_slide": 1.5, "total": 12.5, "backup_minutes": 0}
}
```

`figure_placement.<figid>.mode`：contain=等比放入容器（letterbox 居中）；
cover=铺满容器并中心裁剪（裁剪比例记入 adapt_report）。

## 4. 模板/起始 deck 检查报告（template_inspect.py）

```json
{
  "slide_size": {"w_in": 13.33, "h_in": 7.5},
  "n_masters": 1, "masters": [{"name": "..."}],
  "layouts": [{"index": 0, "name": "Title Slide",
               "placeholders": [{"idx": 0, "type": "CENTER_TITLE (3)", "name": "...",
                                 "x_in": 0.5, "y_in": 0.5, "w_in": 12.3, "h_in": 6.5}],
               "has_footer_ph": true, "footer_ph_idx": [2, 4]}],
  "default_fonts_seen": ["..."],
  "slides": [{"index": 1, "title": "...", "notes_len": 0, "layout": "...",
              "pictures": [{"name": "...", "w_px": 1200, "h_px": 900,
                            "true_aspect": 1.3333, "box_w_in": 6.0, "box_h_in": 2.4,
                            "box_aspect": 2.5, "distorted": true}],
              "texts": ["..."], "non_text_shapes": 0}],
  "theme": {"part": "ppt/theme/theme1.xml", "sha256": "...", "bytes": 12345}
}
```

起始 deck 的 `slides[].pictures[].distorted=true` 表示旧稿把图拉变形；
适配时按 `true_aspect` 重放并记录纠正。

## 5. 适配报告（adapt_deck.py --report）

```json
{
  "mode": "template_adapt", "font": "Microsoft YaHei",
  "template": "<目标模板路径>", "start_deck": "<起始deck路径或空>",
  "deck_pictures_migrated": ["deckfig-3-0"],
  "layouts_used": ["Title and Content", "..."],
  "overflows": [{"page": 3, "box": "body", "what": "bullet",
                 "truncated_to": 60, "orig_len": 96, "at_pt": 16}],
  "pages": [
    {"page": 3, "section": "results", "title": "...", "layout": "Title and Content",
     "placeholder_title": true, "placeholder_body": true,
     "title_pt": 24, "body_pt": 16, "claim_pt": 18, "caption_pt": 10,
     "figures": [{"file": "fig1.png", "mode": "contain",
                  "container_w_in": 8.0, "container_h_in": 3.4,
                  "image_w_px": 1200, "image_h_px": 900, "image_aspect": 1.3333,
                  "placed_w_in": 4.5, "placed_h_in": 3.375,
                  "used_placeholder": false, "crop": [0.0, 0.0, 0.0, 0.0]}],
     "pictures": ["fig1"], "figure_placeholders": []}
  ],
  "warnings": []
}
```

这就是**逐页偏差记录**：每页的版式选择、占位符使用、字号、图适配参数与
截断都落在纸面，他人可复跑逐页核对。

## 6. 批量一致性审计报告（audit_deck.py --out）

```json
{
  "deck": "...", "template": "...",
  "all_pages_audited": true,
  "page_rows": [
    {"page": 3, "layout": "Title and Content", "title_used": true,
     "body_used": true, "footer_ph_inherited": true, "notes": true,
     "pictures": [{"name": "...", "aspect_drift": 0.001, "distorted": false}]}
  ],
  "checks": [{"check": "master count preserved", "result": "pass", "detail": "..."}],
  "warnings": [], "failures": [],
  "passed": 14, "warned": 0, "failed": 0
}
```

## 7. 页级证据映射（evidence_map.json，compose_result.py 输出）

```json
{
  "schema": "slideadapt_evidence_map/1.0",
  "case_id": "...",
  "pages": [
    {"slide": 3, "section": "results", "title": "...", "claim": "...", "strength": "direct",
     "evidence": [{"quote": "...", "source_loc": "paper.pdf:第4页"}],
     "figures": [{"id": "fig1", "caption": "...", "source_loc": "...", "kind": "data"}]}
  ]
}
```

## 8. 案例结果（result.json）

必含字段（不足项如实写，不静默留空）：

```json
{
  "case_id": "...", "status": "success|partial|failed|blocked",
  "task_summary": "...", "goal": "...",
  "audience": {"type": "...", "prior": "...", "concerns": ["..."],
               "time_minutes": 15, "max_slides": 10},
  "narrative": ["title","intro","method","results","conclusion","qa"],
  "slides": [{"index": 1, "title": "...", "claim": "...", "strength": "direct",
              "bullets": [...], "evidence": [{"quote": "...", "source_loc": "..."}],
              "notes": {"takeaway": "...", "tell": "...", "transition": "..."},
              "figure_refs": ["fig1"], "figures": [{"id": "fig1", "caption": "...",
              "source_loc": "...", "kind": "data"}], "notes_file": "deck.pptx#notes"}],
  "template_rule_map": [{"page": 1, "section": "title",
      "template_rule": {"layout": {"name": "...", "placeholders": [...]},
                        "font_ladder": {...}, "figure_rule": "...", "footer_rule": "..."},
      "applied": {"placeholder_title": true, "title_pt": 24, "body_pt": 16,
                  "figures": [...], "footer_written": true},
      "source": {"template_report": "...", "adapt_report": "..."},
      "check": {"machine_fit": [...], "audit_row": {...}, "match_all": true}}],
  "font_color_layout_mapping": {"fonts": {"template_value": [...], "applied": "...",
                                "rationale": "...", "source": "..."}, "colors": {...},
                                "layout": {...}},
  "machine_checks": [{"page": 1, "item": "layout", "template_value": {...},
                      "applied": "...", "match": true, "source": "...",
                      "gate": "enforced"}],
  "consistency_check": {"checks": {...}, "warnings": [...], "failures": [...],
                        "page_rows": [...], "passed": 16, "warned": 0, "failed": 0,
                        "all_pages_audited": true, "summary": {"verdict": "pass"}},
  "fit_audit": {"slides": 9, "fit_rows": 54, "fit_match_rate": 1.0,
                "verdict": "pass", "gates": {...}, "gate_notes": [...]},
  "numeric_unbacked": [],
  "registry_evidence": {"baseline": {...}, "skill": {...}, "comparison": [...],
                        "verdict": "improved", "gate": {...}},
  "gates": {"template_report": "enforced", "adapt_report": "enforced",
            "deck": "enforced", "consistency_check": "enforced", ...},
  "coverage": {"thread": {"status": "ok", "file": "..."}, "page_structure": {...},
               "figure_binding": {...}, "narrative_logic": {...},
               "template_compliance": {...}, "export_rendering": {...}},
  "adaptation": {"template": "...", "start_deck": "...", "layouts_used": [...],
                 "deck_pictures_migrated": [...], "font": "...",
                 "overflows": [...], "warnings": [...],
                 "per_page_deviation": [...], "audit": {...}},
  "per_page_deviation": [{"page": 3, "layout": "...", "placeholder_title": true,
                          "title_pt": 24, "body_pt": 16, "figures": [...],
                          "pictures": ["fig1"]}],
  "evidence_map": "<path>", "evidence_map_pages": [...],
  "sources": [{"path": "...", "status": "read"}],
  "uncertainty": ["..."], "change_records": [{"record": "..."}],
  "verification": {"checks": [...], "warnings": [...], "failures": [...],
                   "passed": 0, "warned": 0, "failed": 0,
                   "numeric_unbacked": [...], "gates": {...}},
  "limits": ["..."],
  "outputs": {"deck": "...", "plan": "...", "ir": "...", "evidence_map": "...",
              "pdf": "...", "pngs": ["..."], "adapt_report": "...",
              "audit_report": "...", "fit_audit": "...", "registry_evidence": "..."},
  "answer": {"deck": "...", "evidence_map": "...", "preview_pdf": "...",
             "previews": ["..."], "narrative": [...], "slides": [...],
             "template_rule_map": [...]}
}
```

- **coverage 六要素同时镜像在结果根**（thread/page_structure/figure_binding/
  narrative_logic/template_compliance/export_rendering）。
- **case.json 的 output_contract 字段必须全部出现在结果根**；脚本算不出的
  字段置 `missing_information` 并列入 `contract_unresolved`。
- **FORMULA-83 全量内嵌**：评分器可能只读 result.json——template_rule_map
  （逐页四元组）、slides（逐页证据/备注/图）、machine_checks（机检三元组）、
  consistency_check（整册审计）、fit_audit（版面预算对账）、numeric_unbacked
  （数字回证未命中清单）、registry_evidence（基线 vs Skill 对照）、gates
  （闸门四态）全部在结果本体内，附件只是副本。
- `status` 由证据决定：deck 或 IR 缺失 → `failed`；模板/材料缺失无法开始 →
  `blocked`；任何 verify FAIL / 缺 PDF/PNG 预览 / 有 unbacked 数字 / fit
  verdict=fail → `partial`；全部通过 → `success`。脚本退出码恒 0，失败只进
  报告。
