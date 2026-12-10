#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bio-pathway verifier（FORMULA-83 机检版，纯标准库）。

每项检查都落 {item, template_value, applied, match} 四元组 + gate 四态：
  enforced              = 已执行并得出真/假结论（match=true/false）
  skipped_not_provided  = 规则所需输入未提供，未执行（登记，不等于通过）
  not_found             = 检查对象文件缺失
  unreadable            = 文件存在但解析失败
「没跑」一律登记，绝不等于通过。所有结论只看 JSON 报告与 summary.failed；
脚本退出码恒 0（失败信号不进退出码，防止 harness 中断）。

svg_verify 五机检（对渲染后的 diagram.svg，每项四元组 + gate）：
  V1 elements_inventory   元素清单：IR 实体/关系/区室 ↔ SVG entity-*/edge-*/
                          compartment-* id 双向一致（in_svg_not_in_map /
                          in_map_not_in_svg 逐条列出）
  V2 text_verbatim        文字逐字：SVG 每个 <text> 必须逐字命中 IR（实体
                          label/detail/状态徽标/边 label/区室 label/图题/
                          图注/图例自动条目/uncertainty/edit_log）或来源语料
  V3 direction            方向：每条边 data-from→data-to 与 IR 一致，
                          data-kind 合法，data-glyph 与 kind 的图元约定一致
                          （activation=开放箭头、inhibition=T-bar、modification
                          =圆圈+P、binding/containment=圆点无箭头…）
  V4 compartment_containment 区室包含：entity-* 几何中心必须落在其
                          data-compartment 对应的 compartment-* 带内；
                          transport 边必须跨区室
  V5 legend_bidirectional 图例双向：图面用到的 kind/类/状态在图例有对应条目，
                          图例每条都有图面使用

另有 IR 检查组（S*/N*/C*/T*/R*/L*/D*/E*，沿用 v2 口径）与
关系方向三列核对表回证（relation_table 每行 起点/kind/终点/方向/证据 与 IR
逐条一致）、数字逐字回证（numeric_unbacked 清单）。

用法:
  python3 verify.py --ir ir.json --sources DIR --artifacts DIR [--out DIR]
                    [--result-update /app/output/result.json] [--strict-exit]
  --result-update: 把 machine_checks / relation_checks / numeric_unbacked /
  gates / verification 增量内嵌进 result.json（FORMULA-83 要素②③④⑤）；
  fail>0 时把 result.json 的 status 冒泡为 partial。
"""
import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

TEXT_EXTS = {".txt", ".md", ".csv", ".tsv", ".json", ".tex", ".xml", ".html", ".rst"}
PDF_EXTS = {".pdf"}
NS = {"s": "http://www.w3.org/2000/svg"}

REL_KINDS = {"activation", "inhibition", "binding", "catalysis", "modification",
             "recruitment", "transport", "conversion", "sequence", "feedback",
             "containment"}
ENTITY_CLASSES = {"gene", "mrna", "protein", "complex", "family", "cell_type",
                  "ligand", "metabolite", "state", "note"}
STRUCTURAL_CATS = {"panel", "phase", "group", "annotation"}
STRENGTHS = {"direct", "indirect", "inferred"}
PRIMARY_EDGES = {"activation", "inhibition", "catalysis", "modification",
                 "recruitment", "conversion", "sequence", "binding", "transport"}
# kind -> expected glyph emitted by render.py draw_edge (documented convention)
KIND_GLYPH = {
    "activation": "line_open", "inhibition": "line_bar", "binding": "line_dot",
    "catalysis": "line_circle", "modification": "line_circle",
    "recruitment": "line_open", "transport": "line_filled",
    "conversion": "line_square", "sequence": "line_filled",
    "feedback": "line_open", "containment": "line_dot",
}
EDGE_NAME = {
    "activation": "激活 Activation", "inhibition": "抑制 Inhibition",
    "binding": "结合 Binding", "catalysis": "催化 Catalysis",
    "modification": "修饰 Modification", "recruitment": "募集 Recruitment",
    "transport": "转运 Transport", "conversion": "转化 Conversion",
    "sequence": "顺序 Sequence", "feedback": "反馈 Feedback",
    "containment": "包含 Containment",
}
ENTITY_NAME = {
    "gene": "基因 Gene", "mrna": "mRNA", "protein": "蛋白 Protein",
    "complex": "复合物 Complex", "family": "家族 Family",
    "cell_type": "细胞类型 Cell type", "ligand": "配体 Ligand",
    "metabolite": "代谢物 Metabolite", "state": "状态 State",
    "note": "注释 Note",
}
# layout scaffolding, not scientific claims: exempt from label traceability.


def norm(s):
    s = s.lower()
    s = re.sub(r"[\s\u3000]+", "", s)
    s = re.sub(r"[()（）\[\]【】{}<>«».,，。;；:：!！?？\"'‘’“”\-–—_/\\|*×xX~`@#$%^&+=·℃°μ‰]", "", s)
    return s


NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


# ---------------------------------------------------------------- sources
def collect_text(sources):
    texts = {}
    root = Path(sources)
    if not root.exists():
        return texts
    paths = [root] if root.is_file() else sorted(root.rglob("*"))
    for p in paths:
        if not p.is_file():
            continue
        if p.suffix.lower() in PDF_EXTS:
            txt = pdf_text(p)
            if txt:
                texts[str(p.name if root.is_file() else p.relative_to(root))] = txt
            continue
        if p.suffix.lower() in TEXT_EXTS:
            try:
                texts[str(p.name if root.is_file() else p.relative_to(root))] = p.read_text(encoding="utf-8",
                                                              errors="ignore")
            except Exception:
                continue
    return texts


def pdf_text(path):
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


# ------------------------------------------------------- four-tuple + gates
GATE_STATES = ("enforced", "skipped_not_provided", "not_found", "unreadable")


def mk(checks, cid, name, template_value, ok, applied, gate="enforced",
       status=None):
    """FORMULA-83 four-tuple {item, template_value, applied, match} + gate."""
    if gate == "enforced":
        match = bool(ok)
        status = status or ("pass" if ok else "fail")
    elif gate in ("not_found", "unreadable"):
        # the object the check needs is missing/unreadable: that IS the failure
        # (honest fail, not a silent skip)
        match = False
        status = status or "fail"
    else:  # skipped_not_provided: required input not provided -> cannot judge
        match = None
        status = status or "skip"
    checks.append({"item": cid, "name": name, "template_value": template_value,
                   "applied": applied, "match": match, "gate": gate,
                   "status": status})
    return bool(ok)


def has_evidence(obj):
    return bool(obj.get("evidence")) and bool(obj.get("source_loc"))


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ir", required=True)
    ap.add_argument("--sources", required=True)
    ap.add_argument("--artifacts", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--result-update", default=None,
                    help="embed machine_checks/relation_checks/numeric_unbacked/"
                         "gates/verification into result.json incrementally")
    ap.add_argument("--strict-exit", action="store_true",
                    help="local CI mode: exit 1 when fail>0 (default: exit 0)")
    args = ap.parse_args()

    checks = []
    gates = {}
    ir = None
    ir_err = None
    try:
        ir = json.load(open(args.ir, encoding="utf-8"))
        if not isinstance(ir, dict):
            ir = None
            raise ValueError("IR must be a JSON object")
    except Exception as e:
        ir_err = str(e)
    texts = collect_text(args.sources)
    hay = norm("\n".join(texts.values()))
    has_sources = bool(texts)

    # ============================================================ IR checks
    ir_gate = "unreadable" if ir_err else "enforced"
    mk(checks, "S00", "IR readable", "valid UTF-8 JSON dict",
       ir is not None, ir_err or "ok", gate=ir_gate)
    if ir is not None:
        has_entities = isinstance(ir.get("entities"), list) and bool(ir["entities"])
        has_series = bool(ir.get("data", {}).get("series"))
        ok = isinstance(ir, dict) and (has_entities or has_series)
        mk(checks, "S01", "IR structure", "entities+relations (pathway) or series (chart)",
           ok, "entities=%d relations=%d compartments=%d series=%d" % (
               len(ir.get("entities", [])), len(ir.get("relations", [])),
               len(ir.get("compartments", [])),
               len(ir.get("data", {}).get("series", []))))
        ids = [e.get("id") for e in ir.get("entities", [])]
        ok = len(ids) == len(set(ids)) and all(isinstance(i, str) and i for i in ids)
        mk(checks, "S02", "entity ids unique/nonempty", "unique non-empty string ids",
           ok, "%d entities" % len(ids))
        cids = [c.get("id") for c in ir.get("compartments", [])]
        ok = len(cids) == len(set(cids)) and all(isinstance(i, str) and i for i in cids)
        mk(checks, "S03", "compartment ids unique/nonempty", "unique non-empty ids",
           ok, "%d compartments" % len(cids))
        fk = ir.get("meta", {}).get("figure_kind")
        ok = fk in {"pathway", "redraw", "chart", "process", "route", "apparatus",
                    "graphical_abstract"}
        mk(checks, "S04", "figure_kind valid", "pathway|redraw|chart|…", ok, str(fk))

        # ---- entity naming
        bad = [e.get("id") for e in ir.get("entities", [])
               if e.get("class") not in ENTITY_CLASSES
               and e.get("category") not in STRUCTURAL_CATS]
        mk(checks, "N01", "entity class valid", "class in 10 legal classes",
           not bad, "; ".join(bad[:8]) or "all valid")
        ital_bad = [e.get("id") for e in ir.get("entities", [])
                    if e.get("class") in ("gene", "mrna")
                    and not (e.get("style") or {}).get("italic")]
        roman_bad = [e.get("id") for e in ir.get("entities", [])
                     if e.get("class") == "protein"
                     and (e.get("style") or {}).get("italic")]
        ok = not (ital_bad or roman_bad)
        mk(checks, "N02", "gene/mrna italic, protein roman",
           "genes italic, proteins upright", ok,
           ("non-italic genes: %s" % "; ".join(ital_bad[:6])) if ital_bad
           else ("italic proteins: %s" % "; ".join(roman_bad[:6])) if roman_bad
           else "naming convention respected")

        # ---- compartments
        comp_ids = {c["id"] for c in ir.get("compartments", [])}
        if has_entities and comp_ids:
            no_comp = [e.get("id") for e in ir.get("entities", [])
                       if e.get("category") not in STRUCTURAL_CATS
                       and e.get("compartment") not in comp_ids]
            mk(checks, "C01", "entity compartment assignment valid",
               "every entity in a declared compartment", not no_comp,
               "; ".join(no_comp[:8]) or "all assigned")
        elif has_entities:
            mk(checks, "C01", "entity compartment assignment valid",
               "every entity in a declared compartment", True,
               "no compartments declared; single implicit band")

        # ---- traceability
        ents = {e["id"]: e for e in ir.get("entities", [])}
        claims = [e for e in ir.get("entities", [])
                  if e.get("category") not in STRUCTURAL_CATS]
        if has_sources:
            miss = []
            for e in claims:
                found, how = label_found(e.get("label", ""), texts)
                if not found:
                    miss.append("%s(%s)" % (e.get("label", e["id"]), how))
            mk(checks, "T01", "entity label traceable to sources",
               "each entity label verbatim/近文 in source corpus", not miss,
               "; ".join(miss[:12]) if miss else "all labels found")
        else:
            mk(checks, "T01", "entity label traceable to sources",
               "each entity label verbatim/近文 in source corpus", None,
               "no source files found under %s" % args.sources,
               gate="skipped_not_provided")
        missing_ev = [e["id"] for e in claims if not has_evidence(e)]
        mk(checks, "T02", "entity evidence complete", "evidence quote + source_loc",
           not missing_ev, "; ".join(missing_ev[:8])
           or "all entities have evidence+source_loc")

        # ---- relations
        rids = [r.get("id") for r in ir.get("relations", [])]
        ok = len(rids) == len(set(rids)) and all(isinstance(i, str) and i for i in rids)
        mk(checks, "R00", "relation ids unique/nonempty", "unique non-empty ids",
           ok, "%d relations" % len(rids))
        bad = [r.get("id") for r in ir.get("relations", [])
               if r.get("kind") not in REL_KINDS]
        mk(checks, "R01", "relation kinds valid", "11 legal kinds", not bad,
           "; ".join(bad[:8]) or "all valid")
        orphans = [r.get("id") for r in ir.get("relations", [])
                   if r["from"] not in ents or r["to"] not in ents]
        selfs = [r.get("id") for r in ir.get("relations", [])
                 if r["from"] == r["to"]]
        ok = not orphans and not selfs
        mk(checks, "R02", "endpoints exist, no self-loop",
           "from/to in entity ids, from != to", ok,
           ("orphans: %s; self-loops: %s" % ("; ".join(orphans[:6]),
                                             "; ".join(selfs[:6])))
           if orphans or selfs else "ok")
        bad = [r.get("id") for r in ir.get("relations", [])
               if r.get("strength", "direct") not in STRENGTHS]
        mk(checks, "R03", "evidence strength valid", "direct|indirect|inferred",
           not bad, "; ".join(bad[:8]) or "ok")
        missing_ev = [r.get("id") for r in ir.get("relations", [])
                      if r.get("kind") != "containment" and not has_evidence(r)]
        mk(checks, "R04", "relation evidence complete", "evidence quote + source_loc",
           not missing_ev, "; ".join(missing_ev[:8])
           or "all relations have evidence+source_loc")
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
        residual = [e for e, d in indeg.items() if d > 0]
        mk(checks, "R05", "pathway direction acyclic (feedback excluded)",
           "no directed cycle among non-feedback edges", not residual,
           "; ".join(residual[:8]) or "ok")
        fb_bad = [r.get("id") for r in ir.get("relations", [])
                  if r.get("kind") == "feedback" and r.get("sign") not in ("+1", "-1", 1, -1)]
        mk(checks, "R06", "feedback sign given", "sign in +1/-1", not fb_bad,
           "; ".join(fb_bad[:6]) or "ok")

        # ---- legend / encoding (IR level)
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
        unlisted -= auto_listed
        ok = not (unused or unlisted)
        mk(checks, "L01", "legend bidirectional consistent (IR)",
           "legend styles used in figure AND figure styles listed", ok,
           ("unused legend styles: %s; " % "; ".join(sorted(unused)[:6]) if unused else "")
           + ("unlisted figure styles: %s" % "; ".join(sorted(unlisted)[:6]) if unlisted else ""))
        bad = []
        for c in ir.get("encodings", []):
            if not (c.get("value") is not None and c.get("evidence")
                    and c.get("source_loc")):
                bad.append(c.get("id", "?"))
        mk(checks, "L02", "encodings carry value+evidence+source_loc",
           "value/unit/evidence/source_loc per encoding", not bad,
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
            mk(checks, "D01", "chart series lengths/numeric",
               "x/y equal length, numeric, yerr length match", not bad,
               "; ".join(bad[:8]) or "ok")
            no_loc = [s.get("name", s.get("id", "?")) for s in series
                      if not s.get("source_loc")]
            mk(checks, "D02", "chart series source_loc",
               "each series carries source_loc", not no_loc,
               "; ".join(no_loc[:6]) or "ok")
        else:
            mk(checks, "D01", "chart series lengths/numeric",
               "x/y equal length, numeric (chart only)", None, "no chart series",
               gate="skipped_not_provided")
            mk(checks, "D02", "chart series source_loc",
               "each series carries source_loc (chart only)", None,
               "no chart series", gate="skipped_not_provided")

        # ---- export integrity (IR level; svg_verify V* does the deep checks)
        arts = Path(args.artifacts)
        svg_path = arts / "diagram.svg"
        if svg_path.exists():
            try:
                ET.parse(str(svg_path))
                mk(checks, "E01", "SVG parses", "parseable XML document", True,
                    str(svg_path))
            except Exception as e:
                mk(checks, "E01", "SVG parses", "parseable XML document", False,
                    str(e)[:120], gate="unreadable")
        else:
            mk(checks, "E01", "SVG parses", "parseable XML document", False,
                "missing %s" % svg_path, gate="not_found")
        png_path = arts / "diagram.png"
        if png_path.exists():
            head = open(str(png_path), "rb").read(8)
            mk(checks, "E02", "PNG header valid", "\\x89PNG\\r\\n\\x1a\\n magic",
               head == b"\x89PNG\r\n\x1a\n", "bytes=%r" % head)
        else:
            mk(checks, "E02", "PNG header valid", "\\x89PNG\\r\\n\\x1a\\n magic",
               False, "missing %s" % png_path, gate="not_found")
        pdf_path = arts / "diagram.pdf"
        if pdf_path.exists():
            head = open(str(pdf_path), "rb").read(5)
            mk(checks, "E03", "PDF header valid", "%PDF- magic",
               head == b"%PDF-", "bytes=%r" % head)
        else:
            mk(checks, "E03", "PDF header valid", "%PDF- magic", False,
               "missing %s" % pdf_path, gate="not_found")
        rr = arts / "render_report.json"
        mk(checks, "E04", "render_report exists", "render_report.json present",
           rr.exists(), str(rr) if rr.exists() else "missing")

    # ====================================================== svg_verify 五机检
    run_svg_verify(checks, ir, texts, hay, Path(args.artifacts))

    # ============================================= relation_table 回证
    rel_rows = relation_table_check(checks, ir, hay, texts, args.result_update)

    # ================================================= numeric backcheck
    numeric_unbacked = numeric_backcheck(checks, ir, texts, hay,
                                         Path(args.artifacts))

    # ======================================================= summary
    fails = [c for c in checks if c["status"] == "fail"]
    warns = [c for c in checks if c["status"] in ("warn", "skip")]
    for c in checks:
        gates.setdefault(c["gate"], []).append(c["item"])
    summary = {"ir": str(args.ir), "checks_total": len(checks),
               "pass": len(checks) - len(fails) - len(warns),
               "warn_or_skip": len(warns), "fail": len(fails),
               "result": "FAIL" if fails else "PASS",
               "gates": {g: sorted(v) for g, v in sorted(gates.items())},
               "numeric_unbacked_count": len(numeric_unbacked)}
    out_dir = Path(args.out) if args.out else Path(args.artifacts)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "verify_report.json").write_text(
        json.dumps({"summary": summary, "checks": checks,
                    "relation_checks": rel_rows,
                    "numeric_unbacked": numeric_unbacked},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# verify_report", "", "| item | gate | match | status | applied |",
             "|---|---|---|---|---|"]
    for c in checks:
        lines.append("| %s | %s | %s | %s | %s |" % (
            c["item"], c["gate"], c["match"], c["status"], str(c["applied"])[:140]))
    (out_dir / "verify_report.md").write_text("\n".join(lines), encoding="utf-8")

    # ---- FORMULA-83: incremental embed into result.json
    if args.result_update:
        if not os.path.exists(args.result_update):
            try:
                os.makedirs(os.path.dirname(os.path.abspath(args.result_update)),
                            exist_ok=True)
                skel = {"case_id": (ir or {}).get("meta", {}).get("case_id", "unknown"),
                        "status": "partial",
                        "note": "skeleton created by verify.py (agent should have "
                                "written it first; see SKILL.md step 1)"}
                json.dump(skel, open(args.result_update, "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
            except Exception as e:
                print("[verify:warning] cannot create result.json:", e,
                      file=sys.stderr)
        try:
            res = json.load(open(args.result_update, encoding="utf-8-sig"))
            res["machine_checks"] = checks
            res["relation_checks"] = rel_rows
            res["numeric_unbacked"] = numeric_unbacked
            res["gates"] = {g: sorted(v) for g, v in sorted(gates.items())}
            res["verification"] = {"summary": summary,
                                   "result": "fail" if fails else "pass",
                                   "report": str(out_dir / "verify_report.json")}
            if fails:
                prev = res.get("status")
                res["status"] = "partial" if prev in (None, "success", "partial") else prev
                res.setdefault("limits", [])
                if isinstance(res.get("limits"), list):
                    res["limits"].append(
                        "verify.py machine checks failed (%d fail): %s" %
                        (len(fails), "; ".join(sorted(
                            {c["item"] for c in fails}))))
            res["stage"] = "verify_done"
            json.dump(res, open(args.result_update, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            print("[verify] result.json updated:", args.result_update)
        except Exception as e:
            print("[verify:warning] result-update failed:", e, file=sys.stderr)

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.strict_exit and fails:
        return 1
    return 0  # FORMULA-83: exit code always 0


# --------------------------------------------------- svg_verify five checks
def parse_svg_groups(svg_path):
    """Return {group_id: (elem, texts[], first_geom_elem, y_range)} for all <g>."""
    try:
        tree = ET.parse(str(svg_path))
    except Exception:
        return None, None
    root = tree.getroot()

    def texts_of(elem):
        out = []
        for t in elem.iter():
            tag = t.tag.split("}")[-1]
            if tag == "text" and t.text:
                out.append(t.text.strip())
        return out

    def geom(elem):
        for g in elem.iter():
            tag = g.tag.split("}")[-1]
            if tag in ("rect", "ellipse", "circle", "polygon", "polyline", "line"):
                return g
        return None

    groups = {}
    for g in root.iter():
        tag = g.tag.split("}")[-1]
        if tag != "g":
            continue
        gid = g.get("id") or ""
        if not gid:
            continue
        groups[gid] = {"elem": g, "texts": texts_of(g), "geom": geom(g)}
    return root, groups


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _geom_center(g):
    if g is None:
        return None, None, None
    tag = g.tag.split("}")[-1]
    if tag == "rect":
        x, y = _num(g.get("x")), _num(g.get("y"))
        w, h = _num(g.get("width")), _num(g.get("height"))
        if None not in (x, y, w, h):
            return x + w / 2, y + h / 2, (y, y + h)
    if tag == "circle":
        cx, cy, r = _num(g.get("cx")), _num(g.get("cy")), _num(g.get("r"))
        if None not in (cx, cy, r):
            return cx, cy, (cy - r, cy + r)
    if tag == "ellipse":
        cx, cy, ry = _num(g.get("cx")), _num(g.get("cy")), _num(g.get("ry"))
        if None not in (cx, cy, ry):
            return cx, cy, (cy - ry, cy + ry)
    if tag in ("polygon", "polyline"):
        pts = [p for p in re.split(r"[\s,]+", g.get("points", "")) if p]
        if pts:
            ys = [_num(v) for i, v in enumerate(pts) if i % 2 == 1]
            xs = [_num(v) for i, v in enumerate(pts) if i % 2 == 0]
            ys = [v for v in ys if v is not None]
            xs = [v for v in xs if v is not None]
            if ys:
                return sum(xs) / len(xs), sum(ys) / len(ys), (min(ys), max(ys))
    if tag == "line":
        y1, y2 = _num(g.get("y1")), _num(g.get("y2"))
        x1, x2 = _num(g.get("x1")), _num(g.get("x2"))
        if y1 is not None and y2 is not None:
            mx = ((x1 if x1 is not None else 0) + (x2 if x2 is not None else 0)) / 2.0
            return mx, (y1 + y2) / 2, (min(y1, y2), max(y1, y2))
    return None, None, None


def run_svg_verify(checks, ir, texts, hay, arts):
    svg_path = arts / "diagram.svg"
    if ir is None:
        for cid, name in (("V1", "elements_inventory"), ("V2", "text_verbatim"),
                          ("V3", "direction"), ("V4", "compartment_containment"),
                          ("V5", "legend_bidirectional")):
            mk(checks, cid, name, "svg_verify group", None, "IR unreadable, skipped",
               gate="skipped_not_provided")
        return
    if not svg_path.exists():
        for cid, name in (("V1", "elements_inventory"), ("V2", "text_verbatim"),
                          ("V3", "direction"), ("V4", "compartment_containment"),
                          ("V5", "legend_bidirectional")):
            mk(checks, cid, name, "svg_verify group", None,
               "missing %s" % svg_path, gate="not_found")
        return
    root, groups = parse_svg_groups(svg_path)
    if root is None:
        for cid, name in (("V1", "elements_inventory"), ("V2", "text_verbatim"),
                          ("V3", "direction"), ("V4", "compartment_containment"),
                          ("V5", "legend_bidirectional")):
            mk(checks, cid, name, "svg_verify group", None,
               "unparseable %s" % svg_path, gate="unreadable")
        return

    ents = {e["id"]: e for e in ir.get("entities", [])}
    rels = {r["id"]: r for r in ir.get("relations", [])}
    comps = {c["id"]: c for c in ir.get("compartments", [])}
    fk = ir.get("meta", {}).get("figure_kind", "pathway")

    # ---- V1 elements inventory
    if fk == "chart":
        need = ["layer-chart-frame", "layer-chart-series", "layer-chart-legend"]
        missing = [n for n in need if n not in groups]
        mk(checks, "V1", "elements_inventory",
           "chart layer groups: layer-chart-frame/series/legend", not missing,
           "missing groups: %s" % "; ".join(missing) if missing
           else "chart layers present")
    else:
        svg_ent = {gid[len("entity-"):] for gid in groups if gid.startswith("entity-")}
        svg_edge = {gid[len("edge-"):] for gid in groups if gid.startswith("edge-")}
        svg_comp = {gid[len("compartment-"):] for gid in groups
                    if gid.startswith("compartment-")}
        in_map_not_in_svg = [i for i in ents if i not in svg_ent]
        in_svg_not_in_map = sorted(svg_ent - set(ents))
        edge_in_map_not_in_svg = [i for i in rels if i not in svg_edge]
        edge_in_svg_not_in_map = sorted(svg_edge - set(rels))
        comp_missing = [i for i in comps if i not in svg_comp]
        ok = not (in_map_not_in_svg or in_svg_not_in_map
                  or edge_in_map_not_in_svg or edge_in_svg_not_in_map
                  or comp_missing)
        mk(checks, "V1", "elements_inventory",
           "IR entities/relations/compartments <-> SVG entity-*/edge-*/"
           "compartment-* ids bidirectional", ok,
           "entities: in_map_not_in_svg=%s in_svg_not_in_map=%s; "
           "edges: in_map_not_in_svg=%s in_svg_not_in_map=%s; "
           "compartments missing=%s" % (
               in_map_not_in_svg, in_svg_not_in_map, edge_in_map_not_in_svg,
               edge_in_svg_not_in_map, comp_missing))

    # ---- V2 text verbatim
    v2_rows = text_verbatim(ir, texts, hay, groups, fk)
    unaccounted = [r for r in v2_rows if not r["accounted"]]
    mk(checks, "V2", "text_verbatim",
       "every SVG <text> verbatim-hits IR (labels/details/states/edge labels/"
       "compartment labels/title/caption/legend auto entries/uncertainty/edit_log)"
       " or source corpus", not unaccounted,
       "; ".join("%s=%r" % (r["gid"], r["text"][:30]) for r in unaccounted[:10])
       if unaccounted else "all %d texts accounted (%d exempt-derived)" % (
           len(v2_rows), sum(1 for r in v2_rows if r["kind"] == "derived")))

    # ---- V3 direction + glyph
    v3_rows = []
    glyph_bad = []
    dir_bad = []
    for gid, info in sorted(groups.items()):
        if not gid.startswith("edge-"):
            continue
        rid = gid[len("edge-"):]
        r = rels.get(rid)
        if r is None:
            dir_bad.append("%s: no IR relation" % gid)
            continue
        e = info["elem"]
        d_from, d_to, d_kind, d_glyph = (e.get("data-from"), e.get("data-to"),
                                         e.get("data-kind"), e.get("data-glyph"))
        if (d_from, d_to) != (r.get("from"), r.get("to")):
            dir_bad.append("%s: data-from/to=%s/%s vs IR %s/%s" % (
                gid, d_from, d_to, r.get("from"), r.get("to")))
        if d_kind != r.get("kind"):
            dir_bad.append("%s: data-kind=%s vs IR kind=%s" % (
                gid, d_kind, r.get("kind")))
        exp = KIND_GLYPH.get(r.get("kind"))
        if r.get("kind") == "feedback" and str(r.get("sign")) == "-1":
            exp = "line_bar"
        if d_glyph != exp:
            glyph_bad.append("%s: data-glyph=%s vs expected %s (kind=%s)" % (
                gid, d_glyph, exp, r.get("kind")))
        v3_rows.append({"item": gid, "template_value": "%s %s->%s glyph=%s" % (
            r.get("kind"), r.get("from"), r.get("to"), exp),
            "applied": "data-from/to=%s/%s kind=%s glyph=%s" % (
                d_from, d_to, d_kind, d_glyph),
            "match": not ((d_from, d_to) != (r.get("from"), r.get("to"))
                          or d_kind != r.get("kind") or d_glyph != exp),
            "gate": "enforced"})
    if rels and v3_rows:
        mk(checks, "V3", "direction",
           "edge data-from->data-to equals IR from->to; kind matches; glyph "
           "matches kind convention (inhibition=T-bar etc.)",
           not (dir_bad or glyph_bad),
           (("DIRECTION: %s; " % "; ".join(dir_bad[:8])) if dir_bad else "")
           + (("GLYPH: %s" % "; ".join(glyph_bad[:8])) if glyph_bad else "all edges ok"))
    elif rels:
        mk(checks, "V3", "direction", "edge groups carry data-from/to/kind/glyph",
           False, "no edge-* groups found in SVG", gate="not_found")
    else:
        mk(checks, "V3", "direction", "edge groups carry data-from/to/kind/glyph",
           None, "no relations in IR", gate="skipped_not_provided")

    # ---- V4 compartment containment + transport crossing
    if fk != "chart" and ents:
        band_rects = {}
        for gid, info in groups.items():
            if not gid.startswith("compartment-"):
                continue
            cid = gid[len("compartment-"):]
            cx, cy, yr = _geom_center(info["geom"])
            if yr is not None:
                geom = info["geom"]
                x0 = _num(geom.get("x"))
                w = _num(geom.get("width"))
                band_rects[cid] = (x0, x0 + w, yr[0], yr[1]) if w else (None, None, yr[0], yr[1])
        misplaced = []
        no_band = []
        comp_mismatch = []
        for eid, e in ents.items():
            g = groups.get("entity-%s" % eid)
            if g is None:
                continue
            cid = e.get("compartment")
            svg_cid = g["elem"].get("data-compartment")
            if cid and svg_cid and svg_cid != cid:
                comp_mismatch.append("%s: svg data-compartment=%s vs IR %s" % (
                    eid, svg_cid, cid))
            if cid not in band_rects:
                no_band.append("%s(%s)" % (eid, cid))
                continue
            ex, ey, eyr = _geom_center(g["geom"])
            if ey is None:
                misplaced.append("%s: no geometry" % eid)
                continue
            x0, x1, y0, y1 = band_rects[cid]
            if x0 is not None and (ex is None or not x0 - 1e-6 <= ex <= x1 + 1e-6):
                misplaced.append("%s: center outside compartment x-range" % eid)
            if not (y0 - 1e-6 <= ey <= y1 + 1e-6):
                misplaced.append("%s: center y=%.1f outside %s band %.1f-%.1f" % (
                    eid, ey, cid, y0, y1))
        t_bad = []
        for rid, r in rels.items():
            if r.get("kind") != "transport":
                continue
            ge = groups.get("edge-%s" % rid)
            g1, g2 = groups.get("entity-%s" % r["from"]), groups.get("entity-%s" % r["to"])
            if ge is None or g1 is None or g2 is None:
                continue
            c1 = r["from"] and ents.get(r["from"], {}).get("compartment")
            c2 = ents.get(r["to"], {}).get("compartment")
            if c1 == c2:
                t_bad.append("%s: same compartment %s" % (rid, c1))
        mk(checks, "V4", "compartment_containment",
           "SVG data-compartment equals IR compartment AND entity geometry center "
           "inside its compartment band; transport edges connect different "
           "compartments",
           not (misplaced or no_band or t_bad or comp_mismatch),
           ("MISMATCH: %s; " % "; ".join(comp_mismatch[:8]) if comp_mismatch else "")
           + ("MISPLACED: %s; " % "; ".join(misplaced[:8]) if misplaced else "")
           + ("NO_BAND: %s; " % "; ".join(no_band[:8]) if no_band else "")
           + ("TRANSPORT: %s" % "; ".join(t_bad[:8]) if t_bad else "all entities in-band"))
    else:
        mk(checks, "V4", "compartment_containment",
           "entity geometry center inside its data-compartment band", None,
           "chart figure or no entities", gate="skipped_not_provided")

    # ---- V5 legend bidirectional
    v5 = legend_bidirectional(ir, groups, fk)
    mk(checks, "V5", "legend_bidirectional",
       "every used relation kind / entity class / state has a legend entry AND "
       "every legend entry is used in the figure", v5["ok"],
       v5["detail"])


def text_verbatim(ir, texts, hay, groups, fk):
    """Classify every SVG <text> as accounted or unaccounted."""
    # allowed bags (normalized)
    allowed = set()
    reasons = {}
    for e in ir.get("entities", []):
        for key in ("label", "detail"):
            v = e.get(key)
            if v:
                allowed.add(norm(v))
                reasons[norm(v)] = "entity.%s.%s" % (e.get("id"), key)
        if e.get("state"):
            allowed.add(norm(e["state"]))
            reasons[norm(e["state"])] = "entity.%s.state" % e["id"]
    for r in ir.get("relations", []):
        if r.get("label"):
            allowed.add(norm(r["label"]))
            reasons[norm(r["label"])] = "relation.%s.label" % r["id"]
        if r.get("mod"):
            allowed.add(norm(r["mod"]))
            reasons[norm(r["mod"])] = "relation.%s.mod" % r["id"]
        if r.get("kind") == "feedback" and r.get("sign") in ("-1", "+1"):
            allowed.add(norm("−" if r["sign"] == "-1" else "+"))
    for c in ir.get("compartments", []):
        if c.get("label"):
            allowed.add(norm(c["label"]))
            reasons[norm(c["label"])] = "compartment.%s" % c["id"]
    title = ir.get("meta", {}).get("title", "")
    if title:
        allowed.add(norm(title))
        reasons[norm(title)] = "meta.title"
    cap = ir.get("figure_caption", "")
    if cap:
        allowed.add(norm(cap))
        reasons[norm(cap)] = "figure_caption"
    for u in ir.get("uncertainty", []):
        v = u.get("item")
        if v:
            allowed.add(norm(v))
            reasons[norm(v)] = "uncertainty"
        if u.get("decision"):
            allowed.add(norm(u["decision"]))
    for lg in ir.get("edit_log", []):
        for key in ("action", "before", "after", "reason"):
            v = lg.get(key)
            if v:
                allowed.add(norm(v))
        allowed.add(norm("edit#%s: %s" % (lg.get("change_id", "?"), lg.get("action", ""))))
        reasons[norm("edit#%s: %s" % (lg.get("change_id", "?"), lg.get("action", "")))] = "edit_log_annotation"
    for k, name in EDGE_NAME.items():
        allowed.add(norm(name))
        reasons[norm(name)] = "legend_edge_name"
        allowed.add(norm(k))
    for cls, name in ENTITY_NAME.items():
        allowed.add(norm(name))
        reasons[norm(name)] = "legend_entity_name"
    # legend glyph samples: gene/mrna sample uses a placeholder italic "A"
    allowed.add(norm("A"))
    reasons[norm("A")] = "legend_sample_gene_placeholder"
    allowed.add(norm("图例 Legend"))
    allowed.add(norm("状态徽标"))
    for st in sorted({e.get("state") for e in ir.get("entities", []) if e.get("state")}):
        allowed.add(norm("状态徽标 %s = 修饰状态" % st))
        reasons[norm("状态徽标 %s = 修饰状态" % st)] = "legend_state_badge"
    for s in ir.get("data", {}).get("series", []):
        v = s.get("name")
        if v:
            allowed.add(norm(v))
            reasons[norm(v)] = "series.name"
    for lg in ir.get("legend", []):
        for key in ("key", "meaning"):
            v = lg.get(key)
            if v:
                allowed.add(norm(v))
    for e in ir.get("entities", []):
        if e.get("quantity", 1) > 1:
            allowed.add(norm("×%d" % e["quantity"]))
    rows = []
    for gid, info in sorted(groups.items()):
        for t in info["texts"]:
            nt = norm(t)
            if not nt:
                continue
            kind = "figure"
            if gid.startswith("compartment-"):
                kind = "scaffold"
            # chart axis frame: tick labels / axis titles are derived scaffolding
            # (values themselves are back-checked in NB via the series evidence)
            if gid == "layer-chart-frame":
                rows.append({"gid": gid, "text": t, "kind": "derived",
                             "accounted": True, "reason": "chart axis scaffolding"})
                continue
            if nt in allowed or (len(nt) >= 2 and nt in hay):
                rows.append({"gid": gid, "text": t, "kind": kind,
                             "accounted": True,
                             "reason": reasons.get(nt, "corpus hit")})
            else:
                rows.append({"gid": gid, "text": t, "kind": kind,
                             "accounted": False, "reason": "no match"})
    return rows


def legend_bidirectional(ir, groups, fk):
    """Check legend group contents vs actually used glyphs/classes/states."""
    legend_texts = []
    for gid, info in groups.items():
        if gid in ("layer-legend", "layer-chart-legend") or gid.startswith("layer-legend"):
            legend_texts += info["texts"]
    legend_norm = {norm(t) for t in legend_texts}
    if fk == "chart":
        used = {norm(s.get("name", "")) for s in ir.get("data", {}).get("series", [])}
        used.discard("")
        unused_legend = sorted({t for t in legend_texts if norm(t) not in used})
        unlisted_used = sorted({k for k in used
                                if k and k not in legend_norm
                                and k not in {norm(x) for x in EDGE_NAME.values()}})
        colors_bad = []
        for si, series in enumerate(ir.get("data", {}).get("series", [])):
            sid = str(series.get("id", si))
            mark = groups.get("series-" + sid)
            key = groups.get("key-" + sid)
            if not mark or not key:
                colors_bad.append(sid + ": series or legend group missing")
                continue
            def ink(group):
                return {el.get("fill", "").lower() for el in group["elem"].iter()
                        if el.tag.rsplit("}", 1)[-1] in ("rect","circle") and el.get("fill")}
            expected = (series.get("style") or {}).get("color", "#1f77b4").lower()
            if ink(mark) != {expected} or ink(key) != {expected}:
                colors_bad.append(sid + ": mark/swatch/source colors differ")
        unlisted_used.extend(colors_bad)
        ok = not (unused_legend or unlisted_used)
        return {"ok": ok, "detail":
                ("legend entries unused: %s; used series unlisted: %s"
                 % (unused_legend, unlisted_used))
                if ok else ("legend entries unused: %s; used series unlisted: %s"
                            % (unused_legend, unlisted_used))}
    used_kinds = {r.get("kind") for r in ir.get("relations", [])}
    used_classes = {e.get("class") for e in ir.get("entities", [])}
    used_states = {e.get("state") for e in ir.get("entities", []) if e.get("state")}
    # every used item must have its legend name in the legend texts
    unlisted = []
    for k in sorted(used_kinds):
        if norm(EDGE_NAME.get(k, "")) not in legend_norm:
            unlisted.append("kind:%s" % k)
    for c in sorted(used_classes):
        if norm(ENTITY_NAME.get(c, "")) not in legend_norm:
            unlisted.append("class:%s" % c)
    # every legend edge/entity name must be used somewhere
    unused = []
    for k, name in EDGE_NAME.items():
        if norm(name) in legend_norm and k not in used_kinds:
            unused.append(name)
    for c, name in ENTITY_NAME.items():
        if norm(name) in legend_norm and c not in used_classes:
            unused.append(name)
    # encodings with style colors must appear as legend swatch texts
    for enc in ir.get("encodings", []):
        sty = enc.get("style") or {}
        if enc.get("channel") in ("color", "width", "size", "shape") and sty.get("color"):
            lbl = "%s=%s %s" % (enc.get("target", ""), enc.get("value", ""),
                                enc.get("unit", ""))
            if norm(lbl) not in legend_norm:
                unlisted.append("encoding:%s" % enc.get("id", "?"))
    ok = not (unlisted or unused)
    return {"ok": ok,
            "detail": ("unlisted in legend: %s; unused legend entries: %s"
                       % (unlisted[:10], unused[:10]))
            if ok else ("unlisted in legend: %s; unused legend entries: %s"
                        % (unlisted[:10], unused[:10]))}


def relation_table_check(checks, ir, hay, texts, result_path):
    """Cross-check the agent-written relation direction table (起点/kind/终点/
    方向/证据 rows) embedded in result.json against the IR."""
    rows = []
    if not result_path or not os.path.exists(result_path):
        return rows
    try:
        res = json.load(open(result_path, encoding="utf-8-sig"))
    except Exception:
        return rows
    table = res.get("relation_table")
    if not isinstance(table, list):
        return rows
    ents = {e["id"]: e for e in (ir or {}).get("entities", [])}
    rels = {r["id"]: r for r in (ir or {}).get("relations", [])}
    for row in table:
        if not isinstance(row, dict):
            continue
        rid = row.get("id")
        r = rels.get(rid) if rid else None
        if r is None:
            rows.append({"item": rid or "?", "template_value": "row id in IR relations",
                         "applied": "not found in IR", "match": False,
                         "gate": "enforced"})
            continue
        f_label = ents.get(r["from"], {}).get("label", r["from"])
        t_label = ents.get(r["to"], {}).get("label", r["to"])
        dir_str = norm(row.get("direction", ""))
        nf, nt = norm(str(f_label)), norm(str(t_label))
        if f_label and t_label and dir_str:
            idx = dir_str.find(nf)
            # same-label entities (e.g. TFN cytosol -> TFN nucleus) share the
            # label; direction order still holds as long as both occur
            ok_dir = idx >= 0 and nt in dir_str[idx+len(nf):]
        else:
            ok_dir = False
        ok_kind = row.get("kind") == r.get("kind")
        ok_ev = bool(row.get("evidence")) and any("".join(row["evidence"].split()) in "".join(src.split()) for src in texts.values())
        ok_src = norm(row.get("source", "")) == norm(f_label)
        ok_tgt = norm(row.get("target", "")) == norm(t_label)
        ok = ok_dir and ok_kind and ok_ev and ok_src and ok_tgt
        rows.append({"item": rid, "template_value": "%s -%s-> %s (direction %s → %s, "
                    "evidence verbatim from sources)" % (f_label, r.get("kind"), t_label,
                                                         f_label, t_label),
                     "applied": "source=%s kind=%s target=%s direction=%r evidence=%r" % (
                         row.get("source"), row.get("kind"), row.get("target"),
                         row.get("direction"), (row.get("evidence") or "")[:60]),
                     "match": ok, "gate": "enforced",
                     "detail": {"direction_ok": ok_dir, "kind_ok": ok_kind,
                                "evidence_ok": ok_ev, "endpoints_ok": ok_src and ok_tgt}})
    recorded = [row.get("id") for row in table if isinstance(row, dict)]
    for rid in rels:
        if recorded.count(rid) != 1:
            rows.append({"item": rid, "match": False, "gate": "enforced",
                         "template_value": "one direction row per relation", "applied": recorded.count(rid)})
    fail = [r for r in rows if not r["match"]]
    mk(checks, "RT", "relation_table direction rows vs IR",
       "each relation_table row (起点/kind/终点/方向/证据) equals IR from/kind/to "
       "with direction A→B and verbatim evidence", not fail,
       "rows=%d fail=%d%s" % (len(rows), len(fail),
                              (" (%s)" % "; ".join(r["item"] for r in fail[:8])) if fail else ""),
       gate="skipped_not_provided" if not rows else "enforced")
    return rows


def numeric_backcheck(checks, ir, texts, hay, arts):
    """Every figure number must verbatim-hit its own evidence quote or the source
    corpus; unmatched numbers go to numeric_unbacked."""
    unbacked = []
    if ir is None:
        return unbacked
    entries = []

    def push(number, where, evidence, corpus_check=False):
        entries.append({"number": number, "where": where, "evidence": evidence,
                        "corpus_check": corpus_check})

    for c in ir.get("encodings") or []:
        if isinstance(c, dict) and c.get("value") is not None:
            push(str(c["value"]), "encodings.%s" % c.get("id", "?"),
                 c.get("evidence") or "")
    for e in ir.get("entities") or []:
        if not isinstance(e, dict):
            continue
        txt = str(e.get("label", "")) + " " + str(e.get("detail", ""))
        for n in NUM_RE.findall(txt):
            push(n, "entities.%s" % e.get("id", "?"), e.get("evidence") or "")
    for r in ir.get("relations") or []:
        if isinstance(r, dict) and r.get("label"):
            for n in NUM_RE.findall(str(r["label"])):
                push(n, "relations.%s.label" % r.get("id", "?"),
                     r.get("evidence") or "")
    for s in ir.get("data", {}).get("series") or []:
        if not isinstance(s, dict):
            continue
        for v in (s.get("x") or []) + (s.get("y") or []) + (s.get("yerr") or []):
            push(str(v), "data.series.%s" % s.get("id", "?"),
                 str(s.get("source_loc") or ""), corpus_check=True)
    # ---- SVG figure texts: every number drawn on the canvas must be backed by
    # some evidence quote or the source corpus (legend/axis scaffolding exempt)
    root, groups = parse_svg_groups(arts / "diagram.svg")
    if root is not None:
        backing = hay or ""
        for e in ir.get("entities") or []:
            if isinstance(e, dict) and e.get("evidence"):
                backing += norm(e["evidence"])
        for r in ir.get("relations") or []:
            if isinstance(r, dict) and r.get("evidence"):
                backing += norm(r["evidence"])
        for c in ir.get("encodings") or []:
            if isinstance(c, dict) and c.get("evidence"):
                backing += norm(c["evidence"])
        for gid, info in sorted(groups.items()):
            if gid == "layer-chart-frame" or gid.startswith("compartment-"):
                continue
            for t in info["texts"]:
                for n in NUM_RE.findall(t):
                    push(n, "svg.%s=%r" % (gid, t[:30]), "", corpus_check=True)
    for e in entries:
        if e["corpus_check"]:
            # svg / chart numbers: must hit the master backing (corpus + all
            # evidence quotes) verbatim
            backing = hay or ""
            for x in (ir.get("entities") or []) + (ir.get("relations") or []) \
                    + (ir.get("encodings") or []):
                if isinstance(x, dict) and x.get("evidence"):
                    backing += norm(x["evidence"])
            hit = norm(e["number"]) in backing if backing else False
        else:
            hit = norm(e["number"]) in norm(e["evidence"]) if e["evidence"] else False
        if not hit:
            unbacked.append({"number": e["number"], "where": e["where"],
                             "evidence": e["evidence"][:80],
                             "evidence_matches": False})
    ok = not unbacked
    mk(checks, "NB", "numeric verbatim backcheck",
       "every figure number verbatim-hits its evidence quote or source corpus; "
       "unmatched listed in numeric_unbacked", ok,
       "numbers=%d unbacked=%d %s" % (len(entries), len(unbacked),
                                      [u["number"] for u in unbacked[:8]] if unbacked else "all backed"),
       gate="skipped_not_provided" if not entries else "enforced")
    return unbacked


if __name__ == "__main__":
    sys.exit(main())
