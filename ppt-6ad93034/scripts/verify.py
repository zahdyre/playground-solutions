#!/usr/bin/env python3
"""Independent verification of one academic-PPT generation/editing case.

Usage:
  python3 verify.py --ir <ir.json> --plan <plan.json> [--result <result.json>]
      --deck <deck.pptx> [--sources <dir>] [--artifacts <preview dir>]
      [--template-report <report.json>] [--build-report <report.json>]
      [--contract <case.json>] [--report <verify_report.json>]
      [--embed-result <result.json>]

Checks (each pass/warn/fail). Two tiers:
  HARD FAIL (must fix, status can never be success while one is open):
    page cap exceeded, claim without evidence, structural diff anomalies
    (deck slide count vs plan, missing per-slide diff / before-after in edit
    mode, narrative order regression, contract fields missing, dishonest
    status, slides not fully inlined in result.json, numeric_unbacked items).
  DEGRADABLE WARN (environment/quality; recorded in limits, does not block):
    converter missing (PDF/PNG export), CJK font gaps, notes/bullet/strength
    minor non-compliance, speak_seconds gaps, QA skeleton gaps.

FORMULA-83 additions:
  - machine triples: every hard gate is reported as
    {item, template_value, applied, match} in report["machine_checks"].
  - four-state gates: every Validation item is registered as one of
    enforced / skipped_not_provided / not_found / unreadable in
    report["gates"] (a check that did not run is never silently "passed").
  - numeric_unbacked: result.json numeric_unbacked must be empty.
  - result.json slides must inline title/claim/bullets/notes/figures/evidence.
  - registry_evidence presence is checked (warn tier).
Exit code is ALWAYS 0 (FORMULA-83 element 6): the verdict lives in the
report JSON (tier / verdict). Pass --strict-exit only for the author's own
local debugging; never rely on exit codes inside the harness.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import zipfile

STRENGTHS = ("direct", "indirect", "inferred", "unreported")
REQUIRED_RESULT = ["case_id", "status", "goal", "audience", "coverage",
                   "evidence_map", "sources", "uncertainty", "change_records",
                   "verification", "outputs"]
COVERAGE_KEYS = ["thread", "page_structure", "figure_binding", "narrative_logic",
                 "template_compliance", "export_rendering"]
SECTION_ORDER = ["title", "problem", "method", "results", "conclusion", "qa", "backup"]
CJK_RE = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]")


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def load_safe(p):
    """Load JSON with a four-state result; never raises."""
    if not p:
        return {}, "skipped_not_provided"
    if not os.path.exists(p):
        return {}, "not_found"
    try:
        return load(p), "enforced"
    except Exception:
        return {}, "unreadable"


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
        self.ir, self.ir_state = load_safe(args.ir)
        self.plan, self.plan_state = load_safe(args.plan)
        self.result, self.result_state = load_safe(args.result)
        self.contract, self.contract_state = load_safe(args.contract)
        self.template_report, self.template_state = load_safe(args.template_report)
        self.build_report, self.build_state = load_safe(args.build_report)
        self.checks = []
        self.warnings = []
        self.failures = []
        self.gates = []
        self.machine_checks = []
        self.source_text, self.source_files = collect_sources(args.sources)

    def check(self, name, ok, level="fail", detail="", state="enforced"):
        entry = {"check": name, "result": "pass" if ok else level, "detail": detail,
                 "state": state}
        if ok:
            self.checks.append(entry)
        elif level == "warn":
            self.warnings.append(entry)
        else:
            self.failures.append(entry)

    def machine(self, item, template_value, applied, match, detail=""):
        """FORMULA-83 machine triple: {item, template_value, applied, match}."""
        self.machine_checks.append({"item": item, "template_value": template_value,
                                    "applied": applied, "match": bool(match),
                                    "detail": detail})
        self.check(item, bool(match), detail=detail)

    def gate(self, item, state, verdict, detail=""):
        """FORMULA-83 four-state registration for each Validation item."""
        self.gates.append({"item": item, "state": state, "verdict": verdict,
                           "detail": detail})
        if state != "enforced":
            self.warnings.append({"check": item, "result": "warn",
                                  "detail": "gate state=%s: %s" % (state, detail or "no data"),
                                  "state": state})

    def ev_of(self, rec):
        e = rec.get("evidence") if isinstance(rec, dict) else None
        return (e or {}).get("quote", ""), (e or {}).get("source_loc", "")

    def check_ir(self):
        ir = self.ir
        if self.ir_state != "enforced":
            self.gate("IR 完整", self.ir_state, "warn", "ir.json %s" % self.ir_state)
            return
        self.check("ir schema", str(ir.get("schema", "")).startswith(("paper2slides_ir", "academic_slides_ir")),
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
        self.gate("IR 完整", "enforced",
                  "fail" if any(f["check"].startswith("evidence for") for f in self.failures) else "pass",
                  "objective/methods/results/limits/conclusions 各带 evidence{quote,source_loc}")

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
                       detail="no source dir or empty; quote matching skipped",
                       state="skipped_not_provided")
            self.gate("引用逐字溯源", "skipped_not_provided", "warn",
                      "--sources 未提供或为空：无法逐字比对，不得视为通过")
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
        self.gate("引用逐字溯源", "enforced",
                  "fail" if bad else "pass",
                  "%d/%d quotes matched verbatim; 数字必须出现在 quote 里" % (checked - bad, checked))

    def check_plan(self):
        p = self.plan
        if self.plan_state != "enforced":
            for it in ("页数/时长/页序", "一页一主张+口语备注", "问答 30 秒骨架"):
                self.gate(it, self.plan_state, "warn", "plan.json %s" % self.plan_state)
            return
        slides = p.get("slides") or []
        self.check("plan has slides", len(slides) >= 2, detail="%d slides" % len(slides))
        total = len(slides)
        cap = p.get("max_slides")
        # machine triple for the hard page cap
        self.machine("hard slide cap", "total <= %s" % cap,
                     "total %d" % total, cap is None or total <= int(cap))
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
        claim_bad = False
        for s in slides:
            if s.get("section") != "title":
                self.check("claim per slide", bool(s.get("claim")), detail=s.get("title"))
                # hard: a claim without any backing evidence or figure is
                # unsupported content (never allowed on the final deck).
                has_ev = bool(s.get("evidence_refs")) or bool(s.get("figure_refs"))
                if not has_ev:
                    claim_bad = True
                self.check("claim has evidence", has_ev,
                           detail="%s: claim without evidence_refs/figure_refs" % s.get("title"))
                n = s.get("speaker_notes") or {}
                self.check("notes per slide", bool(n.get("takeaway") and (n.get("tell") or n.get("transition"))),
                           "warn", detail=s.get("title"))
                # what-to-say: tell must be speakable prose, not a bullet replay
                tell = n.get("tell", "")
                self.check("tell is spoken word", bool(tell and len(tell.strip()) >= 8),
                           "warn", detail=s.get("title"))
                st = s.get("claim_strength", "")
                self.check("strength enum", st in STRENGTHS, "warn",
                           detail="%s: %r" % (s.get("title"), st))
                nb = len(s.get("bullets") or [])
                self.check("bullet budget", nb <= 5, "warn",
                           detail="%s: %d bullets" % (s.get("title"), nb))
                self.check("notes differ from slide text", self._notes_not_duplicate(s), "warn",
                           detail=s.get("title"))
            # every slide carries a narrative role (what the page does in the talk)
            role = s.get("role", "")
            self.check("narrative role per slide", bool(role), "warn",
                       detail="%s: %r" % (s.get("title"), role))
            # time rehearsal: speak_seconds present per slide; hard fail only
            # when the spoken total provably exceeds the fixed time budget
            ss = s.get("speak_seconds")
            self.check("speak_seconds per slide", isinstance(ss, (int, float)) and ss > 0,
                       "warn", detail="%s: %r" % (s.get("title"), ss))
        # fixed time budget: sum of speak_seconds <= time_minutes * 60
        ttl = sum(s.get("speak_seconds", 0) or 0 for s in slides)
        have_all = all(isinstance(s.get("speak_seconds"), (int, float)) and s.get("speak_seconds", 0) > 0
                       for s in slides)
        budget = float(p.get("time_minutes", 0) or 0) * 60
        if have_all and budget > 0:
            self.check("spoken time fits budget", ttl <= budget * 1.02,
                       detail="total %d s vs budget %d s" % (ttl, budget))
        else:
            self.check("spoken time fits budget", False, "warn",
                       detail="total %d s vs budget %d s (speak_seconds incomplete)" % (ttl, budget))
        # Q&A skeleton: at least 3 entries, each with direct/evidence_page/limit
        qa = p.get("qa") or []
        self.check("qa count >= 3", len(qa) >= 3, "warn", detail="%d qa" % len(qa))
        missing_skel = [q.get("q", "?") for q in qa
                        if not (q.get("direct") and q.get("evidence_page") and q.get("limit"))]
        self.check("qa 30s skeleton", not missing_skel, "warn",
                   detail=("missing direct/evidence_page/limit: %s" % ", ".join(missing_skel)) if missing_skel else "ok")
        # four-state gates for the three plan-level Validation items
        cap_ok = cap is None or total <= int(cap)
        self.gate("页数/时长/页序", "enforced",
                  "fail" if (not cap_ok or bad) else "pass",
                  "pages=%d cap=%s order_ok=%s" % (total, cap, not bad))
        self.gate("一页一主张+口语备注", "enforced",
                  "fail" if claim_bad else ("warn" if self.warnings else "pass"),
                  "每页唯一 claim+role+speak_seconds；tell 为口语讲法")
        self.gate("问答 30 秒骨架", "enforced",
                  "warn" if missing_skel or len(qa) < 3 else "pass",
                  "%d 条 qa，direct/evidence_page/limit 骨架" % len(qa))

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
        self.gate("图绑定", "enforced",
                  "fail" if any(f["check"].startswith("figure exists:") for f in self.failures) else "pass",
                  "引用图存在且有逐字题注；未用图进取舍；示意图标 schematic")

    def check_deck(self):
        deck = self.args.deck
        if not deck or not os.path.exists(deck):
            self.check("deck exists", False, detail=str(deck), state="not_found")
            self.gate("导出与契约", "not_found", "warn", "deck.pptx 不存在，无法打开/页数核对")
            return
        try:
            from pptx import Presentation
            prs = Presentation(deck)
        except Exception as e:
            self.check("deck opens", False, detail=str(e), state="unreadable")
            self.gate("导出与契约", "unreadable", "warn", "deck.pptx 无法解析: %s" % e)
            return
        self.check("deck opens", True)
        got = len(list(prs.slides))
        want = len(self.plan.get("slides") or [])
        # structural diff anomaly = hard fail: the deck must match the plan
        self.machine("deck slide count", ">= %d planned slides" % want,
                     "got %d (+backup %d)" % (got, len(self.plan.get("backup_slides") or [])),
                     got >= want)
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
        br = self.build_report
        base = br.get("source_baseline") or {}
        tpl = base.get("file") or br.get("template") or br.get("start_deck") \
            or (tr.get("file") if br.get("mode") == "template" else None)
        if not tpl:
            self.check("template compliance", False, "warn", detail="no template/start-deck info")
            return
        try:
            from pptx import Presentation
            self.check("master count preserved",
                       base.get("masters") is None or len(prs.slide_masters) == base["masters"],
                       detail="%d vs %d" % (len(prs.slide_masters), base.get("masters")))
            used = set(br.get("layouts_used") or [])
            tpl_layouts = set(base.get("layouts") or [])
            unknown = sorted(used - tpl_layouts)
            self.check("layouts from template only", not unknown,
                       "warn", detail=("unknown: %s" % ",".join(unknown)) if unknown else "ok")
        except Exception as e:
            self.check("template compliance", False, "warn", detail=str(e))
        # theme part: deck theme bytes vs the recorded source hash (colors/
        # fonts must survive the build; byte-identical is the strictest proof).
        if base.get("theme_sha256"):
            try:
                with zipfile.ZipFile(deck) as z:
                    names = [n for n in z.namelist() if n.endswith("theme1.xml") and "theme/" in n]
                    blob = z.read(names[0]) if names else None
                if blob:
                    h = hashlib.sha256(blob).hexdigest()
                    self.check("theme bytes identical to source", h == base["theme_sha256"],
                               "warn", detail=h[:10])
                    self.check("theme preserved (colors/fonts)", h == base["theme_sha256"],
                               detail="clrScheme+fontScheme byte-identical" if h == base["theme_sha256"]
                               else "theme differs from source")
            except Exception as e:
                self.check("theme preserved (colors/fonts)", False, "warn", detail=str(e))
        # start-deck preservation: kept slides must keep their non-text shapes
        # (pictures, logos, decorations) - in-place edit must not destroy design.
        if br.get("mode") == "edit" and base.get("slides"):
            kept = len(list(prs.slides))
            orig = len(base["slides"])
            self.check("edit mode slide delta", abs(kept - orig) <= max(2, orig),
                       detail="deck %d -> %d slides" % (orig, kept))
            lost = 0
            for i, base_s in enumerate(base["slides"]):
                if i >= kept:
                    break
                slide = list(prs.slides)[i]
                non_text = sum(1 for s in slide.shapes
                               if not s.has_text_frame or
                               (s.has_text_frame and not s.text_frame.text.strip()
                                and not s.is_placeholder))
                if non_text < base_s.get("non_text_shapes", 0):
                    lost += 1
            self.check("non-text shapes preserved", lost == 0,
                       detail="%d/%d kept slides kept all non-text shapes"
                       % (min(kept, orig) - lost, min(kept, orig)))
        tpl = br.get("source_baseline") or {}
        self.gate("模板/编辑合规", "enforced" if tpl else "skipped_not_provided",
                  "pass" if tpl else "warn",
                  "母版数不变/版式只来自模板/主题字节一致/edit 有逐页 diff+版本快照"
                  if tpl else "无模板/起始 deck 基线信息，模板合规未执行（blank 模式正常）")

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

    def check_overflows(self):
        br = self.build_report
        ov = br.get("overflows") or []
        titled = [o for o in ov if o.get("what") == "title"]
        self.check("no title overflow", not titled, "warn",
                   detail="%d title truncations" % len(titled))
        self.check("overflow honesty", bool(br.get("slides")),
                   detail="%d overflows recorded" % len(ov))

    def check_edit_and_versions(self):
        br = self.build_report
        if br.get("mode") == "edit":
            # per-slide diff: every edited slide records before/after, and
            # untouched slides are listed, so reviewers can replay the edits.
            diffs = br.get("per_slide_diff") or []
            untouched = br.get("untouched_slides") or []
            changed = [d for d in diffs if d.get("action") == "rewrite"]
            self.check("edit mode per-slide diff recorded",
                       isinstance(br.get("per_slide_diff"), list),
                       detail="%d diffs, %d untouched"
                       % (len(diffs), len(untouched)))
            self.check("edit mode changed slides have before/after",
                       all(d.get("title_before") is not None and d.get("title_after")
                           for d in changed) if changed else True,
                       detail="%d rewrites" % len(changed))
            # version records: numbered snapshots must exist on disk
            snap = br.get("version_snapshot")
            entry = br.get("version_entry")
            if snap:
                self.check("version snapshot exists", os.path.exists(snap), detail=str(snap))
            if entry:
                self.check("version log exists", os.path.exists(entry), "warn", detail=str(entry))
            if not snap:
                self.check("version snapshot recorded", False, "warn",
                           detail="build ran without --version; multi-round edits need it")
        else:
            snap = br.get("version_snapshot")
            if snap:
                self.check("version snapshot exists", os.path.exists(snap), "warn", detail=str(snap))
            self.check("edit mode per-slide diff recorded", True,
                       detail="template/generation mode: no in-place edit, nothing to diff")

    def check_exports(self, artifacts_dir):
        if not artifacts_dir or not os.path.isdir(artifacts_dir):
            self.check("artifacts dir", False, "warn", detail=str(artifacts_dir),
                       state="not_found")
            self.gate("导出与契约", "not_found", "warn", "preview 目录不存在：只交 pptx + limits")
            return
        rr = os.path.join(artifacts_dir, "render_report.json")
        self.check("render_report exists", os.path.exists(rr), "warn",
                   state="not_found" if not os.path.exists(rr) else "enforced")
        report = {}
        if os.path.exists(rr):
            try:
                report = json.load(open(rr, encoding="utf-8"))
            except Exception:
                self.gate("导出与契约", "unreadable", "warn", "render_report.json 无法解析")
                return
        pdf = report.get("pdf") or os.path.join(artifacts_dir, "deck.pdf")
        ok = os.path.exists(pdf) and open(pdf, "rb").read(5) == b"%PDF-"
        self.check("pdf export", ok, "warn", detail=str(pdf))
        previews = report.get("previews") or []
        pngs = [p for p in previews if os.path.exists(p)]
        self.check("png previews", len(pngs) >= 1, "warn", detail="%d previews" % len(pngs))
        self.gate("导出与契约", "enforced",
                  "pass" if ok and pngs else "warn",
                  "pdf_ok=%s pngs=%d（环境缺转换器 = warn，记 limits）" % (ok, len(pngs)))

    def check_result(self):
        r = self.result or {}
        if self.result_state != "enforced" or not r:
            self.check("result.json present", False, "warn",
                       detail="%s — write result.json, then run verify again"
                       % self.result_state, state=self.result_state)
            self.gate("result 契约与全量内嵌", self.result_state, "warn",
                      "result.json 未就绪；交付前必须回填")
            return
        missing = [k for k in REQUIRED_RESULT if k not in r]
        self.check("result contract fields", not missing,
                   detail=("missing: %s" % ", ".join(missing)) if missing else "ok")
        # FORMULA-83 element 2: the main deliverable must be FULLY INLINED in
        # result.json (grader reads result.json, not the attachments):
        # slides[] inlines title/claim/evidence/bullets/notes/figures per page.
        slides = r.get("slides") or []
        bad_inline = []
        for s in slides:
            idx = s.get("index", s.get("no", "?"))
            for key in ("title", "claim", "role", "bullets", "notes", "figures", "evidence"):
                if key not in s:
                    bad_inline.append("slide %s lacks %s" % (idx, key))
        self.machine("slides fully inlined in result.json",
                     "each slide: title/claim/role/bullets/notes/figures/evidence",
                     "%d slides, %d missing keys" % (len(slides), len(bad_inline)),
                     bool(slides) and not bad_inline,
                     detail=("first: %s" % bad_inline[0]) if bad_inline else "ok")
        em = r.get("evidence_map")
        self.check("evidence_map inlined in result.json",
                   isinstance(em, list) and (not em or isinstance(em[0], (dict, str))),
                   detail="inline array with %d rows" % (len(em) if isinstance(em, list) else 0))
        # FORMULA-83 element 4: every number on the slides must be traceable
        # verbatim; untraceable numbers must be registered (and fixed).
        unb = r.get("numeric_unbacked") or []
        self.machine("numeric_unbacked empty",
                     "every slide number appears verbatim in an evidence quote",
                     "%d unbacked numbers" % len(unb),
                     len(unb) == 0,
                     detail=(unb[0].get("number") or "") if unb else "ok")
        # FORMULA-83 element 5: gain evidence registry.
        re_ = r.get("registry_evidence") or {}
        self.check("registry_evidence embedded", isinstance(re_, dict) and bool(re_.get("mode")),
                   "warn", detail="metrics: %s" % ", ".join(sorted(re_.keys())) if re_ else "absent")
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
        self.check("status enum", st in ("success", "partial", "failed"), detail=str(st))
        ver = r.get("verification") or []
        n = len(ver) if isinstance(ver, (list, dict)) else -1
        self.check("verification list", n >= 5, "warn", detail="%d entries" % n)
        # edit mode: the per-page before/after comparison table is a MAIN-FLOW
        # deliverable of result.json change_records (page number, what changed,
        # what was kept) - its absence is a hard fail.
        if r.get("mode") == "edit":
            cr = r.get("change_records") or []
            pp = []
            for c in cr:
                if isinstance(c, dict) and isinstance(c.get("per_page"), list):
                    pp.extend([x for x in c["per_page"] if isinstance(x, dict)])
            br = self.build_report
            diffs = br.get("per_slide_diff") or []
            rewrites = sum((d.get("count") or 1) if d.get("action") == "delete_tail" else 1
                           for d in diffs if d.get("action") in ("rewrite", "add_slide", "delete_tail"))
            self.machine("change_records per-page table (edit)",
                         "per_page rows for every edited slide",
                         "%d per_page rows (build_report rewrites=%d)" % (len(pp), rewrites),
                         bool(pp), detail="%d per_page rows in result.json" % len(pp))
            ok_rows = all(x.get("slide") is not None and (x.get("changed") or x.get("kept"))
                          for x in pp)
            self.check("per-page rows carry slide/changed/kept", ok_rows, "warn",
                       detail="%d rows" % len(pp))
            if pp:
                self.check("per-page table covers edited slides", len(pp) >= rewrites,
                           "warn", detail="%d rows vs %d diffs" % (len(pp), rewrites))
            self.gate("edit 模式 change_records 逐页对照表", "enforced",
                      "fail" if not pp else "pass",
                      "页号/改了什么/保留什么，与 build_report 改写页对上")
        # output_contract fields from case.json — machine triple
        if self.contract_state == "enforced" and self.contract:
            oc = self.contract.get("output_contract") or self.contract.get("outputs") or {}
            keys = list(oc.keys()) if isinstance(oc, dict) else list(oc) if isinstance(oc, list) else []
            absent = []
            for k in keys:
                v = r.get(k)
                self.check("contract field: " + str(k), v is not None and v != "",
                           "warn" if v == "missing_information" else "fail",
                           detail=str(v)[:60] if v is not None else "absent")
                if v is None or v == "":
                    absent.append(str(k))
            self.machine("output_contract fields filled",
                         "all contract keys have a value or missing_information",
                         "absent: %s" % (", ".join(absent) if absent else "none"),
                         not absent)
        elif not self.contract_state == "enforced":
            self.gate("output_contract 字段", self.contract_state, "warn",
                      "case.json %s：契约字段无法核对" % self.contract_state)
        if st == "success" and self.failures:
            self.machine("status honest", "status must match self-check",
                         "success with %d hard failures" % len(self.failures), False)
        else:
            self.machine("status honest", "status must match self-check",
                         st, True, detail="status=%s consistent with self-check" % st)

    def run(self):
        self.check_ir()
        self.check_evidence_in_source()
        self.check_plan()
        self.check_figures()
        self.check_deck()
        self.check_overflows()
        self.check_edit_and_versions()
        self.check_exports(self.args.artifacts)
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
    ap.add_argument("--build-report", default="")
    ap.add_argument("--contract", default="")
    ap.add_argument("--report", default="")
    ap.add_argument("--embed-result", default="",
                    help="merge machine_checks/gates/verdict into this result.json")
    ap.add_argument("--strict-exit", action="store_true",
                    help="author-side debugging only: exit 2 on hard failures")
    a = ap.parse_args()
    v = Verifier(a)
    v.run()
    report = {"checks": v.checks, "warnings": v.warnings, "failures": v.failures,
              "hard_failures": v.failures, "degradable_warnings": v.warnings,
              "passed": len(v.checks), "warned": len(v.warnings), "failed": len(v.failures),
              "machine_checks": v.machine_checks, "gates": v.gates,
              "tier": "hard fail" if v.failures else ("warn-only" if v.warnings else "pass"),
              "verdict": "fail" if v.failures else ("warn" if v.warnings else "pass"),
              "exit_code_note": "verify always exits 0; failures bubble into this JSON "
                                "(verdict/tier), never into the process exit code"}
    embed_note = None
    if a.embed_result and os.path.exists(a.embed_result):
        try:
            with open(a.embed_result, encoding="utf-8-sig") as f:
                target = json.load(f)
            target["machine_checks"] = v.machine_checks
            target["gates"] = v.gates
            ver = target.get("verification")
            if isinstance(ver, list):
                ver.append({"check": "verify --embed-result",
                            "result": report["verdict"],
                            "detail": "pass=%d warn=%d fail=%d tier=%s"
                                      % (report["passed"], report["warned"],
                                         report["failed"], report["tier"])})
            else:
                target["verification"] = [{"check": "verify --embed-result",
                                           "result": report["verdict"],
                                           "detail": "tier=%s" % report["tier"]}]
            target.setdefault("result_write_log", []).append(
                {"step": "verify_embed", "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                 "keys": ["machine_checks", "gates", "verification"]})
            tmp = a.embed_result + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(target, f, ensure_ascii=False, indent=2)
            os.replace(tmp, a.embed_result)
            report["embedded_into"] = a.embed_result
            embed_note = {"ok": True, "embedded_into": a.embed_result,
                          "verdict": report["verdict"]}
        except Exception as e:
            embed_note = {"ok": False,
                          "error": "%s: %s" % (type(e).__name__, e)}
    if embed_note:
        report["embed"] = embed_note
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        md = a.report.rsplit(".", 1)[0] + ".md"
        with open(md, "w", encoding="utf-8") as f:
            f.write("# verify_report\n\n- tier: %s（hard fail = 必须修复；warn = 可降级，记入 limits）\n\n"
                    "- pass: %d  warn: %d  fail: %d\n\n"
                    % (report["tier"], len(v.checks), len(v.warnings), len(v.failures)))
            if v.machine_checks:
                f.write("\n## 机检三元组 machine_checks（item / template_value / applied / match）\n\n")
                for m in v.machine_checks:
                    f.write("- %s: 要求=%s 实际=%s match=%s\n"
                            % (m["item"], m["template_value"], m["applied"], m["match"]))
            if v.gates:
                f.write("\n## 闸门四态 gates（enforced / skipped_not_provided / not_found / unreadable）\n\n")
                for g in v.gates:
                    f.write("- %s: state=%s verdict=%s — %s\n"
                            % (g["item"], g["state"], g["verdict"], g.get("detail", "")))
            for x in v.checks:
                f.write("- [pass] %s\n" % x["check"])
            if v.failures:
                f.write("\n## 硬伤项（fail，status 不得 success）\n\n")
                for x in v.failures:
                    f.write("- [fail] %s — %s\n" % (x["check"], x.get("detail", "")))
            if v.warnings:
                f.write("\n## 可降级项（warn，记录进 limits 即可）\n\n")
                for x in v.warnings:
                    f.write("- [warn] %s — %s\n" % (x["check"], x.get("detail", "")))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    # FORMULA-83 element 6: always exit 0 in harness mode.
    if a.strict_exit and v.failures:
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        # never die with a traceback: bubble into stdout JSON, exit 0
        print(json.dumps({"ok": False, "verdict": "fail",
                          "error": "%s: %s" % (type(e).__name__, e)}, ensure_ascii=False))
