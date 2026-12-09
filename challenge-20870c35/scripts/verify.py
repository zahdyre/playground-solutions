#!/usr/bin/env python3
"""Independent verification of a briefing case (academic presentation skill).

Usage:
  python3 verify.py --ir <ir.json> --plan <plan.json> [--result <result.json>]
      [--deck <deck.pptx>] [--sources <dir>] [--artifacts <dir>]
      [--report <verify_report.json>] [--embed-result]

19 machine checks. Every check is reported as a triple
{item, template_value, applied, match} plus a four-state gate:
  enforced            the rule actually ran; match=true means pass,
                      match=false means fail (never silently passed)
  skipped_not_provided  the input the rule needs was not provided
  not_found             the target file/dir the rule needs was not found
  unreadable            the target exists but cannot be parsed
Rules that did not run are registered with their state; they NEVER default
to pass. Numbers on every page (claim + bullets) must hit verbatim inside
that page's quotes; misses are registered in numeric_unbacked.

Exit code is ALWAYS 0. The machine verdict travels in JSON only:
report["status"] and, with --embed-result, result.json["machine_check"],
result.json["numeric_unbacked"], result.json["verification"] and — when
honesty requires it — a downgrade of result.json["status"] from success.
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
NUM_RE = re.compile(r"\d+(?:\.\d+)?%?")

STATES = ("enforced", "skipped_not_provided", "not_found", "unreadable")


def norm(s):
    return re.sub(r"\s+", "", s or "")


def load_json(p):
    """Return (obj, err). err is None on success, else a (state, message) pair."""
    if not p or not os.path.exists(p):
        return None, ("not_found", str(p))
    try:
        with open(p, encoding="utf-8-sig") as f:
            return json.load(f), None
    except Exception as e:
        return None, ("unreadable", "%s: %s" % (p, e))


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


class Reporter:
    """Collects {item, template_value, applied, match} triples + gate state."""

    def __init__(self):
        self.checks = []
        self.numeric_unbacked = []
        self.passed = 0
        self.failed = 0

    def add(self, item, template_value, applied, state="enforced", match=None):
        assert state in STATES, state
        rec = {"item": item, "template_value": template_value,
               "applied": applied, "state": state, "match": match}
        rec["result"] = ("pass" if match else "fail") if state == "enforced" else state
        self.checks.append(rec)
        if state == "enforced":
            if match:
                self.passed += 1
            else:
                self.failed += 1
        return rec

    def summary(self):
        st = {}
        for s in STATES:
            st[s] = sum(1 for c in self.checks if c["state"] == s)
        verdict = "pass" if self.failed == 0 else "fail"
        return {"total": len(self.checks), "enforced": st["enforced"],
                "passed": self.passed, "failed": self.failed,
                "skipped_not_provided": st["skipped_not_provided"],
                "not_found": st["not_found"], "unreadable": st["unreadable"],
                "status": verdict}


class Verifier:
    def __init__(self, ir, plan, result, deck, sources_dir, artifacts_dir,
                 embed_pending=False):
        self.ir = ir or {}
        self.plan = plan or {}
        self.result = result or {}
        self.deck = deck
        self.artifacts_dir = artifacts_dir
        self.embed_pending = embed_pending
        self.rep = Reporter()
        self.source_text, self.source_files = collect_sources(sources_dir)
        self._c01 = None
        self._slides_main = []
        self._slides_all = []

    # ---------------------------------------------------------------- helpers
    def ev_of(self, rec):
        e = rec.get("evidence") if isinstance(rec, dict) else None
        return (e or {}).get("quote", ""), (e or {}).get("source_loc", "")

    def all_slides(self):
        if not self._slides_all:
            self._slides_all = list(self.plan.get("slides") or []) + \
                list(self.plan.get("backup_slides") or [])
        return self._slides_all

    def main_slides(self):
        if not self._slides_main:
            self._slides_main = [s for s in self.all_slides()
                                 if s.get("section") not in ("title", "backup")]
        return self._slides_main

    def ir_items(self):
        items = []
        if self.ir.get("objective"):
            items.append(("objective", self.ir["objective"]))
        for k in ("methods", "results", "limits", "conclusions", "terms"):
            for it in (self.ir.get(k) or []):
                items.append((k, it))
        return items

    def page_quotes(self, s):
        qs = []
        for ref in (s.get("evidence_refs") or []):
            if isinstance(ref, dict):
                e = ref.get("evidence") if isinstance(ref.get("evidence"), dict) else ref
                q = (e or {}).get("quote", "")
                if q:
                    qs.append(q)
        return qs

    # ---------------------------------------------------------------- C01
    def check_result_contract(self):
        item = "C01 result_contract"
        tv = ("result.json 含 case_id/status/goal/audience/coverage(6 keys)/"
              "evidence_map/sources/uncertainty/change_records/verification/outputs，"
              "且 deliverable.slides、machine_check 全量内嵌"
              "（registry_evidence 为可选增益层，缺失不判 fail），"
              "status∈{success,partial,failed,in_progress} 且与自检一致（不诚实即 fail）")
        if self.result is None or not self.result:
            self._c01 = self.rep.add(item, tv,
                                     "未提供 --result；契约与内嵌无法核对",
                                     "skipped_not_provided")
            return
        r = self.result
        missing = [k for k in REQUIRED_RESULT if k not in r]
        cov_missing = [k for k in COVERAGE_KEYS if k not in (r.get("coverage") or {})]
        dlv = r.get("deliverable") or {}
        dslides = dlv.get("slides") or []
        mcheck = r.get("machine_check") or {}
        mchecks = mcheck.get("checks") or []
        reg = r.get("registry_evidence")
        problems = []
        if missing:
            problems.append("缺字段:%s" % ",".join(missing))
        if cov_missing:
            problems.append("coverage缺:%s" % ",".join(cov_missing))
        if not dslides:
            problems.append("deliverable.slides 未内嵌")
        if not mchecks:
            if self.embed_pending:
                self._mc_pending = True
            else:
                problems.append("machine_check 未内嵌")
        if r.get("status") not in ("success", "partial", "failed", "in_progress"):
            problems.append("status=%r（非法）" % r.get("status"))
        applied = "；".join(problems) if problems else "契约+内嵌齐全，status=%s" % r.get("status")
        if not reg:
            applied += "；registry_evidence 未提供（可选增益层，不判 fail）"
        if self.embed_pending and not mchecks:
            applied += "（machine_check 由本次 --embed-result 写入）"
        self._c01 = self.rep.add(item, tv, applied, "enforced", not problems)

    def check_status_honesty(self):
        """Re-evaluate C01 at the end: success while checks failed = dishonest."""
        if self._c01 is None or self._c01["state"] != "enforced":
            return
        r = self.result or {}
        if r.get("status") == "success" and self.rep.failed > 0:
            self._c01["match"] = False
            self._c01["result"] = "fail"
            self._c01["applied"] += ("；不诚实：status=success 但 %d 项机检 fail"
                                     % self.rep.failed)

    # ---------------------------------------------------------------- C02-C04
    def check_ir(self):
        item = "C02 ir_schema"
        tv = "ir.schema == briefing_ir/1.0"
        if not self.ir:
            self.rep.add(item, tv, "ir.json 缺失，无法核对", "skipped_not_provided")
        else:
            ok = self.ir.get("schema", "").startswith("briefing_ir")
            self.rep.add(item, tv, "schema=%s" % self.ir.get("schema", ""),
                         "enforced", ok)

        item = "C03 ir_structure_evidence"
        tv = ("objective/methods/results/limits/conclusions 齐全；每条 quote+"
              "source_loc；figures/tables 有 caption+source_loc")
        missing = [k for k in ("objective", "methods", "results", "limits", "conclusions")
                   if k not in self.ir]
        no_ev = []
        for kind, it in self.ir_items():
            q, loc = self.ev_of(it)
            if not q or not loc:
                no_ev.append("%s:%s" % (kind, it.get("id") or it.get("term") or it.get("label")))
        for k in ("figures", "tables"):
            for it in (self.ir.get(k) or []):
                if not it.get("caption") or not it.get("source_loc"):
                    no_ev.append("%s:%s" % (k, it.get("id")))
        applied = "缺节:%s 缺证据:%s" % (missing, no_ev) if (missing or no_ev) else \
            "%d 项条目证据齐全" % len(self.ir_items())
        self.rep.add(item, tv, applied, "enforced", not missing and not no_ev)

    def check_quotes_verbatim(self):
        item = "C04 quotes_verbatim_source"
        tv = "每条 quote 在提取的源文本中逐字命中（规范空白后子串匹配）"
        if not self.source_text:
            self.rep.add(item, tv, "--sources 未提供或为空；逐字回证未运行",
                         "skipped_not_provided")
            return
        ns = norm(self.source_text)
        bad = []
        checked = 0
        for kind, it in self.ir_items():
            q, loc = self.ev_of(it)
            if not q:
                continue
            checked += 1
            if norm(q) not in ns:
                bad.append("%s:%r" % (loc or kind, q[:60]))
        for it in ((self.ir.get("figures") or []) + (self.ir.get("tables") or [])):
            cap = it.get("caption", "")
            if cap:
                checked += 1
                if norm(cap) not in ns:
                    bad.append("%s:%r" % (it.get("source_loc") or it.get("id"), cap[:60]))
        applied = "%d/%d 命中；未命中:%s" % (checked - len(bad), checked, bad[:4]) \
            if bad else "%d/%d 全部逐字命中" % (checked, checked)
        self.rep.add(item, tv, applied, "enforced", not bad)

    # ---------------------------------------------------------------- C05-C16
    def check_plan(self):
        item = "C05 plan_schema_slides"
        tv = "plan.schema == deck_plan/1.0 且 slides ≥ 2"
        if not self.plan:
            self.rep.add(item, tv, "plan.json 缺失，无法核对", "skipped_not_provided")
        else:
            ok = self.plan.get("schema", "").startswith("deck_plan") and \
                len(self.all_slides()) >= 2
            self.rep.add(item, tv,
                         "schema=%s slides=%d" % (self.plan.get("schema"),
                                                  len(self.all_slides())),
                         "enforced", ok)

        item = "C06 slide_budget"
        cap = self.plan.get("max_slides")
        tv = "正片（title/backup 之外）页数 ≤ max_slides"
        n = len(self.main_slides())
        ok = n <= (cap if isinstance(cap, int) else 10 ** 9)
        self.rep.add(item, tv, "%d 正片 ≤ %s" % (n, cap), "enforced", ok)

        item = "C07 narrative_order"
        tv = "节序 title→intro→method→results→conclusion→qa→backup 不回跳"
        order = [s.get("section", "?") for s in self.all_slides()]
        pos = {k: i for i, k in enumerate(SECTION_ORDER)}
        prev = -1
        bad = None
        for sec in order:
            i = pos.get(sec, 99)
            if i < prev:
                bad = sec
                break
            prev = max(prev, i)
        self.rep.add(item, tv,
                     "回跳:%s" % bad if bad else "->".join(order),
                     "enforced", bad is None)

        item = "C08 per_slide_claim_strength"
        tv = "每张正片有唯一非空 claim；claim_strength ∈ 四档"
        bad = []
        for s in self.main_slides():
            if not (s.get("claim") or "").strip():
                bad.append("无claim:%s" % s.get("title"))
            if s.get("claim_strength") not in STRENGTHS:
                bad.append("强度非法:%s=%r" % (s.get("title"), s.get("claim_strength")))
        self.rep.add(item, tv,
                     "；".join(bad[:5]) if bad else "%d 张正片均合格" % len(self.main_slides()),
                     "enforced", not bad)

        item = "C09 spoken_notes_what_to_say"
        tv = ("每张正片备注含 takeaway + 口语 tell（what-to-say）；"
              "tell 不复述 bullets/claim（逐字相等即 fail）")
        bad = []
        for s in self.main_slides():
            n = s.get("speaker_notes") or {}
            if not (n.get("takeaway") or "").strip():
                bad.append("缺takeaway:%s" % s.get("title"))
            tell = (n.get("tell") or "").strip()
            if not tell:
                bad.append("缺口语tell:%s" % s.get("title"))
            else:
                repeats = [b for b in (s.get("bullets") or []) if norm(b) == norm(tell)]
                if repeats or norm(tell) == norm(s.get("claim", "")):
                    bad.append("tell复述页面:%s" % s.get("title"))
        self.rep.add(item, tv,
                     "；".join(bad[:5]) if bad else "%d 张正片备注合格" % len(self.main_slides()),
                     "enforced", not bad)

        item = "C10 speak_seconds_rehearsal"
        tv = "每张正片（含 title）有 speak_seconds 时间演练值"
        missing = []
        for s in self.all_slides():
            if s.get("section") == "backup":
                continue
            ss = (s.get("speaker_notes") or {}).get("speak_seconds")
            if not (isinstance(ss, (int, float)) and ss >= 0):
                missing.append(s.get("title"))
        self.rep.add(item, tv,
                     "缺演练:%s" % missing[:5] if missing else "正片全部有 speak_seconds",
                     "enforced", not missing)

        # timing three-way consistency: 节合计 = 页合计 = plan 声明合计
        item = "C11 timing_three_way"
        tv = "时长自洽：节合计 = 正片页合计 = plan.timing.total_seconds（±2 秒）"
        sec_sum = 0
        section_sum = {}
        for s in self.all_slides():
            ss = (s.get("speaker_notes") or {}).get("speak_seconds")
            if isinstance(ss, (int, float)) and ss >= 0:
                sec_sum += int(ss)
                section_sum[s.get("section", "?")] = \
                    section_sum.get(s.get("section", "?"), 0) + int(ss)
        declared = (self.plan.get("timing") or {}).get("total_seconds")
        ok = isinstance(declared, (int, float)) and abs(declared - sec_sum) <= 2
        applied = "节合计=%s 页合计=%d 声明=%s" % (section_sum, sec_sum, declared)
        self.rep.add(item, tv, applied, "enforced", ok)

        item = "C12 timing_fits_budget"
        tv = "正页讲时合计 ≤ 时限×60 秒（容差 +36 秒）"
        budget = float(self.plan.get("time_minutes") or 0) * 60
        ok = budget > 0 and sec_sum <= budget + 36
        self.rep.add(item, tv, "合计 %d 秒 vs 预算 %d 秒" % (sec_sum, budget),
                     "enforced", ok)

        self._check_numbers_verbatim()
        self._check_figures()
        self._check_qa()
        self._check_tradeoffs()

    def _check_numbers_verbatim(self):
        item = "C13 numbers_verbatim_in_quotes"
        tv = ("页内每个数字（claim+bullets）必须在该页 evidence quote 中逐字出现；"
              "未命中登记 numeric_unbacked")
        nsrc = norm(self.source_text) if self.source_text else ""
        for idx, s in enumerate(self.all_slides(), 1):
            texts = " ".join([s.get("claim") or ""] + list(s.get("bullets") or []))
            quotes_pool = norm("".join(self.page_quotes(s)))
            for tok in sorted(set(NUM_RE.findall(texts))):
                t = norm(tok)
                if t and t in quotes_pool:
                    continue
                self.rep.numeric_unbacked.append({
                    "slide": idx, "section": s.get("section"),
                    "title": s.get("title", "")[:40],
                    "token": tok, "in_quote": False,
                    "in_source": bool(nsrc and t in nsrc)})
        nb = self.rep.numeric_unbacked
        applied = "numeric_unbacked=%s" % nb if nb else "页内数字全部在 quote 中逐字命中"
        self.rep.add(item, tv, applied, "enforced", not nb)

    def _check_figures(self):
        item = "C14 figure_binding"
        tv = "页引用图存在于 IR 且有题注+来源；未用图进取舍记录"
        figs = {f.get("id"): f for f in (self.ir.get("figures") or [])}
        bad = []
        used = set()
        for s in self.all_slides():
            for fid in (s.get("figure_refs") or []):
                used.add(fid)
                f = figs.get(fid)
                if not f:
                    bad.append("图不存在:%s(%s)" % (fid, s.get("title", "")[:20]))
                elif not f.get("caption") or not f.get("source_loc"):
                    bad.append("图缺题注:%s" % fid)
        trade = " ".join(t.get("item", "") for t in self.plan.get("tradeoffs", []))
        for fid in figs:
            if fid not in used and fid not in trade:
                bad.append("未用未记录:%s" % fid)
        self.rep.add(item, tv,
                     "；".join(bad[:5]) if bad else "图 %s 全部绑定或记录" % sorted(used),
                     "enforced", not bad)

    def _check_qa(self):
        item = "C15 qa_prep_pointer_backup"
        tv = "qa ≥ 4 条；每条有 question+answer+pointer（有效页号）+backup（边界或备用页）"
        qa = self.plan.get("qa") or []
        n_slides = len(self.all_slides())
        bad = []
        for q in qa:
            if not (q.get("question") and q.get("answer")):
                bad.append("缺问答:%r" % q.get("question", "")[:30])
                continue
            sk = q.get("skeleton") or {}
            ptr = q.get("page_ref")
            if not isinstance(ptr, int):
                ptr = sk.get("evidence_page")
            if not (isinstance(ptr, int) and 1 <= ptr <= n_slides):
                bad.append("pointer无效:%r" % q.get("question", "")[:30])
            backup_ok = bool((sk.get("limit") or "").strip()) or \
                isinstance(q.get("backup_slide"), int)
            if not backup_ok:
                bad.append("缺backup:%r" % q.get("question", "")[:30])
        applied = "%d 条；%s" % (len(qa), "；".join(bad[:4]) if bad else "全部带 pointer+backup")
        self.rep.add(item, tv, applied, "enforced", len(qa) >= 4 and not bad)

    def _check_tradeoffs(self):
        item = "C16 tradeoffs_logged"
        tv = "被砍结果（未上任何页）必须进 tradeoffs（含其文本/ID）"
        results = self.ir.get("results") or []
        if not results:
            self.rep.add(item, tv, "IR 无结果，无可核对项", "enforced", True)
            return
        cited = set()
        for s in self.all_slides():
            cited.update(s.get("result_ids") or [])
        logged = " ".join(t.get("item", "") for t in self.plan.get("tradeoffs", []))
        missing = []
        for r in results:
            rid = r.get("id")
            if rid and rid not in cited:
                frag = str(r.get("claim", ""))[:20]
                if rid not in logged and (not frag or frag not in logged):
                    missing.append(rid)
        self.rep.add(item, tv,
                     "未记录被砍结果:%s" % missing if missing else "取舍记录完整",
                     "enforced", not missing)

    # ---------------------------------------------------------------- C17-C19
    def check_deck(self):
        item = "C17 deck_opens"
        tv = "deck.pptx 存在且可被 python-pptx 打开"
        if not self.deck:
            self.rep.add(item, tv, "未提供 --deck；未核对", "skipped_not_provided")
            self.rep.add("C18 deck_content_notes",
                         "页数 ≥ plan 页数（含备用）且 ≥80% 内容页有备注",
                         "C17 门未通过，未核对", "skipped_not_provided")
            return
        if not os.path.exists(self.deck):
            self.rep.add(item, tv, "文件不存在:%s" % self.deck, "not_found")
            self.rep.add("C18 deck_content_notes",
                         "页数 ≥ plan 页数（含备用）且 ≥80% 内容页有备注",
                         "C17 门未通过，未核对", "skipped_not_provided")
            return
        try:
            from pptx import Presentation
            prs = Presentation(self.deck)
        except Exception as e:
            self.rep.add(item, tv, "无法打开:%s" % e, "unreadable")
            self.rep.add("C18 deck_content_notes",
                         "页数 ≥ plan 页数（含备用）且 ≥80% 内容页有备注",
                         "C17 门未通过，未核对", "skipped_not_provided")
            return
        self.rep.add(item, tv, "可打开（python-pptx）", "enforced", True)

        item = "C18 deck_content_notes"
        tv = "页数 ≥ plan 页数（含备用）且 ≥80% 内容页有备注"
        want = len(self.all_slides())
        got = len(list(prs.slides))
        notes = 0
        for s in prs.slides:
            try:
                if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip():
                    notes += 1
            except Exception:
                pass
        content = max(1, len(self.all_slides()))
        ok = got >= want and notes >= 0.8 * content
        self.rep.add(item, tv,
                     "deck %d 页(plan %d)，备注 %d/%d" % (got, want, notes, got),
                     "enforced", ok)

    def check_exports(self):
        item = "C19 exports_honest"
        tv = ("预览产物与 render_report 一致且诚实：pdf 有 %PDF 头或如实告警；"
              "无渲染器时如实记录")
        if not self.artifacts_dir:
            self.rep.add(item, tv, "未提供 --artifacts；未核对", "skipped_not_provided")
            return
        if not os.path.isdir(self.artifacts_dir):
            self.rep.add(item, tv, "目录不存在:%s" % self.artifacts_dir, "not_found")
            return
        rr = os.path.join(self.artifacts_dir, "render_report.json")
        if not os.path.exists(rr):
            self.rep.add(item, tv, "render_report.json 不存在", "not_found")
            return
        report, err = load_json(rr)
        if err:
            self.rep.add(item, tv, "render_report 不可读:%s" % err[1], "unreadable")
            return
        status = report.get("status", "")
        if not status:
            # backward compat: derive from converter/pdf_ok/previews
            status = "ok" if (report.get("pdf_ok") and report.get("previews")) else \
                ("pdf_only_no_png" if report.get("pdf_ok") else "no_renderer")
        honest = status in ("ok", "pdf_only_no_png", "no_renderer")
        pdf = report.get("pdf") or os.path.join(self.artifacts_dir, "deck.pdf")
        if honest and status in ("ok", "pdf_only_no_png"):
            try:
                honest = open(pdf, "rb").read(5) == b"%PDF-"
            except Exception:
                honest = False
        previews = report.get("previews") or []
        pngs = [p for p in previews if os.path.exists(p)]
        if honest and status == "ok":
            honest = len(pngs) >= 1
        applied = "render=%s pdf_ok=%s png=%d" % (status, honest and status != "no_renderer", len(pngs))
        self.rep.add(item, tv, applied, "enforced", honest)

    # ---------------------------------------------------------------- run
    def run(self):
        self.check_result_contract()
        self.check_ir()
        self.check_quotes_verbatim()
        self.check_plan()
        self.check_deck()
        self.check_exports()
        self.check_status_honesty()

    def report(self):
        return {"summary": self.rep.summary(),
                "checks": self.rep.checks,
                "numeric_unbacked": self.rep.numeric_unbacked,
                "status": self.rep.summary()["status"]}


def embed_result(result_path, report, verifier):
    """Merge machine_check/numeric_unbacked/verification into result.json and
    keep the status honest (success only survives a machine pass; skeleton
    status in_progress is finalized by the machine verdict)."""
    r, err = load_json(result_path)
    if err:
        print(json.dumps({"embed": "failed", "error": err[1]}, ensure_ascii=False))
        return False
    r = r or {}
    r["machine_check"] = report
    r["numeric_unbacked"] = report["numeric_unbacked"]
    r["verification"] = [
        {"check": c["item"], "result": c["result"], "detail": c["applied"]}
        for c in report["checks"]]
    s = report["summary"]
    has_out = bool((r.get("outputs") or {}).get("pptx")) or \
        bool((r.get("outputs") or {}).get("plan")) or \
        bool((r.get("outputs") or {}).get("ir"))
    if r.get("status") == "success" and report["status"] == "fail":
        r["status"] = "partial"
        r.setdefault("change_records", []).append({
            "step": "verify",
            "change": "status success→partial（机检存在 fail）",
            "reason": "状态由校验决定，不由乐观决定",
            "basis": "verify.py machine_check"})
    elif r.get("status") not in ("success", "partial", "failed"):
        if report["status"] == "pass" and s["enforced"] == s["total"]:
            r["status"] = "success"
        else:
            r["status"] = "partial" if has_out else "failed"
        r.setdefault("change_records", []).append({
            "step": "verify",
            "change": "status 骨架(in_progress)→%s（机检 %s，enforced=%d/%d）"
                      % (r["status"], report["status"], s["enforced"], s["total"]),
            "reason": "状态由校验决定", "basis": "verify.py machine_check"})
    with open(result_path, "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=2)
    print(json.dumps({"embed": "ok", "machine_status": report["status"],
                      "result_status": r.get("status")}, ensure_ascii=False))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--result", default="")
    ap.add_argument("--deck", default="")
    ap.add_argument("--sources", default="")
    ap.add_argument("--artifacts", default="")
    ap.add_argument("--report", default="")
    ap.add_argument("--embed-result", action="store_true")
    a = ap.parse_args()

    ir, ir_err = load_json(a.ir)
    plan, plan_err = load_json(a.plan)
    result = None
    if a.result:
        result, res_err = load_json(a.result)
    if ir_err:
        print(json.dumps({"error": "ir %s" % ir_err[1]}, ensure_ascii=False))
    if plan_err:
        print(json.dumps({"error": "plan %s" % plan_err[1]}, ensure_ascii=False))

    v = Verifier(ir, plan, result, a.deck, a.sources, a.artifacts,
                 embed_pending=a.embed_result)
    v.run()
    report = v.report()

    if a.report:
        try:
            with open(a.report, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
            md = a.report.rsplit(".", 1)[0] + ".md"
            with open(md, "w", encoding="utf-8") as f:
                s = report["summary"]
                f.write("# verify_report（19 项机检三元组）\n\n- status: %s  "
                        "enforced=%d passed=%d failed=%d  skipped=%d  not_found=%d  unreadable=%d\n\n"
                        % (report["status"], s["enforced"], s["passed"], s["failed"],
                           s["skipped_not_provided"], s["not_found"], s["unreadable"]))
                for c in report["checks"]:
                    f.write("- [%s] %s — %s\n" % (c["result"], c["item"], c["applied"]))
                if report["numeric_unbacked"]:
                    f.write("\n# numeric_unbacked（数字无 quote 出处）\n")
                    for u in report["numeric_unbacked"]:
                        f.write("- 页%d %s token=%s in_source=%s\n"
                                % (u["slide"], u["title"], u["token"], u["in_source"]))
        except Exception as e:
            print(json.dumps({"warning": "report write failed: %s" % e},
                             ensure_ascii=False))

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if a.embed_result and a.result:
        embed_result(a.result, report, v)
    # Exit code is ALWAYS 0 — the machine verdict lives in JSON only.
    return 0


if __name__ == "__main__":
    sys.exit(main())
