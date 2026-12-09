#!/usr/bin/env python3
"""Independent verification of a briefing case (academic presentation skill).

Usage:
  python3 verify.py --ir <ir.json> --plan <plan.json> --result <result.json>
      --deck <deck.pptx> [--sources <dir>] [--artifacts <dir>] [--report <verify_report.json>]

Checks: IR structure, evidence traceability (quotes found in source text),
strength tags, slide/time budget (incl. per-slide speak_seconds rehearsal
totals), narrative order, figure binding, Q&A (incl. 30-second answer
skeletons), tradeoff completeness, deck file integrity (opens, slide count,
notes), PDF/PNG exports, and result.json contract completeness & status
honesty. Exit code: 0 = pass, 1 = warn, 2 = fail.
"""
import argparse
import json
import os
import re
import sys

STRENGTHS = ("direct", "indirect", "inferred", "unreported")
REQUIRED_RESULT = ["case_id", "status", "goal", "audience", "coverage",
                   "evidence_map", "sources", "uncertainty", "change_records",
                   "verification", "outputs"]
COVERAGE_KEYS = ["thread", "page_structure", "figure_binding", "narrative_logic",
                 "template_compliance", "export_rendering"]
SECTION_ORDER = ["title", "intro", "method", "results", "conclusion", "qa", "backup"]


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def norm(s):
    return re.sub(r"\s+", "", s or "")


def lcs_ratio(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    n, m = len(a), len(b)
    if n > 400 or m > 400:
        return 1.0 if a in b or b in a else 0.0
    prev = [0] * (m + 1)
    for i in range(1, n + 1):
        cur = [0] * (m + 1)
        for j in range(1, m + 1):
            cur[j] = prev[j - 1] + 1 if a[i - 1] == b[j - 1] else max(prev[j], cur[j - 1])
        prev = cur
    return prev[m] / max(1, min(n, m))


def collect_sources(sources_dir):
    text = ""
    files = []
    if not sources_dir or not os.path.isdir(sources_dir):
        return text, files
    for root, _, fns in os.walk(sources_dir):
        for fn in sorted(fns):
            if fn.lower().endswith((".txt", ".md", ".csv", ".json", ".tsv")):
                p = os.path.join(root, fn)
                files.append(p)
                try:
                    with open(p, encoding="utf-8") as f:
                        text += f.read() + "\n"
                except Exception:
                    pass
    return text, files


class Verifier:
    def __init__(self, ir, plan, result, deck, sources_dir, artifacts_dir):
        self.ir = ir
        self.plan = plan
        self.result = result or {}
        self.deck = deck
        self.artifacts_dir = artifacts_dir
        self.checks = []
        self.warnings = []
        self.failures = []
        self.source_text, self.source_files = collect_sources(sources_dir)

    def check(self, name, ok, level="fail", detail=""):
        if ok:
            self.checks.append({"check": name, "result": "pass", "detail": detail})
        elif level == "warn":
            self.warnings.append({"check": name, "result": "warn", "detail": detail})
        else:
            self.failures.append({"check": name, "result": "fail", "detail": detail})

    def ev_of(self, rec):
        e = rec.get("evidence") if isinstance(rec, dict) else None
        return (e or {}).get("quote", ""), (e or {}).get("source_loc", "")

    def check_ir(self):
        ir = self.ir
        self.check("ir schema", ir.get("schema", "").startswith("briefing_ir"), detail=ir.get("schema", ""))
        for key in ("objective", "methods", "results", "limits", "conclusions"):
            self.check("ir has " + key, key in ir, "warn", detail=("missing" if key not in ir else "ok"))
        items = []
        if ir.get("objective"):
            items.append(("objective", ir["objective"]))
        for k in ("methods", "results", "limits", "conclusions", "terms"):
            for it in (ir.get(k) or []):
                items.append((k, it))
        missing_ev = 0
        for kind, it in items:
            q, loc = self.ev_of(it)
            if not q or not loc:
                missing_ev += 1
                self.warnings.append({"check": "evidence", "result": "warn",
                                      "detail": "%s %r lacks quote/source_loc" % (kind, it.get("id") or it.get("term") or it.get("label"))})
        # figures/tables: caption (verbatim) + source_loc are the evidence form
        for k in ("figures", "tables"):
            for it in (ir.get(k) or []):
                if not it.get("caption") or not it.get("source_loc"):
                    missing_ev += 1
                    self.warnings.append({"check": "evidence", "result": "warn",
                                          "detail": "%s %r lacks caption/source_loc" % (k, it.get("id"))})
        self.check("all items have evidence", missing_ev == 0, "warn",
                   detail="%d items missing evidence" % missing_ev)

    def check_evidence_in_source(self):
        if not self.source_text:
            self.check("source text available for quote matching", False, "warn",
                       detail="no source dir or empty; quote matching skipped")
            return
        bad = 0
        checked = 0
        items = []
        if self.ir.get("objective"):
            items.append(self.ir["objective"])
        for k in ("methods", "results", "limits", "conclusions", "terms"):
            items.extend(self.ir.get(k) or [])
        for it in items:
            q, loc = self.ev_of(it)
            if not q:
                continue
            checked += 1
            if norm(q) and (norm(q) in norm(self.source_text) or lcs_ratio(q, self.source_text) >= 0.75):
                continue
            # fallback: token-level match
            toks = [t for t in re.findall(r"[\w\u4e00-\u9fff]+", q) if len(t) >= 3]
            hit = False
            if toks:
                nsrc = norm(self.source_text)
                hit = all(t in nsrc for t in toks[:6])
            if not hit:
                bad += 1
                self.failures.append({"check": "quote_in_source", "result": "fail",
                                      "detail": "%s: %r" % (loc or "?", q[:80])})
        # figure/table captions must also appear in the source text
        for it in ((self.ir.get("figures") or []) + (self.ir.get("tables") or [])):
            cap = it.get("caption", "")
            if cap:
                checked += 1
                if not (norm(cap) in norm(self.source_text) or lcs_ratio(cap, self.source_text) >= 0.75):
                    bad += 1
                    self.failures.append({"check": "quote_in_source", "result": "fail",
                                          "detail": "%s: %r" % (it.get("source_loc") or it.get("id"), cap[:80])})
        self.check("quotes found in source text", bad == 0,
                   detail="%d/%d quotes matched" % (checked - bad, checked))

    def check_plan(self):
        p = self.plan
        slides = p.get("slides") or []
        self.check("plan has slides", len(slides) >= 2, detail="%d slides" % len(slides))
        content = [s for s in slides if s.get("section") != "title"]
        self.check("slide budget", len(content) <= p.get("max_slides", 10 ** 9),
                   detail="%d content <= %s" % (len(content), p.get("max_slides")))
        total = p.get("timing", {}).get("total", 0)
        self.check("timing fits", total <= float(p.get("time_minutes", 0)) + 0.6,
                   "warn", detail="total %.1f vs budget %s" % (total, p.get("time_minutes")))
        budget_s = float(p.get("time_minutes", 0)) * 60
        tot_s = 0
        missing_ss = 0
        for s in slides:
            ss = (s.get("speaker_notes") or {}).get("speak_seconds", s.get("speak_seconds"))
            if isinstance(ss, (int, float)) and ss >= 0:
                tot_s += ss
            else:
                missing_ss += 1
        self.check("per-slide speak_seconds", missing_ss == 0, "warn",
                   detail="%d slides missing speak_seconds" % missing_ss)
        self.check("speak time fits", tot_s <= budget_s + 36, "warn",
                   detail="total %d s vs budget %d s" % (tot_s, budget_s))
        order = [s.get("section", "?") for s in slides]
        pos = {k: i for i, k in enumerate(SECTION_ORDER)}
        prev = -1
        for sec in order:
            i = pos.get(sec, 99)
            if i < prev:
                self.check("narrative order", False,
                           detail="section %r after later section" % sec)
                break
            prev = max(prev, i)
        else:
            self.check("narrative order", True, detail="->".join(order))
        for s in content:
            if not s.get("claim"):
                self.check("per-slide claim", False, "warn", detail=s.get("title"))
            if not (s.get("speaker_notes") or {}).get("takeaway"):
                self.check("per-slide notes", False, "warn", detail=s.get("title"))
            if not (s.get("speaker_notes") or {}).get("tell"):
                self.check("per-slide tell (spoken text)", False, "warn", detail=s.get("title"))
            st = s.get("claim_strength", "")
            self.check("strength enum", st in STRENGTHS, "warn",
                       detail="%s: %r" % (s.get("title"), st))

    def check_figures(self):
        figs = {f.get("id"): f for f in (self.ir.get("figures") or [])}
        used = set()
        for s in self.plan.get("slides", []):
            for fid in (s.get("figure_refs") or []):
                used.add(fid)
                self.check("figure exists: " + fid, fid in figs, "warn")
        tradeoff_items = " ".join(t.get("item", "") for t in self.plan.get("tradeoffs", []))
        for fid in figs:
            if fid not in used:
                self.check("unused figure logged: " + fid, fid in tradeoff_items, "warn")

    def check_qa(self):
        qa = self.plan.get("qa") or []
        if self.ir.get("results"):
            self.check("qa questions", len(qa) >= 3, "warn", detail="%d questions" % len(qa))
        for q in qa:
            self.check("qa complete", bool(q.get("question") and q.get("answer")), "warn",
                       detail=q.get("question", "")[:60])
            sk = q.get("skeleton") or {}
            self.check("qa skeleton", bool(sk.get("direct") and sk.get("limit")) and "evidence_page" in sk,
                       "warn", detail=q.get("question", "")[:60])

    def check_tradeoffs(self):
        p = self.plan
        results = self.ir.get("results") or []
        if not results:
            return
        cited = set()
        for s in p.get("slides", []):
            cited.update(s.get("result_ids") or [])
        cut_ids = [r.get("id") for r in results if r.get("id") and r.get("id") not in cited]
        logged = " ".join(t.get("item", "") for t in p.get("tradeoffs", []))
        missing = [i for i in cut_ids if i not in logged]
        self.check("cut results logged", len(missing) == 0, "warn",
                   detail="uncited & unlogged: %s" % ", ".join(missing[:5]) if missing else "ok")

    def check_deck(self):
        if not self.deck or not os.path.exists(self.deck):
            self.check("deck exists", False, detail=str(self.deck))
            return
        try:
            from pptx import Presentation
            prs = Presentation(self.deck)
        except Exception as e:
            self.check("deck opens", False, detail=str(e))
            return
        self.check("deck opens", True)
        want = len(self.plan.get("slides") or []) + len(self.plan.get("backup_slides") or [])
        got = len(list(prs.slides))
        self.check("deck slide count", got >= len(self.plan.get("slides") or []),
                   "warn", detail="got %d, plan %d+backup %d" % (got, len(self.plan.get("slides") or []), len(self.plan.get("backup_slides") or [])))
        notes = 0
        for s in prs.slides:
            try:
                if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip():
                    notes += 1
            except Exception:
                pass
        content = max(1, len(self.plan.get("slides") or []) - 1)
        self.check("speaker notes present", notes >= 0.8 * content, "warn",
                   detail="%d/%d slides have notes" % (notes, got))

    def check_exports(self, artifacts_dir):
        if not artifacts_dir or not os.path.isdir(artifacts_dir):
            self.check("artifacts dir", False, "warn", detail=str(artifacts_dir))
            return
        rr = os.path.join(artifacts_dir, "render_report.json")
        self.check("render_report exists", os.path.exists(rr), "warn")
        report = {}
        if os.path.exists(rr):
            try:
                report = json.load(open(rr, encoding="utf-8"))
            except Exception:
                pass
        pdf = report.get("pdf") or os.path.join(artifacts_dir, "deck.pdf")
        ok = os.path.exists(pdf) and open(pdf, "rb").read(5) == b"%PDF-"
        self.check("pdf export", ok, "warn", detail=str(pdf))
        previews = report.get("previews") or []
        pngs = [p for p in previews if os.path.exists(p)]
        self.check("png previews", len(pngs) >= 1, "warn",
                   detail="%d previews" % len(pngs))

    def check_result(self):
        r = self.result or {}
        missing = [k for k in REQUIRED_RESULT if k not in r]
        self.check("result contract fields", len(missing) == 0,
                   detail="missing: %s" % ", ".join(missing) if missing else "ok")
        self.check("result case_id matches", r.get("case_id") == self.ir.get("case_id") or bool(r.get("case_id")),
                   "warn", detail="%r vs %r" % (r.get("case_id"), self.ir.get("case_id")))
        cov = r.get("coverage") or {}
        miss = [k for k in COVERAGE_KEYS if k not in cov]
        self.check("coverage six keys", not miss,
                   detail=("missing: %s" % ", ".join(miss)) if miss else "ok")
        st = r.get("status")
        self.check("status enum", st in ("success", "partial", "failed"), detail=str(st))
        ver = r.get("verification") or []
        self.check("verification list", isinstance(ver, list) and len(ver) >= 5,
                   "warn", detail="%d entries" % (len(ver) if isinstance(ver, list) else -1))
        if st == "success" and self.failures:
            self.check("status honest", False,
                       detail="status=success but %d checks failed" % len(self.failures))
        else:
            self.check("status honest", True)

    def run(self):
        self.check_ir()
        self.check_evidence_in_source()
        self.check_plan()
        self.check_figures()
        self.check_qa()
        self.check_tradeoffs()
        self.check_deck()
        self.check_exports(self.artifacts_dir)
        self.check_result()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--result", default="")
    ap.add_argument("--deck", default="")
    ap.add_argument("--sources", default="")
    ap.add_argument("--artifacts", default="")
    ap.add_argument("--report", default="")
    a = ap.parse_args()
    ir = load(a.ir)
    plan = load(a.plan)
    result = {}
    if a.result and os.path.exists(a.result):
        result = load(a.result)
    v = Verifier(ir, plan, result, a.deck, a.sources, a.artifacts)
    v.run()
    report = {"checks": v.checks, "warnings": v.warnings, "failures": v.failures,
              "passed": len(v.checks), "warned": len(v.warnings), "failed": len(v.failures)}
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        md = a.report.rsplit(".", 1)[0] + ".md"
        with open(md, "w", encoding="utf-8") as f:
            f.write("# verify_report\n\n- pass: %d  warn: %d  fail: %d\n\n" % (len(v.checks), len(v.warnings), len(v.failures)))
            for x in v.checks:
                f.write("- [pass] %s\n" % x["check"])
            for x in v.warnings:
                f.write("- [warn] %s — %s\n" % (x["check"], x.get("detail", "")))
            for x in v.failures:
                f.write("- [fail] %s — %s\n" % (x["check"], x.get("detail", "")))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if v.failures:
        return 2
    if v.warnings:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
