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
  "case_id": "...", "status": "success|partial|failed|blocked",
  "task_summary": "...", "goal": "...",
  "audience": {"type": "...", "prior": "...", "concerns": ["..."],
               "time_minutes": 15, "max_slides": 10},
  "narrative": ["title","intro","method","results","limitation","conclusion","qa"],
  "slides": [{"index": 1, "title": "...", "claim": "...", "strength": "direct",
              "figure_refs": ["fig1"], "notes_file": "deck.pptx#notes"}],
  "deliverable": {"slides": ["<slides_embed 全量内嵌：每页 no/section/role/title/claim/claim_strength/bullets/figures/notes/evidence(type+locator+quote)>"],
                  "slides_count": 10, "embed_source": "machine",
                  "page_plan_summary": "问题2页-方法3页-结果3页-限制1页-结论1页",
                  "deck": "deck.pptx"},
  "coverage": {"thread": {"status": "ok", "file": "..."}, "page_structure": {...},
               "figure_binding": {...}, "narrative_logic": {...},
               "template_compliance": {...}, "export_rendering": {...}},
  "evidence_map": "<path>",
  "gates": {"quote_gate": {"status": "enforced|skipped_not_provided|not_found|unreadable",
                           "rows": 14, "quotes_checked": 14, "fail": 0, "fails": []},
            "coverage_gate": {"status": "enforced", "fail_slides": 0, "warn_slides": 0},
            "numeric_unbacked": {}, "plan_gate_verdict": "pass"},
  "template_fit": {"status": "enforced", "match_all": true,
                   "items": [{"item": "slide_3_layout", "template_value": "...",
                              "applied": "...", "match": true}]},
  "registry_evidence": {"baseline": {"mode": "baseline_no_evidence_mapping", "...": "..."},
                        "skill": {"metrics": {"quote_verifiable_rate": 1.0, "...": "..."},
                                  "baseline_comparison": {"reduction_rate": 0.967}}},
  "sources": [{"path": "...", "status": "read"}],
  "uncertainty": ["..."], "change_records": [{"record": "..."}],
  "verification": {"checks": [...], "warnings": [...], "failures": [...],
                   "passed": 0, "warned": 0, "failed": 0, "summary": {...}},
  "limits": ["..."],
  "outputs": {"deck": "...", "plan": "...", "ir": "...", "evidence_map": "...",
              "pdf": "...", "pngs": ["..."]},
  "degrade_chain": [{"stage": "probe|build|verify|render|gain_evidence|result",
                     "fallback": "script|degraded_...|no_renderer|not_run", "reason": null}],
  "answer": {"deck": "...", "evidence_map": "...", "preview_pdf": "...",
             "previews": ["..."], "narrative": [...], "slides": "<内嵌>"}
}
```

- **主产物全量内嵌**：`deliverable.slides` 是 gate_report/verify_report 的
  slides_embed 机器生成值，禁止手写；评审只读 result.json 即可逐页核对。
- **闸门四态**：quote_gate/coverage_gate 的 status 必须是 enforced /
  skipped_not_provided / not_found / unreadable 之一；未执行 ≠ 通过，须在
  uncertainty 登记。numeric_unbacked 记录每页未回证的百分数/小数/带单位数。
- **机检三元组**：template_fit.items 每项 {item, template_value, applied,
  match}，由 verify 从 template_report + build_report 机器比对生成。
- **registry_evidence**：gain_evidence.py 同输入基线 vs Skill 双跑（页证据
  覆盖率、quote 逐字可回证率、数值有据率、相对基线人工核对削减量）。
- **coverage 六要素同时镜像在结果根**（thread/page_structure/figure_binding/
  narrative_logic/template_compliance/export_rendering），评委按根字段取值即可。
- **case.json 的 output_contract 字段必须全部出现在结果根**；脚本算不出的字段
  置 `missing_information` 并列入 `contract_unresolved`，由 Agent 复核时按实际
  结果填写或说明原因，禁止静默留空。
- `status` 由 verify/渲染证据决定：材料缺失无法开始 → `blocked`；deck 或 IR
  缺失 → `failed`；任何闸门/verify FAIL 或缺少 PDF/PNG 预览 → `partial`；
  全部通过 → `success`。

## 6. 构建前闸门报告（verify.py PLAN → gate_report.json）

```json
{
  "mode": "plan_gate", "inputs": {"paper": {"status": "loaded"}, "plan": {"status": "loaded"}},
  "quote_gate": {"status": "enforced", "rows": 14, "quotes_checked": 14, "fail": 0,
                 "fails": [{"row": 5, "slide_no": 6, "reason": "quote_not_found_in_paper", "...": "..."}]},
  "coverage_gate": {"status": "enforced", "fail_slides": 0, "warn_slides": 0},
  "slide_coverage": [{"slide_no": 6, "section": "results", "evidence_rows": 3,
                      "numeric_tokens": ["298K"], "numeric_unbacked": [], "verdict": "pass"}],
  "page_hygiene": [{"slide_no": 7, "issues": ["notes_too_short"]}],
  "slides_embed": ["<逐页合并记录，result.json 内嵌唯一来源>"],
  "summary": {"verdict": "pass", "fail": 0, "warn": 0,
              "quote_gate_status": "enforced", "numeric_unbacked": {},
              "coverage_fail_slides": []}
}
```

## 7. 模板/起始演示文稿检查报告（template_inspect.py）

```json
{
  "ok": true,
  "file": "...", "slide_size": {"w_in": 13.33, "h_in": 7.5},
  "n_masters": 1, "masters": [{"name": "..."}],
  "layouts": [{"index": 0, "name": "Title Slide",
               "placeholders": [{"idx": 0, "type": "CENTER_TITLE (3)", "name": "...",
                                 "x_in": 0.5, "y_in": 0.5, "w_in": 12.3, "h_in": 6.5}]}],
  "default_fonts_seen": ["..."],
  "slides": [{"index": 1, "title": "...", "notes_len": 0, "pictures": 0, "texts": ["..."]}],
  "theme": {"part": "ppt/theme/theme1.xml", "sha256": "...", "bytes": 12345,
            "fonts": {"majorFont": {"latin": "Calibri", "ea": "宋体"},
                      "minorFont": {"latin": "Calibri", "ea": "宋体"}},
            "colors": {"accent1": "4F81BD", "...": "..."}}
}
```

用于生成前后核对：母版数量不变、所用版式全部来自模板、主题 XML 哈希不变
（= 配色/字体/页脚未被覆盖）；主题 fonts 决定 font_mode（ea 存在 →
theme_inherit，不存在 → cjk_explicit）。python-pptx 缺失时仍输出 theme 部分
（ok:false，退出码 0）。

## 8. 构建报告（build_pptx.py --report）

```json
{
  "mode": "template|edit", "font": null, "font_mode": "theme_inherit|cjk_explicit",
  "slides": [{"index": 1, "section": "...", "title": "...", "layout": "...",
              "pictures": ["fig1"], "figure_placeholders": ["fig2"]}],
  "overflows": [{"slide_title": "...", "box": "body", "what": "bullet",
                 "truncated_to": 60, "orig_len": 96}],
  "layouts_used": ["..."], "warnings": [], "saved_slides": 10,
  "n_masters_applied": 1, "theme_sha256": "ab12...",
  "original_slide_titles": ["..."]
}
```

任何文本截断都必须出现在 `overflows` 里（可复核的取舍），不允许静默缩字号；
`n_masters_applied`/`theme_sha256` 是 template_fit 三元组的 applied 侧机器值。
