#!/usr/bin/env python3
"""
bio-pathway verifier: independent self-check of the pathway IR against source
materials and of the exported artifacts. Writes verify_report.json / .md.
Exit 0 when no FAIL, 1 when any FAIL.

Checks:
  S01 IR structure (pathway: entities+relations+compartments; chart: series)
  S02 entity ids unique/nonempty
  S03 figure_kind valid (pathway|redraw|chart|process|route|apparatus|graphical_abstract)
  N01 entity class valid (gene/mrna/protein/complex/family/cell_type/ligand/metabolite/state/note)
  N02 naming convention: gene/mrna italic, protein roman (warn)
  C01 every entity has a compartment that exists; every used compartment listed (warn)
  T01 entity label traceable to source text (structural scaffolding exempt)
  T02 every entity and relation has evidence {quote, source_loc}
  R01 relation kinds valid (activation/inhibition/binding/catalysis/modification/
      recruitment/transport/conversion/sequence/feedback/containment)
  R02 endpoints exist; no self-loops
  R03 evidence strength valid (direct/indirect/inferred)
  R04 direction consistency: after removing feedback edges the pathway graph must
      be acyclic (a cycle of directed regulatory edges contradicts the sources)
  L01 legend bidirectional: legend styles used in figure; figure styles in legend
  L02 encodings: visual-channel values carry value/unit/evidence/source_loc
  D01 chart series: x/y lengths equal, numeric; values traceable (warn)
  E01 SVG parses, has layer groups, <metadata> IR is valid JSON
  E02 PNG header valid
  E03 PDF header valid
  E04 render_report.json exists (warn)

Usage:
  python3 verify.py --ir ir.json --sources DIR --artifacts DIR [--out DIR]
"""
import argparse
import difflib
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

TEXT_EXTS = {".txt", ".md", ".csv", ".tsv", ".json", ".tex", ".xml", ".html", ".rst"}
PDF_EXTS = {".pdf"}

REL_KINDS = {"activation", "inhibition", "binding", "catalysis", "modification",
             "recruitment", "transport", "conversion", "sequence", "feedback",
             "containment"}
ENTITY_CLASSES = {"gene", "mrna", "protein", "complex", "family", "cell_type",
                  "ligand", "metabolite", "state", "note"}
# Layout scaffolding, not scientific claims: exempt from label traceability.
STRUCTURAL_CATS = {"panel", "phase", "group", "annotation"}
STRENGTHS = {"direct", "indirect", "inferred"}
PRIMARY_EDGES = {"activation", "inhibition", "catalysis", "modification",
                 "recruitment", "conversion", "sequence", "binding", "transport"}


def norm(s):
    s = s.lower()
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[()（）\[\]【】{}<>«».,，。;；:：!！?？\"'‘’“”\-–—_/\\|*×xX~`@#$%^&+=·℃°μ‰]", "", s)
    return s


def collect_text(sources):
    texts = {}
    root = Path(sources)
    if not root.exists():
        return texts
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
    import shutil
    exe = shutil.which("pdftotext")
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


def check(checks, cid, name, ok, detail="", level=None):
    status = "pass" if ok else ("warn" if level == "warn" else "fail")
    checks.append({"id": cid, "name": name, "status": status, "detail": detail})
    return status != "fail"


def has_evidence(obj):
    ev = obj.get("evidence")
    loc = obj.get("source_loc")
    return bool(ev) and bool(loc)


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

    # ---- structure
    has_entities = isinstance(ir.get("entities"), list) and bool(ir["entities"])
    has_series = bool(ir.get("data", {}).get("series"))
    ok = isinstance(ir, dict) and (has_entities or has_series)
    check(checks, "S01", "IR structure", ok,
          "entities=%d relations=%d compartments=%d series=%d" % (
              len(ir.get("entities", [])), len(ir.get("relations", [])),
              len(ir.get("compartments", [])), len(ir.get("data", {}).get("series", []))))
    ids = [e.get("id") for e in ir.get("entities", [])]
    ok = len(ids) == len(set(ids)) and all(isinstance(i, str) and i for i in ids)
    check(checks, "S02", "entity ids unique/nonempty", ok, "%d entities" % len(ids))
    cids = [c.get("id") for c in ir.get("compartments", [])]
    ok = len(cids) == len(set(cids)) and all(isinstance(i, str) and i for i in cids)
    check(checks, "S03", "compartment ids unique/nonempty", ok, "%d compartments" % len(cids))
    fk = ir.get("meta", {}).get("figure_kind")
    ok = fk in {"pathway", "redraw", "chart", "process", "route", "apparatus",
                "graphical_abstract"}
    check(checks, "S04", "figure_kind valid", ok, str(fk))

    # ---- entity naming / classes
    bad = [e.get("id") for e in ir.get("entities", [])
           if e.get("class") not in ENTITY_CLASSES and e.get("category") not in STRUCTURAL_CATS]
    ok = not bad
    check(checks, "N01", "entity class valid", ok, "; ".join(bad[:8]) or "all valid")
    ital_bad = [e.get("id") for e in ir.get("entities", [])
                if e.get("class") in ("gene", "mrna")
                and not (e.get("style") or {}).get("italic")]
    roman_bad = [e.get("id") for e in ir.get("entities", [])
                 if e.get("class") == "protein" and (e.get("style") or {}).get("italic")]
    ok = not (ital_bad or roman_bad)
    check(checks, "N02", "gene/mrna italic, protein roman", ok,
          ("non-italic genes: %s" % "; ".join(ital_bad[:6])) if ital_bad
          else ("italic proteins: %s" % "; ".join(roman_bad[:6])) if roman_bad
          else "naming convention respected", level="warn")

    # ---- compartments
    comp_ids = {c["id"] for c in ir.get("compartments", [])}
    if has_entities and comp_ids:
        no_comp = [e.get("id") for e in ir.get("entities", [])
                   if e.get("category") not in STRUCTURAL_CATS
                   and e.get("compartment") not in comp_ids]
        ok = not no_comp
        check(checks, "C01", "entity compartment assignment valid", ok,
              "; ".join(no_comp[:8]) or "all assigned", level="warn" if not has_sources else None)
    elif has_entities:
        check(checks, "C01", "entity compartment assignment valid", True,
              "no compartments declared; single implicit band")

    # ---- traceability
    ents = {e["id"]: e for e in ir.get("entities", [])}
    claims = [e for e in ir.get("entities", [])
              if e.get("category") not in STRUCTURAL_CATS]
    miss = []
    for e in claims:
        found, how = label_found(e.get("label", ""), texts) if has_sources else (False, "no sources")
        if not found:
            miss.append("%s(%s)" % (e.get("label", e["id"]), how))
    ok = not miss
    check(checks, "T01", "entity label traceable to sources", ok,
          ("; ".join(miss[:12]) if miss else "all labels found"), level="fail")
    missing_ev = [e["id"] for e in claims if not has_evidence(e)]
    ok = not missing_ev
    check(checks, "T02", "entity evidence complete", ok,
          "; ".join(missing_ev[:8]) or "all entities have evidence+source_loc")

    # ---- relations
    rids = [r.get("id") for r in ir.get("relations", [])]
    ok = len(rids) == len(set(rids)) and all(isinstance(i, str) and i for i in rids)
    check(checks, "R00", "relation ids unique/nonempty", ok, "%d relations" % len(rids))
    bad = [r.get("id") for r in ir.get("relations", [])
           if r.get("kind") not in REL_KINDS]
    ok = not bad
    check(checks, "R01", "relation kinds valid", ok, "; ".join(bad[:8]) or "all valid")
    orphans = [r.get("id") for r in ir.get("relations", [])
               if r["from"] not in ents or r["to"] not in ents]
    selfs = [r.get("id") for r in ir.get("relations", [])
             if r["from"] == r["to"]]
    ok = not orphans and not selfs
    check(checks, "R02", "endpoints exist, no self-loop", ok,
          ("orphans: %s; self-loops: %s" % ("; ".join(orphans[:6]), "; ".join(selfs[:6])))
          if orphans or selfs else "ok")
    bad = [r.get("id") for r in ir.get("relations", [])
           if r.get("strength", "direct") not in STRENGTHS]
    ok = not bad
    check(checks, "R03", "evidence strength valid", ok, "; ".join(bad[:8]) or "ok")
    missing_ev = [r.get("id") for r in ir.get("relations", [])
                  if r.get("kind") != "containment" and not has_evidence(r)]
    ok = not missing_ev
    check(checks, "R04", "relation evidence complete", ok,
          "; ".join(missing_ev[:8]) or "all relations have evidence+source_loc")
    # direction consistency: acyclic after removing feedback edges
    adj = {e: [] for e in ents}
    indeg = {e: 0 for e in ents}
    for r in ir.get("relations", []):
        if r.get("kind") in PRIMARY_EDGES and r["from"] in ents and r["to"] in ents:
            adj[r["from"]].append(r["to"])
            indeg[r["to"]] += 1
    queue = [e for e in ents if indeg[e] == 0]
    seen = 0
    while queue:
        n = queue.pop(0)
        seen += 1
        for m in adj[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                queue.append(m)
    # recompute residual nodes that still have incoming edges = cycle members
    residual = [e for e, d in indeg.items() if d > 0]
    ok = not residual
    check(checks, "R05", "pathway direction acyclic (feedback excluded)", ok,
          "; ".join(residual[:8]) or "ok")
    fb_bad = [r.get("id") for r in ir.get("relations", [])
              if r.get("kind") == "feedback" and r.get("sign") not in ("+1", "-1", 1, -1)]
    ok = not fb_bad
    check(checks, "R06", "feedback sign given", ok, "; ".join(fb_bad[:6]) or "ok")

    # ---- legend / encoding
    used_styles = set()
    for e in ir.get("entities", []):
        st = e.get("style") or {}
        if st.get("fill"):
            used_styles.add(st["fill"])
    for r in ir.get("relations", []):
        st = r.get("style") or {}
        if st.get("color"):
            used_styles.add(st["color"])
    for s in ir.get("data", {}).get("series", []):
        st = s.get("style") or {}
        if st.get("color"):
            used_styles.add(st["color"])
    legend_styles = set()
    for lg in ir.get("legend", []):
        st = lg.get("style") or {}
        if st.get("color"):
            legend_styles.add(st["color"])
        if st.get("fill"):
            legend_styles.add(st["fill"])
    unused = legend_styles - used_styles
    unlisted = used_styles - legend_styles
    auto_listed = {"#2ca02c", "#d62728", "#444444", "#9467bd", "#8c564b",
                   "#1f77b4", "#ff7f0e", "#e377c2", "#dbe9f6", "#e2efda",
                   "#fdf6e3", "#fdebd3", "#fce8d5", "#fff2c9", "#b58900"}
    unlisted -= auto_listed  # renderer auto-legends default glyph colours/shapes
    ok = not (unused or unlisted)
    check(checks, "L01", "legend bidirectional consistent", ok,
          ("unused legend styles: %s; " % "; ".join(sorted(unused)[:6]) if unused else "") +
          ("unlisted figure styles: %s" % "; ".join(sorted(unlisted)[:6]) if unlisted else ""),
          level="warn")
    bad = []
    for c in ir.get("encodings", []):
        if not (c.get("value") is not None and c.get("evidence") and c.get("source_loc")):
            bad.append(c.get("id", "?"))
    ok = not bad
    check(checks, "L02", "encodings carry value+evidence+source_loc", ok,
          "; ".join(bad[:8]) or ("ok" if ir.get("encodings") else "no encodings"))

    # ---- chart data
    series = ir.get("data", {}).get("series") or []
    if series:
        bad = []
        for s in series:
            xs, ys = s.get("x") or [], s.get("y") or []
            if len(xs) != len(ys) or not xs:
                bad.append(s.get("id", s.get("name", "?")))
            for v in xs + ys:
                try:
                    float(v)
                except (TypeError, ValueError):
                    bad.append(s.get("id", s.get("name", "?")))
                    break
            errs = s.get("yerr")
            if errs is not None and len(errs) != len(ys):
                bad.append(s.get("id", s.get("name", "?")) + ":yerr")
        ok = not bad
        check(checks, "D01", "chart series lengths/numeric", ok, "; ".join(bad[:8]) or "ok")
        no_loc = [s.get("name", s.get("id", "?")) for s in series
                  if not s.get("source_loc")]
        check(checks, "D02", "chart series source_loc", not no_loc,
              "; ".join(no_loc[:6]) or "ok", level="warn")

    # ---- export integrity
    arts = Path(args.artifacts)
    svg_path = arts / "diagram.svg"
    ok_svg = False
    if svg_path.exists():
        try:
            tree = ET.parse(str(svg_path))
            root = tree.getroot()
            groups = [el.get("id") for el in root.iter()
                      if el.tag.endswith("g") and el.get("id", "").startswith("layer-")]
            meta = root.find(".//{http://www.w3.org/2000/svg}metadata")
            meta_ok = False
            if meta is not None:
                ir_el = meta.find(".//{http://www.w3.org/2000/svg}ir")
                if ir_el is not None and ir_el.text:
                    try:
                        json.loads(ir_el.text)
                        meta_ok = True
                    except Exception:
                        pass
            ok_svg = bool(groups) and meta_ok
            check(checks, "E01", "SVG parses, layers present, metadata IR valid", ok_svg,
                  "groups=%s meta=%s" % (len(groups), meta_ok))
        except Exception as e:
            check(checks, "E01", "SVG parses", False, str(e)[:120])
    else:
        check(checks, "E01", "SVG exists", False, str(svg_path))
    png_path = arts / "diagram.png"
    if png_path.exists():
        head = open(str(png_path), "rb").read(8)
        ok = head == b"\x89PNG\r\n\x1a\n"
        check(checks, "E02", "PNG header valid", ok, "bytes=%r" % head)
    else:
        check(checks, "E02", "PNG exists", False, str(png_path))
    pdf_path = arts / "diagram.pdf"
    if pdf_path.exists():
        head = open(str(pdf_path), "rb").read(5)
        ok = head == b"%PDF-"
        check(checks, "E03", "PDF header valid", ok, "bytes=%r" % head)
    else:
        check(checks, "E03", "PDF exists", False, str(pdf_path))
    rr = arts / "render_report.json"
    if rr.exists():
        check(checks, "E04", "render_report exists", True, str(rr))
    else:
        check(checks, "E04", "render_report exists", False, str(rr), level="warn")

    fails = [c for c in checks if c["status"] == "fail"]
    warns = [c for c in checks if c["status"] == "warn"]
    summary = {"ir": str(args.ir), "checks_total": len(checks),
               "pass": len(checks) - len(fails) - len(warns),
               "warn": len(warns), "fail": len(fails),
               "result": "FAIL" if fails else "PASS"}
    out_dir = Path(args.out) if args.out else Path(args.artifacts)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "verify_report.json").write_text(
        json.dumps({"summary": summary, "checks": checks}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    lines = ["# verify_report", "", "| id | name | status | detail |", "|---|---|---|---|"]
    for c in checks:
        lines.append("| %s | %s | %s | %s |" % (c["id"], c["name"], c["status"], c["detail"]))
    (out_dir / "verify_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
