# SCHEMA — academic-slides-gen-edit 数据结构

所有 JSON 一律 UTF-8、无尾逗号、可被 `json.load` 解析。quote 必须逐字来自
材料提取文本；数字必须出现在 quote 里。

## ir.json（内容 IR，模型直出）

```json
{
  "schema": "academic_slides_ir/1.0",
  "case_id": "…",
  "objective": {"text": "研究问题一句话", "evidence": {"quote": "…", "source_loc": "paper.txt:页3/abstract"}},
  "methods": [{"label": "…", "detail": "…", "evidence": {"quote": "…", "source_loc": "…"}}],
  "results": [{"id": "r1", "claim": "…", "value": "数字/结论", "figures": ["fig1"],
               "strength": "direct|indirect|inferred|unreported",
               "evidence": {"quote": "…", "source_loc": "…"}}],
  "limits": [{"label": "…", "detail": "…", "evidence": {"quote": "…", "source_loc": "…"}}],
  "conclusions": [{"id": "c1", "claim": "…", "strength": "direct|…",
                   "evidence": {"quote": "…", "source_loc": "…"}}],
  "figures": [{"id": "fig1", "caption": "逐字题注", "kind": "data|schematic|photo|unknown",
               "source_loc": "paper.pdf:页4"}],
  "tables": [{"id": "tab1", "caption": "逐字题注", "source_loc": "paper.pdf:页5"}],
  "terms": [{"term": "…", "evidence": {"quote": "…", "source_loc": "…"}}],
  "uncertainty": [{"item": "…", "handling": "…"}]
}
```

## plan.json（页级规划，模型直出，确定性规则见 SKILL.md 硬性规则 3-4）

```json
{
  "case_id": "…", "audience": "group_meeting|defense|review", "time_minutes": 20,
  "max_slides": 15, "mode": "generate|edit|blank",
  "slides": [
    {"index": 1, "section": "title", "role": "hook",
     "title": "…", "claim": "…", "claim_strength": "direct",
     "bullets": ["…"], "figure_refs": ["fig1"],
     "figure_notes": [{"id": "fig1", "caption": "…", "source_loc": "…", "kind": "data"}],
     "evidence_refs": [{"evidence": {"quote": "…", "source_loc": "…"}}],
     "speaker_notes": {"takeaway": "一句话要点", "tell": "本页 30 秒口语（what-to-say，逐句可念出口）",
                        "emphasis": "…", "transition": "…", "expect_question": "…", "backup": "…"},
     "speak_seconds": 90}
  ],
  "backup_slides": [],
  "tradeoffs": [{"item": "被砍内容", "why": "原因", "fallback": "去向"}],
  "qa": [{"q": "…", "a": "…", "slide": 3, "direct": "一句话结论",
           "evidence_page": 4, "limit": "一句局限边界",
           "evidence": {"quote": "…", "source_loc": "…"}}],
  "change_summary": "本轮改了什么/为什么（多轮编辑时必填）",
  "timing": {"total": 18.0}
}
```

role 取值：hook/problem/method/evidence/takeaway/qa/backup；section 取值：
title/problem/method/results/conclusion/qa/backup（顺序不回跳）。tell 是口语
讲法（what-to-say），不与 bullets 逐字复述；speak_seconds 正页合计 ≤
time_minutes×60 秒；qa 每条带 30 秒应答骨架 {direct,evidence_page,limit}。

## result.json（交付汇总，模型直出）

```json
{
  "case_id": "…", "status": "success|partial|failed", "mode": "generate|edit|blank",
  "goal": "…", "audience": {"type": "…", "time_minutes": 20, "max_slides": 15},
  "narrative": "主线一句话（与材料贡献一致）",
  "slides": [{"index": 1, "title": "…", "claim": "…", "role": "…",
              "strength": "…", "figure_refs": ["fig1"], "evidence_refs": ["…"],
              "notes": "备注摘要"}],
  "coverage": {"thread": {"status": "ok|partial|missing", "file": "…"},
               "page_structure": {}, "figure_binding": {}, "narrative_logic": {},
               "template_compliance": {}, "export_rendering": {}},
  "thread": "…", "page_structure": "…", "figure_binding": "…",
  "narrative_logic": "…", "template_compliance": "…", "export_rendering": "…",
  "evidence_map": "evidence_map.json 路径",
  "sources": [{"file": "…", "role": "paper|template|start_deck", "note": "…"}],
  "uncertainty": [{"item": "…", "handling": "…"}],
  "change_records": [
    {"version": "v2", "what": "…", "why": "…",
     "diff": "build_report_edit.json per_slide_diff 摘要",
     "rollback": "把 versions/deck_v2.pptx 之前的快照复制回 deck.pptx 即回退",
     "per_page": [
       {"slide": 1, "before_title": "…", "after_title": "…",
        "changed": "改了什么（重写标题/要点/图绑定/备注）", "kept": "保留了什么（版式/非文本形状/页脚）"},
       {"slide": 2, "before_title": "…", "after_title": "…", "changed": "…", "kept": "…"}
     ]}
  ],
  "verification": [{"check": "…", "result": "pass|warn|fail", "detail": "…"}],
  "limits": ["…"], "outputs": {"deck": "…", "preview_pdf": "…", "preview_png": ["…"],
    "plan": "…", "ir": "…", "evidence_map": "…", "versions": "…"},
  "<output_contract 其余字段>": "有值或 missing_information + 说明"
}
```

coverage 六要素同时在 coverage 对象与结果根各写一份（评委按 result["answer"]
取也能拿到）。verification 逐项来自 verify_report.json，status 必须与自检一致。

**edit 模式的 change_records.per_page 是主流程必产物**：每页一行（页号、
改了什么、保留了什么），由 Agent 从 build_report 的 per_slide_diff 与
untouched_slides 逐页整理后写入 result.json——评委据此复核编辑过程；
verify.py 检查该表存在（缺失 = 硬伤 fail）。
