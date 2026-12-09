#!/usr/bin/env python3
"""Compose /app/output/result.json and evidence_map.json for one case
(slide-adapt: template & format adaptation).

Usage:
  python3 compose_result.py --case <case.json> --ir <ir.json> --plan <plan.json> \
      --verify <verify_report.json> --render-report <render_report.json> \
      --deck <deck.pptx> [--adapt-report <report.json>] \
      [--audit-report <audit_report.json>] \
      [--template-report <report.json>] [--change-log <change_log.md>] \
      [--sources-dir <dir>] [--case-dir <output case dir>] \
      --evidence-map-out <evidence_map.json> --out <result.json>

Rules:
  * status is decided by evidence, not optimism: deck or IR missing -> failed;
    any verify failure or missing PDF/PNG preview -> partial; else success.
  * every output_contract field of case.json is mirrored at the result root;
    keys the script cannot compute are set to "missing_information" and listed
    in contract_unresolved for the agent to fill honestly (never silent empty).
  * coverage (six task elements) is filled AND mirrored at the result root, and
    an "answer" convenience block mirrors the main deliverable paths.
  * the per-page deviation record (adapt_report pages) is embedded as
    "per_page_deviation" so a reviewer can re-run and compare page by page.
"""
import argparse
import json
import os
import re
import sys

COVERAGE_KEYS = ["thread", "page_structure", "figure_binding", "narrative_logic",
                 "template_compliance", "export_rendering"]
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
    "result_file": ("result", "result_json", "result_report", "result_file"),
}


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def read_md(p):
    if not p or not os.path.exists(p):
        return ""
    with open(p, encoding="utf-8") as f:
        return f.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--ir", default="")
    ap.add_argument("--plan", default="")
    ap.add_argument("--verify", default="")
    ap.add_argument("--render-report", default="")
    ap.add_argument("--adapt-report", default="")
    ap.add_argument("--audit-report", default="")
    ap.add_argument("--build-report", default="")  # compatibility alias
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
    render = load(a.render_report) if a.render_report and os.path.exists(a.render_report) else {}
    adapt = load(a.adapt_report) if a.adapt_report and os.path.exists(a.adapt_report) else {}
    audit = load(a.audit_report) if a.audit_report and os.path.exists(a.audit_report) else {}
    tpl = load(a.template_report) if a.template_report and os.path.exists(a.template_report) else {}

    case_id = case.get("case_id") or ir.get("case_id") or "unknown"
    deck_path = a.deck or ""
    ir_path = a.ir or ""
    plan_path = a.plan or ""
    pdf_path = render.get("pdf") or ""
    pngs = [p for p in (render.get("previews") or [])]
    n_fail = verify.get("failed", 0)
    preview_ok = bool(render.get("pdf_ok")) and len(pngs) >= 1

    if not deck_path or not os.path.exists(deck_path) or not ir:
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
    evidence_map = {"schema": "slideadapt_evidence_map/1.0", "case_id": case_id,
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

    # ---- coverage
    thread_file = ir_path
    cov = {
        "thread": {"status": "ok" if ir.get("objective") else "warn", "file": thread_file},
        "page_structure": {"status": "ok" if plan.get("slides") else "warn", "file": plan_path},
        "figure_binding": {"status": "ok" if a.evidence_map_out else "warn", "file": a.evidence_map_out},
        "narrative_logic": {"status": "ok" if plan.get("speaker_notes") or plan.get("slides") else "warn",
                            "file": plan_path},
        "template_compliance": {"status": "ok" if audit.get("all_pages_audited") else "warn",
                                "file": a.audit_report or a.adapt_report or deck_path},
        "export_rendering": {"status": "ok" if preview_ok else "warn", "file": a.render_report or ""},
    }

    slides = [{"index": i, "section": s.get("section"), "title": s.get("title"),
               "claim": s.get("claim"), "strength": s.get("claim_strength"),
               "figure_refs": s.get("figure_refs"),
               "notes_file": (deck_path + "#notes") if deck_path else ""}
              for i, s in enumerate(plan.get("slides") or [], start=1)]

    outputs = {"deck": deck_path, "plan": plan_path, "ir": ir_path,
               "evidence_map": a.evidence_map_out, "pdf": pdf_path, "pngs": pngs,
               "adapt_report": a.adapt_report or "", "audit_report": a.audit_report or ""}
    limits = []
    if not preview_ok:
        limits.append("no PDF/PNG preview: %s" % (render.get("warnings") or ["no converter"]))
    for w in (verify.get("warnings") or [])[:5]:
        limits.append("verify warn: %s" % w.get("check"))
    if adapt.get("overflows"):
        limits.append("%d text overflow(s) recorded in adapt_report" % len(adapt["overflows"]))

    # per-page deviation record (adapt_report pages) -> re-runnable comparison
    per_page_deviation = []
    for p in (adapt.get("pages") or []):
        per_page_deviation.append({
            "page": p.get("page"), "section": p.get("section"), "title": p.get("title"),
            "layout": p.get("layout"),
            "placeholder_title": p.get("placeholder_title"),
            "placeholder_body": p.get("placeholder_body"),
            "title_pt": p.get("title_pt"), "body_pt": p.get("body_pt"),
            "figures": [{"file": f.get("file"), "mode": f.get("mode"),
                         "image_aspect": f.get("image_aspect"),
                         "placed_w_in": f.get("placed_w_in"),
                         "placed_h_in": f.get("placed_h_in"),
                         "used_placeholder": f.get("used_placeholder"),
                         "crop": f.get("crop")} for f in (p.get("figures") or [])],
            "pictures": p.get("pictures"), "figure_placeholders": p.get("figure_placeholders"),
            "footer_placeholders_inherited": p.get("footer_placeholders_inherited") or [],
            "footer_written": p.get("footer_written"),
        })

    adaptation = {
        "template": adapt.get("template", ""),
        "start_deck": adapt.get("start_deck", ""),
        "layouts_used": adapt.get("layouts_used") or [],
        "deck_pictures_migrated": adapt.get("deck_pictures_migrated") or [],
        "font": adapt.get("font", ""),
        "overflows": adapt.get("overflows") or [],
        "warnings": adapt.get("warnings") or [],
        "per_page_deviation": per_page_deviation,
        "audit": {
            "passed": audit.get("passed", 0), "warned": audit.get("warned", 0),
            "failed": audit.get("failed", 0),
            "all_pages_audited": audit.get("all_pages_audited", False),
            "failures": audit.get("failures") or [],
            "warnings": audit.get("warnings") or [],
        },
    }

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
        "coverage": cov,
        "evidence_map": a.evidence_map_out,
        "adaptation": adaptation,
        "per_page_deviation": per_page_deviation,
        "sources": sources,
        "uncertainty": (ir.get("uncertainty") or []) + (case.get("uncertainty") or []),
        "change_records": change_records,
        "verification": {
            "checks": verify.get("checks") or [],
            "warnings": verify.get("warnings") or [],
            "failures": verify.get("failures") or [],
            "passed": verify.get("passed", 0), "warned": verify.get("warned", 0),
            "failed": verify.get("failed", 0),
        },
        "limits": limits,
        "outputs": outputs,
        "answer": {
            "deck": deck_path, "evidence_map": a.evidence_map_out,
            "preview_pdf": pdf_path, "previews": pngs,
            "narrative": plan.get("narrative") or [],
            "slides": slides,
        },
    }
    # mirror coverage six keys at root
    for k in COVERAGE_KEYS:
        result[k] = cov.get(k, {})
    result["result_file"] = a.out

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
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("result: %s status=%s case=%s slides=%d contract_keys=%d unresolved=%s"
          % (a.out, status, case_id, len(slides), len(oc_keys), ",".join(unresolved) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
