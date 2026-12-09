#!/usr/bin/env python3
"""
sci-graphical-abstract / sci-diagram verifier: independent self-check of IR
against source materials and of exported artifacts. Writes
verify_report.json / verify_report.md. **Exit code is always 0** — the
conclusion lives in the report (status fail/warn/pass) and must bubble into
result.json status; a non-zero exit must never abort the platform session.

Every check carries a gate (FORMULA-83 four states):
  enforced             = the check actually ran and produced a verdict
  skipped_not_provided = input needed for the check was not provided (e.g. no
                         source materials) — registered, NOT a pass
  not_found            = the checked object (artifact) does not exist
  unreadable           = the object exists but cannot be parsed
A skipped check is reported as "skip", never counted as "pass".

Structural panel entities (category "panel"/"phase") are layout scaffolding,
not scientific claims: exempt from label-traceability and from the hard
evidence requirement, but the panel roles of a graphical_abstract must cover
question/methods/results/conclusion (check G01, warn level).

v2 additions:
- narrative recipe checks G02-G05: each Q/M/R/C panel carries 1-3 points with
  evidence quote + source_loc + a legal evidence-strength label
  (direct/indirect/inferred/unreported); points must be traceable to sources.
- V01: strength labels on entities/relations/encodings must be legal.
- redraw guard RI0-RI4: figure_kind=redraw must carry redraw_inventory
  (original-figure element list: compartments/entities/arrows/text with
  original position -> redrawn position -> fidelity), mechanically checked for
  element counts (RI1), verbatim text (RI2), arrow direction (RI3) and
  fidelity labels (RI4).

v3 additions (FORMULA-83):
- gate four-states on every check + gates summary in the report;
- A05: SVG data-zone groups (Q/M/R/C) present for graphical_abstract (warn;
  svg_audit.py is the authoritative machine check);
- exit code always 0.

Usage:
  python3 verify.py --ir ir.json --sources DIR --artifacts DIR [--out DIR]
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

TEXT_EXTS = {".txt", ".md", ".csv", ".tsv", ".json", ".tex", ".xml", ".html", ".rst"}
PDF_EXTS = {".pdf"}

KINDS = {"material_flow", "energy_flow", "signal_flow", "sequence",
         "dependency", "loop_back", "containment"}

# Structural layout scaffolding (graphical-abstract panels, route phases):
# not scientific claims, so label-traceability / hard evidence do not apply.
STRUCTURAL_CATS = {"panel", "phase"}
PANEL_ROLES = {"question", "methods", "results", "conclusion"}
STRENGTHS = {"direct", "indirect", "inferred", "unreported"}  # 4 evidence levels
FIDELITY = {"exact", "equivalent", "changed"}  # redraw inventory fidelity
GATES = {"enforced", "skipped_not_provided", "not_found", "unreadable"}


def norm(s):
    s = s.lower()
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[()（）\[\]【】{}<>«».,，。;；:：!！?？\"'‘’“”\-–—_/\\|*×xX~`@#$%^&+=·℃°μ‰]", "", s)
    return s


def collect_text(sources):
    """Return {relative_path: text} for all readable material files."""
    texts = {}
    root = Path(sources)
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if p.suffix.lower() in PDF_EXTS:
            txt = pdf_text(p)
            if txt:
                texts[str(p.relative_to(root))] = txt
            continue
        if p.suffix.lower() in TEXT_EXTS or p.stat().st_size < 2_000_000:
            try:
                texts[str(p.relative_to(root))] = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
    return texts


def pdf_text(path):
    exe = None
    for name in ("pdftotext",):
        import shutil
        exe = shutil.which(name)
    if not exe:
        return ""
    try:
        out = subprocess.run([exe, "-layout", str(path), "-"], capture_output=True,
                             timeout=120)
        return out.stdout.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def tokenize(s):
    return [t for t in re.findall(r"[\u4e00-\u9fff]|[a-z0-9]+", norm(s))]


def label_found(label, texts):
    """True if the label is traceable to any source text."""
    nl = norm(label)
    if not nl:
        return True, "empty label"
    hay = norm("\n".join(texts.values()))
    if nl in hay:
        return True, "exact"
    if len(nl) >= 6 and difflib.SequenceMatcher(None, nl, hay).ratio() >= 0.92:
        return True, "fuzzy"
    toks = [t for t in tokenize(label) if len(t) >= 2]
    if toks:
        found = sum(1 for t in toks if t in hay)
        if found / len(toks) >= 0.75:
            return True, "tokens %d/%d" % (found, len(toks))
    return False, "not found"


def check(checks, cid, name, ok, detail="", level=None, gate="enforced"):
    # level: when the check fails, report "warn" instead of "fail" for
    # non-blocking items. Passing checks are always "pass".
    # ok=None means the check could not run (gate != enforced) -> "skip".
    if gate not in GATES:
        gate = "enforced"
    if ok is None:
        status = "skip"
    elif ok:
        status = "pass"
    elif level == "warn":
        status = "warn"
    else:
        status = "fail"
    checks.append({"id": cid, "name": name, "status": status, "detail": detail,
                   "gate": gate})
    return status != "fail"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir", required=True)
    ap.add_argument("--sources", required=True)
    ap.add_argument("--artifacts", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    checks = []
    ir = json.load(open(args.ir, encoding="utf-8"))
    texts = collect_text(args.sources)
    hay = norm("\n".join(texts.values()))
    has_sources = bool(texts)
    art = Path(args.artifacts)
    svg_raw = ""
    try:
        if (art / "diagram.svg").exists():
            svg_raw = (art / "diagram.svg").read_text(encoding="utf-8", errors="ignore")
    except Exception:
        svg_raw = ""
    # exclude the embedded IR metadata block so the inventory text check
    # compares against real canvas text, not the IR echo inside the SVG
    svg_norm = norm(re.sub(r"<metadata[^>]*>.*?</metadata>", "", svg_raw,
                           flags=re.S))

    # ---- structure
    has_entities = isinstance(ir.get("entities"), list) and bool(ir["entities"])
    has_series = bool(ir.get("data", {}).get("series"))
    ok = isinstance(ir, dict) and (has_entities or has_series)
    check(checks, "S01", "IR structure", ok,
          "entities=%d series=%d" % (len(ir.get("entities", [])), len(ir.get("data", {}).get("series", []))))
    ids = [e.get("id") for e in ir.get("entities", [])]
    ok = len(ids) == len(set(ids)) and all(isinstance(i, str) and i for i in ids)
    check(checks, "S02", "entity ids unique/nonempty", ok, "%d entities" % len(ids))
    ok = ir.get("meta", {}).get("figure_kind") in \
        {"apparatus", "process", "route", "chart", "redraw", "graphical_abstract"}
    check(checks, "S03", "figure_kind valid", ok, str(ir.get("meta", {}).get("figure_kind")))

    # ---- traceability
    ents = {e["id"]: e for e in ir.get("entities", [])}
    claims = [e for e in ir.get("entities", [])
              if e.get("category") not in STRUCTURAL_CATS]
    miss = []
    for e in claims:
        found, how = label_found(e.get("label", ""), texts) if has_sources else (False, "no sources")
        if not found:
            miss.append("%s(%s)" % (e.get("label", e["id"]), how))
    n_struct = len(ir.get("entities", [])) - len(claims)
    if has_sources:
        check(checks, "T01", "entity label traceable to sources (panels exempt)", not miss,
              ("; ".join(miss[:12]) if miss else "all labels found") +
              ("; %d structural panels exempt" % n_struct if n_struct else ""),
              level="fail")
    else:
        check(checks, "T01", "entity label traceable to sources (panels exempt)", None,
              "sources not provided — traceability NOT verified (registered, not a pass)",
              gate="skipped_not_provided")
    noev = [e["id"] for e in claims if not e.get("evidence")]
    check(checks, "T02", "every claim entity has evidence", not noev,
          "; ".join(noev[:10]) if noev else "ok", level="fail")
    noev_struct = [e["id"] for e in ir.get("entities", [])
                   if e.get("category") in STRUCTURAL_CATS and not e.get("evidence")]
    check(checks, "T02b", "panel entities have evidence (warn only)",
          not noev_struct, "; ".join(noev_struct[:10]) if noev_struct else "ok",
          level="warn")
    nosrc = [e["id"] for e in ir.get("entities", []) if not e.get("source_loc")]
    check(checks, "T03", "every entity has source_loc", not nosrc,
          "; ".join(nosrc[:10]) if nosrc else "ok", level="warn")
    noev = [r.get("id", i) for i, r in enumerate(ir.get("relations", []))
            if not r.get("evidence")]
    check(checks, "T04", "every relation has evidence", not noev,
          "; ".join(str(x) for x in noev[:10]) if noev else "ok", level="warn")
    noev = [s.get("no", i) for i, s in enumerate(ir.get("steps", [])) if not s.get("evidence")]
    check(checks, "T05", "every step has evidence", not noev,
          "; ".join(str(x) for x in noev[:10]) if noev else "ok", level="warn")

    # ---- relation integrity
    bad = []
    for r in ir.get("relations", []):
        if r.get("from") not in ents or r.get("to") not in ents:
            bad.append("endpoint %s->%s" % (r.get("from"), r.get("to")))
        elif r.get("kind") not in KINDS:
            bad.append("kind %s" % r.get("kind"))
    check(checks, "R01", "relation endpoints and kinds valid", not bad,
          "; ".join(bad[:10]) if bad else "ok", level="fail")
    rev = []
    for r in ir.get("relations", []):
        if r.get("kind") == "loop_back" and r.get("from") == r.get("to"):
            rev.append(r.get("id", "?"))
        if r.get("kind") in ("material_flow", "energy_flow", "signal_flow", "sequence",
                             "dependency") and r.get("to") == r.get("from"):
            rev.append(r.get("id", "?"))
    check(checks, "R02", "no self-loop on directed edges", not rev,
          "; ".join(rev[:10]) if rev else "ok", level="fail")

    # ---- step ordering
    steps = sorted(ir.get("steps", []), key=lambda s: s.get("no", 0))
    nums = [s.get("no") for s in steps]
    if not steps:
        check(checks, "P01", "step numbers are 1..N in order", True, "no steps")
    else:
        ok = nums and nums == list(range(1, len(nums) + 1))
        check(checks, "P01", "step numbers are 1..N in order", ok, str(nums), level="fail")
    bad = []
    byno = {s.get("no"): s for s in steps}
    for s in steps:
        if s.get("loop_to") is not None:
            if s["loop_to"] not in byno or s["loop_to"] >= s.get("no", 0):
                bad.append("step %s loop_to %s" % (s.get("no"), s.get("loop_to")))
        if s.get("parallel_with") is not None and s["parallel_with"] not in byno:
            bad.append("step %s parallel_with %s" % (s.get("no"), s.get("parallel_with")))
    check(checks, "P02", "loop/parallel references valid", not bad,
          "; ".join(bad[:10]) if bad else "ok", level="fail")

    # ---- graphical abstract panels (structure of a graphical_abstract IR)
    if ir.get("meta", {}).get("figure_kind") == "graphical_abstract":
        phases = ir.get("phases", [])
        roles = set()
        for ph in phases:
            r = ph.get("role")
            if r:
                roles.add(r)
        for e in ir.get("entities", []):
            r = e.get("panel_role")
            if r:
                roles.add(r)
        missing = sorted(PANEL_ROLES - roles)
        check(checks, "G01", "graphical abstract panels cover Q/M/R/C roles",
              not missing, "missing=%s phases=%d" % (missing, len(phases)),
              level="warn")
        # narrative recipe: 1-3 points per panel, each with verbatim
        # quote + source_loc + a legal evidence-strength label
        bad_pts, bad_strength = [], []
        for ph in phases:
            pts = ph.get("points") or []
            evs = ph.get("point_evidence") or []
            if not (1 <= len(pts) <= 3):
                bad_pts.append("%s: points=%d (want 1-3)" % (ph.get("role", ph.get("id")), len(pts)))
            if len(evs) < len(pts):
                bad_pts.append("%s: point_evidence %d < points %d" % (ph.get("role", ph.get("id")), len(evs), len(pts)))
            for ev in evs:
                st = ev.get("strength")
                if st not in STRENGTHS:
                    bad_strength.append("%s: strength=%r" % (ph.get("id"), st))
                if not ev.get("quote") or not ev.get("source_loc"):
                    bad_pts.append("%s: point evidence missing quote/source_loc" % ph.get("id"))
        check(checks, "G02", "each panel has 1-3 points with evidence quote+source_loc",
              not bad_pts, "; ".join(bad_pts[:10]) if bad_pts else "ok", level="fail")
        check(checks, "G03", "point evidence strength is direct/indirect/inferred/unreported",
              not bad_strength, "; ".join(bad_strength[:10]) if bad_strength else "ok",
              level="fail")
        uniq = []
        for ph in phases:
            for pt in (ph.get("points") or []):
                found, how = label_found(pt, texts) if has_sources else (False, "no sources")
                if not found:
                    uniq.append("%s: %s" % (ph.get("id"), pt[:30]))
        if has_sources:
            check(checks, "G04", "panel points traceable to sources (verbatim/tokens)",
                  not uniq, ("; ".join(uniq[:8]) if uniq else "all points found"),
                  level="fail")
        else:
            check(checks, "G04", "panel points traceable to sources (verbatim/tokens)", None,
                  "sources not provided — point traceability NOT verified (registered, not a pass)",
                  gate="skipped_not_provided")
        nr = sum(1 for ph in phases for ev in (ph.get("point_evidence") or [])
                 if ev.get("strength") == "unreported")
        check(checks, "G05", "unreported points kept off-canvas (recorded)",
              True, "unreported points=%d (must go to caption/uncertainty, not canvas)"
              % nr)
    else:
        check(checks, "G01", "graphical abstract panels (n/a for this kind)",
              True, "figure_kind=%s" % ir.get("meta", {}).get("figure_kind"))

    # ---- evidence-strength labels on entities/relations/encodings
    bad_st = [e["id"] for e in ir.get("entities", [])
              if e.get("strength") and e["strength"] not in STRENGTHS]
    bad_st += [r.get("id", i) for i, r in enumerate(ir.get("relations", []))
               if r.get("strength") and r["strength"] not in STRENGTHS]
    bad_st += [c.get("id", i) for i, c in enumerate(ir.get("encodings", []))
               if c.get("strength") and c["strength"] not in STRENGTHS]
    check(checks, "V01", "entity/relation/encoding strength labels legal", not bad_st,
          "; ".join(str(x) for x in bad_st[:10]) if bad_st else "ok", level="warn")

    # ---- redraw inventory (source-preserving redraw guard, mechanical checks)
    inv = ir.get("redraw_inventory") or []
    if ir.get("meta", {}).get("figure_kind") == "redraw":
        if not inv:
            check(checks, "RI0", "redraw_inventory present for source-preserving redraw",
                  False, "write the original-figure element inventory before redrawing "
                         "(script unavailable: model writes it directly)", level="fail")
        else:
            n_ent = len([e for e in ir.get("entities", [])
                         if e.get("category") not in STRUCTURAL_CATS])
            n_rel = len([r for r in ir.get("relations", [])
                         if r.get("kind") != "containment"])
            inv_ent = len([i for i in inv if i.get("kind") == "entity"])
            inv_arrow = len([i for i in inv if i.get("kind") == "arrow"])
            inv_text = len([i for i in inv if i.get("kind") == "text"])
            check(checks, "RI1", "inventory counts match IR (entities/arrows)",
                  inv_ent == n_ent and inv_arrow == n_rel,
                  "inventory e/a=%d/%d vs IR=%d/%d (text items=%d)"
                  % (inv_ent, inv_arrow, n_ent, n_rel, inv_text), level="fail")
            miss_txt = []
            for i in inv:
                if i.get("kind") != "text":
                    continue
                t = norm(i.get("src_label", ""))
                if not t:
                    continue
                in_ir = any(t in norm(e.get("label", "") + e.get("detail", ""))
                            for e in ir.get("entities", []))
                in_svg = (t in svg_norm) if svg_norm else False
                if not (in_ir or in_svg):
                    miss_txt.append(i.get("src_label", i.get("id", "?"))[:24])
            check(checks, "RI2", "inventory text labels verbatim in IR or SVG", not miss_txt,
                  "; ".join(miss_txt[:8]) if miss_txt else "ok", level="fail")
            rel_pairs = {(r.get("from"), r.get("to")) for r in ir.get("relations", [])}
            bad_arr = []
            for i in inv:
                if i.get("kind") == "arrow":
                    ft = (i.get("from"), i.get("to"))
                    if None not in ft and ft not in rel_pairs:
                        bad_arr.append("%s->%s" % ft)
            check(checks, "RI3", "inventory arrow directions match IR relations", not bad_arr,
                  "; ".join(bad_arr[:8]) if bad_arr else "ok", level="fail")
            badf = [i.get("id", "?") for i in inv if i.get("fidelity") not in FIDELITY]
            check(checks, "RI4", "inventory fidelity labels legal (exact/equiv/changed)",
                  not badf, "; ".join(badf[:8]) if badf else "ok", level="warn")
    else:
        check(checks, "RI0", "redraw inventory (n/a for this kind)", True,
              "figure_kind=%s" % ir.get("meta", {}).get("figure_kind"))

    # ---- legend consistency
    legend = ir.get("legend") or []
    used_colors = set()
    for e in ir.get("entities", []):
        if e.get("style", {}).get("fill"):
            used_colors.add(e["style"]["fill"])
    for r in ir.get("relations", []):
        if r.get("style", {}).get("color"):
            used_colors.add(r["style"]["color"])
    for s in ir.get("data", {}).get("series", []):
        if s.get("style", {}).get("color"):
            used_colors.add(s["style"]["color"])
    used_kinds = {r.get("kind") for r in ir.get("relations", [])}
    legend_colors = {lg.get("style", {}).get("color") for lg in legend}
    legend_kinds = {lg.get("kind") for lg in legend}
    unkeyed = sorted(used_colors - legend_colors)
    orphan = [lg.get("key") for lg in legend
              if lg.get("kind") not in used_kinds and
              lg.get("style", {}).get("color") not in used_colors]
    check(checks, "L01", "legend entries match styles used on canvas", not orphan,
          "; ".join(str(x) for x in orphan[:8]) if orphan else "ok", level="warn")
    check(checks, "L02", "canvas colors all keyed in legend", not unkeyed,
          "; ".join(unkeyed[:8]) if unkeyed else "ok", level="warn")

    # ---- data integrity
    series = ir.get("data", {}).get("series", [])
    if series:
        bad = []
        for s in series:
            if len(s.get("x", [])) != len(s.get("y", [])):
                bad.append(s.get("name", s.get("id", "?")))
            try:
                [float(v) for v in s.get("x", [])]
                [float(v) for v in s.get("y", [])]
            except (TypeError, ValueError):
                bad.append(s.get("name", s.get("id", "?")) + "(non-numeric)")
            if s.get("yerr") and len(s["yerr"]) != len(s.get("y", [])):
                bad.append(s.get("name", s.get("id", "?")) + "(yerr)")
        check(checks, "D01", "chart series x/y/yerr consistent & numeric", not bad,
              "; ".join(bad[:8]) if bad else "ok", level="fail")
        nosrc = [s.get("name", s.get("id", "?")) for s in series if not s.get("source_loc")]
        check(checks, "D02", "chart series has source_loc", not nosrc,
              "; ".join(str(x) for x in nosrc[:8]) if nosrc else "ok", level="warn")
    else:
        check(checks, "D01", "chart series consistent (no data)", True, "no chart data")

    # ---- artifacts
    svg_path = art / "diagram.svg"
    png_path = art / "diagram.png"
    pdf_path = art / "diagram.pdf"
    rep_path = art / "render_report.json"

    svg_ok = svg_path.exists()
    detail = ""
    is_chart = ir.get("meta", {}).get("figure_kind") == "chart"
    svg_gate = "enforced"
    zone_ids = set()
    if svg_ok:
        try:
            tree = ET.parse(str(svg_path))
            root = tree.getroot()
            layers = {g.get("id") for g in root.iter() if g.tag.endswith("g")}
            zone_ids = {g.get("data-zone") for g in root.iter()
                        if g.tag.endswith("g") and g.get("data-zone")}
            meta = root.find(".//{http://www.w3.org/2000/svg}metadata")
            meta = meta is not None
            want = {"layer-chart-frame", "layer-chart-series", "layer-chart-legend"} \
                if is_chart else {"layer-entities", "layer-relations", "layer-legend"}
            has_layers = want.issubset(layers)
            ir_json = ""
            if meta:
                m = root.find(".//{http://www.w3.org/2000/svg}metadata")
                ir_json = (m.text or "").strip()
            ir_ok = False
            try:
                json.loads(ir_json)
                ir_ok = True
            except Exception:
                pass
            svg_ok = svg_ok and meta and has_layers and ir_ok
            detail = "layers=%s metadata=%s ir=%s" % (sorted(want & layers), meta, ir_ok)
        except Exception as e:
            svg_ok = False
            svg_gate = "unreadable"
            detail = "xml error: %s" % e
    else:
        svg_gate = "not_found"
    check(checks, "A01", "diagram.svg valid, layered, IR in metadata", svg_ok, detail,
          level="fail", gate=svg_gate)

    png_ok = png_path.exists() and png_path.stat().st_size > 1000
    png_detail = ""
    png_gate = "enforced" if png_ok else "not_found"
    if png_ok:
        with open(png_path, "rb") as f:
            head = f.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            w = int.from_bytes(head[16:20], "big")
            h = int.from_bytes(head[20:24], "big")
            png_detail = "%dx%d px" % (w, h)
        else:
            png_ok = False
            png_gate = "unreadable"
    check(checks, "A02", "diagram.png present & readable", png_ok, png_detail,
          level="fail", gate=png_gate)

    pdf_ok = pdf_path.exists() and pdf_path.stat().st_size > 500
    pdf_gate = "enforced" if pdf_ok else "not_found"
    if pdf_ok:
        with open(pdf_path, "rb") as f:
            pdf_ok = f.read(5) == b"%PDF-"
        if not pdf_ok:
            pdf_gate = "unreadable"
    check(checks, "A03", "diagram.pdf present & valid header", pdf_ok, "",
          level="fail", gate=pdf_gate)
    check(checks, "A04", "render_report.json present", rep_path.exists(), "",
          level="warn", gate="enforced" if rep_path.exists() else "not_found")

    # v3 (FORMULA-83): data-zone groups presence (warn; svg_audit.py is the
    # authoritative machine check for zone content/placement)
    if ir.get("meta", {}).get("figure_kind") == "graphical_abstract":
        missing_zones = sorted(PANEL_ROLES - zone_ids)
        check(checks, "A05", "SVG data-zone groups cover Q/M/R/C",
              not missing_zones, "missing=%s present=%s" % (missing_zones, sorted(zone_ids)),
              level="warn", gate="enforced" if zone_ids else "not_found")

    fails = [c for c in checks if c["status"] == "fail"]
    warns = [c for c in checks if c["status"] == "warn"]
    skips = [c for c in checks if c["status"] == "skip"]
    gate_counts = {}
    for c in checks:
        gate_counts[c["gate"]] = gate_counts.get(c["gate"], 0) + 1
    report = {
        "status": "fail" if fails else ("warn" if (warns or skips) else "pass"),
        "sources_loaded": sorted(texts.keys()),
        "checks": checks,
        "gates": gate_counts,
        "summary": "%d checks: %d pass, %d warn, %d fail, %d skip (gates %s)" %
                   (len(checks), len(checks) - len(fails) - len(warns) - len(skips),
                    len(warns), len(fails), len(skips),
                    json.dumps(gate_counts, ensure_ascii=False)),
    }
    out_dir = Path(args.out) if args.out else art
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "verify_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# verify_report", "", report["summary"], ""]
    for c in checks:
        lines.append("- [%s] %s: %s" % (c["status"].upper(), c["name"], c["detail"] or "ok"))
    (out_dir / "verify_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    # FORMULA-83: fail 照实冒泡进 status/report；退出码恒 0，不中断平台会话。
    return 0


if __name__ == "__main__":
    main()
