# Schema：内容 IR / 配置 / 规划 / 结果（v2.1）

全部为 UTF-8 JSON。字段中凡涉及材料内容的（quote、claim、数字）必须逐字来自
输入材料；`evidence.quote` 是材料原文片段，`evidence.source_loc` 形如
`paper.pdf:第3页`、`methods 第2段`、`data.csv:第12行`。

## 1. 内容 IR（ir.json）

```json
{
  "schema": "briefing_ir/1.0",
  "case_id": "<case_id>",
  "source_id": "<材料名/文件名>",
  "title": "<汇报标题>",
  "objective": {
    "text": "<研究问题/本次汇报要达成的目标>",
    "evidence": {"quote": "...", "source_loc": "..."}
  },
  "methods": [
    {"id": "m1", "label": "<步骤名>", "claim": "<一句话方法主张>",
     "detail": "<细节>", "evidence": {"quote": "...", "source_loc": "..."}}
  ],
  "results": [
    {"id": "r1", "claim": "<结论性结果一句话>", "value": "<关键数字或留空>",
     "figures": ["fig1"], "tables": ["tab1"],
     "strength": "direct|indirect|inferred|unreported",
     "evidence": {"quote": "...", "source_loc": "..."}}
  ],
  "limits": [
    {"id": "l1", "text": "<限制>", "evidence": {"quote": "...", "source_loc": "..."}}
  ],
  "conclusions": [
    {"id": "c1", "claim": "<结论>", "strength": "direct|...",
     "evidence": {"quote": "...", "source_loc": "..."}}
  ],
  "figures": [
    {"id": "fig1", "caption": "<题注原文>", "source_loc": "paper.pdf:第4页"}
  ],
  "tables": [
    {"id": "tab1", "caption": "<表题原文>", "source_loc": "..."}
  ],
  "terms": [
    {"term": "<术语>", "explain": "<一句话解释，来自材料或通用定义>",
     "evidence": {"quote": "...", "source_loc": "..."}}
  ],
  "qa_extra": [
    {"question": "<听众可能追问>", "answer": "<口径一致的回答>", "page_ref": 3}
  ]
}
```

`strength` 四档：direct=直接数据/原文支持；indirect=邻近段落/间接支持；
inferred=基于材料合理推断；unreported=材料未报告（此时 claim 只能转述材料已
有内容，不得生成新结论）。

## 2. 听众/时长配置（config.json）

```json
{
  "audience_type": "group_meeting|defense|review",
  "audience_prior": "high|medium|low",
  "audience_concerns": ["<关切关键词，如 创新性、风险、成本>"],
  "goal": "<本次汇报要达成的可检查目标>",
  "time_minutes": 15,
  "max_slides": 10,
  "pace_min_per_slide": 1.4
}
```

## 3. 页级规划（plan.json，plan_deck.py 输出，或模型按本 schema 直接写出）

模型直出时须遵守 SKILL.md 步骤 4 与「页级模板卡」的规则（页数≈(time−1)/1.4、
节比重按听众、叙事顺序 title→intro→method→results→conclusion→qa→backup、
tradeoffs、qa≥4）。`speaker_notes.tell` 写本页 30 秒口语（what-to-say），
不复述 bullets；`speak_seconds` 为预计讲解秒数，正页合计 ≤ 时限×60 秒。
qa 每条带 30 秒应答骨架（直接答→证据页号→局限边界）。开场 90 秒与收尾 30 秒
写进 `opening`/`closing` 字段（并落第一页/结论页 notes.tell）。

```json
{
  "schema": "deck_plan/1.0",
  "goal": "...",
  "audience_type": "...",
  "content_budget": 8,
  "narrative": ["title", "intro", "method", "results", "conclusion", "qa", "backup"],
  "slides": [
    {"section": "results", "title": "...", "claim": "<一页一句话结论>",
     "claim_strength": "direct", "claim_strength_label": "直接证据",
     "bullets": ["..."], "figure_refs": ["fig1"],
     "evidence_refs": [{"id": "r1", "evidence": {"quote": "...", "source_loc": "..."}}],
     "result_ids": ["r1"],
     "speaker_notes": {"takeaway": "...", "strength": "direct",
                       "tell": "<本页 30 秒口语，逐句可念，不复述要点>",
                       "expect_question": "<可能追问>", "speak_seconds": 81}}
  ],
  "backup_slides": ["...同结构"],
  "tradeoffs": [{"item": "<被砍内容>", "reason": "time|audience|redundant", "moved_to": "backup"}],
  "qa": [{"question": "...", "answer": "...", "page_ref": 3,
          "skeleton": {"direct": "<一句话直接答>", "evidence_page": 3,
                       "limit": "<一句局限边界>"}}],
  "opening": {"research_question": "<一句话研究问题>",
              "one_line_answer": "<一句话结论>",
              "evidence_tour": "<接下来 X 分钟用第起–止页支撑，最后 2 分钟讲…>",
              "template": "<开场 90 秒三句，可照念>"},
  "closing": {"conclusion": "<一句话结论>", "boundary": "<一句主要局限>",
              "next_step": "<下一步工作一句>", "template": "<收尾 30 秒三句，可照念>"},
  "timing": {"title_minutes": 0.5, "per_content_slide": 1.5, "total": 12.5,
             "total_seconds": 750, "speak_seconds_per_content": 90, "backup_minutes": 0}
}
```

## 4. 案例结果（result.json，骨架先行 + 全量内嵌）

SKILL.md 步骤 2 先写骨架（output_contract 全字段 + `status:"in_progress"` +
空 verification/machine_check/numeric_unbacked/registry_evidence），之后每步
增量写回。**主产物全量内嵌本文件**：评审只读 result.json 就能完整复核，附件
只作副本。最终形态：

```json
{
  "case_id": "<case_id>",
  "status": "success|partial|failed（由 machine_check 决定，success 只在此刻写）",
  "goal": "...",
  "audience": {"type": "...", "prior": "...", "concerns": ["..."]},
  "coverage": {
    "thread": {"status": "ok", "file": "ir.json"},
    "page_structure": {"status": "ok", "file": "plan.json"},
    "figure_binding": {"status": "ok", "file": "plan.json"},
    "narrative_logic": {"status": "ok", "file": "plan.json"},
    "template_compliance": {"status": "ok", "file": "deck.pptx"},
    "export_rendering": {"status": "ok|pdf_only_no_png|no_renderer", "file": "preview/render_report.json"}
  },
  "thread": "<论文主线一句话>",
  "page_structure": "plan.json", "figure_binding": "plan.json",
  "narrative_logic": "plan.json", "template_compliance": "deck.pptx",
  "export_rendering": "preview/render_report.json",
  "deliverable": {
    "goal": "...",
    "audience": {"type": "...", "prior": "...", "concerns": ["..."]},
    "adaptation": [{"decision": "...", "because": "...", "from": "audience|duration|evidence", "moved_to": "backup"}],
    "slides": [
      {"index": 3, "section": "results", "title": "...", "claim": "...",
       "strength": "direct", "bullets": ["..."],
       "evidence": [{"id": "r1", "quote": "...", "source_loc": "paper.pdf:第4页"}],
       "figures": [{"id": "fig1", "caption": "...", "source_loc": "..."}],
       "notes": {"takeaway": "...", "tell": "<30秒口语>", "expect_question": "...",
                 "speak_seconds": 81},
       "is_title": false, "is_backup": false}
    ],
    "qa": [
      {"question": "...", "answer": "...",
       "pointer": {"page_ref": 5, "evidence_page": 5},
       "backup": {"limit": "<一句边界>", "backup_slide": null},
       "skeleton": {"direct": "...", "evidence_page": 5, "limit": "..."}}
    ],
    "opening": {"research_question": "...", "one_line_answer": "...",
                "evidence_tour": "...", "template": "<开场 90 秒三句>"},
    "closing": {"conclusion": "...", "boundary": "...", "next_step": "...",
                "template": "<收尾 30 秒三句>"}
  },
  "evidence_map": {"schema": "evidence_map/1.0", "pages": [
    {"slide": 3, "title": "...", "claim": "...", "strength": "direct",
     "evidence": [{"id": "r1", "quote": "...", "source_loc": "..."}],
     "figures": [{"id": "fig1", "caption": "...", "source_loc": "..."}]}
  ]},
  "talkplan": {
    "duration_min": 10, "budget_seconds": 600,
    "main_slides": 8, "backup_slides": 2, "title_seconds": 30,
    "section_sum_seconds": {"intro": 81, "method": 162, "...": "..."},
    "slide_sum_seconds": 597, "declared_total_seconds": 597,
    "per_slide_mean_seconds": 74.6, "qa_count": 5, "checks_target": 19,
    "machine_status": "pass"
  },
  "machine_check": {
    "summary": {"total": 19, "enforced": 19, "passed": 19, "failed": 0,
                "skipped_not_provided": 0, "not_found": 0, "unreadable": 0,
                "status": "pass"},
    "checks": [
      {"item": "C13 numbers_verbatim_in_quotes",
       "template_value": "页内每个数字（claim+bullets）必须在该页 evidence quote 中逐字出现",
       "applied": "页内数字全部在 quote 中逐字命中",
       "state": "enforced", "match": true, "result": "pass"}
    ],
    "numeric_unbacked": [],
    "status": "pass"
  },
  "numeric_unbacked": [],
  "registry_evidence": {
    "baseline": {"label": "...", "pages_main": 9, "pages_compliant": false,
                 "evidence_coverage": "0/11 页带逐字证据", "self_check_passes": "9/15",
                 "requests": 1},
    "skill": {"label": "...", "pages_main": 7, "pages_compliant": true,
              "evidence_coverage": "8/10 页带逐字证据", "self_check_passes": "18/19",
              "requests": 8},
    "delta": {"pages_compliant_gain": true, "evidence_coverage_gain": "0→8 页带证据",
              "self_check_passes_gain": "+9（9/15 → 18/19）", "requests_skill": 8},
    "method": "基线=同案例同 IR 朴素铺排过同一套 19 门；Skill=交付 plan 过同一套门..."
  },
  "sources": [{"path": "...", "version": "...", "status": "read"}],
  "uncertainty": ["<不确定点与处置>"],
  "change_records": [{"step": "...", "change": "...", "reason": "...", "basis": "..."}],
  "verification": [{"check": "C13 ...", "result": "pass|fail|<四态>", "detail": "..."}],
  "limits": ["<未完成/降级项>"],
  "outputs": {"pptx": "...", "pdf": "...", "pngs": ["..."], "plan": "...", "ir": "..."}
}
```

- 机检三元组：每项 `{item, template_value, applied, match}` + 闸门四态
  `enforced`（跑了，match=true 通过 / false 失败）/
  `skipped_not_provided` / `not_found` / `unreadable`。**没跑的规则登记状态，
  绝不默认通过。**
- registry_evidence 为**可选增益层**（预算 ≥40% 才跑；verify.py C01 对其缺失
  不判 fail）：跑则写 baseline/skill/delta/method 四段；没跑写
  `{"method":"not_run","reason":"<预算不足/未跑>"}` 即可。
- 数字逐字回证：页内每个数字必须在 quote 里逐字命中；未命中的进
  `numeric_unbacked`（含 slide/token/in_quote/in_source）。
- coverage 六要素同时镜像在结果根（thread/page_structure/figure_binding/
  narrative_logic/template_compliance/export_rendering），评委按根字段取值即可。
- `status` 由 machine_check 决定：verify.py --embed-result 自动把 in_progress
  定稿（19/19 enforced pass → success；有 fail → partial/failed；success 配
  fail 自动降 partial）。verify.py 退出码恒 0，结论只在 JSON 里。

## 5. 页级证据映射（evidence_map.json，已内嵌 result.json.evidence_map）

```json
{
  "schema": "evidence_map/1.0",
  "pages": [
    {"slide": 3, "title": "...", "claim": "...", "strength": "direct",
     "evidence": [{"id": "r1", "quote": "...", "source_loc": "paper.pdf:第4页"}],
     "figures": [{"id": "fig1", "caption": "...", "source_loc": "..."}]}
  ]
}
```
