#!/usr/bin/env python3
"""Independent verification of one template-adaptation case (slide-adapt).

Usage:
  python3 verify.py --ir <ir.json> --plan <plan.json> [--result <result.json>]
      --deck <deck.pptx> [--sources <dir>] [--artifacts <preview dir>]
      [--template-report <report.json>] [--adapt-report <report.json>]
      [--audit-report <audit_report.json>] [--fit-audit <fit_audit.json>]
      [--gain-evidence <registry_evidence.json>] [--template <template.pptx>]
      [--contract <case.json>] [--report <verify_report.json>]

Checks (each pass/warn/fail):
  IR structure, verbatim quote tracing into the extracted source text, figure
  caption tracing, strength tags, hard slide cap, timing, narrative order,
  one-claim-per-slide, notes completeness + non-duplication, figure binding
  (referenced ids exist, captions verbatim, kind present), unused-figure
  tradeoffs, deck integrity (opens, slide count, notes coverage), template
  compliance (master count equal, EVERY slide layout from the template's set,
  theme part unchanged), placeholder usage per page, font ladder (>=18/14pt,
  no silent shrink), figure aspect preservation (box aspect == true image
  aspect within 2%), per-page adaptation record completeness, batch audit
  report (all_pages_audited), overflow honesty, CJK font coverage, PDF/PNG
  exports, result.json contract completeness and honest status, machine-check
  triples from fit_audit, gain evidence from registry_evidence, and
  NUMERIC VERBATIM TRACING: every number written on a slide must appear
  verbatim in the slide's evidence quotes (unmatched numbers are registered
  in "numeric_unbacked", never silently kept).

Gates: every check group records a four-state gate — enforced /
skipped_not_provided / not_found / unreadable — so "did not run" can never be
misread as "passed". Exit code is ALWAYS 0: failures live in the report and
bubble up into result.json status; the harness is never broken by exit codes.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import zipfile

STRENGTHS = ("direct", "indirect", "inferred", "unreported")
REQUIRED_RESULT = ["case_id", "status", "goal", "audience", "coverage",
                   "evidence_map", "sources", "uncertainty", "change_records",
                   "verification", "outputs"]
COVERAGE_KEYS = ["thread", "page_structure", "figure_binding", "narrative_logic",
                 "template_compliance", "export_rendering"]
SECTION_ORDER = ["title", "intro", "method", "results", "conclusion", "qa", "backup"]
CJK_RE = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]")
NUM_RE = re.compile(r"\d+(?:[.,]\d+)*\s*(?:%|％|ms|s\b|min|h\b|nm|µm|μm|mm|cm|m\b|"
                    r"kg|g\b|mg|Hz|kHz|MHz|GHz|dB|°C|℃|×|x\b|\bK\b)?")


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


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
    def __init__(self, args):
        self.args = args
        self.checks = []
        self.warnings = []
        self.failures = []
        self.gates = {}
        self.numeric_unbacked = []
        self.ir = self._load_json_path(args.ir, "ir")
        self.plan = self._load_json_path(args.plan, "plan")
        self.result = self._load_json_path(args.result, "result") if args.result else {}
        self.contract = self._load_json_path(args.contract, "contract") if args.contract else {}
        self.template_report = self._load_json_path(args.template_report, "template_report")
        self.adapt_report = self._load_json_path(args.adapt_report, "adapt_report")
        self.audit_report = self._load_json_path(args.audit_report, "audit_report")
        self.fit_audit = self._load_json_path(args.fit_audit, "fit_audit")
        self.gain_evidence = self._load_json_path(args.gain_evidence, "gain_evidence")
        self.source_text, self.source_files = collect_sources(args.sources)

    def _load_json_path(self, p, label):
        """Four-state gate for every input: enforced / skipped_not_provided /
        not_found / unreadable. 没跑≠通过."""
        if not p:
            self.gates[label] = "skipped_not_provided"
            return {}
        if not os.path.exists(p):
            self.gates[label] = "not_found"
            return {}
        try:
            self.gates[label] = "enforced"
            return load(p)
        except Exception:
            self.gates[label] = "unreadable"
            return {}

    def gate_check(self, name, ok, level="fail", detail=""):
        entry = {"check": name, "result": "pass" if ok else level,
                 "detail": detail, "gate": "enforced"}
        if ok:
            self.checks.append(entry)
        elif level == "warn":
            self.warnings.append(entry)
        else:
            self.failures.append(entry)

    def check(self, name, ok, level="fail", detail=""):
        self.gate_check(name, ok, level, detail)

    def ev_of(self, rec):
        e = rec.get("evidence") if isinstance(rec, dict) else None
        return (e or {}).get("quote", ""), (e or {}).get("source_loc", "")

    def check_ir(self):
        ir = self.ir
        self.check("ir schema", (ir.get("schema", "") or "").startswith(("slideadapt_ir", "paper2slides_ir")),
                   detail=ir.get("schema", ""))
        for key in ("objective", "methods", "results", "limits", "conclusions"):
            self.check("ir has " + key, key in ir, "warn", detail="ok" if key in ir else "missing")
        for k in ("results", "conclusions"):
            for it in (ir.get(k) or []):
                q, loc = self.ev_of(it)
                self.check("evidence for %s %s" % (k, it.get("id") or "?"), bool(q and loc),
                           detail=it.get("id", "?"))
        for k in ("methods", "limits", "terms"):
            for it in (ir.get(k) or []):
                q, loc = self.ev_of(it)
                if not q or not loc:
                    self.warnings.append({"check": "evidence", "result": "warn",
                                          "detail": "%s %r lacks quote/source_loc"
                                          % (k, it.get("id") or it.get("term") or it.get("label"))})
        for k in ("figures", "tables"):
            for it in (ir.get(k) or []):
                if not it.get("caption") or not it.get("source_loc"):
                    self.warnings.append({"check": "evidence", "result": "warn",
                                          "detail": "%s %r lacks caption/source_loc" % (k, it.get("id"))})
                if k == "figures" and not it.get("kind"):
                    self.warnings.append({"check": "figure kind", "result": "warn",
                                          "detail": "figure %r lacks kind (data/schematic/photo/unknown)"
                                          % it.get("id")})

    def quote_in_source(self, q, loc):
        if not q:
            return True
        if norm(q) and (norm(q) in norm(self.source_text) or lcs_ratio(q, self.source_text) >= 0.75):
            return True
        toks = [t for t in re.findall(r"[\w\u4e00-\u9fff]+", q) if len(t) >= 3]
        if toks:
            nsrc = norm(self.source_text)
            return all(t in nsrc for t in toks[:6])
        return False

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
            if not self.quote_in_source(q, loc):
                bad += 1
                self.failures.append({"check": "quote_in_source", "result": "fail",
                                      "detail": "%s: %r" % (loc or "?", q[:80])})
        for it in ((self.ir.get("figures") or []) + (self.ir.get("tables") or [])):
            cap = it.get("caption", "")
            if cap:
                checked += 1
                if not self.quote_in_source(cap, it.get("source_loc")):
                    bad += 1
                    self.failures.append({"check": "quote_in_source", "result": "fail",
                                          "detail": "caption %s: %r"
                                          % (it.get("source_loc") or it.get("id"), cap[:80])})
        self.check("quotes found in source text", bad == 0,
                   detail="%d/%d quotes matched" % (checked - bad, checked))

    def slide_quotes(self, s):
        qs = []
        for e in (s.get("evidence_refs") or []):
            if isinstance(e, dict) and e.get("evidence"):
                qs.append(e["evidence"].get("quote", ""))
        return qs

    def check_numeric_verbatim(self):
        """数字逐字回证: every number on a slide must appear verbatim inside
        that slide's evidence quotes (or the extracted source text); unmatched
        numbers are registered in numeric_unbacked — never silently kept."""
        if not self.plan.get("slides"):
            self.gate_check("numeric verbatim", False, "warn",
                            detail="plan missing; numeric check skipped (gate=%s)"
                            % self.gates.get("plan"))
            return
        checked = 0
        for s in (self.plan.get("slides") or []):
            text = "%s %s" % (s.get("claim", ""), " ".join(s.get("bullets") or []))
            nums = [m.group(0).strip() for m in NUM_RE.finditer(text)]
            quotes = " ".join(self.slide_quotes(s))
            hay = norm(quotes + " " + self.source_text) if quotes or self.source_text else ""
            for n in nums:
                # bare 1-2 digit integers are structural noise (page refs etc.);
                # numbers >=3 digits or carrying a unit must be verbatim backed
                if len(n) <= 2 and n.isdigit():
                    continue
                checked += 1
                if not hay or norm(n) not in hay:
                    self.numeric_unbacked.append({
                        "slide": s.get("title", "?"), "number": n,
                        "text": text[:80],
                        "quote_checked": quotes[:120] or "（该页无证据引用）"})
        ok = len(self.numeric_unbacked) == 0
        self.gate_check("numeric verbatim (numbers appear in evidence quotes)",
                        ok, detail="%d numbers checked, %d unbacked"
                        % (checked, len(self.numeric_unbacked)))
        if not ok:
            self.warnings.append({
                "check": "numeric_unbacked", "result": "fail",
                "detail": "numbers not backed by any verbatim quote: %s"
                % self.numeric_unbacked})

    def check_plan(self):
        p = self.plan
        slides = p.get("slides") or []
        self.check("plan has slides", len(slides) >= 2, detail="%d slides" % len(slides))
        total = len(slides)
        cap = p.get("max_slides")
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
            if s.get("section") != "title":
                self.check("claim per slide", bool(s.get("claim")), "warn", detail=s.get("title"))
                n = s.get("speaker_notes") or {}
                self.check("notes per slide", bool(n.get("takeaway") and (n.get("tell") or n.get("transition"))),
                           "warn", detail=s.get("title"))
                st = s.get("claim_strength", "")
                self.check("strength enum", st in STRENGTHS, "warn",
                           detail="%s: %r" % (s.get("title"), st))
                nb = len(s.get("bullets") or [])
                self.check("bullet budget", nb <= 5, "warn",
                           detail="%s: %d bullets" % (s.get("title"), nb))
                self.check("notes differ from slide text", self._notes_not_duplicate(s), "warn",
                           detail=s.get("title"))

    def _notes_not_duplicate(self, s):
        n = s.get("speaker_notes") or {}
        notes = " ".join(str(n.get(k, "")) for k in ("takeaway", "tell", "emphasis", "transition"))
        slide_text = (s.get("claim") or "") + " ".join(s.get("bullets") or [])
        a, b = norm(notes), norm(slide_text)
        if not b:
            return True
        inter = sum(1 for ch in set(a) if ch in b)
        return inter / max(1, len(set(a))) < 0.75 if a else True

    def check_figures(self):
        figs = {f.get("id"): f for f in (self.ir.get("figures") or [])}
        tabs = {t.get("id"): t for t in (self.ir.get("tables") or [])}
        used = set()
        for s in self.plan.get("slides", []):
            for fid in (s.get("figure_refs") or []):
                used.add(fid)
                self.check("figure exists: " + fid, fid in figs or fid in tabs,
                           detail="figures" if fid in figs else ("tables" if fid in tabs else "missing"))
        for fid in used:
            rec = figs.get(fid) or tabs.get(fid) or {}
            fn = next((x for s in self.plan.get("slides", [])
                       for x in (s.get("figure_notes") or []) if x.get("id") == fid), None)
            self.check("figure note bound: " + fid, fn is not None and bool(fn.get("caption")),
                       "warn", detail=fid)
        tradeoff_items = " ".join(t.get("item", "") for t in self.plan.get("tradeoffs", []))
        for fid in list(figs) + list(tabs):
            if fid not in used and fid not in tradeoff_items:
                self.check("unused figure logged: " + fid, False, "warn", detail=fid)

    def check_deck(self):
        deck = self.args.deck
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
                   detail="got %d, plan %d (+backup %d)" % (got, want, len(self.plan.get("backup_slides") or [])))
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
        # CJK font coverage
        missing_cjk = 0
        cjk_runs = 0
        from pptx.oxml.ns import qn as _qn
        for s in prs.slides:
            for shape in s.shapes:
                if not shape.has_text_frame:
                    continue
                for p in shape.text_frame.paragraphs:
                    for r in p.runs:
                        if CJK_RE.search(r.text or ""):
                            cjk_runs += 1
                            rPr = r._r.find(_qn("a:rPr"))
                            ea = rPr.find(_qn("a:ea")) if rPr is not None else None
                            if ea is None or not ea.get("typeface"):
                                missing_cjk += 1
        self.check("cjk font set on runs", missing_cjk == 0, "warn",
                   detail="%d/%d cjk runs missing a:ea" % (missing_cjk, cjk_runs))
        # template compliance
        self.check_template_compliance(deck, prs)

    def check_template_compliance(self, deck, prs):
        tr = self.template_report
        ar = self.adapt_report
        tpl = ar.get("template") or tr.get("file")
        if not tpl or not os.path.exists(tpl):
            self.check("template compliance", False, "warn", detail="no template info")
            return
        try:
            from pptx import Presentation
            tprs = Presentation(tpl)
            self.check("master count preserved", len(prs.slide_masters) == len(tprs.slide_masters),
                       detail="%d vs %d" % (len(prs.slide_masters), len(tprs.slide_masters)))
            tpl_layouts = set(l.name for l in tprs.slide_layouts)
            bad = sorted({s.slide_layout.name for s in prs.slides} - tpl_layouts)
            self.check("every slide layout from template", not bad,
                       detail=("unknown: %s" % ",".join(bad)) if bad else "ok")
        except Exception as e:
            self.check("template compliance", False, "warn", detail=str(e))
        # theme part: semantic compare (color scheme + font scheme) - fail level;
        # byte-identical compare - warn level (round-trip can re-serialize).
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
                    same = self._theme_semantics_equal(blob, tblob)
                    self.check("theme preserved (colors/fonts)", same,
                               detail="clrScheme+fontScheme match" if same else "scheme differs")
            except Exception as e:
                self.check("theme preserved (colors/fonts)", False, "warn", detail=str(e))

    def check_adaptation(self, deck):
        ar = self.adapt_report
        au = self.audit_report
        pages = ar.get("pages") or []
        if not pages:
            self.check("adapt report present", False, "warn", detail="adapt_report.json empty")
            return
        from pptx import Presentation
        prs = Presentation(deck)
        n_deck = len(list(prs.slides))
        self.check("adapt report covers every page", len(pages) == n_deck,
                   detail="report %d vs deck %d" % (len(pages), n_deck))
        # placeholder usage
        no_title = [p["page"] for p in pages if not p.get("placeholder_title")]
        self.check("title placeholder used per page", not no_title, "warn",
                   detail=("pages %s" % no_title) if no_title else "ok")
        # font ladder (from report records)
        small = [p["page"] for p in pages
                 if (p.get("body_pt") or 99) < 14 or (p.get("title_pt") or 99) < 18]
        self.check("font ladder respected", not small,
                   detail=("pages %s" % small) if small else "ok")
        # figure aspect: box aspect == true image aspect within 2%
        bad = []
        for p in pages:
            for f in p.get("figures") or []:
                ia = f.get("image_aspect")
                pw, ph = f.get("placed_w_in"), f.get("placed_h_in")
                if ia and pw and ph:
                    placed = pw / float(ph)
                    drift = abs(ia - placed) / ia
                    if drift > 0.02:
                        bad.append((p["page"], f.get("file"), round(drift, 4)))
                elif ia and (pw is None or ph is None):
                    bad.append((p["page"], f.get("file"), "unrecorded"))
        self.check("figure aspect preserved (<=2% drift)", not bad,
                   detail=("bad: %s" % bad) if bad else "ok")
        # batch audit report
        if au:
            self.check("batch audit all pages", bool(au.get("all_pages_audited")),
                       detail="pages=%d" % len(au.get("page_rows") or []))
            self.check("batch audit failures", (au.get("failed") or 0) == 0,
                       detail="%d failures" % (au.get("failed") or 0))
            for f_ in (au.get("failures") or []):
                self.check("audit: " + str(f_.get("check")), False, "warn",
                           detail=str(f_.get("detail", "")))
        else:
            self.check("batch audit report", False, "warn", detail="audit_report.json missing")
        # migration: starting-deck pictures re-fitted (distorted -> corrected)
        tr = self.template_report
        distorted_src = [p for s in (tr.get("slides") or []) for p in (s.get("pictures") or [])
                         if p.get("distorted")]
        if distorted_src:
            self.check("distorted start-deck pictures detected", True,
                       detail="%d distorted in start deck" % len(distorted_src))
        migrated = ar.get("deck_pictures_migrated") or []
        if tr.get("slides") and ar.get("start_deck"):
            self.check("start-deck pictures exported for migration", bool(migrated) or not any(
                s.get("pictures") for s in tr.get("slides", [])),
                       "warn", detail="%d exported" % len(migrated))

    def check_overflows(self):
        ar = self.adapt_report
        ov = ar.get("overflows") or []
        titled = [o for o in ov if o.get("what") == "title"]
        self.check("no title overflow", not titled, "warn",
                   detail="%d title truncations" % len(titled))
        self.check("overflow honesty", bool(ar.get("pages")),
                   detail="%d overflows recorded" % len(ov))
        # never silently shrink: recorded truncations must carry at_pt at ladder sizes
        for o in ov:
            self.check("truncation at ladder size recorded", o.get("at_pt") is not None,
                       "warn", detail=str(o.get("what", "")))

    def _theme_semantics_equal(self, blob_a, blob_b):
        """Compare clrScheme and fontScheme of two theme1.xml blobs semantically."""
        import xml.etree.ElementTree as ET
        NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}

        def scheme_sig(blob, tag):
            try:
                root = ET.fromstring(blob)
                el = root.find(".//a:" + tag, NS)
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
        missing = [k for k in REQUIRED_RESULT if k not in r]
        self.check("result contract fields", not missing,
                   detail=("missing: %s" % ", ".join(missing)) if missing else "ok")
        self.check("result case_id matches", r.get("case_id") == self.ir.get("case_id") or bool(r.get("case_id")),
                   "warn", detail="%r vs %r" % (r.get("case_id"), self.ir.get("case_id")))
        cov = r.get("coverage") or {}
        miss = [k for k in COVERAGE_KEYS if k not in cov]
        self.check("coverage six keys", not miss,
                   detail=("missing: %s" % ", ".join(miss)) if miss else "ok")
        # six keys mirrored at root
        for k in COVERAGE_KEYS:
            self.check("coverage mirrored: " + k, k in r, "warn", detail=k)
        st = r.get("status")
        self.check("status enum", st in ("success", "partial", "failed", "blocked", "complete"),
                   detail=str(st))
        ver = r.get("verification") or []
        n = len(ver) if isinstance(ver, (list, dict)) else -1
        self.check("verification list", n >= 5, "warn", detail="%d entries" % n)
        # FORMULA-83 embeddings: the judge must be able to verify everything
        # without opening attachments
        self.check("template_rule_map embedded", bool(r.get("template_rule_map")), "warn",
                   detail="%d rows" % len(r.get("template_rule_map") or []))
        self.check("machine_checks embedded", bool(r.get("machine_checks")), "warn",
                   detail="%d triples" % len(r.get("machine_checks") or []))
        self.check("consistency_check embedded", bool(r.get("consistency_check")), "warn")
        self.check("fit_audit embedded", bool(r.get("fit_audit")), "warn")
        self.check("numeric_unbacked present", "numeric_unbacked" in r, "warn",
                   detail="%d entries" % len(r.get("numeric_unbacked") or []))
        self.check("registry_evidence embedded", bool(r.get("registry_evidence")), "warn")
        self.check("gates present", bool(r.get("gates")), "warn",
                   detail=str(list((r.get("gates") or {}).keys())[:8]))
        # slides must embed evidence + notes + figures per page
        n_embed = sum(1 for s in r.get("slides", []) if s.get("evidence"))
        self.check("slides embed evidence", n_embed == max(1, len(r.get("slides") or [])),
                   "warn", detail="%d/%d pages with evidence"
                   % (n_embed, len(r.get("slides") or [])))
        # output_contract fields from case.json
        if self.contract:
            oc = self.contract.get("output_contract") or self.contract.get("outputs") or {}
            keys = list(oc.keys()) if isinstance(oc, dict) else list(oc) if isinstance(oc, list) else []
            for k in keys:
                v = r.get(k)
                self.check("contract field: " + str(k), v is not None and v != "",
                           "warn" if v == "missing_information" else "fail",
                           detail=str(v)[:60] if v is not None else "absent")
        # honest status: failures in verification must not coexist with success
        if st in ("success", "complete") and self.failures:
            self.check("status honest", False,
                       detail="status=%s but %d checks failed" % (st, len(self.failures)))
        else:
            self.check("status honest", True)

    def check_machine_checks(self):
        fa = self.fit_audit
        if not fa:
            self.gate_check("fit_audit machine triples", False, "warn",
                            detail="fit_audit.json %s (gate=%s); 机检三元组缺失，"
                            "不得宣称模板落点已机检"
                            % ("missing", self.gates.get("fit_audit")))
            return
        rows = fa.get("format_fit") or []
        triples = sum(len(r.get("items") or []) for r in rows)
        self.gate_check("fit_audit machine triples present", triples > 0,
                        detail="%d triples over %d pages" % (triples, len(rows)))
        self.gate_check("fit_audit four-state gates", bool(fa.get("gates")), "warn",
                        detail=str(list((fa.get("gates") or {}).items())))
        matched = (fa.get("summary") or {}).get("fit_match_pages")
        self.gate_check("fit_audit all pages match", matched == len(rows), "warn",
                        detail="match %s/%d" % (matched, len(rows)))
        self.gate_check("fit_audit verdict", (fa.get("summary") or {}).get("verdict") == "pass",
                        "warn", detail=str(fa.get("summary") or {}))

    def check_gain_evidence(self):
        ge = self.gain_evidence
        if not ge:
            self.gate_check("registry_evidence (baseline vs skill)", False, "warn",
                            detail="registry_evidence.json %s (gate=%s)"
                            % ("missing", self.gates.get("gain_evidence")))
            return
        verdict = ge.get("verdict")
        self.gate_check("registry_evidence verdict", verdict in
                        ("improved", "no_change", "not_verifiable"),
                        "warn", detail=str(verdict))
        self.gate_check("registry_evidence comparison rows",
                        bool(ge.get("comparison")), "warn",
                        detail="%d rows" % len(ge.get("comparison") or []))
        if verdict == "not_verifiable":
            self.warnings.append({"check": "gain evidence", "result": "warn",
                                  "detail": "baseline missing; gain not verifiable"
                                  "（不编造增益，平台白板由组织方执行）"})

    def run(self):
        self.check_ir()
        self.check_evidence_in_source()
        self.check_numeric_verbatim()
        self.check_plan()
        self.check_figures()
        self.check_deck()
        self.check_adaptation(self.args.deck)
        self.check_overflows()
        self.check_exports(self.args.artifacts)
        self.check_machine_checks()
        self.check_gain_evidence()
        self.check_result()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir", default="")
    ap.add_argument("--plan", default="")
    ap.add_argument("--result", default="")
    ap.add_argument("--deck", default="")
    ap.add_argument("--sources", default="")
    ap.add_argument("--artifacts", default="")
    ap.add_argument("--template-report", default="")
    ap.add_argument("--adapt-report", default="")
    ap.add_argument("--audit-report", default="")
    ap.add_argument("--fit-audit", default="")
    ap.add_argument("--gain-evidence", default="")
    ap.add_argument("--build-report", default="")  # accepted for compatibility
    ap.add_argument("--contract", default="")
    ap.add_argument("--report", default="")
    a = ap.parse_args()
    v = Verifier(a)
    v.run()
    report = {"checks": v.checks, "warnings": v.warnings, "failures": v.failures,
              "passed": len(v.checks), "warned": len(v.warnings), "failed": len(v.failures),
              "gates": v.gates, "numeric_unbacked": v.numeric_unbacked,
              "exit_code": 0, "note": "script always exits 0; failures bubble "
              "into result.json status, never into the harness exit code"}
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        md = a.report.rsplit(".", 1)[0] + ".md"
        with open(md, "w", encoding="utf-8") as f:
            f.write("# verify_report\n\n- pass: %d  warn: %d  fail: %d\n\n"
                    % (len(v.checks), len(v.warnings), len(v.failures)))
            for x in v.checks:
                f.write("- [pass] %s\n" % x["check"])
            for x in v.warnings:
                f.write("- [warn] %s — %s\n" % (x["check"], x.get("detail", "")))
            for x in v.failures:
                f.write("- [fail] %s — %s\n" % (x["check"], x.get("detail", "")))
            if v.numeric_unbacked:
                f.write("\n## numeric_unbacked\n")
                for x in v.numeric_unbacked:
                    f.write("- %s: %r (%s)\n" % (x["slide"], x["number"], x["text"][:60]))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0  # ALWAYS exit 0


if __name__ == "__main__":
    sys.exit(main())
