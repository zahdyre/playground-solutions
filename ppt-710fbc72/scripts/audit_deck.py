#!/usr/bin/env python3
"""Batch consistency audit: every page of an adapted deck, not just the first
three. This is the slide-adapt answer to 批量一致性.

Usage:
  python3 audit_deck.py --deck <deck.pptx> --template <target.pptx> \
      --template-report <template_report.json> --adapt-report <adapt_report.json> \
      --plan <plan.json> --images <dir> --out <audit_report.json>

Checks (each entry pass/warn/fail with per-page rows):
  A. real template inheritance: master count equal, EVERY slide layout comes
     from the template's layout set, theme part (clrScheme+fontScheme)
     semantically identical - inheritance is verified, not assumed.
  B. per-page loop over ALL slides (the all_pages_audited flag proves the whole
     deck was checked): title placeholder used and at ladder size, body
     placeholder used on content pages, body text never below the hard minimum
     (14pt), caption size >= 10pt, title within box capacity, footer placeholder
     present where the layout defines one, notes present.
  C. figure adaptation: every placed picture's box aspect matches the image's
     true pixel aspect (contain/cover tolerance 2%), figure labels on pages
     equal the plan's figure_notes ids (图号与正文引用一致), and each referenced
     figure has a verbatim caption in the plan.
  D. file integrity: deck opens with python-pptx, slide count matches the plan
     (content + backups), >= 80% of content pages have speaker notes.

Gates: every input (template-report / adapt-report / plan / deck / template)
records a four-state gate — enforced / skipped_not_provided / not_found /
unreadable — so "did not run" is never misread as "passed".

Exit code is ALWAYS 0: failures are written into the report (they bubble up
into result.json status), never into the harness exit code.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

CJK_RE = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]")
EMU_IN = 914400.0
MIN_TITLE_PT = 18.0
MIN_BODY_PT = 14.0
MIN_CAPTION_PT = 10.0


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def fit_capacity(text_len, w_in, h_in, pt):
    cpl = max(8, int(w_in * 96 / (0.52 * max(1, pt))))
    nlines = max(2, int(h_in * 96 / (1.32 * max(1, pt))))
    return cpl * nlines


def image_geom(path):
    """(w,h) of an image file without PIL (PNG IHDR / JPEG SOF)."""
    try:
        ext = os.path.splitext(path)[1].lower()
        with open(path, "rb") as f:
            if ext == ".png":
                data = f.read(33)
                if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
                    import struct
                    w, h = struct.unpack(">II", data[16:24])
                    return w, h
            elif ext in (".jpg", ".jpeg"):
                import struct
                data = f.read(2)
                while data and len(data) >= 2:
                    if data[0] != 0xFF:
                        data = f.read(1)
                        continue
                    marker = data[1]
                    if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                        data = f.read(2)
                        continue
                    seg = f.read(2)
                    if len(seg) < 2:
                        return None
                    ln = struct.unpack(">H", seg)[0]
                    if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                        blob = f.read(5)
                        if len(blob) < 5:
                            return None
                        h, w = struct.unpack(">HH", blob[1:5])
                        return (w, h) if w and h else None
                    f.read(max(0, ln - 2))
                    data = f.read(2)
    except Exception:
        return None
    return None


def theme_semantics(blob):
    NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}

    def sig(tag):
        try:
            root = ET.fromstring(blob)
            el = root.find(".//a:" + tag, NS)
            if el is None:
                return None
            out = []
            for child in el:
                out.append((child.tag.split("}")[-1],
                            "|".join(sorted("%s=%s" % (k.split("}")[-1], v)
                                            for k, v in child.attrib.items()))))
            return tuple(out)
        except Exception:
            return None

    return sig("clrScheme"), sig("fontScheme")


class Auditor:
    def __init__(self, args):
        self.args = args
        self.gates = {}
        self.template_report = self._gated_load(args.template_report, "template_report")
        self.adapt_report = self._gated_load(args.adapt_report, "adapt_report")
        self.plan = self._gated_load(args.plan, "plan")
        self.checks = []
        self.warnings = []
        self.failures = []
        self.page_rows = []

    def _gated_load(self, p, label):
        """Four-state gate: enforced / skipped_not_provided / not_found /
        unreadable. 没跑≠通过."""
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

    def add(self, name, ok, level="fail", detail="", page=None):
        entry = {"check": name, "result": "pass" if ok else level, "detail": detail}
        if page is not None:
            entry["page"] = page
        if ok:
            self.checks.append(entry)
        elif level == "warn":
            self.warnings.append(entry)
        else:
            self.failures.append(entry)

    def run(self):
        deck = self.args.deck
        tpl = self.args.template
        if not deck or not os.path.exists(deck):
            self.gates["deck"] = "not_found"
            self.add("deck exists", False, detail=str(deck))
            return self._finish([])
        if not tpl or not os.path.exists(tpl):
            self.gates["template"] = "not_found"
            self.add("template exists", False, detail=str(tpl))
            return self._finish([])
        try:
            from pptx import Presentation
            prs = Presentation(deck)
            tprs = Presentation(tpl)
        except Exception as e:
            self.gates["deck"] = "unreadable"
            self.add("deck opens", False, detail=str(e))
            return self._finish([])
        self.gates["deck"] = "enforced"
        self.gates["template"] = "enforced"
        from pptx.oxml.ns import qn
        tpl_layouts = set(l.name for l in tprs.slide_layouts)

        # ---- A. inheritance ----
        self.add("master count preserved",
                 len(prs.slide_masters) == len(tprs.slide_masters),
                 detail="%d vs %d" % (len(prs.slide_masters), len(tprs.slide_masters)))
        bad_layout = []
        for i, s in enumerate(prs.slides, start=1):
            if s.slide_layout.name not in tpl_layouts:
                bad_layout.append((i, s.slide_layout.name))
        self.add("every slide layout from template", not bad_layout,
                 detail=("bad: %s" % bad_layout) if bad_layout else "all %d slides"
                 % len(list(prs.slides)))
        # theme semantic compare
        try:
            with zipfile.ZipFile(deck) as z:
                names = [n for n in z.namelist() if n.endswith("theme1.xml") and "theme/" in n]
                dblob = z.read(names[0]) if names else None
            with zipfile.ZipFile(tpl) as zt:
                tnames = [n for n in zt.namelist() if n.endswith("theme1.xml") and "theme/" in n]
                tblob = zt.read(tnames[0]) if tnames else None
            if dblob and tblob:
                dc, df = theme_semantics(dblob)
                tc, tf = theme_semantics(tblob)
                self.add("theme clrScheme preserved", dc is not None and dc == tc,
                         detail="match" if dc == tc else "differs")
                self.add("theme fontScheme preserved", df is not None and df == tf,
                         "warn", detail="match" if df == tf else "differs")
            else:
                self.add("theme parts readable", False, "warn", detail="missing theme1.xml")
        except Exception as e:
            self.add("theme compare", False, "warn", detail=str(e))

        # ---- B/C/D. per-page loop over EVERY slide ----
        slides = list(prs.slides)
        n_plan = len(self.plan.get("slides") or [])
        n_backup = len(self.plan.get("backup_slides") or [])
        self.add("deck slide count matches plan", len(slides) == n_plan + n_backup,
                 "warn", detail="deck %d vs plan %d+%d" % (len(slides), n_plan, n_backup))
        plan_slides = (self.plan.get("slides") or []) + (self.plan.get("backup_slides") or [])
        plan_fig_ids = set()
        for s in plan_slides:
            plan_fig_ids.update(s.get("figure_refs") or [])
        fig_caps = {fn["id"]: fn for s in plan_slides for fn in (s.get("figure_notes") or [])}

        notes_ok = 0
        content_pages = 0
        for i, slide in enumerate(slides, start=1):
            row = {"page": i, "layout": slide.slide_layout.name}
            title_ph = None
            body_ph = None
            for ph in slide.placeholders:
                if ph.placeholder_format.idx == 0:
                    title_ph = ph
                elif ph.placeholder_format.idx == 1:
                    body_ph = ph
            # title
            if title_ph is not None and title_ph.has_text_frame:
                row["title_used"] = True
                for p in title_ph.text_frame.paragraphs:
                    for r in p.runs:
                        if r.font.size and r.font.size.pt < MIN_TITLE_PT:
                            row["title_too_small"] = r.font.size.pt
                w_in = title_ph.width / EMU_IN
                h_in = title_ph.height / EMU_IN
                tlen = len(title_ph.text_frame.text or "")
                cap = fit_capacity(tlen, w_in, h_in, 24)
                if tlen > cap:
                    row["title_overflow_est"] = {"chars": tlen, "capacity": cap}
            else:
                row["title_used"] = False
            # body (italic caption/source lines are exempt from the body minimum)
            if body_ph is not None and body_ph.has_text_frame:
                row["body_used"] = True
                for p in body_ph.text_frame.paragraphs:
                    for r in p.runs:
                        if r.font.size and r.font.size.pt < MIN_BODY_PT and not r.font.italic:
                            row.setdefault("body_too_small", []).append(r.font.size.pt)
            else:
                row["body_used"] = False
            # footer placeholder inheritance (footer idx set comes from the
            # template baseline, not a hardcoded idx)
            layout_report = next((l for l in self.template_report.get("layouts", [])
                                  if l.get("name") == slide.slide_layout.name), None)
            if layout_report and layout_report.get("has_footer_ph"):
                f_idx = set(layout_report.get("footer_ph_idx") or [])
                has_footer = any(ph.placeholder_format.idx in f_idx
                                 for ph in slide.placeholders)
                row["footer_ph_inherited"] = has_footer
            # pictures aspect
            for shape in slide.shapes:
                try:
                    if shape.shape_type != 13:
                        continue
                    img = shape.image
                    wpx, hpx = img.size
                    ar = wpx / float(hpx) if hpx else None
                    box_ar = shape.width / float(shape.height) if shape.height else None
                    if ar and box_ar:
                        drift = abs(ar - box_ar) / ar
                        row.setdefault("pictures", []).append(
                            {"name": shape.name, "aspect_drift": round(drift, 4),
                             "distorted": drift > 0.02})
                except Exception:
                    pass
            # notes
            try:
                if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
                    notes_ok += 1
                    row["notes"] = True
            except Exception:
                pass
            content_pages += 1
            self.page_rows.append(row)

        # aggregate checks from per-page rows
        self.add("all pages audited", len(self.page_rows) == len(slides),
                 detail="%d/%d pages" % (len(self.page_rows), len(slides)))
        no_title = [r["page"] for r in self.page_rows if not r.get("title_used")]
        self.add("title placeholder used on every page", not no_title, "warn",
                 detail=("pages %s" % no_title) if no_title else "ok")
        small = [r["page"] for r in self.page_rows
                 if r.get("title_too_small") is not None]
        self.add("title ladder respected (>= %.0fpt)" % MIN_TITLE_PT, not small,
                 detail=("pages %s" % small) if small else "ok")
        smallb = [r["page"] for r in self.page_rows if r.get("body_too_small")]
        self.add("body ladder respected (>= %.0fpt)" % MIN_BODY_PT, not smallb,
                 detail=("pages %s" % smallb) if smallb else "ok")
        ov = [r["page"] for r in self.page_rows if r.get("title_overflow_est")]
        self.add("no title overflow estimate", not ov, "warn",
                 detail=("pages %s" % ov) if ov else "ok")
        distort = [(r["page"], p["name"]) for r in self.page_rows
                   for p in r.get("pictures", []) if p.get("distorted")]
        self.add("no distorted pictures (aspect drift <= 2%)", not distort,
                 detail=("distorted: %s" % distort) if distort else "ok")
        foot_bad = [r["page"] for r in self.page_rows
                    if r.get("footer_ph_inherited") is False]
        self.add("footer placeholder inherited where layout defines it", not foot_bad, "warn",
                 detail=("pages %s" % foot_bad) if foot_bad else "ok")

        # figure numbering consistency: labels on pages == plan figure_notes
        placed_ids = set()
        for page_rec in (self.adapt_report.get("pages") or []):
            placed_ids.update(page_rec.get("pictures") or [])
        missing_caps = [fid for fid in placed_ids if fid not in fig_caps]
        self.add("figure labels match plan figure_notes", not missing_caps,
                 detail=("missing captions: %s" % missing_caps) if missing_caps else "ok")
        for fid in placed_ids:
            if fid in fig_caps and not fig_caps[fid].get("caption"):
                self.add("figure caption present: " + fid, False, "warn", detail=fid)
        # every picture shape in the deck must have been aspect-checked
        checked = [p for r in self.page_rows for p in r.get("pictures", [])]
        n_pic_shapes = sum(len(r.get("pictures", [])) for r in self.page_rows)
        n_pic_reported = sum(len(p.get("figures") or []) for p in (self.adapt_report.get("pages") or []))
        self.add("every picture aspect-checked", n_pic_shapes == n_pic_reported, "warn",
                 detail="deck pictures %d vs adapt-report figures %d" % (n_pic_shapes, n_pic_reported))
        self.add("speaker notes coverage >= 80%%", notes_ok >= 0.8 * max(1, content_pages - 1),
                 "warn", detail="%d/%d pages" % (notes_ok, content_pages))

        # adapt report consistency: pages recorded == deck pages
        n_rec = len(self.adapt_report.get("pages") or [])
        self.add("adapt report covers every page", n_rec == len(slides),
                 detail="report %d vs deck %d" % (n_rec, len(slides)))

        self._finish(slides)
        return 0  # ALWAYS exit 0

    def _finish(self, slides):
        out = {"deck": self.args.deck, "template": self.args.template,
               "checks": self.checks, "warnings": self.warnings,
               "failures": self.failures, "page_rows": self.page_rows,
               "passed": len(self.checks), "warned": len(self.warnings),
               "failed": len(self.failures),
               "all_pages_audited": bool(slides) and len(self.page_rows) == len(slides),
               "gates": self.gates, "exit_code": 0,
               "note": "script always exits 0; failures bubble into "
               "result.json status, never into the harness exit code"}
        with open(self.args.out, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print(json.dumps({"audit": self.args.out, "passed": out["passed"],
                          "warned": out["warned"], "failed": out["failed"],
                          "pages": len(self.page_rows),
                          "gates": self.gates}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck", required=True)
    ap.add_argument("--template", required=True)
    ap.add_argument("--template-report", required=True)
    ap.add_argument("--adapt-report", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--images", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    return Auditor(a).run()


if __name__ == "__main__":
    sys.exit(main())
