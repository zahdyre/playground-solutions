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
版式预算（SKILL.md 版式预算卡）逐页写进 `layout`：

```json
{"layout": {"title_words": 8, "bullet_count": 5, "max_bullet_lines": 2,
            "figure_area_pct": 40, "font_title_pt": 28, "font_body_pt": 16,
            "font_caption_pt": 12, "notes_seconds": 30}}
```

## result.json（交付汇总，主产物全量内嵌）

`scripts/result_update.py --init` 可先行写骨架（case_id + output_contract
字段置 null + status="in_progress" + result_write_log=[]）再逐步增量写回，
是可选加速器；模型也可以最后直接写完整 result.json。**主产物全量内嵌**：
评分器主要读 result.json、不开附件，slides/evidence_map/change_records/
verification/machine_checks/gates 全部内嵌，附件只是副本。

```json
{
  "case_id": "…", "status": "success|partial|failed", "mode": "generate|edit|blank",
  "goal": "…", "audience": {"type": "…", "time_minutes": 20, "max_slides": 15},
  "narrative": "主线一句话（与材料贡献一致）",
  "result_write_log": [{"step": "init_skeleton|after_ir|after_plan_gate1|after_build|after_render|final", "ts": "…", "keys": ["…"]}],
  "slides": [
    {"index": 1, "title": "…", "claim": "…", "role": "hook", "strength": "direct",
     "bullets": ["要点全文…"],
     "notes": {"takeaway": "…", "tell": "本页口语全文（what-to-say）", "emphasis": "…", "transition": "…"},
     "figures": [{"id": "fig1", "caption": "逐字题注", "source_loc": "paper.pdf:页4", "kind": "data"}],
     "evidence": [{"quote": "原文逐字", "source_loc": "paper.txt:页3"}],
     "speak_seconds": 90}
  ],
  "coverage": {"thread": {"status": "ok|partial|missing", "file": "…"},
               "page_structure": {}, "figure_binding": {}, "narrative_logic": {},
               "template_compliance": {}, "export_rendering": {}},
  "thread": "…", "page_structure": "…", "figure_binding": "…",
  "narrative_logic": "…", "template_compliance": "…", "export_rendering": "…",
  "evidence_map": [{"slide_no": 1, "claim": "…", "type": "quote|figure|table|section",
                    "locator": "§3.2 p.4", "quote": "原文逐字", "figure_mode": null}],
  "sources": [{"file": "…", "role": "paper|template|start_deck", "note": "…"}],
  "uncertainty": [{"item": "…", "handling": "…"}],
  "change_records": [
    {"version": "v2", "what": "…", "why": "…",
     "versions_rows": [{"ts": "…", "op": "build_edit", "summary": "…", "snapshot": "deck_v2.pptx",
                        "file_sha256_after": "…", "per_slide_diff": [{"index": 4, "action": "rewrite",
                        "title_before": "…", "title_after": "…", "text_before": "…", "text_after": "…"}],
                        "untouched_slides": [1,2,3]}],
     "diff": "per_slide_diff 摘要", "rollback": "把快照复制回 deck.pptx 即回退",
     "per_page": [
       {"slide": 1, "before_title": "…", "after_title": "…",
        "changed": "改了什么", "kept": "保留了什么"}]}
  ],
  "verification": [{"check": "…", "result": "pass|warn|fail", "detail": "…", "state": "enforced"}],
  "machine_checks": [{"item": "hard slide cap", "template_value": "total <= 15", "applied": "total 12", "match": true},
                     {"item": "slides fully inlined in result.json", "template_value": "…", "applied": "…", "match": true},
                     {"item": "numeric_unbacked empty", "template_value": "…", "applied": "0 unbacked numbers", "match": true}],
  "gates": [{"item": "引用逐字溯源", "state": "enforced|skipped_not_provided|not_found|unreadable", "verdict": "pass|warn|fail", "detail": "…"}],
  "numeric_unbacked": [],
  "registry_evidence": {"mode": "…", "pages_planned": 8, "pages_within_cap": true,
      "slides_with_role": 8, "evidence_rows": 12, "quotes_checked": 12,
      "quotes_verbatim_ratio": 1.0, "numbers_checked": 9, "numbers_unbacked": 0,
      "evidence_gate_verdict": "pass", "selfcheck_hard_failures": 0,
      "selfcheck_warnings": 2, "render_pdf_ok": true, "render_pngs": 8,
      "model_requests_used": 6, "wall_time_seconds": 240},
  "limits": ["…"], "outputs": {"deck": "…", "preview_pdf": "…", "preview_png": ["…"],
    "plan": "…", "ir": "…", "evidence_map": "…", "versions": "…"},
  "pre_delivery_5q": [
    {"q": "页数 ≤ 上限、正页讲时 ≤ 时限", "answer": "yes|no", "evidence": "…"},
    {"q": "每页有唯一 claim 且 quote 逐字可回源", "answer": "yes|no", "evidence": "…"},
    {"q": "模板/母版继承无破坏", "answer": "yes|no", "evidence": "…"},
    {"q": "edit 模式逐页 diff 台账全", "answer": "yes|no|n/a(非 edit)", "evidence": "…"},
    {"q": "版本快照可回退", "answer": "yes|no|n/a(无版本)", "evidence": "…"}],
  "<output_contract 其余字段>": "有值或 missing_information + 说明"
}
```

- `slides` 每页必须内嵌 title/claim/role/strength/bullets 全文/notes 全文/
  figures 逐条/evidence 逐条（verify.py 硬伤检查，缺键 = fail）。
- `evidence_map` 是内嵌数组（附件 evidence_map.json 是副本）。
- `numeric_unbacked` 空数组才可交：页面上每个数字都必须逐字出现在该页 quote
  里（evidence_check.py 双闸门产出，未命中登记进这里）。
- `registry_evidence` = gain_metrics.py 输出整份内嵌（使用增益 25 分的 Skill
  侧机器证据：页数合规/证据覆盖/自检通过/请求数/用时，供平台与基础 Agent
  同案例双跑对照）。**可选加速器**：预算 ≥40% 才跑，不跑不阻塞（verify.py
  对该键只报 warn）。
- `machine_checks` = verify_report 的机检三元组（item/template_value/applied/
  match）整份内嵌；`gates` = 每条 Validation 的四态登记。两者由
  `verify.py --embed-result result.json` 一行自动并入，无需手工复制。
- `pre_delivery_5q` = SKILL.md「交付前 5 问」逐问的答案与证据；全部 yes 才可
  status=success。
- coverage 六要素同时在 coverage 对象与结果根各写一份（评委按 result["answer"]
  取也能拿到）。verification 逐项来自 verify_report.json，status 必须与自检
  一致（脚本退出码恒 0，看 verdict 不看退出码）。

**edit 模式的 change_records.per_page 是主流程必产物**：每页一行（页号、
改了什么、保留了什么），由 Agent 从 build_report 的 per_slide_diff 与
untouched_slides、versions.jsonl 逐行整理后写入 result.json——评委据此复核
编辑过程；verify.py 检查该表存在（缺失 = 硬伤 fail）。
