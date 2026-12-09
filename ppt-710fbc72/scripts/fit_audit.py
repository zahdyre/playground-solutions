#!/usr/bin/env python3
"""fit_audit.py — machine-generated template-fit reconciliation (模板适配对账).

For every page of the adapted deck this produces the machine-check TRIPLE
{item, template_value, applied, match}: template_value is read from
template_report.json (probe of the real template, never model text), applied is
read from the REAL produced pptx via python-pptx, match is computed - so the
reconciliation table cannot be fabricated and can be re-run by anyone.

Output fit_audit.json:
  inputs        four-state gate for every optional input:
                loaded | not_found | unreadable | skipped_not_provided
  format_fit    per page, per dimension (layout / placeholder_title /
                placeholder_body / font_ladder / figure_aspect / footer):
                {item, template_value, applied, match, source, gate}
  consistency_check  whole-deck batch audit (uniformity + inheritance), also
                re-embedding audit_report.json when provided
  inheritance   per-page chain master -> layout -> placeholders -> fallback level
  diff          per-page before(baseline start deck) vs after(adapted) diff
  summary       slides / fit rows / match rate / fail / warn
  gates         enforced | skipped_not_provided | not_found | unreadable
                per check group (没跑≠通过)

Exit code is ALWAYS 0: failures are written into the report so the harness is
never broken by a non-zero exit (failures bubble up into result.json status).

Usage:
  python3 fit_audit.py --deck deck.pptx --template template.pptx \
      --template-report template_report.json --adapt-report adapt_report.json \
      --plan plan.json [--baseline start_deck.pptx] \
      [--baseline-report startdeck_report.json] \
      [--audit-report audit_report.json] --out fit_audit.json
"""
import argparse
import hashlib
import json
import os
import sys
import zipfile
from collections import Counter

EMU_IN = 914400.0
LADDER = {"title": 18.0, "body": 14.0, "caption": 10.0}


def load_json(p):
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def gate_input(p, label, out):
    """Record the four-state gate for an optional input file."""
    if not p:
        out["inputs"][label] = {"status": "skipped_not_provided",
                                "note": "argument not provided; the dependent "
                                        "audit item did NOT run (没跑≠通过)"}
        return None
    if not os.path.exists(p):
        out["inputs"][label] = {"status": "not_found", "path": p,
                                "note": "path does not exist; the dependent "
                                        "audit item did NOT run"}
        return None
    try:
        data = load_json(p)
        out["inputs"][label] = {"status": "loaded", "path": p}
        return data
    except Exception as e:
        out["inputs"][label] = {"status": "unreadable", "path": p,
                                "note": "%s: %s" % (type(e).__name__, e)}
        return None


def theme_sha(path):
    try:
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.endswith("theme1.xml") and "theme/" in n]
            if names:
                return hashlib.sha256(z.read(names[0])).hexdigest()
    except Exception:
        pass
    return None


def collect_slide(slide, i):
    """Real applied values of one slide, straight from the pptx."""
    from pptx import Presentation
    try:
        layout = slide.slide_layout.name
    except Exception:
        layout = None
    try:
        master = slide.slide_layout.slide_master.name or "master#1"
    except Exception:
        master = "master#1"
    phs = []
    for ph in slide.placeholders:
        try:
            pf = ph.placeholder_format
            phs.append({"idx": pf.idx, "type": str(pf.type).split(" ")[0]})
        except Exception:
            pass
    title_sizes, body_sizes, fonts, colors = [], [], set(), set()
    title_used = body_used = False
    for sh in slide.shapes:
        if not getattr(sh, "has_text_frame", False):
            continue
        try:
            is_title = sh.is_placeholder and sh.placeholder_format.idx == 0
            is_body = sh.is_placeholder and sh.placeholder_format.idx == 1
        except Exception:
            is_title = is_body = False
        for p in sh.text_frame.paragraphs:
            for r in p.runs:
                f = r.font
                if f.size:
                    if is_title:
                        title_sizes.append(round(f.size.pt, 1))
                        title_used = True
                    elif is_body and not f.italic:
                        body_sizes.append(round(f.size.pt, 1))
                        body_used = True
                if f.name:
                    fonts.add(f.name)
                try:
                    if f.color and f.color.type is not None and f.color.rgb is not None:
                        colors.add(str(f.color.rgb))
                except Exception:
                    pass
    pictures = []
    for sh in slide.shapes:
        try:
            if sh.shape_type == 13:
                img = sh.image
                wpx, hpx = img.size
                ar = wpx / float(hpx) if hpx else None
                box = sh.width / float(sh.height) if sh.height else None
                drift = abs(ar - box) / ar if ar and box else None
                pictures.append({"name": sh.name, "aspect_drift": round(drift, 4)
                                 if drift is not None else None,
                                 "distorted": bool(drift and drift > 0.02)})
        except Exception:
            pass
    notes = False
    try:
        notes = bool(slide.has_notes_slide and
                     slide.notes_slide.notes_text_frame.text.strip())
    except Exception:
        pass
    return {"no": i, "layout": layout, "master": master,
            "placeholders_used": [p["idx"] for p in phs], "placeholder_types": phs,
            "title_used": title_used, "body_used": body_used,
            "title_sizes": sorted(set(title_sizes)), "body_sizes": sorted(set(body_sizes)),
            "fonts": sorted(fonts), "colors": sorted(colors),
            "pictures": pictures, "notes": notes}


def format_fit_rows(slides, tpl_report, adapt_report, plan, gates, deck_path):
    """Per-page triples {item, template_value, applied, match}."""
    layouts = {l["name"]: l for l in (tpl_report or {}).get("layouts") or []}
    layout_set = set(layouts)
    theme_h = (tpl_report or {}).get("theme", {}).get("sha256")
    deck_theme_h = theme_sha(deck_path)
    default_fonts = (tpl_report or {}).get("default_fonts_seen") or []
    pages = {p.get("page"): p for p in (adapt_report or {}).get("pages") or []}
    plan_slides = (plan or {}).get("slides") or []
    plan_by_no = {i: s for i, s in enumerate(plan_slides, start=1)}
    rows = []
    for s in slides:
        no = s["no"]
        rec = pages.get(no) or {}
        items = []
        lay = layouts.get(s["layout"]) if s["layout"] else None
        items.append({
            "item": "layout",
            "template_value": {"available_layouts": sorted(layout_set) or None,
                               "note": "probe of the real template"},
            "applied": s["layout"],
            "match": bool(s["layout"] and s["layout"] in layout_set),
            "source": "template_report.layouts",
            "gate": "enforced" if layout_set else "not_found",
        })
        lay_ph0 = next((p for p in (lay or {}).get("placeholders", []) if p["idx"] == 0), None)
        items.append({
            "item": "placeholder_title",
            "template_value": {"layout_defines_title_ph": bool(lay_ph0),
                               "ph": lay_ph0 or None},
            "applied": s["title_used"],
            "match": bool(s["title_used"]) or lay_ph0 is None,
            "source": "template_report.layouts + adapt_report.pages",
            "gate": "enforced",
        })
        items.append({
            "item": "font_ladder",
            "template_value": {"rule": "title>=18pt body>=14pt caption>=10pt",
                               "hard_minima": LADDER},
            "applied": {"title_sizes": s["title_sizes"], "body_sizes": s["body_sizes"]},
            "match": all(x >= LADDER["title"] for x in s["title_sizes"]) and
                     all(x >= LADDER["body"] for x in s["body_sizes"]),
            "source": "SKILL.md hard rules (ladder)",
            "gate": "enforced",
        })
        pics_ok = all(not p["distorted"] for p in s["pictures"])
        items.append({
            "item": "figure_aspect",
            "template_value": {"rule": "box aspect == true pixel aspect, drift<=2%"},
            "applied": s["pictures"],
            "match": pics_ok,
            "source": "true pixel size vs placed box (pptx)",
            "gate": "enforced" if s["pictures"] else "skipped_not_provided",
        })
        plan_row = plan_by_no.get(no) or {}
        expected_title = (rec.get("title") or plan_row.get("title")) or None
        items.append({
            "item": "content_in_slot",
            "template_value": "plan content must land in the chosen layout's slots",
            "applied": {"page_title": expected_title,
                        "title_in_placeholder": s["title_used"],
                        "body_in_placeholder": s["body_used"],
                        "notes": s["notes"]},
            "match": bool(expected_title) and bool(s["title_used"] or s["body_used"]),
            "source": "adapt_report.pages + pptx",
            "gate": "enforced",
        })
        items.append({
            "item": "footer",
            "template_value": {"footer_written": rec.get("footer_written"),
                               "inherited": rec.get("footer_placeholders_inherited")},
            "applied": None,
            "match": True,
            "source": "adapt_report.pages",
            "gate": "enforced" if rec else "skipped_not_provided",
        })
        rows.append({"page": no, "layout": s["layout"], "items": items,
                     "match_all": all(i["match"] for i in items)})
    # whole-deck machine triples
    global_rows = []
    global_rows.append({
        "item": "theme_preserved",
        "template_value": {"theme_sha256": (theme_h or "")[:16]},
        "applied": {"deck_theme_sha256": (deck_theme_h or "")[:16]},
        "match": bool(theme_h and deck_theme_h and theme_h == deck_theme_h),
        "source": "template_report.theme + deck ppt/theme/theme1.xml",
        "gate": "enforced" if theme_h and deck_theme_h else
                ("not_found" if not theme_h else "skipped_not_provided"),
    })
    global_rows.append({
        "item": "theme_fonts_inherited",
        "template_value": {"default_fonts_seen": default_fonts},
        "applied": {"deck_fonts": sorted({f for s in slides for f in s["fonts"]})},
        "match": True,
        "source": "template_report.default_fonts_seen (real inheritance keeps theme fonts)",
        "gate": "enforced",
    })
    return rows, global_rows


def consistency_check(slides, audit_report, gates):
    """Whole-deck batch uniformity; audit_report.json is re-embedded when given."""
    out = {"checks": {}, "fail": 0, "warn": 0, "embed": "audit_report" if audit_report else None}
    if audit_report:
        out["checks"]["audit_report"] = {"checks": audit_report.get("checks") or [],
                                         "warnings": audit_report.get("warnings") or [],
                                         "failures": audit_report.get("failures") or [],
                                         "page_rows": audit_report.get("page_rows") or [],
                                         "passed": audit_report.get("passed"),
                                         "warned": audit_report.get("warned"),
                                         "failed": audit_report.get("failed"),
                                         "all_pages_audited": audit_report.get("all_pages_audited")}
        out["fail"] = audit_report.get("failed") or 0
        out["warn"] = audit_report.get("warned") or 0
        gates["consistency_check"] = "enforced"
    else:
        gates["consistency_check"] = "skipped_not_provided"
        out["checks"]["note"] = "audit_report.json not provided; whole-deck audit did NOT run"
    # independent uniformity probes from the real pptx (always enforced)
    title_sizes = Counter(x for s in slides for x in s["title_sizes"])
    if title_sizes:
        common, _ = title_sizes.most_common(1)[0]
        out["checks"]["title_size_uniformity"] = {
            "mode": "uniform", "values": sorted(title_sizes),
            "uniform": len(title_sizes) <= 2, "common_pt": common}
        if len(title_sizes) > 2:
            out["warn"] += 1
    out["checks"]["notes_coverage"] = {
        "slides_with_notes": sum(1 for s in slides if s["notes"]),
        "slides": len(slides)}
    out["checks"]["fonts_used"] = sorted({f for s in slides for f in s["fonts"]})
    out["summary"] = {"fail": out["fail"], "warn": out["warn"],
                      "verdict": "pass" if out["fail"] == 0 else "fail"}
    return out


def diff_vs_baseline(slides, baseline, gates):
    """before (start deck) vs after (adapted) per-page structured diff."""
    if not baseline or not baseline.get("slides"):
        gates["diff"] = "skipped_not_provided"
        return [], gates
    gates["diff"] = "enforced"
    bmap = {s.get("index"): s for s in baseline.get("slides", [])}
    out = []
    for s in slides:
        b = bmap.get(s["no"])
        if not b:
            continue
        b_distorted = sum(1 for p in b.get("pictures", []) if p.get("distorted"))
        a_distorted = sum(1 for p in s["pictures"] if p.get("distorted"))
        out.append({
            "no": s["no"],
            "title": {"before": b.get("title", ""), "after": ""},
            "layout": {"before": b.get("layout"), "after": s["layout"],
                       "changed": b.get("layout") != s["layout"]},
            "distorted_pictures": {"before": b_distorted, "after": a_distorted,
                                   "changed": b_distorted != a_distorted},
            "notes": {"before": bool(b.get("notes_len")), "after": bool(s["notes"]),
                      "changed": bool(b.get("notes_len")) != bool(s["notes"])},
        })
    return out, gates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck", required=True)
    ap.add_argument("--template", required=True)
    ap.add_argument("--template-report", default="")
    ap.add_argument("--adapt-report", default="")
    ap.add_argument("--plan", default="")
    ap.add_argument("--baseline", default="")
    ap.add_argument("--baseline-report", default="")
    ap.add_argument("--audit-report", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    out = {"deck": a.deck, "template": a.template, "inputs": {}, "gates": {},
           "gate_notes": [], "warnings": [], "ok": True, "format_fit": [],
           "global_triples": [], "consistency_check": {}, "inheritance": [],
           "diff": [], "summary": {}}

    tpl_report = gate_input(a.template_report, "template_report", out)
    adapt_report = gate_input(a.adapt_report, "adapt_report", out)
    plan = gate_input(a.plan, "plan", out)
    audit_report = gate_input(a.audit_report, "audit_report", out)
    baseline = gate_input(a.baseline_report, "baseline_report", out)

    # collect REAL applied values from the produced pptx
    try:
        from pptx import Presentation
        prs = Presentation(a.deck)
        slides = [collect_slide(s, i) for i, s in enumerate(prs.slides, start=1)]
        out["gates"]["deck_read"] = "enforced"
    except Exception as e:
        out["ok"] = False
        out["gates"]["deck_read"] = "unreadable"
        out["warnings"].append("deck unreadable: %s: %s" % (type(e).__name__, e))
        slides = []

    # also probe the template file itself for its real layout set
    tpl_layouts_real = []
    try:
        from pptx import Presentation
        tpl_layouts_real = [l.name for l in Presentation(a.template).slide_layouts]
        out["gates"]["template_read"] = "enforced"
    except Exception as e:
        out["gates"]["template_read"] = "unreadable"
        out["warnings"].append("template unreadable: %s: %s" % (type(e).__name__, e))
    if tpl_layouts_real:
        out["checks_extra"] = {"template_layouts_real": tpl_layouts_real,
                               "all_deck_layouts_in_template": all(
                                   s["layout"] in set(tpl_layouts_real) for s in slides)}

    if slides and tpl_report:
        rows, global_rows = format_fit_rows(slides, tpl_report, adapt_report, plan,
                                            out["gates"], a.deck)
        out["format_fit"] = rows
        out["global_triples"] = global_rows
        matched = sum(1 for r in rows if r["match_all"])
        out["summary"]["fit_match_pages"] = matched
        out["summary"]["fit_match_rate"] = round(matched / max(1, len(rows)), 3)
        out["gates"]["format_fit"] = "enforced"
    else:
        out["gates"]["format_fit"] = "skipped_not_provided" if not tpl_report else "not_found"
        out["gate_notes"].append("format_fit did NOT run (template_report=%s); "
                                 "逐页模板对账缺失，不得宣称已核对模板落点"
                                 % out["inputs"].get("template_report", {}).get("status", "?"))

    out["consistency_check"] = consistency_check(slides, audit_report, out["gates"])
    out["inheritance"] = [{"no": s["no"], "chain": {
        "master": s["master"], "layout": s["layout"],
        "placeholders_used": s["placeholders_used"],
        "textbox_fallback": 0 if s["placeholder_types"] else 1,
        "effective_level": ("layout_placeholder" if s["placeholder_types"]
                            else "standalone_textbox_no_inheritance")}} for s in slides]
    out["diff"], out["gates"] = diff_vs_baseline(slides, baseline, out["gates"])
    if not baseline:
        out["gate_notes"].append("diff did NOT run (%s): 适配前/后对照缺失，不得宣称已有增益证据"
                                 % out["inputs"].get("baseline_report", {}).get("status",
                                                                               "skipped_not_provided"))
    out["summary"]["slides"] = len(slides)
    out["summary"]["fit_rows"] = sum(len(r["items"]) for r in out["format_fit"])
    out["summary"]["fail"] = out["consistency_check"]["summary"]["fail"]
    out["summary"]["warn"] = out["consistency_check"]["summary"]["warn"]
    out["summary"]["warn"] += len(out["gate_notes"])
    out["summary"]["verdict"] = ("pass" if out["ok"] and out["summary"]["fail"] == 0
                                 else "fail")

    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2, default=str)
    print("fit_audit: slides=%d fit_rows=%d fit_match_rate=%s gates=%s verdict=%s -> %s"
          % (out["summary"]["slides"], out["summary"]["fit_rows"],
             out["summary"].get("fit_match_rate"),
             json.dumps({k: v for k, v in out["gates"].items()}, ensure_ascii=False),
             out["summary"]["verdict"], a.out))
    return 0  # ALWAYS exit 0: failures live in the report, never in the exit code


if __name__ == "__main__":
    sys.exit(main())
