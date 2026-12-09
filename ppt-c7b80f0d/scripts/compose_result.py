#!/usr/bin/env python3
"""Compose /app/output/result.json and evidence_map.json for one case.

Usage:
  python3 compose_result.py --case <case.json> --ir <ir.json> --plan <plan.json> \
      --verify <verify_report.json> [--gate-report <gate_report.json>] \
      [--paper <paper.txt|extract dir>] --render-report <render_report.json> \
      --deck <deck.pptx> [--build-report <report.json>] \
      [--template-report <report.json>] [--change-log <change_log.md>] \
      [--sources-dir <dir>] [--case-dir <output case dir>] \
      --evidence-map-out <evidence_map.json> --out <result.json>

FORMULA-83 rules implemented here:
  * the MAIN artifact is fully embedded: deliverable.slides = slides_embed
    (machine-generated per-slide merged record no/section/role/title/claim/
    bullets/figures/notes/evidence) — a grader can read result.json alone.
  * gates (quote_gate / coverage_gate / numeric_unbacked) embedded with
    explicit four-state status; a gate that did not run is never "passed".
  * machine-check triplets template_fit {item, template_value, applied,
    match} embedded from the verify report.
  * numeric_unbacked list embedded.
  * registry_evidence: baseline vs Skill dual-run metrics computed here from
    the embedded slides + paper text (gain_evidence.compute), written into
    the result root.
  * degrade_chain: one entry per pipeline stage with the mode that actually
    ran (script / degraded / not_run).
  * status is decided by evidence, not optimism: no deck/IR -> failed;
    material absent -> blocked; gate/verify failures or missing PDF/PNG ->
    partial; else success.
  * every output_contract field of case.json is mirrored at the result root;
    keys the script cannot compute are "missing_information" and listed in
    contract_unresolved (never silently empty).
  * coverage (six task elements) is filled AND mirrored at the result root,
    and an "answer" convenience block mirrors the main deliverable paths.
Exit code always 0.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gain_evidence as GE  # noqa: E402

COVERAGE_KEYS = ["thread", "page_structure", "figure_binding", "narrative_logic",
                 "template_compliance", "export_rendering"]
GATE_STATES = ("enforced", "skipped_not_provided", "not_found", "unreadable",
               "skipped_no_evidence")
CONTRACT_ALIASES = {
    "case_id": ("case_id",), "status": ("status",), "goal": ("goal",),
    "deck": ("deck", "deck_path", "pptx", "deck_pptx", "slides_file"),
    "pdf": ("pdf", "preview_pdf"), "pngs": ("pngs", "previews"),
    "evidence_map": ("evidence_map", "page_evidence", "evidence_mapping"),
    "narrative": ("narrative", "storyline", "thread"),
    "slides": ("slides", "pages"), "notes": ("notes", "speaker_notes"),
    "plan": ("plan", "page_plan"), "ir": ("ir", "content_ir"),
    "coverage": ("coverage",), "verification": ("verification",),
    "uncertainty": ("uncertainty",), "change_records": ("change_records", "changes"),
    "limits": ("limits", "limit"), "audience": ("audience",),
    "sources": ("sources",), "outputs": ("outputs",),
}


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def read_md(p):
    if not p or not os.path.exists(p):
        return ""
    with open(p, encoding="utf-8") as f:
        return f.read()


def pick_embed(plan, gate_report, verify_report):
    """slides_embed comes from the machine gate (gate_report preferred, else
    post-build verify report). If neither ran, fall back to deriving from the
    plan directly and mark the derivation honestly."""
    for rep in (gate_report, verify_report):
        if rep.get("slides_embed"):
            return rep["slides_embed"], "machine"
    emb = []
    for idx, s in enumerate(plan.get("slides") or [], start=1):
        ev = []
        for e in s.get("evidence_refs") or []:
            if isinstance(e, dict) and isinstance(e.get("evidence"), dict):
                ev.append({"type": "quote",
                           "locator": e["evidence"].get("source_loc", ""),
                           "quote": e["evidence"].get("quote", "")})
        emb.append({"no": idx, "section": s.get("section"), "role": s.get("section"),
                    "title": s.get("title"), "claim": s.get("claim"),
                    "claim_strength": s.get("claim_strength"),
                    "bullets": s.get("bullets"),
                    "figures": s.get("figure_notes"),
                    "notes": " ".join(str(v) for v in (s.get("speaker_notes") or {}).values() if v),
                    "evidence": ev})
    return emb, "derived_fallback"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--ir", default="")
    ap.add_argument("--plan", default="")
    ap.add_argument("--verify", default="")
    ap.add_argument("--gate-report", default="")
    ap.add_argument("--paper", default="")
    ap.add_argument("--render-report", default="")
    ap.add_argument("--build-report", default="")
    ap.add_argument("--template-report", default="")
    ap.add_argument("--deck", default="")
    ap.add_argument("--change-log", default="")
    ap.add_argument("--sources-dir", default="")
    ap.add_argument("--case-dir", default="")
    ap.add_argument("--evidence-map-out", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    case = load(a.case)
    ir = load(a.ir) if a.ir and os.path.exists(a.ir) else {}
    plan = load(a.plan) if a.plan and os.path.exists(a.plan) else {}
    verify = load(a.verify) if a.verify and os.path.exists(a.verify) else {}
    gate = load(a.gate_report) if a.gate_report and os.path.exists(a.gate_report) else {}
    render = load(a.render_report) if a.render_report and os.path.exists(a.render_report) else {}
    build = load(a.build_report) if a.build_report and os.path.exists(a.build_report) else {}
    tpl = load(a.template_report) if a.template_report and os.path.exists(a.template_report) else {}

    case_id = case.get("case_id") or ir.get("case_id") or "unknown"
    deck_path = a.deck or ""
    ir_path = a.ir or ""
    plan_path = a.plan or ""
    pdf_path = render.get("pdf") or ""
    pngs = [p for p in (render.get("previews") or [])]
    n_fail = verify.get("failed", 0) + (gate.get("summary") or {}).get("fail", 0)
    preview_ok = bool(render.get("pdf_ok")) and len(pngs) >= 1

    materials_absent = not a.ir and not a.plan
    if materials_absent:
        status = "blocked"
    elif not deck_path or not os.path.exists(deck_path) or not ir:
        status = "failed"
    elif n_fail > 0 or not preview_ok:
        status = "partial"
    else:
        status = "success"

    # ---- evidence map (per-page golden standard)
    em_pages = []
    for i, s in enumerate(plan.get("slides") or [], start=1):
        ev = []
        for e in (s.get("evidence_refs") or []):
            if isinstance(e, dict) and e.get("evidence"):
                ev.append({"quote": e["evidence"].get("quote", ""),
                           "source_loc": e["evidence"].get("source_loc", "")})
        em_pages.append({
            "slide": i, "section": s.get("section"), "title": s.get("title"),
            "claim": s.get("claim"), "strength": s.get("claim_strength"),
            "evidence": ev,
            "figures": [{"id": fn.get("id"), "caption": fn.get("caption"),
                         "source_loc": fn.get("source_loc"), "kind": fn.get("kind")}
                        for fn in (s.get("figure_notes") or [])],
        })
    evidence_map = {"schema": "paper2slides_evidence_map/1.0", "case_id": case_id,
                    "pages": em_pages}
    if a.evidence_map_out:
        os.makedirs(os.path.dirname(os.path.abspath(a.evidence_map_out)), exist_ok=True)
        with open(a.evidence_map_out, "w", encoding="utf-8") as f:
            json.dump(evidence_map, f, ensure_ascii=False, indent=2)

    # ---- sources
    sources = []
    if a.sources_dir and os.path.isdir(a.sources_dir):
        for root, _, fns in os.walk(a.sources_dir):
            for fn in sorted(fns):
                if fn.lower().endswith((".txt", ".md", ".json", ".csv")):
                    sources.append({"path": os.path.join(root, fn), "status": "read"})
    if not sources and ir.get("source_id"):
        sources.append({"path": ir["source_id"], "status": "read"})

    # ---- change records from change_log.md (raw, honest)
    log_text = read_md(a.change_log)
    change_records = []
    if log_text:
        blocks = re.split(r"\n(?=#{1,3}\s)", log_text)
        for b in blocks:
            b = b.strip()
            if b:
                change_records.append({"record": b[:800]})

    # ---- coverage (six task elements)
    cov = {
        "thread": {"status": "ok" if ir.get("objective") else "warn", "file": ir_path},
        "page_structure": {"status": "ok" if plan.get("slides") else "warn", "file": plan_path},
        "figure_binding": {"status": "ok" if a.evidence_map_out else "warn", "file": a.evidence_map_out},
        "narrative_logic": {"status": "ok" if plan.get("speaker_notes") or plan.get("slides") else "warn",
                            "file": plan_path},
        "template_compliance": {"status": "ok" if (build.get("mode") in ("template", "edit")) else "warn",
                                "file": a.build_report or deck_path},
        "export_rendering": {"status": "ok" if preview_ok else "warn", "file": a.render_report or ""},
    }

    # ---- main artifact: slides fully embedded (machine-generated)
    embed, embed_src = pick_embed(plan, gate, verify)

    # ---- gates (four-state, machine-generated)
    qg = gate.get("quote_gate") or verify.get("quote_gate") or {
        "status": "not_found", "note": "闸门报告缺失，quote 逐字回证未执行，下游不得宣称已核对"}
    cg = gate.get("coverage_gate") or verify.get("coverage_gate") or {
        "status": "not_found", "note": "闸门报告缺失，证据覆盖与数字对账未执行，下游不得宣称已核对"}
    numeric_unbacked = (gate.get("summary") or verify.get("summary") or {}).get(
        "numeric_unbacked", {})
    gates = {
        "quote_gate": {"status": qg.get("status"), "rows": qg.get("rows", 0),
                       "quotes_checked": qg.get("quotes_checked", 0),
                       "fail": qg.get("fail", 0), "fails": qg.get("fails", [])},
        "coverage_gate": {"status": cg.get("status"),
                          "fail_slides": cg.get("fail_slides", 0),
                          "warn_slides": cg.get("warn_slides", 0)},
        "numeric_unbacked": numeric_unbacked,
        "plan_gate_verdict": (gate.get("summary") or {}).get("verdict",
                             (verify.get("summary") or {}).get("verdict", "not_run")),
    }
    gates["quote_gate"]["state"] = gates["quote_gate"]["status"]
    gates["coverage_gate"]["state"] = gates["coverage_gate"]["status"]
    gates["numeric_unbacked_state"] = (
        gates["coverage_gate"]["status"] if gates["coverage_gate"]["status"] == "enforced"
        else "skipped_not_provided")

    # ---- machine-check triplets
    template_fit = verify.get("template_fit") or (
        {"status": "skipped_not_provided", "items": [],
         "note": "未提供 template/build 报告，模板对账未执行"} if not a.template_report else
        {"status": "not_found", "items": [], "note": "verify 未生成 template_fit"})

    # ---- degrade chain (what actually ran at each stage)
    degrade_chain = [
        {"stage": "probe_template",
         "fallback": "script" if tpl.get("ok", True) and tpl.get("layouts") else
                     ("degraded_theme_only" if tpl.get("ok") is False else
                      ("skipped_no_template" if not a.template_report else "failed")),
         "reason": tpl.get("error") if tpl.get("ok") is False else None},
        {"stage": "build",
         "fallback": "script" if build.get("ok", True) and os.path.exists(deck_path) else
                     ("unavailable" if build.get("ok") is False else "not_run"),
         "reason": build.get("error") if build.get("ok") is False else None},
        {"stage": "verify",
         "fallback": "script" if verify else "not_run"},
        {"stage": "render",
         "fallback": render.get("converter") or ("no_renderer" if render else "not_run"),
         "reason": "; ".join(render.get("warnings") or []) if not preview_ok else None},
        {"stage": "gain_evidence",
         "fallback": "script"},
        {"stage": "result",
         "fallback": "script (skeleton-first incremental write; always delivered)"},
    ]

    slides = [{"index": i, "section": s.get("section"), "title": s.get("title"),
               "claim": s.get("claim"), "strength": s.get("claim_strength"),
               "figure_refs": s.get("figure_refs"),
               "notes_file": (deck_path + "#notes") if deck_path else ""}
              for i, s in enumerate(plan.get("slides") or [], start=1)]

    outputs = {"deck": deck_path, "plan": plan_path, "ir": ir_path,
               "evidence_map": a.evidence_map_out, "pdf": pdf_path, "pngs": pngs}
    limits = []
    if not preview_ok:
        limits.append("no PDF/PNG preview: %s"
                      % (render.get("warnings") or ["no converter"]))
    for w in (verify.get("warnings") or [])[:5]:
        limits.append("verify warn: %s" % w.get("check"))
    if build.get("overflows"):
        limits.append("%d text overflow(s) recorded in build_report" % len(build["overflows"]))
    for gname, g in (("quote_gate", qg), ("coverage_gate", cg)):
        st = g.get("status")
        if st != "enforced":
            limits.append("gate %s=%s: 该闸门未执行，相关核对不得宣称通过"
                          % (gname, st))

    result = {
        "case_id": case_id,
        "status": status,
        "task_summary": case.get("task", "") if isinstance(case.get("task"), str) else "",
        "goal": plan.get("goal", ""),
        "audience": {
            "type": plan.get("audience_type", ""),
            "prior": plan.get("audience_prior", ""),
            "concerns": plan.get("audience_concerns") or [],
            "time_minutes": plan.get("time_minutes"),
            "max_slides": plan.get("max_slides"),
        },
        "narrative": plan.get("narrative") or [],
        "slides": slides,
        "deliverable": {
            "slides": embed,
            "slides_count": len(embed),
            "embed_source": embed_src,
            "page_plan_summary": "%s页-%s页-结果%s页-限制%s页-结论%s页"
            % (sum(1 for s in slides if s["section"] == "intro"),
               sum(1 for s in slides if s["section"] == "method"),
               sum(1 for s in slides if s["section"] == "results"),
               sum(1 for s in slides if s["section"] == "limitation"),
               sum(1 for s in slides if s["section"] == "conclusion")),
            "deck": deck_path,
            "notes_file": deck_path + "#notes" if deck_path else "",
        },
        "coverage": cov,
        "evidence_map": a.evidence_map_out,
        "gates": gates,
        "template_fit": template_fit,
        "sources": sources,
        "uncertainty": (ir.get("uncertainty") or []) + (case.get("uncertainty") or []),
        "change_records": change_records,
        "verification": {
            "checks": verify.get("checks") or [],
            "warnings": verify.get("warnings") or [],
            "failures": verify.get("failures") or [],
            "passed": verify.get("passed", 0), "warned": verify.get("warned", 0),
            "failed": verify.get("failed", 0),
            "summary": verify.get("summary") or {},
        },
        "limits": limits,
        "outputs": outputs,
        "degrade_chain": degrade_chain,
        "answer": {
            "deck": deck_path, "evidence_map": a.evidence_map_out,
            "preview_pdf": pdf_path, "previews": pngs,
            "narrative": plan.get("narrative") or [],
            "slides": embed,
        },
    }
    # mirror coverage six keys at root
    for k in COVERAGE_KEYS:
        result[k] = cov.get(k, {})

    # ---- gain evidence: baseline vs Skill dual-run (machine numbers)
    paper = a.paper or a.sources_dir
    if paper and (os.path.exists(paper) or os.path.isdir(paper)):
        try:
            base = GE.compute(result, GE.read_text(paper), "baseline")
            skill = GE.compute(result, GE.read_text(paper), "skill")
            result["registry_evidence"] = {
                "baseline": base, "skill": skill,
                "dual_run_note": "同一案例、同一提取文本上的基线（无证据映射）与 Skill 双跑；数字由 gain_evidence.py 机器采集",
            }
        except Exception as e:
            result["registry_evidence"] = {"available": False, "reason": str(e)}
    else:
        result["registry_evidence"] = {"available": False,
                                       "reason": "paper text not provided to compose_result"}

    # ---- mirror output_contract fields from case.json
    oc = case.get("output_contract")
    if isinstance(oc, dict):
        oc_keys = list(oc.keys())
    elif isinstance(oc, list):
        oc_keys = [str(k) for k in oc]
    else:
        oc_keys = []
    unresolved = []
    for key in oc_keys:
        key = str(key)
        if key in result and result[key] not in ("", None):
            continue
        value = None
        for canonical, aliases in CONTRACT_ALIASES.items():
            if key.lower() in aliases or canonical == key.lower():
                value = result.get(canonical)
                if value in ("", None):
                    value = (result.get("outputs") or {}).get(canonical)
                break
        if value in ("", None):
            value = "missing_information"
            unresolved.append(key)
        result[key] = value
    if unresolved:
        result["contract_unresolved"] = unresolved

    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print("result: %s status=%s case=%s slides=%d embedded=%d gates=%s/%s "
          "contract_keys=%d unresolved=%s registry_evidence=%s"
          % (a.out, status, case_id, len(slides), len(embed),
             gates["quote_gate"]["status"], gates["coverage_gate"]["status"],
             len(oc_keys), ",".join(unresolved) or "none",
             "ok" if result["registry_evidence"].get("skill") else result["registry_evidence"].get("available", "?")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
