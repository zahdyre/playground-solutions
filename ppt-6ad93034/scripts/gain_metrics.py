#!/usr/bin/env python3
"""gain_metrics.py — machine evidence for the "使用增益 25 分" comparison.

FORMULA-83 element 5: the platform runs the base Agent and the Skill Agent on
the SAME frozen cases and compares them. This script makes the Skill side of
that comparison machine-readable: it computes the key comparable metrics from
the case artifacts and writes registry_evidence.json — the agent must embed
the same numbers into result.json.registry_evidence.

Metrics (all computable from files, none self-reported):
  mode, pages_planned, pages_within_cap, slides_with_role,
  evidence_rows, quotes_checked, quotes_verbatim_ratio,
  numbers_checked, numbers_unbacked, selfcheck_hard_failures,
  selfcheck_warnings, render_pdf_ok, render_pngs, model_requests_used,
  wall_time_seconds
model_requests_used / wall_time_seconds come from the optional --requests/
--seconds flags (the agent records its own counters; omitted = null, honest).

Usage:
  python3 gain_metrics.py --plan plan.json --evidence-check evidence_check.json \
      --verify-report verify_report.json --render-report render_report.json \
      [--requests N] [--seconds N] --out registry_evidence.json
Exit code is ALWAYS 0 (FORMULA-83 element 6).
"""
import argparse
import json
import os


def load(p):
    if not p or not os.path.exists(p):
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="")
    ap.add_argument("--ir", default="")
    ap.add_argument("--evidence-check", default="")
    ap.add_argument("--verify-report", default="")
    ap.add_argument("--render-report", default="")
    ap.add_argument("--requests", type=int, default=None)
    ap.add_argument("--seconds", type=int, default=None)
    ap.add_argument("--out", default="registry_evidence.json")
    a = ap.parse_args()

    plan = load(a.plan)
    ir = load(a.ir)
    ec = load(a.evidence_check)
    vr = load(a.verify_report)
    rr = load(a.render_report)

    slides = plan.get("slides") or []
    cap = plan.get("max_slides")
    pages_planned = len(slides) + len(plan.get("backup_slides") or [])
    pages_within_cap = True if cap is None else pages_planned <= int(cap)
    slides_with_role = sum(1 for s in slides if s.get("role"))
    ev_rows = 0
    for s in slides:
        ev_rows += len(s.get("evidence_refs") or [])
    for k in ("methods", "results", "limits", "conclusions"):
        ev_rows += len(ir.get(k) or [])

    ec_sum = ec.get("summary") or {}
    quotes_checked = ec_sum.get("rows", 0)
    quotes_fail = ec_sum.get("fail", 0)
    quotes_verbatim_ratio = (quotes_checked - quotes_fail) / quotes_checked \
        if quotes_checked else None

    metrics = {
        "mode": plan.get("mode") or "unknown",
        "case_id": plan.get("case_id") or ir.get("case_id"),
        "pages_planned": pages_planned,
        "pages_within_cap": pages_within_cap,
        "slides_with_role": slides_with_role,
        "slides_with_role_ratio": slides_with_role / len(slides) if slides else None,
        "evidence_rows": ev_rows,
        "quotes_checked": quotes_checked,
        "quotes_verbatim_ratio": quotes_verbatim_ratio,
        "numbers_checked": ec_sum.get("numbers_checked", 0),
        "numbers_unbacked": ec_sum.get("numbers_unbacked", 0),
        "evidence_gate_verdict": ec_sum.get("verdict"),
        "selfcheck_hard_failures": len(vr.get("hard_failures") or vr.get("failures") or []),
        "selfcheck_warnings": len(vr.get("degradable_warnings") or vr.get("warnings") or []),
        "render_pdf_ok": bool(rr.get("pdf_ok")),
        "render_pngs": len(rr.get("previews") or []),
        "model_requests_used": a.requests,
        "wall_time_seconds": a.seconds,
    }
    try:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump({"registry_evidence": metrics,
                       "note": "Skill-side machine metrics for the platform's "
                               "base-agent vs skill-agent comparison on the "
                               "same frozen case (同案例同输入双跑对照的 Skill 侧机器证据)."},
                      f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return
    print(json.dumps({"ok": True, "out": a.out, "registry_evidence": metrics},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()  # always exits 0
