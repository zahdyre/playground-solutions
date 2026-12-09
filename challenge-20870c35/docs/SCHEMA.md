# Schema：内容 IR / 配置 / 规划 / 结果（v1.0）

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

模型直出时须遵守 SKILL.md 步骤 2 的规则（页数≈(time−1)/1.4、节比重按听众
（速查见 SKILL.md「三种听众速查表」）、叙事顺序 title→intro→method→results→
conclusion→qa→backup、tradeoffs、qa≥3）。`speaker_notes.tell` 写本页 30 秒
口语（what-to-say），不复述 bullets；`speak_seconds` 为预计讲解秒数，正页
合计 ≤ 时限×60 秒。qa 每条带 30 秒应答骨架（直接答→证据页号→局限边界）。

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
  "timing": {"title_minutes": 0.5, "per_content_slide": 1.5, "total": 12.5,
             "total_seconds": 750, "speak_seconds_per_content": 90, "backup_minutes": 0}
}
```

## 4. 案例结果（result.json）

```json
{
  "case_id": "<case_id>",
  "status": "success|partial|failed",
  "goal": "...",
  "audience": {"type": "...", "prior": "...", "concerns": ["..."]},
  "narrative": ["title", "intro", "method", "results", "conclusion", "qa"],
  "slides": [{"index": 1, "title": "...", "claim": "...", "strength": "direct",
              "evidence_refs": ["r1"], "figure_refs": ["fig1"],
              "notes_file": "deck.pptx#notes"}],
  "coverage": {
    "thread": {"status": "ok", "file": "ir.json"},
    "page_structure": {"status": "ok", "file": "plan.json"},
    "figure_binding": {"status": "ok", "file": "evidence_map.json"},
    "narrative_logic": {"status": "ok", "file": "plan.md"},
    "template_compliance": {"status": "ok", "file": "deck.pptx"},
    "export_rendering": {"status": "ok", "file": "preview/render_report.json"}
  },
  "thread": "<论文主线一句话>",
  "page_structure": "ir.json",
  "figure_binding": "evidence_map.json",
  "narrative_logic": "plan.md",
  "template_compliance": "deck.pptx",
  "export_rendering": "preview/render_report.json",
  "evidence_map": "<path>",
  "sources": [{"path": "...", "version": "...", "status": "read"}],
  "uncertainty": ["<不确定点与处置>"],
  "change_records": [{"step": "...", "change": "...", "reason": "...", "basis": "..."}],
  "verification": [{"check": "...", "result": "pass|warn|fail", "detail": "..."}],
  "limits": ["<未完成/降级项>"],
  "outputs": {"pptx": "...", "pdf": "...", "pngs": ["..."], "plan": "...", "ir": "..."}
}
```

coverage 六要素同时镜像在结果根（thread/page_structure/figure_binding/
narrative_logic/template_compliance/export_rendering），评委按根字段取值即可。

## 5. 页级证据映射（evidence_map.json）

```json
{
  "schema": "evidence_map/1.0",
  "pages": [
    {"slide": 3, "title": "...", "claim": "...", "strength": "direct",
     "evidence": [{"quote": "...", "source_loc": "paper.pdf:第4页"}],
     "figures": [{"id": "fig1", "caption": "...", "source_loc": "..."}]}
  ]
}
```
