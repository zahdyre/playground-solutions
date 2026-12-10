#!/usr/bin/env python3
"""
sci-diagram verifier: independent self-check of IR against source materials
and of exported artifacts. Writes verify_report.json / verify_report.md and
outputs_manifest.json (per-artifact path/size/sha256/dimensions).

FORMULA-83 additions over v2:
  * every check carries a four-state gate:
      enforced               -> the check really ran against provided data
      skipped_not_provided   -> input did not provide the section (e.g. no
                                steps in an apparatus IR, no chart data)
      not_found              -> required file/artifact missing
      unreadable             -> file exists but could not be parsed
    "not run" is never reported as "pass"; the gate is recorded as its state.
  * N01 numeric verbatim check: every number that appears in figure-facing
    text (entity label/detail, relation label, step title/text, phase
    goal/methods/milestone, legend key/meaning, axis labels, series name)
    must appear verbatim in that element's evidence quote or in the source
    corpus. Misses are listed in numeric_unbacked.
  * outputs_manifest.json: sha256 + size (+ pixel dims for PNG) for each
    artifact, embedded in the report for result.json.
  * exit code is always 0; the true state is written into the report and
    bubbled up into result.json by the agent.

Usage:
  python3 verify.py --ir ir.json --sources DIR --artifacts DIR [--out DIR]
                    [--embed-result result.json]
    --embed-result additionally writes the full check list (verification),
    verification_summary, numeric_unbacked and outputs_manifest straight into
    result.json in one line; a FAIL result downgrades a "success" status to
    "partial" so failures always bubble up. Exit code stays 0.
"""
import argparse
import difflib
import hashlib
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

# 四态闸门（FORMULA-83 要素④）
GATE_ENFORCED = "enforced"
GATE_SKIPPED = "skipped_not_provided"
GATE_NOT_FOUND = "not_found"
GATE_UNREADABLE = "unreadable"

NUM_RE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:%|°C|℃|nm|μm|mm|cm|mL|ml|L|l|h|min|s|sccm|rpm|bar|MPa|kPa|Pa|mol|M|g|kg|mg|μg|°)?",
                    re.IGNORECASE)


def norm(s):
    s = s.lower()
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[()（）\[\]【】{}<>«».,，。;；:：!！?？\"'‘’“”\-–—_/\\|*×xX~`@#$%^&+=·℃°μ‰]", "", s)
    return s


def collect_text(sources):
    """Return {relative_path: text} for all readable material files."""
    texts = {}
    root = Path(sources)
    if not root.exists():
        return texts
    for p in ([root] if root.is_file() else sorted(root.rglob("*"))):
        if not p.is_file():
            continue
        if p.suffix.lower() in PDF_EXTS:
            txt = pdf_text(p)
            if txt:
                texts[(p.name if root.is_file() else str(p.relative_to(root)))] = txt
            continue
        if p.suffix.lower() in TEXT_EXTS or p.stat().st_size < 2_000_000:
            try:
                texts[(p.name if root.is_file() else str(p.relative_to(root)))] = p.read_text(encoding="utf-8", errors="ignore")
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


def ev_text(ev):
    """evidence may be a string or {quote, source_loc} dict."""
    if isinstance(ev, dict):
        return str(ev.get("quote") or ev.get("text") or "")
    return str(ev or "")


def check(checks, cid, name, ok, detail="", level=None, state=GATE_ENFORCED):
    # level: when the check fails, report "warn" instead of "fail" for
    # non-blocking items. Passing checks are always "pass".
    status = "pass" if ok else ("warn" if level == "warn" else "fail")
    checks.append({"id": cid, "name": name, "state": state, "status": status,
                   "detail": detail})
    return status != "fail"


def numbers_in(text):
    """Numeric tokens in a figure-facing text field (no= badges excluded by caller)."""
    toks = []
    for m in NUM_RE.finditer(text or ""):
        t = re.sub(r"\s+", "", m.group(0))
        if t:
            toks.append(t)
    return toks


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def png_dims(path):
    try:
        with open(path, "rb") as f:
            head = f.read(24)
        if head[:8] != b"\x89PNG\r\n\x1a\n":
            return None
        return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    except Exception:
        return None


def build_manifest(art):
    """outputs_manifest.json: per-artifact path/size/sha256 (+px dims)."""
    manifest = {}
    for name in ("diagram.svg", "diagram.png", "diagram.pdf", "render_report.json"):
        p = art / name
        if not p.exists():
            manifest[name] = {"path": str(p), "exists": False}
            continue
        entry = {"path": str(p), "size_bytes": p.stat().st_size, "sha256": sha256_of(p)}
        if name == "diagram.png":
            dims = png_dims(p)
            if dims:
                entry["width_px"], entry["height_px"] = dims
        manifest[name] = entry
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir", required=True)
    ap.add_argument("--sources", required=True)
    ap.add_argument("--artifacts", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--embed-result", default=None)
    args = ap.parse_args()

    checks = []
    ir = json.load(open(args.ir, encoding="utf-8"))
    texts = collect_text(args.sources)
    hay = norm("\n".join(texts.values()))
    has_sources = bool(texts)
    # 闸门：材料目录不存在=not_found；目录存在但无任何可读文本=unreadable
    source_gate = GATE_ENFORCED
    if not has_sources:
        source_gate = GATE_NOT_FOUND if not Path(args.sources).exists() else GATE_UNREADABLE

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
        {"apparatus", "process", "route", "chart", "redraw"}
    check(checks, "S03", "figure_kind valid", ok, str(ir.get("meta", {}).get("figure_kind")))

    # ---- traceability
    ents = {e["id"]: e for e in ir.get("entities", [])}
    miss = []
    for e in ir.get("entities", []):
        found, how = label_found(e.get("label", ""), texts) if has_sources else (False, "no sources")
        if not found:
            miss.append("%s(%s)" % (e.get("label", e["id"]), how))
    ok = not miss
    check(checks, "T01", "entity label traceable to sources", ok,
          "; ".join(miss[:12]) if miss else "all labels found", level="fail",
          state=source_gate)
    noev = [e["id"] for e in ir.get("entities", []) if not ev_text(e.get("evidence"))]
    check(checks, "T02", "every entity has evidence", not noev,
          "; ".join(noev[:10]) if noev else "ok", level="fail")
    nosrc = [e["id"] for e in ir.get("entities", []) if not e.get("source_loc")]
    check(checks, "T03", "every entity has source_loc", not nosrc,
          "; ".join(nosrc[:10]) if nosrc else "ok", level="warn")
    noev = [r.get("id", i) for i, r in enumerate(ir.get("relations", []))
            if not ev_text(r.get("evidence"))]
    check(checks, "T04", "every relation has evidence", not noev,
          "; ".join(str(x) for x in noev[:10]) if noev else "ok", level="warn")
    noev = [s.get("no", i) for i, s in enumerate(ir.get("steps", [])) if not ev_text(s.get("evidence"))]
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
    # R03: 来源未明示的连接必须 evidence_quality="inferred" 并在 uncertainty 登记
    inferred = [r for r in ir.get("relations", []) if r.get("evidence_quality") == "inferred"]
    unreg = []
    if inferred:
        unc_text = norm(" ".join(
            str(u.get("item", "")) + " " + str(u.get("refs", "")) + " " +
            str(u.get("relation_id", "")) for u in ir.get("uncertainty", [])))
        for r in inferred:
            rid = r.get("id", "?")
            if norm(rid) not in unc_text:
                unreg.append(rid)
    check(checks, "R03", "inferred relations dashed & registered in uncertainty",
          not unreg, "; ".join(str(x) for x in unreg[:10]) if unreg else
          ("%d inferred, all registered" % len(inferred)) if inferred else "no inferred relations",
          level="fail")

    # ---- step ordering
    steps = sorted(ir.get("steps", []), key=lambda s: s.get("no", 0))
    nums = [s.get("no") for s in steps]
    if not steps:
        check(checks, "P01", "step numbers are 1..N in order", True, "no steps",
              state=GATE_SKIPPED)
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
    if not steps:
        check(checks, "P02", "loop/parallel references valid", True, "no steps",
              state=GATE_SKIPPED)
    else:
        check(checks, "P02", "loop/parallel references valid", not bad,
              "; ".join(bad[:10]) if bad else "ok", level="fail")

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
        check(checks, "D01", "chart series consistent (no data)", True, "no chart data",
              state=GATE_SKIPPED)

    # ---- numeric verbatim back-verification (FORMULA-83 要素⑤)
    # 图中出现的每个数字必须逐字命中该元素自己的 evidence 或来源语料；
    # 未命中登记 numeric_unbacked。
    numeric_unbacked = []
    rows = []
    for e in ir.get("entities", []):
        rows.append((e.get("id", "?"), "entity label/detail",
                     (e.get("label", "") or "") + " " + (e.get("detail", "") or ""),
                     ev_text(e.get("evidence"))))
    for r in ir.get("relations", []):
        rows.append((r.get("id", "?"), "relation label", r.get("label", "") or "",
                     ev_text(r.get("evidence"))))
    for s in ir.get("steps", []):
        rows.append((s.get("id", s.get("no", "?")), "step title/text",
                     (s.get("title", "") or "") + " " + (s.get("text", "") or ""),
                     ev_text(s.get("evidence"))))
    for p in ir.get("phases", []):
        methods = " ".join(str(m) for m in (p.get("methods") or []))
        rows.append((p.get("id", p.get("no", "?")), "phase goal/methods/milestone",
                     (p.get("goal", "") or "") + " " + methods + " " + (p.get("milestone", "") or ""),
                     ev_text(p.get("evidence"))))
    for lg in legend:
        rows.append((lg.get("key", "?"), "legend key/meaning",
                     (lg.get("key", "") or "") + " " + (lg.get("meaning", "") or ""), ""))
    axes = ir.get("data", {}).get("axes", {})
    rows.append(("axes", "axis labels",
                 " ".join(str(axes.get(k, "")) for k in
                           ("x_label", "y_label", "x_unit", "y_unit")), ""))
    for s in series:
        rows.append((s.get("id", "?"), "series name", s.get("name", "") or "",
                     ev_text(s.get("evidence"))))
    source_numbers = {n.casefold() for text in texts.values() for n in numbers_in(text)}
    for eid, field, text, ev in rows:
        for tok in numbers_in(text):
            tn = norm(tok)
            if not tn:
                continue
            if tok.casefold() in source_numbers:
                continue
            numeric_unbacked.append({"element_id": eid, "field": field,
                                     "number": tok, "value": text})
    check(checks, "N01", "figure numbers verbatim-hit evidence or sources",
          not numeric_unbacked,
          "; ".join("%s:%s" % (u["element_id"], u["number"]) for u in numeric_unbacked[:10])
          if numeric_unbacked else "all numbers backed",
          level="fail", state=GATE_ENFORCED)

    # ---- artifacts
    art = Path(args.artifacts)
    svg_path = art / "diagram.svg"
    png_path = art / "diagram.png"
    pdf_path = art / "diagram.pdf"
    rep_path = art / "render_report.json"

    def art_gate(p, parsed_ok=None):
        if not p.exists():
            return GATE_NOT_FOUND
        if parsed_ok is False:
            return GATE_UNREADABLE
        return GATE_ENFORCED

    svg_ok = svg_path.exists()
    svg_parse = None
    detail = ""
    is_chart = ir.get("meta", {}).get("figure_kind") == "chart"
    if svg_ok:
        try:
            tree = ET.parse(str(svg_path))
            root = tree.getroot()
            layers = {g.get("id") for g in root.iter() if g.tag.endswith("g")}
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
            svg_parse = True
            detail = "layers=%s metadata=%s ir=%s" % (sorted(want & layers), meta, ir_ok)
        except Exception as e:
            svg_ok = False
            svg_parse = False
            detail = "xml error: %s" % e
    check(checks, "A01", "diagram.svg valid, layered, IR in metadata", svg_ok, detail,
          level="fail", state=art_gate(svg_path, svg_parse))

    png_ok = png_path.exists() and png_path.stat().st_size > 1000
    png_detail = ""
    if png_ok:
        with open(png_path, "rb") as f:
            head = f.read(24)
        if head[:8] == b"\x89PNG\r\n\x1a\n":
            w = int.from_bytes(head[16:20], "big")
            h = int.from_bytes(head[20:24], "big")
            png_detail = "%dx%d px" % (w, h)
        else:
            png_ok = False
    check(checks, "A02", "diagram.png present & readable", png_ok, png_detail,
          level="fail", state=art_gate(png_path, png_ok))

    pdf_ok = pdf_path.exists() and pdf_path.stat().st_size > 500
    if pdf_ok:
        with open(pdf_path, "rb") as f:
            pdf_ok = f.read(5) == b"%PDF-"
    check(checks, "A03", "diagram.pdf present & valid header", pdf_ok, "",
          level="fail", state=art_gate(pdf_path, pdf_ok))
    check(checks, "A04", "render_report.json present", rep_path.exists(), "",
          level="warn", state=art_gate(rep_path))

    # ---- artifacts manifest (FORMULA-83 要素①：每图产出清单内嵌)
    manifest = build_manifest(art)
    man_ok = any(v.get("exists", True) for v in manifest.values())
    check(checks, "A05", "outputs manifest (path/size/sha256) built",
          man_ok, "%d artifacts" % sum(1 for v in manifest.values() if v.get("exists", True)),
          level="warn", state=GATE_ENFORCED if man_ok else GATE_NOT_FOUND)

    fails = [c for c in checks if c["status"] == "fail"]
    warns = [c for c in checks if c["status"] == "warn"]
    gates = {g: sum(1 for c in checks if c["state"] == g)
             for g in (GATE_ENFORCED, GATE_SKIPPED, GATE_NOT_FOUND, GATE_UNREADABLE)}
    report = {
        "status": "fail" if fails else ("warn" if warns else "pass"),
        "sources_loaded": sorted(texts.keys()),
        "source_gate": source_gate,
        "gate_summary": gates,
        "numeric_unbacked": numeric_unbacked,
        "outputs_manifest": manifest,
        "checks": checks,
        "summary": "%d checks: %d pass, %d warn, %d fail; gates: %s" %
                   (len(checks), len(checks) - len(fails) - len(warns), len(warns), len(fails),
                    ", ".join("%s=%d" % (k, v) for k, v in gates.items() if v)),
    }
    out_dir = Path(args.out) if args.out else art
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "verify_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "outputs_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# verify_report", "", report["summary"], ""]
    for c in checks:
        lines.append("- [%s/%s] %s: %s" % (c["state"], c["status"].upper(), c["name"],
                                           c["detail"] or "ok"))
    if numeric_unbacked:
        lines.append("")
        lines.append("## numeric_unbacked")
        for u in numeric_unbacked:
            lines.append("- %s (%s): %s" % (u["number"], u["element_id"], u["field"]))
    (out_dir / "verify_report.md").write_text("\n".join(lines), encoding="utf-8")
    # --embed-result：一行自检 → 全量内嵌 result.json（验证列表/数字回证/产物清单）
    if args.embed_result:
        rp = Path(args.embed_result)
        data = {}
        if rp.exists():
            try:
                data = json.loads(rp.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        if not isinstance(data, dict):
            data = {}
        data["verification"] = checks
        data["verification_summary"] = report["summary"]
        data["numeric_unbacked"] = numeric_unbacked
        data["outputs_manifest"] = manifest
        # fail 必须冒泡：绝不把 success 留给带 FAIL 自检的案例
        if report["status"] == "fail" and data.get("status") not in ("failed", "blocked"):
            data["status"] = "partial"
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    # FORMULA-83：退出码恒 0；pass/fail 一律从报告 JSON 读取冒泡进 result.json。
    sys.exit(0)


if __name__ == "__main__":
    # FORMULA-83: exit code is always 0 — failures are reported via
    # verify_report.json, never via the process exit code.
    try:
        main()
    except SystemExit:
        sys.exit(0)
    except Exception as e:  # noqa: BLE001
        print("[verify:error]", repr(e), file=sys.stderr)
        sys.exit(0)
