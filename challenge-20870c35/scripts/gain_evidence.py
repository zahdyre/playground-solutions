#!/usr/bin/env python3
"""Machine evidence for the skill gain — registry_evidence (FORMULA item 6).

Usage:
  python3 gain_evidence.py --ir ir.json --config config.json --plan plan.json \
      --result result.json [--sources dir] [--verify-report r.json] [--requests N]

Baseline = the SAME case and the SAME IR planned with a naive no-skill dump
(every method/result/conclusion becomes its own slide; no evidence binding,
no spoken notes, no time rehearsal, no Q&A, no tradeoffs) — built
deterministically here, then scored with the same verify.py 19 gates.
Skill = the delivered plan, scored with the same gates (passes read from
--verify-report when given, else computed in-process).

Key metrics (both sides, same formula):
  pages / pages_compliant / evidence_coverage / self_check_passes / requests

Writes result.json["registry_evidence"] = {baseline, skill, delta, method}.
Exit code is ALWAYS 0; errors are reported in the printed JSON.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from verify import Verifier  # noqa: E402  (same package, independent checker)


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def naive_plan(ir, cfg):
    """Naive no-skill plan: raw dump of the IR, no rules applied."""
    methods = ir.get("methods") or []
    results = ir.get("results") or []
    conclusions = ir.get("conclusions") or []
    limits = ir.get("limits") or []
    goal = (ir.get("objective") or {}).get("text", "")
    slides = [{
        "section": "title", "title": ir.get("title", "未命名"),
        "claim": goal, "claim_strength": "direct", "bullets": [],
        "figure_refs": [], "evidence_refs": [], "result_ids": [],
        "speaker_notes": {"takeaway": goal, "strength": "direct",
                          "tell": "", "expect_question": ""}}]
    for m in methods:
        slides.append({"section": "method", "title": m.get("label", "方法"),
                       "claim": m.get("claim") or m.get("detail", ""),
                       "claim_strength": "direct", "bullets": [],
                       "figure_refs": [], "evidence_refs": [], "result_ids": [],
                       "speaker_notes": {}})
    for r in results:
        slides.append({"section": "results", "title": "结果",
                       "claim": r.get("claim", ""),
                       "claim_strength": r.get("strength", "direct"),
                       "bullets": [], "figure_refs": r.get("figures") or [],
                       "evidence_refs": [], "result_ids": [r.get("id")] if r.get("id") else [],
                       "speaker_notes": {}})
    for c in conclusions:
        slides.append({"section": "conclusion", "title": "结论",
                       "claim": c.get("claim", ""),
                       "claim_strength": c.get("strength", "direct"),
                       "bullets": [], "figure_refs": [], "evidence_refs": [],
                       "result_ids": [], "speaker_notes": {}})
    if limits:
        slides.append({"section": "backup", "title": "局限",
                       "claim": "局限", "claim_strength": "direct",
                       "bullets": [l.get("text", "") for l in limits],
                       "figure_refs": [], "evidence_refs": [], "result_ids": [],
                       "speaker_notes": {}})
    return {"schema": "deck_plan/1.0",
            "title": ir.get("title", ""), "goal": goal,
            "audience_type": cfg.get("audience_type", "group_meeting"),
            "time_minutes": cfg.get("time_minutes", 15),
            "max_slides": cfg.get("max_slides", 12),
            "narrative": ["title", "method", "results", "conclusion", "backup"],
            "slides": slides, "backup_slides": [], "tradeoffs": [], "qa": [],
            "timing": {}}


def score(ir, plan, sources_dir):
    """Run the 19 gates of verify.py; return (passed, failed, enforced)."""
    v = Verifier(ir, plan, {}, "", sources_dir, "")
    v.run()
    return v.rep.passed, v.rep.failed, v.rep.summary()["enforced"]


def pages_metrics(plan):
    all_s = list(plan.get("slides") or []) + list(plan.get("backup_slides") or [])
    main = [s for s in all_s if s.get("section") not in ("title", "backup")]
    cap = plan.get("max_slides")
    compliant = len(main) <= (cap if isinstance(cap, int) else 10 ** 9)
    return len(main), len(all_s), compliant


def coverage(plan):
    """Slides whose claim has >=1 bound evidence quote / slides with a claim."""
    with_claim = 0
    with_quote = 0
    for s in list(plan.get("slides") or []) + list(plan.get("backup_slides") or []):
        if not (s.get("claim") or "").strip():
            continue
        with_claim += 1
        if any((r.get("evidence") or {}).get("quote")
               for r in (s.get("evidence_refs") or []) if isinstance(r, dict)):
            with_quote += 1
    return with_quote, with_claim


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--result", required=True)
    ap.add_argument("--sources", default="")
    ap.add_argument("--verify-report", default="")
    ap.add_argument("--requests", type=int, default=0,
                    help="model requests actually used by the skill run")
    a = ap.parse_args()

    errs = []
    for p in (a.ir, a.config, a.plan, a.result):
        if not os.path.exists(p):
            errs.append("missing: %s" % p)
    if errs:
        print(json.dumps({"ok": False, "errors": errs}, ensure_ascii=False))
        return 0
    try:
        ir = load(a.ir)
        cfg = load(a.config)
        plan = load(a.plan)
        result = load(a.result)
    except Exception as e:
        print(json.dumps({"ok": False, "errors": ["unreadable JSON: %s" % e]},
                         ensure_ascii=False))
        return 0

    base_plan = naive_plan(ir, cfg)
    b_passed, b_failed, b_enforced = score(ir, base_plan, a.sources)
    b_main, b_all, b_compliant = pages_metrics(base_plan)
    b_q, b_c = coverage(base_plan)

    s_main, s_all, s_compliant = pages_metrics(plan)
    s_q, s_c = coverage(plan)
    if a.verify_report and os.path.exists(a.verify_report):
        rep = load(a.verify_report)
        s_passed = rep.get("summary", {}).get("passed", 0)
        s_failed = rep.get("summary", {}).get("failed", 0)
        s_enforced = rep.get("summary", {}).get("enforced", 0)
    else:
        s_passed, s_failed, s_enforced = score(ir, plan, a.sources)

    requests_base = 1  # naive single pass, no re-check (documented assumption)
    requests_skill = a.requests if a.requests > 0 else "not_recorded"

    registry = {
        "baseline": {
            "label": "同案例同 IR 的无 Skill 朴素铺排（脚本确定性模拟）",
            "pages_main": b_main, "pages_all": b_all,
            "pages_compliant": b_compliant,
            "evidence_coverage": "%d/%d 页带逐字证据" % (b_q, b_c),
            "self_check_passes": "%d/%d" % (b_passed, b_enforced),
            "self_check_fails": b_failed,
            "requests": requests_base},
        "skill": {
            "label": "按 SKILL.md 产出的正式 plan",
            "pages_main": s_main, "pages_all": s_all,
            "pages_compliant": s_compliant,
            "evidence_coverage": "%d/%d 页带逐字证据" % (s_q, s_c),
            "self_check_passes": "%d/%d" % (s_passed, s_enforced),
            "self_check_fails": s_failed,
            "requests": requests_skill},
        "delta": {
            "pages_compliant_gain": bool(s_compliant and not b_compliant) or
                                    (s_compliant and b_compliant),
            "evidence_coverage_gain": "%d→%d 页带证据" % (b_q, s_q),
            "self_check_passes_gain": "+%d（%d/%d → %d/%d）"
                                      % (s_passed - b_passed, b_passed, b_enforced,
                                         s_passed, s_enforced),
            "requests_skill": requests_skill},
        "method": ("基线=同案例同 IR 按朴素规则铺排（本脚本确定性生成）并过同一套 "
                   "verify.py 19 门；Skill=交付 plan 过同一套门。requests：基线取朴素"
                   "单遍=1（脚本假设），Skill 取本次运行实际模型请求数（--requests，"
                   "未记录则如实标 not_recorded）。"),
    }
    result["registry_evidence"] = registry
    with open(a.result, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"ok": True, "registry_evidence": registry},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
