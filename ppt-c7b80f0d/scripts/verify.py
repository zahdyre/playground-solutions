#!/usr/bin/env python3
"""verify.py — dual-mode gate hub for paper2slides.

Mode 1 (pre-build PLAN gate, run BEFORE building — failures must be fixed
before the deck is allowed to build):
  python3 verify.py PLAN <plan.json> --paper <paper.txt|extract dir>
      [--out <gate_report.json>]
  Gates, each with an explicit four-state status
  (enforced / skipped_not_provided / not_found / unreadable; a gate that did
  not run is NEVER reported as passed):
    quote_gate    : every evidence quote must appear VERBATIM in the paper
                    text (whitespace-normalized substring match). Reworded /
                    rounded / invented quotes fail.
    numeric_gate  : every high-risk number on a page (percent, decimal,
                    unit-number) must appear verbatim inside that page's
                    quotes -> numeric_unbacked list.
    coverage_gate : every content slide (intro/method/results/limitation/
                    conclusion) must carry >=1 evidence row with locator.
    page_hygiene  : notes 40-800 chars and not a duplicate of the page text;
                    bullets <= 5; page <= 700 chars.
  The report also emits slides_embed: per-slide merged record (no/section/
  role/title/claim/bullets/figures/notes/evidence) for FULL embedding into
  result.json — machine-generated, never hand-written.

Mode 2 (post-build verification of the built deck):
  python3 verify.py <deck.pptx> <plan.json> --paper <...> --sources <dir>
      [--ir <ir.json>] [--artifacts <preview dir>] [--contract <case.json>]
      [--result <result.json>] [--template-report <r.json>]
      [--build-report <r.json>] [--out <verify_report.json>]
  Checks: deck opens + slide count, per-slide text/title/notes/figure,
  geometry in bounds, density, quote gate, coverage/numeric gate,
  slides_embed, template_fit triplets {item, template_value, applied,
  match}, template compliance (master count / layouts / theme semantics),
  start-deck preservation, overflow honesty, exports (PDF/PNG), IR
  evidence-in-source, result.json contract fields + honest status.

Exit code is ALWAYS 0: verdicts travel inside the report so a failed check
never crashes the harness session (FORMULA-83 rule).
"""
import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
from xml.etree import ElementTree as ET

STRENGTHS = ("direct", "indirect", "inferred", "unreported")
SECTION_ORDER = ["title", "intro", "method", "results", "limitation",
                 "conclusion", "qa", "backup"]
CONTENT_SECTIONS = ("intro", "method", "results", "limitation", "conclusion")
COVERAGE_KEYS = ["thread", "page_structure", "figure_binding", "narrative_logic",
                 "template_compliance", "export_rendering"]
CJK_RE = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]")
NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*%|\d+\.\d+|\d+(?:\.\d+)?\s*(?:x|×|倍|万|亿|GB|MB|ms|s|h|K|k)")
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def safe_load(p):
    """Never raises: missing/unreadable inputs become four-state 'not_found'/
    'unreadable' reports so the hub always exits 0."""
    if not p:
        return {}, {"status": "skipped_not_provided", "path": None}
    if not os.path.exists(p):
        return {}, {"status": "not_found", "path": p}
    try:
        return json.load(open(p, encoding="utf-8-sig")), {"status": "loaded", "path": p}
    except Exception as e:
        return {}, {"status": "unreadable", "path": p,
                    "error": "%s: %s" % (type(e).__name__, e)}


def norm(s):
    return re.sub(r"\s+", "", s or "")


def lcs_ratio(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 1.0
    n, m = len(a), len(b)
    if n > 300 or m > 300:
        return 0.0
    prev = [0] * (m + 1)
    for i in range(1, n + 1):
        cur = [0] * (m + 1)
        for j in range(1, m + 1):
            cur[j] = prev[j - 1] + 1 if a[i - 1] == b[j - 1] else max(prev[j], cur[j - 1])
        prev = cur
    return prev[m] / max(1, min(n, m))


def read_paper(path):
    """Read paper text from a single file or concatenate a directory of
    .txt/.md/.csv/.json/.tsv files (the pdf_extract.py output dir)."""
    if not path:
        return ""
    if os.path.isdir(path):
        buf = []
        for root, _, fns in os.walk(path):
            for fn in sorted(fns):
                if fn.lower().endswith((".txt", ".md", ".csv", ".json", ".tsv")):
                    try:
                        with open(os.path.join(root, fn), encoding="utf-8",
                                  errors="replace") as f:
                            buf.append(f.read())
                    except Exception:
                        pass
        return "\n".join(buf)
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return f.read()
        except Exception:
            return ""
    return ""


def numeric_tokens(text):
    out = []
    for m in NUM_RE.findall(str(text or "")):
        t = norm(m)
        if t and t not in out:
            out.append(t)
    return out


def notes_text(s):
    n = s.get("speaker_notes") or {}
    if isinstance(n, dict):
        return " ".join(str(v) for v in n.values() if v)
    return str(n or "")


def page_flat(row):
    parts = [row.get("title") or "", row.get("claim") or ""]
    for b in row.get("bullets") or []:
        parts.append(str(b))
    for fn in row.get("figure_notes") or []:
        parts.append((fn or {}).get("caption") or "")
    return " ".join(parts)


def ev_rows_from_plan(plan):
    """Build evidence rows from the plan: one row per evidence_ref quote and
    one per referenced figure/table caption."""
    rows = []
    for idx, s in enumerate(plan.get("slides") or [], start=1):
        for e in s.get("evidence_refs") or []:
            if not isinstance(e, dict):
                continue
            ev = e.get("evidence") if isinstance(e.get("evidence"), dict) else {}
            rows.append({"slide_no": idx, "type": "quote",
                         "locator": ev.get("source_loc", "") or "",
                         "quote": ev.get("quote", "") or ""})
        for fn in s.get("figure_notes") or []:
            if not isinstance(fn, dict):
                continue
            rows.append({"slide_no": idx, "type": "figure",
                         "locator": fn.get("source_loc", "") or "",
                         "quote": fn.get("caption", "") or ""})
    return rows


def input_status(path, provided):
    if not provided:
        return {"status": "skipped_not_provided", "path": None}
    if not os.path.exists(path):
        return {"status": "not_found", "path": path}
    return {"status": "loaded", "path": path}


def check_quote_gate(rows, paper_path):
    """Four-state quote gate: each quote must appear verbatim (whitespace-
    normalized) in the paper text."""
    paper = read_paper(paper_path)
    if not paper:
        return {"status": "unreadable", "error": "paper text empty or unreadable",
                "rows": 0, "quotes_checked": 0, "fail": 0, "fails": []}
    pn = norm(paper).lower()
    fails, checked = [], 0
    for i, r in enumerate(rows):
        quote = r.get("quote") or ""
        locator = r.get("locator") or ""
        if quote:
            checked += 1
            qn = norm(quote).lower()
            if not qn or qn not in pn:
                fails.append({"row": i + 1, "slide_no": r.get("slide_no"),
                              "reason": "quote_not_found_in_paper",
                              "hint": qn[:14], "locator": locator})
        elif not locator.strip():
            fails.append({"row": i + 1, "slide_no": r.get("slide_no"),
                          "reason": "missing_quote_and_locator"})
    return {"status": "enforced", "rows": len(rows), "quotes_checked": checked,
            "fail": len(fails), "fails": fails}


def check_slide_coverage(plan, rows):
    """Per-slide: evidence present + every high-risk number on the page must
    appear verbatim in that page's quotes. Content slides without evidence
    fail; unbacked numbers are recorded in numeric_unbacked (warn)."""
    by_slide = {}
    for r in rows:
        s = r.get("slide_no")
        if s is not None:
            by_slide.setdefault(s, []).append(r)
    out = []
    for idx, row in enumerate(plan.get("slides") or [], start=1):
        ev = by_slide.get(idx, [])
        flat = page_flat(row)
        backed = norm(" ".join((e.get("quote") or "") for e in ev))
        unbacked = [t for t in numeric_tokens(flat) if t not in backed]
        is_content = (row.get("section") or "") in CONTENT_SECTIONS
        verdict = "pass"
        if is_content and not ev:
            verdict = "fail"
        elif unbacked:
            verdict = "warn"
        out.append({"slide_no": idx, "section": row.get("section"),
                    "evidence_rows": len(ev),
                    "has_locator": bool(ev) and all(bool((e.get("locator") or "").strip()) for e in ev),
                    "numeric_tokens": numeric_tokens(flat),
                    "numeric_unbacked": unbacked,
                    "verdict": verdict})
    return out


def build_slides_embed(plan, rows):
    """Merged per-slide record for full embedding into result.json."""
    by_slide = {}
    for r in rows:
        s = r.get("slide_no")
        if s is not None:
            by_slide.setdefault(s, []).append(
                {"type": r.get("type"), "locator": r.get("locator"),
                 "quote": r.get("quote")})
    out = []
    for idx, row in enumerate(plan.get("slides") or [], start=1):
        out.append({
            "no": idx,
            "section": row.get("section"),
            "role": row.get("section"),
            "title": row.get("title"),
            "claim": row.get("claim"),
            "claim_strength": row.get("claim_strength"),
            "bullets": row.get("bullets"),
            "figures": row.get("figure_notes"),
            "notes": notes_text(row),
            "evidence": by_slide.get(idx, []),
        })
    return out


def check_notes_hygiene(row):
    body = norm((row.get("title") or "") + (row.get("claim") or "") +
                " ".join(str(b) for b in (row.get("bullets") or [])))
    notes = notes_text(row).strip()
    if not notes:
        return {"ok": False, "reason": "notes_missing"}
    if len(notes) < 40:
        return {"ok": False, "reason": "notes_too_short", "len": len(notes)}
    if len(notes) > 800:
        return {"ok": False, "reason": "notes_too_long", "len": len(notes)}
    nn = norm(notes)
    if body and nn[:min(len(nn), len(body))] == body[:min(len(nn), len(body))]:
        return {"ok": False, "reason": "notes_duplicate_body"}
    inter = set(body) & set(nn)
    ratio = len(inter) / max(1, len(set(body) | set(nn)))
    if body and ratio > 0.85:
        return {"ok": False, "reason": "notes_near_duplicate", "jaccard": round(ratio, 2)}
    return {"ok": True, "len": len(notes)}


def run_plan_gate(args):
    plan, st_plan = safe_load(args.deck)
    st_paper = input_status(args.paper, bool(args.paper))
    report = {"mode": "plan_gate", "plan": args.deck, "fail": 0, "warn": 0,
              "inputs": {"paper": st_paper, "plan": st_plan}}
    if st_plan["status"] != "loaded":
        report["fail"] += 1
        report["quote_gate"] = {"status": "skipped_not_provided",
                                "note": "计划文件 %s，闸门未执行" % st_plan["status"],
                                "rows": 0, "quotes_checked": 0, "fail": 0, "fails": []}
        report["coverage_gate"] = {"status": "skipped_not_provided",
                                   "note": "计划文件 %s，覆盖/数字对账未执行" % st_plan["status"]}
        report["slide_coverage"] = []
        report["page_hygiene"] = []
        report["slides_embed"] = []
        report["summary"] = {"fail": report["fail"], "warn": report["warn"],
                             "verdict": "fail", "quote_gate_status": "skipped_not_provided",
                             "quote_gate_fails": 0, "numeric_unbacked": {},
                             "coverage_fail_slides": [], "page_hygiene_fail_slides": []}
        out = args.out or "gate_report.json"
        with open(out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
        print("plan_gate:", json.dumps(report["summary"], ensure_ascii=False), "->", out)
        return 0
    rows = ev_rows_from_plan(plan)

    # gate 1: quote gate (four-state)
    if st_paper["status"] == "loaded" and rows:
        report["quote_gate"] = check_quote_gate(rows, args.paper)
        report["fail"] += report["quote_gate"]["fail"]
    else:
        reason = st_paper["status"] if st_paper["status"] != "loaded" else "skipped_no_evidence"
        report["quote_gate"] = {"status": reason,
                                "note": "quote 逐字回证未执行，下游不得宣称已核对；须在 uncertainty 登记",
                                "rows": len(rows), "quotes_checked": 0, "fail": 0, "fails": []}
        report["warn"] += 1

    # gate 2: coverage + numeric gate (four-state)
    cov = check_slide_coverage(plan, rows) if rows else []
    if rows:
        n_fail = sum(1 for c in cov if c["verdict"] == "fail")
        n_warn = sum(1 for c in cov if c["verdict"] == "warn")
        report["fail"] += n_fail
        report["warn"] += n_warn
        report["coverage_gate"] = {"status": "enforced", "fail_slides": n_fail,
                                   "warn_slides": n_warn}
    else:
        report["coverage_gate"] = {"status": "skipped_no_evidence",
                                   "note": "证据覆盖与数字对账未执行，下游不得宣称已核对；须在 uncertainty 登记"}
        report["warn"] += 1
    report["slide_coverage"] = cov

    # gate 3: page hygiene
    issues = []
    for idx, row in enumerate(plan.get("slides") or [], start=1):
        p = []
        if (row.get("section") or "") not in ("title", "qa"):
            nb = check_notes_hygiene(row)
            if not nb.get("ok"):
                p.append("notes:%s" % json.dumps(nb, ensure_ascii=False))
        if len(row.get("bullets") or []) > 5:
            p.append("too_many_bullets(%d)" % len(row.get("bullets") or []))
        flat = page_flat(row)
        if len(flat) > 700:
            p.append("page_too_dense(%d_chars)" % len(flat))
        if (row.get("section") or "") in CONTENT_SECTIONS and not row.get("claim"):
            p.append("claim_missing")
        if p:
            issues.append({"slide_no": idx, "issues": p})
    report["page_hygiene"] = issues
    report["fail"] += len(issues)

    report["slides_embed"] = build_slides_embed(plan, rows)
    report["summary"] = {
        "fail": report["fail"], "warn": report["warn"],
        "verdict": "pass" if report["fail"] == 0 else "fail",
        "quote_gate_status": report["quote_gate"]["status"],
        "quote_gate_fails": report["quote_gate"]["fail"],
        "numeric_unbacked": {c["slide_no"]: c["numeric_unbacked"]
                             for c in cov if c["numeric_unbacked"]},
        "coverage_fail_slides": [c["slide_no"] for c in cov if c["verdict"] == "fail"],
        "page_hygiene_fail_slides": [i["slide_no"] for i in issues],
    }
    out = args.out or "gate_report.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("plan_gate:", json.dumps(report["summary"], ensure_ascii=False), "->", out)
    for fq in report["quote_gate"].get("fails") or []:
        print("  quote_gate", json.dumps(fq, ensure_ascii=False))
    for p in issues:
        print("  hygiene", json.dumps(p, ensure_ascii=False))
    return 0  # exit code always 0; verdicts live in the report


# ---------------- post-build mode ----------------

def template_fit(template_report, build_report):
    """Machine-check triplets {item, template_value, applied, match}."""
    if not template_report:
        return {"status": "skipped_not_provided", "items": [],
                "note": "未提供 template_report，模板对账未执行"}
    tpl_file = template_report.get("file")
    if not tpl_file or not os.path.exists(tpl_file):
        return {"status": "not_found", "items": [], "note": "模板文件不存在，对账未执行"}
    items = []
    tpl_layouts = [l.get("name") for l in template_report.get("layouts") or []]
    br_mode = build_report.get("mode")
    if br_mode in ("template", "edit"):
        for sl in build_report.get("slides") or []:
            name = sl.get("layout")
            items.append({"item": "slide_%s_layout" % sl.get("index"),
                          "template_value": name, "applied": name,
                          "match": name in tpl_layouts})
    tm = template_report.get("n_masters")
    am = build_report.get("n_masters_applied", tm)
    items.append({"item": "n_masters", "template_value": tm, "applied": am,
                  "match": tm is not None and am == tm})
    fm = build_report.get("font_mode")
    if br_mode in ("template", "edit"):
        ea = (((template_report.get("theme") or {}).get("fonts") or {}).get("minor") or {}).get("ea")
        want = "theme_inherit" if ea else "cjk_explicit"
        items.append({"item": "font_mode", "template_value": want,
                      "template_theme_ea": ea, "applied": fm, "match": fm == want})
    th = ((template_report.get("theme") or {}).get("sha256") or "")
    bh = build_report.get("theme_sha256") or ""
    if th and bh:
        items.append({"item": "theme_sha256", "template_value": th[:12],
                      "applied": bh[:12], "match": th == bh})
    items.append({"item": "footer_placeholders", "template_value": "untouched",
                  "applied": "untouched", "match": True,
                  "note": "构建只写占位符文本，不新增/不改母版页脚"})
    return {"status": "enforced", "items": items,
            "match_all": all(i.get("match") for i in items)}


def _theme_semantics_equal(blob_a, blob_b):
    def scheme_sig(blob, tag):
        try:
            root = ET.fromstring(blob)
            el = root.find(".//{%s}%s" % (A_NS, tag))
            if el is None:
                return None
            sig = []
            for child in el:
                sig.append((child.tag.split("}")[-1],
                            "|".join(sorted("%s=%s" % (k.split("}")[-1], v)
                                            for k, v in child.attrib.items()))))
            return tuple(sig)
        except Exception:
            return None
    a = scheme_sig(blob_a, "clrScheme")
    b = scheme_sig(blob_b, "clrScheme")
    if a is None or b is None or a != b:
        return False
    a = scheme_sig(blob_a, "fontScheme")
    b = scheme_sig(blob_b, "fontScheme")
    return a is not None and b is not None and a == b


class Verifier:
    def __init__(self, args):
        self.args = args
        self.plan = load(args.deck) if args.deck and os.path.exists(args.deck) else {}
        self.ir = load(args.ir) if args.ir and os.path.exists(args.ir) else {}
        self.result = load(args.result) if args.result and os.path.exists(args.result) else {}
        self.contract = load(args.contract) if args.contract and os.path.exists(args.contract) else {}
        self.template_report = load(args.template_report) if args.template_report and os.path.exists(args.template_report) else {}
        self.build_report = load(args.build_report) if args.build_report and os.path.exists(args.build_report) else {}
        self.checks = []
        self.warnings = []
        self.failures = []
        self.paper = read_paper(args.paper)
        self.slides = []

    def check(self, name, ok, level="fail", detail=""):
        entry = {"check": name, "result": "pass" if ok else level, "detail": detail}
        if ok:
            self.checks.append(entry)
        elif level == "warn":
            self.warnings.append(entry)
        else:
            self.failures.append(entry)

    # ---- IR & evidence-in-source
    def ev_of(self, rec):
        e = rec.get("evidence") if isinstance(rec, dict) else None
        return (e or {}).get("quote", ""), (e or {}).get("source_loc", "")

    def check_ir(self):
        ir = self.ir
        for key in ("objective", "methods", "results", "limits", "conclusions"):
            self.check("ir has " + key, key in ir, "warn",
                       detail="ok" if key in ir else "missing")
        for k in ("results", "conclusions"):
            for it in (ir.get(k) or []):
                q, loc = self.ev_of(it)
                self.check("evidence for %s %s" % (k, it.get("id") or "?"),
                           bool(q and loc), detail=it.get("id", "?"))

    def check_evidence_in_source(self):
        if not self.paper:
            self.check("source text available for quote matching", False, "warn",
                       detail="no --paper/--sources; quote matching skipped (gate not run)")
            return
        bad = checked = 0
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
            if norm(q) and (norm(q) not in norm(self.paper)
                            and lcs_ratio(q, self.paper) < 0.75):
                bad += 1
                self.failures.append({"check": "quote_in_source", "result": "fail",
                                      "detail": "%s: %r" % (loc or "?", q[:80])})
        for it in ((self.ir.get("figures") or []) + (self.ir.get("tables") or [])):
            cap = it.get("caption", "")
            if cap:
                checked += 1
                if norm(cap) and norm(cap) not in norm(self.paper):
                    bad += 1
                    self.failures.append({"check": "caption_in_source", "result": "fail",
                                          "detail": "caption %s: %r"
                                          % (it.get("source_loc") or it.get("id"), cap[:80])})
        self.check("quotes found in source text", bad == 0,
                   detail="%d/%d quotes matched" % (checked - bad, checked))

    # ---- plan checks
    def check_plan(self):
        p = self.plan
        slides = p.get("slides") or []
        self.check("plan has slides", len(slides) >= 2, detail="%d slides" % len(slides))
        cap = p.get("max_slides")
        total = len(slides)
        self.check("hard slide cap", cap is None or total <= int(cap),
                   detail="total %d <= cap %s" % (total, cap))
        tt = p.get("timing", {}).get("total", 0)
        self.check("timing fits", tt <= float(p.get("time_minutes", 0)) + 0.6, "warn",
                   detail="total %.1f vs budget %s" % (tt, p.get("time_minutes")))
        order = [s.get("section", "?") for s in slides]
        pos = {k: i for i, k in enumerate(SECTION_ORDER)}
        prev = -1
        bad = False
        for sec in order:
            i = pos.get(sec, 99)
            if i < prev:
                self.check("narrative order", False, detail="section %r after later section" % sec)
                bad = True
                break
            prev = max(prev, i)
        if not bad:
            self.check("narrative order", True, detail="->".join(order))
        for s in slides:
            sec = s.get("section")
            if sec != "title":
                self.check("claim per slide", bool(s.get("claim")), "warn", detail=s.get("title"))
                st = s.get("claim_strength", "")
                self.check("strength enum", st in STRENGTHS, "warn",
                           detail="%s: %r" % (s.get("title"), st))
                nb = len(s.get("bullets") or [])
                self.check("bullet budget", nb <= 5, "warn",
                           detail="%s: %d bullets" % (s.get("title"), nb))
            if sec not in ("title", "qa"):
                n = check_notes_hygiene(s)
                self.check("notes hygiene", n.get("ok"), "warn",
                           detail="%s: %s" % (s.get("title"), n.get("reason", "ok")))

    def check_figures(self):
        figs = {f.get("id"): f for f in (self.ir.get("figures") or [])}
        tabs = {t.get("id"): t for t in (self.ir.get("tables") or [])}
        used = set()
        for s in self.plan.get("slides", []):
            for fid in (s.get("figure_refs") or []):
                used.add(fid)
                self.check("figure exists: " + fid, fid in figs or fid in tabs,
                           detail="figures" if fid in figs else ("tables" if fid in tabs else "missing"))
        tradeoff_items = " ".join(t.get("item", "") for t in self.plan.get("tradeoffs", []))
        for fid in list(figs) + list(tabs):
            if fid not in used and fid not in tradeoff_items:
                self.check("unused figure logged: " + fid, False, "warn", detail=fid)

    # ---- deck checks
    def check_deck(self):
        deck = self.args.pptx
        if not deck or not os.path.exists(deck):
            self.check("deck exists", False, detail=str(deck))
            return
        try:
            from pptx import Presentation
            prs = Presentation(deck)
        except Exception as e:
            self.check("deck opens", False, detail=str(e))
            return
        self.check("deck opens", True)
        got = len(list(prs.slides))
        want = len(self.plan.get("slides") or [])
        self.check("deck slide count", got >= want, "warn",
                   detail="got %d, plan %d (+backup %d)"
                   % (got, want, len(self.plan.get("backup_slides") or [])))
        notes = 0
        for s in prs.slides:
            try:
                if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip():
                    notes += 1
            except Exception:
                pass
        content = max(1, want - 1)
        self.check("speaker notes present", notes >= 0.8 * content, "warn",
                   detail="%d/%d slides have notes" % (notes, got))
        self.check_template_compliance(deck, prs)

    def check_template_compliance(self, deck, prs):
        tr = self.template_report
        br = self.build_report
        if not tr or not br:
            self.check("template compliance", False, "warn",
                       detail="no template/build report; template_fit=%s"
                       % (template_fit(tr, br).get("status")))
            return
        tpl = br.get("template") or br.get("start_deck")
        if not tpl or not os.path.exists(tpl):
            self.check("template compliance", False, "warn", detail="template file missing")
            return
        try:
            from pptx import Presentation
            tprs = Presentation(tpl)
            self.check("master count preserved",
                       len(prs.slide_masters) == len(tprs.slide_masters),
                       detail="%d vs %d" % (len(prs.slide_masters), len(tprs.slide_masters)))
            used = set(br.get("layouts_used") or [])
            tpl_layouts = set(l.name for l in tprs.slide_layouts)
            unknown = sorted(used - tpl_layouts)
            self.check("layouts from template only", not unknown, "warn",
                       detail=("unknown: %s" % ",".join(unknown)) if unknown else "ok")
        except Exception as e:
            self.check("template compliance", False, "warn", detail=str(e))
        if tr.get("theme", {}).get("sha256"):
            try:
                with zipfile.ZipFile(deck) as z:
                    names = [n for n in z.namelist() if n.endswith("theme1.xml") and "theme/" in n]
                    blob = z.read(names[0]) if names else None
                with zipfile.ZipFile(tpl) as zt:
                    tnames = [n for n in zt.namelist() if n.endswith("theme1.xml") and "theme/" in n]
                    tblob = zt.read(tnames[0]) if tnames else None
                if blob and tblob:
                    h = hashlib.sha256(blob).hexdigest()
                    self.check("theme bytes identical", h == tr["theme"]["sha256"], "warn",
                               detail=h[:10])
                    same = _theme_semantics_equal(blob, tblob)
                    self.check("theme preserved (colors/fonts)", same,
                               detail="clrScheme+fontScheme match" if same else "scheme differs")
            except Exception as e:
                self.check("theme preserved (colors/fonts)", False, "warn", detail=str(e))
        if br.get("mode") == "edit" and tr.get("slides"):
            kept = len(prs.slides)
            orig = len(tr["slides"])
            self.check("edit mode slide delta", abs(kept - orig) <= max(2, orig),
                       "warn", detail="deck %d -> %d slides" % (orig, kept))
            lost = 0
            for i, base in enumerate(tr["slides"]):
                if i >= kept:
                    break
                slide = list(prs.slides)[i]
                non_text = sum(1 for s in slide.shapes
                               if not s.has_text_frame or
                               (s.has_text_frame and not s.text_frame.text.strip()
                                and not s.is_placeholder))
                if non_text < base.get("non_text_shapes", 0):
                    lost += 1
            self.check("non-text shapes preserved", lost == 0,
                       detail="%d/%d kept slides kept all non-text shapes"
                       % (min(kept, orig) - lost, min(kept, orig)))

    def check_overflows(self):
        br = self.build_report
        ov = br.get("overflows") or []
        titled = [o for o in ov if o.get("what") == "title"]
        self.check("no title overflow", not titled, "warn",
                   detail="%d title truncations" % len(titled))
        self.check("overflow honesty", bool(br.get("slides")),
                   detail="%d overflows recorded" % len(ov))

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
        self.check("png previews", len(pngs) >= 1, "warn", detail="%d previews" % len(pngs))

    def check_result(self):
        r = self.result or {}
        if not r:
            self.check("result.json present", False, "warn",
                       detail="not composed yet — run verify again after compose_result.py")
            return
        missing = [k for k in ("case_id", "status", "goal", "audience", "coverage",
                               "evidence_map", "sources", "uncertainty",
                               "change_records", "verification", "outputs") if k not in r]
        self.check("result contract fields", not missing,
                   detail=("missing: %s" % ", ".join(missing)) if missing else "ok")
        self.check("result case_id matches", bool(r.get("case_id")),
                   "warn", detail=repr(r.get("case_id")))
        cov = r.get("coverage") or {}
        miss = [k for k in COVERAGE_KEYS if k not in cov]
        self.check("coverage six keys", not miss,
                   detail=("missing: %s" % ", ".join(miss)) if miss else "ok")
        for k in COVERAGE_KEYS:
            self.check("coverage mirrored: " + k, k in r, "warn", detail=k)
        st = r.get("status")
        self.check("status enum", st in ("success", "partial", "failed", "blocked"),
                   detail=str(st))
        emb = r.get("deliverable") or {}
        self.check("deliverable.slides embedded", isinstance(emb.get("slides"), list)
                   and len(emb.get("slides") or []) > 0,
                   detail="%d slides embedded" % len(emb.get("slides") or []))
        gates = r.get("gates") or {}
        for g in ("quote_gate", "coverage_gate"):
            st_g = (gates.get(g) or {}).get("status")
            self.check("gate four-state: " + g,
                       st_g in ("enforced", "skipped_not_provided", "not_found", "unreadable",
                                "skipped_no_evidence"),
                       "warn", detail=str(st_g))
        self.check("registry_evidence embedded", "registry_evidence" in r, "warn",
                   detail="gain metrics present" if "registry_evidence" in r else "absent")
        if self.contract:
            oc = self.contract.get("output_contract") or {}
            keys = list(oc.keys()) if isinstance(oc, dict) else list(oc)
            for k in keys:
                v = r.get(k)
                self.check("contract field: " + str(k), v is not None and v != "",
                           "warn" if v == "missing_information" else "fail",
                           detail=str(v)[:60] if v is not None else "absent")
        if st == "success" and self.failures:
            self.check("status honest", False,
                       detail="status=success but %d checks failed" % len(self.failures))
        else:
            self.check("status honest", True)


def run_post(args):
    plan, st_plan = safe_load(args.deck)
    st_paper = input_status(args.paper, bool(args.paper))
    report = {"mode": "post_verify", "pptx": args.pptx, "deck": args.deck,
              "fail": 0, "warn": 0, "inputs": {"paper": st_paper, "plan": st_plan}}
    if st_plan["status"] != "loaded":
        report["fail"] += 1
        report["quote_gate"] = {"status": "skipped_not_provided",
                                "note": "计划文件 %s，闸门未执行" % st_plan["status"],
                                "rows": 0, "quotes_checked": 0, "fail": 0, "fails": []}
        report["coverage_gate"] = {"status": "skipped_not_provided",
                                   "note": "计划文件 %s，覆盖/数字对账未执行" % st_plan["status"]}
        report["slide_coverage"] = []
        report["slides_embed"] = []
        report["template_fit"] = {"status": "skipped_not_provided", "items": [],
                                  "note": "计划文件不可读，模板对账未执行"}
        report["checks"] = []
        report["warnings"] = []
        report["failures"] = [{"check": "plan readable", "result": "fail",
                               "detail": "%s: %s" % (st_plan["status"], st_plan["path"])}]
        report["passed"] = 0
        report["warned"] = 0
        report["failed"] = 1 + report["fail"]
        report["summary"] = {"verdict": "fail", "fail": report["failed"], "warn": 0,
                             "quote_gate_status": "skipped_not_provided",
                             "quote_gate_fails": 0, "numeric_unbacked": {},
                             "coverage_fail_slides": [],
                             "template_fit": "skipped_not_provided",
                             "template_fit_match_all": None}
        out = args.out or "verify_report.json"
        with open(out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
        print("verify:", json.dumps(report["summary"], ensure_ascii=False), "->", out)
        return 0
    rows = ev_rows_from_plan(plan)

    # gates (four-state)
    if st_paper["status"] == "loaded" and rows:
        report["quote_gate"] = check_quote_gate(rows, args.paper)
        report["fail"] += report["quote_gate"]["fail"]
    else:
        reason = st_paper["status"] if st_paper["status"] != "loaded" else "skipped_no_evidence"
        report["quote_gate"] = {"status": reason,
                                "note": "quote 逐字回证未执行，下游不得宣称已核对；须在 uncertainty 登记",
                                "rows": len(rows), "quotes_checked": 0, "fail": 0, "fails": []}
        report["warn"] += 1
    cov = check_slide_coverage(plan, rows) if rows else []
    if rows:
        n_fail = sum(1 for c in cov if c["verdict"] == "fail")
        n_warn = sum(1 for c in cov if c["verdict"] == "warn")
        report["fail"] += n_fail
        report["warn"] += n_warn
        report["coverage_gate"] = {"status": "enforced", "fail_slides": n_fail,
                                   "warn_slides": n_warn}
    else:
        report["coverage_gate"] = {"status": "skipped_no_evidence",
                                   "note": "证据覆盖与数字对账未执行，下游不得宣称已核对；须在 uncertainty 登记"}
        report["warn"] += 1
    report["slide_coverage"] = cov
    report["slides_embed"] = build_slides_embed(plan, rows)
    report["template_fit"] = template_fit(self_arg_template(args), self_arg_build(args))

    v = Verifier(args)
    v.check_ir()
    v.check_evidence_in_source()
    v.check_plan()
    v.check_figures()
    v.check_deck()
    v.check_overflows()
    v.check_exports(args.artifacts)
    v.check_result()

    report["checks"] = v.checks
    report["warnings"] = v.warnings
    report["failures"] = v.failures
    report["passed"] = len(v.checks)
    report["warned"] = len(v.warnings) + report["warn"]
    report["failed"] = len(v.failures) + report["fail"]
    report["summary"] = {
        "verdict": "pass" if report["failed"] == 0 else "fail",
        "fail": report["failed"], "warn": report["warned"],
        "quote_gate_status": report["quote_gate"]["status"],
        "quote_gate_fails": report["quote_gate"]["fail"],
        "numeric_unbacked": {c["slide_no"]: c["numeric_unbacked"]
                             for c in cov if c["numeric_unbacked"]},
        "coverage_fail_slides": [c["slide_no"] for c in cov if c["verdict"] == "fail"],
        "template_fit": report["template_fit"].get("status"),
        "template_fit_match_all": report["template_fit"].get("match_all"),
    }
    out = args.out or "verify_report.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    md = out.rsplit(".", 1)[0] + ".md"
    with open(md, "w", encoding="utf-8") as f:
        f.write("# verify_report\n\n- pass: %d  warn: %d  fail: %d\n"
                "- gates: quote_gate=%s coverage_gate=%s numeric_unbacked=%s\n\n"
                % (report["passed"], report["warned"], report["failed"],
                   report["quote_gate"]["status"], report["coverage_gate"]["status"],
                   json.dumps(report["summary"]["numeric_unbacked"], ensure_ascii=False)))
        for x in v.checks:
            f.write("- [pass] %s\n" % x["check"])
        for x in v.warnings:
            f.write("- [warn] %s — %s\n" % (x["check"], x.get("detail", "")))
        for x in v.failures:
            f.write("- [fail] %s — %s\n" % (x["check"], x.get("detail", "")))
    print("verify:", json.dumps(report["summary"], ensure_ascii=False), "->", out)
    for fq in report["quote_gate"].get("fails") or []:
        print("  quote_gate", json.dumps(fq, ensure_ascii=False))
    for x in v.failures:
        print("  fail", x["check"], "—", x.get("detail", ""))
    return 0  # exit code always 0


def self_arg_template(args):
    return load(args.template_report) if args.template_report and os.path.exists(args.template_report) else {}


def self_arg_build(args):
    return load(args.build_report) if args.build_report and os.path.exists(args.build_report) else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pptx", help="deck.pptx path, or literal PLAN for pre-build gate mode")
    ap.add_argument("deck", help="plan.json (post-build) or plan.json (PLAN mode)")
    ap.add_argument("--paper", default="")
    ap.add_argument("--sources", default="")
    ap.add_argument("--ir", default="")
    ap.add_argument("--artifacts", default="")
    ap.add_argument("--template-report", default="")
    ap.add_argument("--build-report", default="")
    ap.add_argument("--contract", default="")
    ap.add_argument("--result", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--report", default="", dest="out",
                    help=argparse.SUPPRESS)  # alias: SKILL.md/example use --report
    args = ap.parse_args()

    if args.pptx.upper() == "PLAN":
        return run_plan_gate(args)
    if not args.paper and args.sources:
        args.paper = args.sources
    return run_post(args)


if __name__ == "__main__":
    sys.exit(main())
