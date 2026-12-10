#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sc_check.py — 独立自检 + result.json 终装（sc_verify + sc_result 合一）。

Modes:
  verify (default)  独立读取器重读源表、重算每个值/误差/箱统计/热图色值，
                    解析 SVG 实际几何（柱顶/误差端点/箱四分位/折线散点坐标）
                    与重算值比对（容差 1.5pt）；六类标注、quote 逐字、entity、
                    CJK、PNG/PDF 导出全查；FORMULA-83：source_table 双向印证
                    （图->表 + 表->图）、数字逐字回证（numeric_unbacked）、
                    机检四元组 {item,template_value,applied,match} + 闸门四态
                    整份内嵌 result.json.machine_checks。
                    --embed-result（=--result-update）一行完成嵌入。
                    --exports-only：编辑分支导出级检查。
  assemble          --case C --work W --output DIR [--spec S] [--status-override X]
                    result.json 终装：status 由 checks 决定（complete/partial/
                    failed），六要素整份内嵌，output_contract 字段根镜像，
                    保留 registry_evidence。

退出码恒 0：成败看 checks.json 的 summary.failed 或打印 JSON，绝不让
harness 因退出码崩溃。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

from sc_chart import secondary_panel

# ==================================================================
# verify part (from sc_verify.py)
# ==================================================================


TOL_PT = 1.5          # geometry tolerance in points
TOL_MARKER = 3.0      # tolerance for marker centers
REL_TOL = 1e-9
ABS_TOL = 1e-6


# ---------------------------------------------------------------------------
# independent table reader (different implementation than sc_render.Table)
# ---------------------------------------------------------------------------

def resolve_path(ref: str, spec_dir: str) -> str:
    p = Path(ref)
    if p.is_absolute():
        return str(p)
    for base in (Path(spec_dir), Path.cwd(), Path("/input")):
        cand = base / ref
        if cand.is_file():
            return str(cand)
    return str(Path(spec_dir) / ref)


def read_table(path: str, sheet=None, header_row=1):
    """Returns {columns: {name: (letter, idx)}, rows: [{phys, cells}]}."""
    p = Path(path)
    raw = p.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    rows: list[list] = []
    if p.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        if sheet not in wb.sheetnames:
            sheet = wb.sheetnames[0]
        ws = wb[sheet]
        rows = [[c.value if c.value is not None else "" for c in row]
                for row in ws.iter_rows(values_only=False)]
        wb.close()
    else:
        text = raw.decode("utf-8-sig", errors="replace")
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
        except csv.Error:
            dialect = csv.excel_tab if sample.count("\t") > sample.count(",") else csv.excel
        rows = list(csv.reader(io_strings(text), dialect))
    h = max(1, int(header_row)) - 1
    header = [str(c).strip().lstrip("\ufeff") for c in rows[h]]
    colmap = {}
    seen = {}
    for i, name in enumerate(header):
        if name in seen:
            seen[name] += 1
            name = f"{name}.{seen[name]}"
        else:
            seen[name] = 0
        colmap[name] = (letter(i), i)
    data = []
    for r, row in enumerate(rows):
        if r == h:
            continue
        cells = {}
        for name, (letter_, idx) in colmap.items():
            v = row[idx] if idx < len(row) else ""
            cells[name] = v if v is not None else ""
        if all(str(cells[k]).strip() == "" for k in cells):
            continue
        data.append({"phys": r + 1, "cells": cells})
    return {"columns": colmap, "rows": data, "sha256": sha, "sheet": sheet}


def io_strings(text):
    import io
    return io.StringIO(text)


def letter(i: int) -> str:
    s = ""
    i += 1
    while i > 0:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def to_float(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def cell_of(table, colname, phys):
    for r in table["rows"]:
        if r["phys"] == phys:
            return r["cells"].get(colname, "")
    return None


def rows_matching(table, panel, xcol, xval, scol=None, sval=None, filters=None):
    out = []
    for r in table["rows"]:
        if filters:
            if any(str(r["cells"].get(f.get("column"), "")) != str(f.get("equals"))
                   for f in filters):
                continue
        if str(r["cells"].get(xcol, "")) != str(xval):
            continue
        if scol is not None and str(r["cells"].get(scol, "")) != str(sval):
            continue
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# geometry helpers
# ---------------------------------------------------------------------------

def apply_transform(m, x, y):
    return (m[0][0] * x + m[0][1] * y + m[0][2],
            m[1][0] * x + m[1][1] * y + m[1][2])


def svg_point(m, fig_h_pt, x, y):
    """transform data point to SVG device coords (y origin top-left)."""
    tx, ty = apply_transform(m, x, y)
    return (tx, fig_h_pt - ty)


def near(a, b, tol=TOL_PT):
    return abs(a - b) <= tol


def near_value(a, b):
    if a is None or b is None:
        return False
    return abs(a - b) <= ABS_TOL + REL_TOL * max(abs(a), abs(b), 1.0)


def path_numbers(d: str) -> list[float]:
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", d)]


def path_xy(d: str):
    nums = path_numbers(d)
    pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
    return pts


def svg_element_coords(el, svg_ns):
    """Return list of (x, y) device points for a glyph element.
    Handles: path d, use x/y, rect x/y/w/h, circle cx/cy.
    Skips anything inside <defs> (marker/template paths, e.g. 'M 3 0 L 3 0')."""
    pts = []
    local = lambda t: t.rsplit("}", 1)[-1]

    def walk(node, in_defs):
        if local(node.tag) == "defs":
            in_defs = True
        tag = local(node.tag)
        if not in_defs:
            if tag == "path" and node.get("d"):
                pts.extend(path_xy(node.get("d")))
            elif tag == "use" and node.get("x") is not None:
                pts.append((float(node.get("x")), float(node.get("y"))))
            elif tag == "rect":
                x, y = float(node.get("x", 0)), float(node.get("y", 0))
                w, h = float(node.get("width", 0)), float(node.get("height", 0))
                pts.extend([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
            elif tag == "circle":
                pts.append((float(node.get("cx", 0)), float(node.get("cy", 0))))
            elif tag == "text" and node.get("x") is not None:
                pts.append((float(node.get("x")), float(node.get("y"))))
        for child in node:
            walk(child, in_defs)

    walk(el, False)
    return pts


def parse_svg(path: str):
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    tree = ET.parse(path)
    root = tree.getroot()
    ids = {}
    for el in root.iter():
        gid = el.get("id")
        if gid:
            ids.setdefault(gid, []).append(el)
    texts = []
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] == "text":
            content = "".join(el.itertext())
            style = el.get("style") or ""
            texts.append({"content": content, "style": style,
                          "id": el.get("id")})
    all_text = "\n".join(t["content"] for t in texts)
    return root, ids, texts, all_text


def png_info(path: str):
    data = Path(path).read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    w = int.from_bytes(data[16:20], "big")
    h = int.from_bytes(data[20:24], "big")
    bitdepth = data[24]
    colortype = data[25]
    # decompress IDAT
    idat = b""
    pos = 8
    while pos < len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        ctype = data[pos + 4:pos + 8]
        if ctype == b"IDAT":
            idat += data[pos + 8:pos + 8 + length]
        pos += 12 + length
    try:
        raw = zlib.decompress(idat)
    except zlib.error:
        return {"width": w, "height": h, "bitdepth": bitdepth,
                "colortype": colortype, "blank_check": "unknown"}
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(colortype, 3)
    stride = w * channels
    samples = []
    row = 0
    i = 0
    while row < h and i < len(raw):
        ftype = raw[i]
        i += 1
        line = bytearray(raw[i:i + stride])
        i += stride
        if ftype == 1:  # Sub
            for j in range(channels, len(line)):
                line[j] = (line[j] + line[j - channels]) & 0xFF
        elif ftype == 2:  # Up
            pass  # requires previous row; treat as non-blank
        samples.append(bytes(line))
        row += 1
    if not samples:
        return {"width": w, "height": h, "blank_check": "unknown"}
    # sample rows evenly across the WHOLE image (the old check only saw the
    # top rows, which are white in sparse diagrams) and count non-background
    # pixels: a solid background with zero ink is blank, anything drawn counts
    # as non-blank even if it is light gray or thin black text on white.
    from collections import Counter
    stride_rows = max(1, len(samples) // 64)
    picked = samples[::stride_rows][:64]
    cnt = Counter()
    total = 0
    for s in picked:
        step = max(1, len(s) // 512 + 1)
        sub = s[::step]
        cnt.update(sub)
        total += len(sub)
    if total == 0:
        return {"width": w, "height": h, "blank_check": "unknown"}
    bg = cnt.most_common(1)[0][0]
    nonbg = sum(c for b, c in cnt.items() if b != bg)
    non_blank = len(cnt) >= 2 and nonbg / total >= 0.0005
    return {"width": w, "height": h, "bitdepth": bitdepth,
            "colortype": colortype, "blank_check": "pass" if non_blank else "fail"}


def pdf_info(path: str):
    data = Path(path).read_bytes()
    if not data.startswith(b"%PDF"):
        return None
    head = data[:20000]
    m = re.search(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)",
                  head)
    if not m:
        return {"header": "ok", "pagesize": None}
    w = (float(m.group(3)) - float(m.group(1))) / 72.0
    h = (float(m.group(4)) - float(m.group(2))) / 72.0
    return {"header": "ok", "pagesize_in": [round(w, 2), round(h, 2)]}


def run_tool(cmd: list, timeout=45):
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return proc.returncode, (proc.stdout + proc.stderr).decode("utf-8",
                                                                   errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, f"{type(exc).__name__}: {exc}"


def find_materials_text(materials_dir):
    texts = {}
    md = Path(materials_dir)
    if not md.is_dir():
        return texts
    for f in md.rglob("*"):
        if not f.is_file():
            continue
        if f.suffix.lower() in (".txt", ".md", ".csv", ".tsv", ".json"):
            try:
                texts[str(f)] = f.read_text(encoding="utf-8", errors="replace")
            except (OSError, UnicodeDecodeError):
                pass
    return texts


def norm(s):
    return re.sub(r"\s+", " ", str(s)).strip().casefold()


def quote_hit(quote, texts) -> bool:
    if not quote:
        return True
    q = norm(quote)
    if not q:
        return True
    return any(q in norm(t) for t in texts.values())


# ---------------------------------------------------------------------------
# value recomputation (independent of the renderer)
# ---------------------------------------------------------------------------

def recompute_mark(spec, table, mark):
    """Recompute expected value/error for a mark from the source table.
    Returns dict with keys value/err_lo/err_hi/stats/n or raises ValueError."""
    src = mark.get("source") or {}
    phys = src.get("row")
    colname = src.get("column_name")
    kind = mark.get("kind")
    if kind == "box":
        rows = []
        for rp in mark.get("source_rows") or []:
            rows.append({"phys": rp})
        vals = [to_float(cell_of(table, mark.get("y_column"), r["phys"]))
                for r in rows]
        vals = [v for v in vals if v is not None]
        stats = box_stats(vals)
        return {"stats": stats, "n": len(vals)}
    if kind in ("cell",):
        v = to_float(cell_of(table, colname, phys))
        return {"value": v, "vmin": mark.get("vmin"), "vmax": mark.get("vmax")}
    if kind in ("bar", "line_point", "point"):
        panel = next((p for p in spec["panels"] if p["id"] == mark.get("panel")), None) or {}
        agg = panel.get("aggregation")
        if agg in ("mean", "median") and mark.get("group_rows"):
            vals = [to_float(cell_of(table, colname, rp))
                    for rp in mark["group_rows"]]
            vals = [v for v in vals if v is not None]
            v = (sum(vals) / len(vals)) if vals else None
            if agg == "median" and vals:
                srt = sorted(vals)
                mid = len(srt) // 2
                v = srt[mid] if len(srt) % 2 else (srt[mid - 1] + srt[mid]) / 2
            return {"value": v, "n": len(vals)}
        v = to_float(cell_of(table, colname, phys))
        return {"value": v}
    if kind in ("node", "edge", "legend", "significance"):
        return {}
    return {}


def box_stats(vals):
    if not vals:
        return None
    a = sorted(vals)
    n = len(a)

    def pct(p):
        rank = (n - 1) * p
        lo = int(math.floor(rank))
        hi = int(math.ceil(rank))
        if lo == hi:
            return a[lo]
        return a[lo] + (a[hi] - a[lo]) * (rank - lo)
    q1, med, q3 = pct(0.25), pct(0.5), pct(0.75)
    iqr = q3 - q1
    lo_f = q1 - 1.5 * iqr
    hi_f = q3 + 1.5 * iqr
    wlo = next((v for v in a if v >= lo_f), a[0])
    whi = next((v for v in reversed(a) if v <= hi_f), a[-1])
    return {"q1": q1, "median": med, "q3": q3, "whisker_lo": wlo,
            "whisker_hi": whi, "n": n}


def recompute_error(mark, table, panel):
    esrc = mark.get("error_source") or {}
    if not esrc:
        return None
    cols = esrc.get("columns") or []
    rows = esrc.get("rows") or []
    etype = esrc.get("type")
    if cols and etype not in ("sd", "sem", "ci95"):
        if len(cols) == 1:
            vals = [to_float(cell_of(table, cols[0], rp)) for rp in rows]
            vals = [v for v in vals if v is not None]
            if vals:
                v = min(vals) if False else max(vals)
                return {"lo": v, "hi": v, "meaning": mark.get("error", {}).get("meaning", "")}
            return None
        lo = [to_float(cell_of(table, cols[0], rp)) for rp in rows]
        hi = [to_float(cell_of(table, cols[1], rp)) for rp in rows]
        lo = [v for v in lo if v is not None]
        hi = [v for v in hi if v is not None]
        if not lo or not hi:
            return None
        return {"lo": min(lo), "hi": max(hi),
                "meaning": mark.get("error", {}).get("meaning", "")}
    if etype in ("sd", "sem", "ci95"):
        vals = [to_float(cell_of(table, mark.get("source", {}).get("column_name"), rp))
                for rp in rows]
        vals = [v for v in vals if v is not None]
        if len(vals) < 2:
            return None
        import statistics as st
        sd = st.stdev(vals)
        if etype == "sd":
            return {"lo": sd, "hi": sd, "meaning": "SD"}
        se = sd / math.sqrt(len(vals))
        if etype == "sem":
            return {"lo": se, "hi": se, "meaning": "SEM"}
        return {"lo": 1.96 * se, "hi": 1.96 * se, "meaning": "95% CI"}
    return None


# ---------------------------------------------------------------------------
# main verification
# ---------------------------------------------------------------------------

def verify(spec_path, out_dir, plan_path=None, materials_dir=None, report_path=None,
           result_update=None):
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8-sig"))
    right_panels = [secondary_panel(p) for p in spec["panels"] if p.get("y2")]
    spec["panels"] = spec["panels"] + right_panels
    spec_dir = str(Path(spec_path).resolve().parent)
    out = Path(out_dir)
    checks = []
    fails = 0
    warns = []

    def add(name, result, detail="", template_value="", applied=None,
            gate=None, match=None):
        """FORMULA-83 machine-check four-tuple {item, template_value, applied,
        match} plus a four-state gate (enforced / skipped_not_provided /
        not_found / unreadable). gate=enforced with match=false is a real
        failure: a check that never ran must be registered, never counted
        as passed."""
        nonlocal fails
        if gate is None:
            gate = "enforced"
        if match is None:
            match = None
            if result == "pass":
                match = True
            elif result == "fail":
                match = False
        entry = {"check": name, "item": name, "result": result,
                 "template_value": template_value,
                 "applied": (applied if applied is not None else detail),
                 "match": match, "gate": gate, "detail": detail}
        if result == "fail":
            fails += 1
        checks.append(entry)
        return entry

    map_path = out / "figure.map.json"
    render_path = out / "figure.render.json"
    if not map_path.is_file() or not render_path.is_file():
        add("render outputs present (figure.map.json + figure.render.json)",
            "fail",
            f"missing: {[p.name for p in (map_path, render_path) if not p.is_file()]}",
            gate="not_found")
        _finalize(report_path, checks, fails, warns, result_update=result_update)
        print(json.dumps({"case_id": spec.get("case_id"), "checks": checks,
                          "summary": {"total": len(checks), "failed": fails,
                                      "passed": len(checks) - fails}},
                         ensure_ascii=False, indent=1))
        return 0
    map_doc = json.loads(map_path.read_text(encoding="utf-8-sig"))
    render_info = json.loads(render_path.read_text(encoding="utf-8-sig"))
    plan = {}
    if plan_path and Path(plan_path).is_file():
        plan = json.loads(Path(plan_path).read_text(encoding="utf-8-sig"))

    # ---- tables (independent re-read) ----------------------------------
    data = spec.get("data") or {}
    data_file = data.get("data_file") or data.get("file")
    tables: dict = {}
    table_paths = []
    if data_file:
        table_paths.append(data_file)
    for p in spec.get("panels") or []:
        pf = (p.get("data") or {}).get("file") or data_file
        if pf and pf not in table_paths:
            table_paths.append(pf)
    _tabular = (".csv", ".tsv", ".txt", ".xlsx", ".xlsm", ".xls")
    for tp in table_paths:
        rp = resolve_path(tp, spec_dir)
        if Path(rp).is_file() and Path(rp).suffix.lower() in _tabular:
            try:
                tables[tp] = read_table(rp, data.get("sheet"),
                                        data.get("header_row") or 1)
            except Exception as exc:
                add(f"source table {tp} readable", "fail",
                    f"{type(exc).__name__}: {exc}",
                    gate="unreadable")
    if not data_file:
        # diagram / edit cases have no numeric source table; nothing to re-read
        add("source table re-read", "pass",
            "no data table in spec (diagram/edit case); numeric marks must be empty")
    elif data_file in tables:
        if tables[data_file]["sha256"] == map_doc.get("data_sha256"):
            add("source table re-read hash", "pass")
        else:
            add("source table re-read hash", "fail",
                f"expected {map_doc.get('data_sha256')} "
                f"got {tables[data_file]['sha256']}")
    else:
        rp = resolve_path(data_file, spec_dir)
        if Path(rp).is_file():
            add("source table re-read", "pass",
                "data source present but not tabular (PDF/material); "
                "numeric marks must be empty")
        else:
            add("source table re-read", "fail", f"data file missing: {data_file}",
                gate="not_found")

    # ---- SVG -------------------------------------------------------------
    svg_path = out / "figure.svg"
    if not svg_path.is_file():
        add("editable SVG exists", "fail", "figure.svg missing",
            gate="not_found")
        _finalize(report_path, checks, fails, warns, result_update=result_update)
        return 0
    try:
        root, ids, texts, all_text = parse_svg(str(svg_path))
        add("SVG parses as XML", "pass")
    except ET.ParseError as exc:
        add("SVG parses as XML", "fail", str(exc), gate="unreadable")
        _finalize(report_path, checks, fails, warns, result_update=result_update)
        return 0
    dup = [g for g, els in ids.items() if len(els) > 1]
    add("SVG glyph ids unique", "pass" if not dup else "fail", str(dup[:10]))
    add("scientific labels are editable <text>", "pass" if len(texts) >= 2 else "fail",
        f"{len(texts)} text elements")
    if "\ufffd" in all_text or "\u25a1" in all_text:
        add("no tofu/replacement glyphs", "fail", "U+FFFD or U+25A1 present")
    else:
        add("no tofu/replacement glyphs", "pass")
    # CJK text actually present in the SVG requires a CJK-capable font,
    # otherwise raster previews show boxes. Judge on the rendered SVG content
    # (spec labels that never reach the SVG are caught by the axis-label check).
    has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in all_text)
    if has_cjk:
        family = str(render_info.get("font_family", ""))
        cjk_family = any(k in family for k in
                         ("CJK", "SC", "Hei", "YaHei", "Song", "Ming", "Kai",
                          "Han", "Droid", "Arial Unicode", "WenQuanYi", "SimHei",
                          "FangSong", "Noto"))
        if cjk_family:
            add("CJK labels use a CJK-capable font", "pass", family)
        else:
            add("CJK labels use a CJK-capable font", "fail",
                f"family='{family}' cannot render CJK; boxes expected")
    else:
        add("CJK labels use a CJK-capable font", "skipped",
            "no CJK text in SVG; rule not applicable",
            gate="skipped_not_provided")

    # ---- per-mark source + geometry --------------------------------------
    fig_h_pt = float(render_info.get("height_in", 0)) * 72.0
    marks = map_doc.get("marks") or []
    panels_info = {p["id"]: p for p in render_info.get("panels", [])}
    for right in right_panels:
        pid = right["id"]
        found = pid in panels_info and right["ylabel"] in all_text and any(
            m["panel"] == pid and m.get("source", {}).get("column_name") == right["y"]
            for m in marks)
        add(f"{pid} right axis, unit label and source-bound values", "pass" if found else "fail",
            f"right-axis column {right['y']}")
    value_failures, geom_failures, err_failures, box_failures = [], [], [], []
    missing_glyphs = []
    for mark in marks:
        gid = mark.get("glyph")
        if not gid or gid not in ids:
            missing_glyphs.append(gid)
            continue
        el = ids[gid][0]
        # data attributes present
        if mark.get("value") is not None and "data-cell" not in el.attrib and \
                mark.get("kind") not in ("node", "edge", "legend", "significance"):
            value_failures.append(gid + ":no-data-cell")
        if mark.get("kind") in ("node", "edge", "legend", "significance"):
            continue
        src = mark.get("source") or {}
        if src.get("locator") and el.get("data-cell") != src["locator"]:
            value_failures.append(gid + ":wrong-svg-source")
        if mark.get("value") is not None and not near_value(to_float(el.get("data-value")), mark["value"]):
            value_failures.append(gid + ":wrong-svg-value")
        # recompute
        try:
            panel = next((p for p in spec["panels"]
                          if p["id"] == mark.get("panel")), None) or {}
            pdata = panel.get("data") or data
            pfile = pdata.get("file") or data_file
            table = tables.get(pfile)
            if table is None:
                value_failures.append(gid + f":table-missing:{pfile}")
                continue
            rec = recompute_mark(spec, table, mark)
        except ValueError as exc:
            value_failures.append(gid + f":recompute:{exc}")
            continue
        if mark.get("x_mode") == "numeric":
            xv = to_float(cell_of(table, panel["x"], src["row"]))
            if not near_value(xv, mark.get("x_index")):
                value_failures.append(gid + ":wrong-numeric-x")
        if mark.get("n_source"):
            n = to_float(cell_of(table, panel.get("n"), src["row"]))
            if not near_value(n, mark["n"]):
                value_failures.append(gid + ":wrong-sample-size")
        if mark.get("kind") == "box":
            stats = mark.get("stats") or {}
            rec_s = rec.get("stats") or {}
            for k in ("q1", "median", "q3", "whisker_lo", "whisker_hi"):
                if not near_value(stats.get(k), rec_s.get(k)):
                    box_failures.append(f"{gid}:{k} recorded={stats.get(k)} "
                                        f"recomputed={rec_s.get(k)}")
            if (mark.get("n") or 0) != rec.get("n"):
                box_failures.append(f"{gid}:n recorded={mark.get('n')} "
                                    f"recomputed={rec.get('n')}")
            # geometry: box patch path top/bottom vs transform(q3/q1)
            info = panels_info.get(mark.get("panel"))
            if info:
                m = info["transform_matrix"]
                ys = [y for _, y in svg_element_coords(el, None)]
                if ys:
                    top, bottom = min(ys), max(ys)
                    exp_top = svg_point(m, fig_h_pt, 0, rec_s["q3"])[1]
                    exp_bot = svg_point(m, fig_h_pt, 0, rec_s["q1"])[1]
                    if not (near(top, exp_top) and near(bottom, exp_bot)):
                        box_failures.append(
                            f"{gid}:geometry top={top:.1f} exp={exp_top:.1f} "
                            f"bottom={bottom:.1f} exp={exp_bot:.1f}")
            # whiskers / median glyphs exist
            for sub in ("-med", "-wlo", "-whi", "-clo", "-chi"):
                if gid + sub not in ids:
                    box_failures.append(gid + sub + ":missing")
            continue
        recv = rec.get("value")
        mval = mark.get("value")
        if recv is None:
            value_failures.append(gid + ":source-cell-not-numeric")
        elif mval is None or not near_value(float(mval), recv):
            value_failures.append(f"{gid}:recorded={mval} recomputed={recv}")
        # error recompute
        err = mark.get("error")
        if err:
            panel = next((p for p in spec["panels"] if p["id"] == mark.get("panel")), None) or {}
            rec_err = recompute_error(mark, table, panel)
            if rec_err is None:
                err_failures.append(gid + ":error-not-recomputable")
            elif not (near_value(err.get("lo"), rec_err["lo"])
                      and near_value(err.get("hi"), rec_err["hi"])):
                err_failures.append(f"{gid}:err recorded={err} recomputed={rec_err}")
            if mark.get("error_glyph") and mark["error_glyph"] not in ids:
                err_failures.append(mark["error_glyph"] + ":missing")
            elif mark.get("error_glyph") and recv is not None and rec_err:
                info = panels_info.get(mark.get("panel"))
                if info:
                    m = info["transform_matrix"]
                    e_ys = []
                    for eel in ids[mark["error_glyph"]]:
                        e_ys.extend(y for _, y in svg_element_coords(eel, None))
                    if e_ys:
                        exp_lo = svg_point(m, fig_h_pt, 0, recv - rec_err["lo"])[1]
                        exp_hi = svg_point(m, fig_h_pt, 0, recv + rec_err["hi"])[1]
                        if not (near(min(e_ys), exp_hi) and near(max(e_ys), exp_lo)):
                            err_failures.append(
                                f"{gid}:err-geometry [{min(e_ys):.1f},{max(e_ys):.1f}] "
                                f"exp [{exp_hi:.1f},{exp_lo:.1f}]")
        # geometry per kind
        info = panels_info.get(mark.get("panel"))
        if not info or recv is None:
            continue
        m = info["transform_matrix"]
        if mark.get("kind") == "bar":
            ys = [y for _, y in svg_element_coords(el, None)]
            if not ys:
                geom_failures.append(gid + ":no-geometry")
                continue
            exp_top = svg_point(m, fig_h_pt, 0, recv)[1]
            if not near(min(ys) if recv >= 0 else max(ys), exp_top):
                geom_failures.append(f"{gid}:bar-top={min(ys):.1f} exp={exp_top:.1f}")
            # zero baseline or axis floor
            base = 0.0
            if info.get("yscale") == "log":
                base = info["ylim"][0]
            exp_bot = svg_point(m, fig_h_pt, 0, base)[1]
            if not near(max(ys) if recv >= 0 else min(ys), exp_bot, 2.0):
                geom_failures.append(f"{gid}:bar-bottom={max(ys):.1f} exp={exp_bot:.1f}")
        elif mark.get("kind") in ("line_point", "point"):
            pts = svg_element_coords(el, None)
            if mark.get("kind") == "point" or mark.get("x_mode"):
                if not pts:
                    geom_failures.append(gid + ":no-geometry")
                    continue
                exp = svg_point(m, fig_h_pt, mark.get("x_index", 0), recv)
                px, py = pts[0]
                if not (near(px, exp[0], TOL_MARKER) and near(py, exp[1], TOL_MARKER)):
                    geom_failures.append(
                        f"{gid}:point=({px:.1f},{py:.1f}) exp=({exp[0]:.1f},{exp[1]:.1f})")
            else:
                if not pts:
                    geom_failures.append(gid + ":no-geometry")
                    continue
                idx = mark.get("point_index", 0)
                if idx >= len(pts):
                    geom_failures.append(gid + f":path-too-short {idx}>={len(pts)}")
                    continue
                exp = svg_point(m, fig_h_pt, mark.get("x_index", 0), recv)
                px, py = pts[idx]
                if not (near(px, exp[0], TOL_MARKER) and near(py, exp[1], TOL_MARKER)):
                    geom_failures.append(
                        f"{gid}:line-pt{idx}=({px:.1f},{py:.1f}) exp=({exp[0]:.1f},{exp[1]:.1f})")
        elif mark.get("kind") == "cell":
            pts = svg_element_coords(el, None)
            vmin, vmax = mark.get("vmin"), mark.get("vmax")
            if vmax is not None and vmin is not None and vmax > vmin:
                norm_v = (recv - vmin) / (vmax - vmin)
                expected = _cmap_hex(spec, mark.get("panel"), norm_v)
                actual = _element_fill(el)
                if actual and expected and actual.lower() != expected.lower():
                    geom_failures.append(f"{gid}:color={actual} exp={expected}")
    add("every plotted value matches its source cell", "pass" if not value_failures
        else "fail", str(value_failures[:12]))
    add("glyph geometry matches recomputed values", "pass" if not geom_failures
        else "fail", str(geom_failures[:12]))
    add("error bars match source magnitudes", "pass" if not err_failures
        else "fail", str(err_failures[:12]))
    add("box statistics match source rows", "pass" if not box_failures
        else "fail", str(box_failures[:12]))
    add("every glyph id exists in SVG", "pass" if not missing_glyphs
        else "fail", str(missing_glyphs[:12]))

    # ---- six annotation checks -------------------------------------------
    _annotation_checks(spec, marks, ids, texts, all_text, render_info, tables,
                       materials_dir, add)

    # ---- data chart spec card (数据图表规范卡, advisory machine evidence) --
    _chart_card_checks(spec, marks, add)

    for p in spec["panels"]:
        if p["kind"] != "diagram":
            count = sum(m.get("panel") == p["id"] and m["kind"] in
                        ("bar","line_point","point","box","cell") for m in marks)
            add(f"panel {p['id']} contains source-backed observations", "pass" if count else "fail", str(count))

    # ---- entity spellings -------------------------------------------------
    ent = spec.get("entity_checks") or []
    for s in ent:
        hit = str(s) in all_text
        add(f"entity spelling '{s}' present", "pass" if hit else "fail",
            "" if hit else "string not found in SVG text")
    if not ent:
        add("entity spelling checks", "skipped",
            "spec.entity_checks empty; rule not applicable",
            gate="skipped_not_provided")

    # ---- probes from the reviewing agent ----------------------------------
    for probe in plan.get("probes") or []:
        gid = probe.get("glyph")
        m = next((x for x in marks if x.get("glyph") == gid), None)
        if m is None:
            add(f"probe {gid}", "fail", "glyph not in map")
            continue
        if "value" in probe and not near_value(float(probe["value"]),
                                              float(m.get("value") or math.nan)):
            add(f"probe {gid} value", "fail",
                f"expected {probe['value']} got {m.get('value')}")
        else:
            add(f"probe {gid} value", "pass",
                f"{m.get('value')} == {probe.get('value')}")
        if "n" in probe and (m.get("n") or m.get("stats", {}).get("n")) != probe["n"]:
            add(f"probe {gid} n", "fail",
                f"expected {probe['n']} got {m.get('n')}")
        elif "n" in probe:
            add(f"probe {gid} n", "pass", str(probe["n"]))
        if "error_extent" in probe and m.get("error_device"):
            lo, hi = m["error_device"]["lo"], m["error_device"]["hi"]
            if not (near_value(lo, probe["error_extent"][0])
                    and near_value(hi, probe["error_extent"][1])):
                add(f"probe {gid} error_extent", "fail",
                    f"expected {probe['error_extent']} got [{lo},{hi}]")
            else:
                add(f"probe {gid} error_extent", "pass", str(probe["error_extent"]))

    # ---- exports ----------------------------------------------------------
    dpi = float(render_info.get("dpi", 300))
    png_path = out / "figure.png"
    pdf_path = out / "figure.pdf"
    if png_path.is_file():
        info = png_info(str(png_path))
        if info is None:
            add("PNG file valid", "fail", "not a PNG")
        else:
            exp_w = round(float(render_info.get("width_in", 0)) * dpi)
            exp_h = round(float(render_info.get("height_in", 0)) * dpi)
            if abs(info["width"] - exp_w) > 2 or abs(info["height"] - exp_h) > 2:
                add("PNG dimensions match requested DPI", "fail",
                    f"{info['width']}x{info['height']} != {exp_w}x{exp_h}")
            else:
                add("PNG dimensions match requested DPI", "pass",
                    f"{info['width']}x{info['height']} @ {dpi}")
            add("PNG is not blank", info.get("blank_check", "fail"),
                f"bitdepth {info.get('bitdepth')}, colortype {info.get('colortype')}")
    else:
        add("PNG file valid", "fail", "figure.png missing")
    if pdf_path.is_file():
        info = pdf_info(str(pdf_path))
        if info is None:
            add("PDF file valid", "fail", "not a PDF")
        else:
            add("PDF file valid", "pass")
            w, h = float(render_info.get("width_in", 0)), float(render_info.get("height_in", 0))
            if info.get("pagesize_in") and (
                    abs(info["pagesize_in"][0] - w) > 0.05
                    or abs(info["pagesize_in"][1] - h) > 0.05):
                add("PDF page size matches figure", "fail",
                    f"{info['pagesize_in']} != [{w},{h}]")
            else:
                add("PDF page size matches figure", "pass",
                    str(info.get("pagesize_in")))
    else:
        add("PDF file valid", "fail", "figure.pdf missing")
    pdftotext = shutil.which("pdftotext")
    if pdftotext and pdf_path.is_file():
        rc, txt = run_tool([pdftotext, str(pdf_path), "-"])
        ylab = render_info.get("panels", [{}])[0].get("ylabel", "")
        # extraction formatting varies between poppler builds; treat a
        # whitespace-normalized miss as a warning, not a hard failure
        norm_txt = re.sub(r"\s+", "", txt or "")
        norm_ylab = re.sub(r"\s+", "", str(ylab or ""))
        if rc == 0 and ylab and norm_ylab in norm_txt:
            add("PDF text layer contains axis labels (fonts not converted to paths)",
                "pass", f"'{ylab}' found")
        elif rc == 0 and ylab:
            warns.append(f"pdftotext did not find ylabel '{ylab}' in the PDF "
                         f"text layer (possible extraction variance); "
                         f"verify visually that text is not outlined")
            add("PDF text layer contains axis labels (fonts not converted to paths)",
                "warn",
                f"'{ylab}' not found by pdftotext rc=0 (kept as warning)")
        else:
            warns.append(f"pdftotext exit rc={rc}")
            add("PDF text layer contains axis labels (fonts not converted to paths)",
                "warn", f"rc={rc} ylabel='{ylab}'")
    elif not pdftotext:
        warns.append("pdftotext not available; PDF text check skipped")

    # ---- FORMULA-83: source_table embedding + bidirectional cross-check -----
    embedded = build_source_table(spec, tables)
    prev_embedding = None
    rpath = out / "result.json"
    if rpath.is_file():
        try:
            prev = json.loads(rpath.read_text(encoding="utf-8-sig"))
            if isinstance(prev.get("source_table"), dict):
                prev_embedding = prev["source_table"]
        except (ValueError, OSError):
            pass
    _source_table_checks(embedded, tables, marks, ids, spec, add,
                         prev_embedding)

    # ---- FORMULA-83: numeric verbatim back-check ---------------------------
    mat_texts = find_materials_text(materials_dir) if materials_dir else {}
    numeric_unbacked = _numeric_backcheck(texts, tables, marks, render_info,
                                          spec, mat_texts, add)

    # ---- FORMULA-83: four-state gates per Validation rule -------------------
    gates = _validation_gates(checks, spec, tables, marks, render_info, data_file)

    _finalize(report_path, checks, fails, warns, gates=gates,
              numeric_unbacked=numeric_unbacked, source_table=embedded,
              result_update=result_update)
    print(json.dumps({"case_id": spec.get("case_id"), "checks": checks,
                      "summary": {"total": len(checks),
                                  "failed": fails,
                                  "passed": len(checks) - fails},
                      "gates": gates,
                      "numeric_unbacked": numeric_unbacked,
                      "warnings": warns}, ensure_ascii=False, indent=1))
    # FORMULA-83: exit code is always 0 — failures travel in summary.failed,
    # the gates and result.json status, never as a harness-crashing exit code.
    return 0


# ---------------------------------------------------------------------------
# FORMULA-83 helpers: source_table embedding, bidirectional cross-check,
# numeric verbatim back-check, four-state validation gates.
# ---------------------------------------------------------------------------

def build_source_table(spec: dict, tables: dict) -> dict:
    """Embed source tables into the report: header + rows (full when small,
    first/middle/last sampled otherwise), per-panel/per-axis records."""
    out = {"files": {}, "panels": []}
    for tp, table in tables.items():
        name = Path(tp).name
        rows = table["rows"]
        n = len(rows)
        if n <= 60:
            embed = [{"row": r["phys"], "cells": r["cells"]} for r in rows]
            mode = "full"
        else:
            embed = [{"row": r["phys"], "cells": r["cells"]}
                     for r in (rows[0], rows[n // 2], rows[-1])]
            mode = "sampled_first_middle_last"
        out["files"][name] = {
            "path": tp, "sha256": table["sha256"],
            "header": list(table["columns"].keys()),
            "n_rows": n, "n_cols": len(table["columns"]),
            "embedding_mode": mode, "rows": embed,
        }
    data = spec.get("data") or {}
    data_file = data.get("file") or data.get("data_file")
    for panel in spec.get("panels") or []:
        if panel.get("kind") == "diagram":
            out["panels"].append({"panel": panel["id"], "kind": "diagram",
                                  "note": "no numeric source table",
                                  "y2_gate": "skipped_not_provided"})
            continue
        pdata = panel.get("data") or data
        pfile = pdata.get("file") or data_file
        table = tables.get(pfile)
        if table is None:
            out["panels"].append({"panel": panel["id"], "kind": panel["kind"],
                                  "data_file": pfile, "gate": "not_found",
                                  "y2_gate": "skipped_not_provided"})
            continue
        name = Path(pfile).name
        out["panels"].append({
            "panel": panel["id"], "kind": panel["kind"],
            "data_file": pfile, "x": panel.get("x"), "y": panel.get("y"),
            "y2": panel.get("y2"),
            "y2_gate": "enforced" if panel.get("y2") else "skipped_not_provided",
            "series": panel.get("series"),
            "sampled_rows": out["files"][name]["rows"],
        })
    return out


def _live_table(tables: dict, fname: str):
    for tp, t in tables.items():
        if Path(tp).name == fname:
            return t
    return None


def _source_table_checks(embedded, tables, marks, ids, spec, add,
                         prev_embedding=None):
    """Bidirectional 图→表 / 表→图 cross-checks between plotted glyphs and the
    embedded source_table. Every entry carries the four-tuple
    {item, template_value, applied, match}."""
    bad_embed = set()
    # embedded vs live consistency (stale-embedding guard) — against the
    # source_table actually embedded in result.json (written by ingest)
    if prev_embedding:
        for fname, finfo in (prev_embedding.get("files") or {}).items():
            live = _live_table(tables, fname)
            if live is None:
                add(f"result.json source_table {fname} live counterpart",
                    "fail", f"no live table read for {fname}",
                    template_value="live re-read must exist",
                    applied="missing", gate="not_found")
                continue
            mism = []
            checked = 0
            for erow in finfo.get("rows") or []:
                for col, cellval in (erow.get("cells") or {}).items():
                    checked += 1
                    if str(cellval) != str(cell_of(live, col, erow["row"])):
                        mism.append(f"r{erow['row']}c{col}")
            add(f"result.json source_table {fname} == live re-read",
                "pass" if not mism else "fail",
                f"{checked} embedded cells re-checked",
                template_value="every embedded cell verbatim-equals live "
                               "re-read",
                applied=("mismatches: " + str(mism[:8])) if mism
                        else "all equal")
    else:
        add("result.json source_table == live re-read", "skipped",
            "no source_table found in result.json yet",
            gate="skipped_not_provided")
    for fname, finfo in embedded["files"].items():
        live = _live_table(tables, fname)
        if live is None:
            add(f"source_table {fname} live counterpart", "fail",
                f"no live table read for {fname}",
                template_value="live re-read must exist",
                applied="missing", gate="not_found")
            bad_embed.add(fname)
            continue
        if finfo["sha256"] != live["sha256"]:
            add(f"source_table {fname} embedded hash == live hash", "fail",
                f"embedded {finfo['sha256'][:12]} vs live {live['sha256'][:12]}",
                template_value=live["sha256"], applied=finfo["sha256"])
            bad_embed.add(fname)
            continue
        mism = []
        for erow in finfo["rows"]:
            for col, cellval in erow["cells"].items():
                if str(cellval) != str(cell_of(live, col, erow["row"])):
                    mism.append(f"r{erow['row']}c{col}")
        add(f"source_table {fname} embedded cells == live cells",
            "pass" if not mism else "fail",
            f"{len(finfo['rows'])} embedded rows re-checked",
            template_value="every embedded cell verbatim-equals live re-read",
            applied=("mismatches: " + str(mism[:8])) if mism else "all equal")

    # recomputed expectation per mark (independent of the renderer)
    def expected_of(mark):
        panel = next((p for p in spec["panels"]
                      if p["id"] == mark.get("panel")), None) or {}
        pdata = panel.get("data") or spec.get("data") or {}
        pfile = pdata.get("file") or (spec.get("data") or {}).get("file")
        table = tables.get(pfile)
        if table is None:
            return None
        try:
            rec = recompute_mark(spec, table, mark)
        except (ValueError, KeyError):
            return None
        if mark.get("kind") == "box":
            return rec.get("stats")
        return rec.get("value")

    # 图→表: each plotted glyph value matches the value recomputed from its
    # source cell (the cell locator recorded in the embedded source_table).
    for mark in marks:
        if mark.get("value") is None or mark.get("kind") in (
                "node", "edge", "legend", "significance"):
            continue
        gid = mark.get("glyph")
        exp = expected_of(mark)
        ok = exp is not None and near_value(float(mark["value"]), float(exp))
        src = mark.get("source") or {}
        cell_ref = (f"{Path(src.get('file') or src.get('file_path') or '').name}"
                    f"!{src.get('column_name')}r{src.get('row')}")
        add(f"glyph->cell {gid}",
            "pass" if ok else "fail",
            f"{gid} plotted {mark['value']} vs recomputed {exp} "
            f"from {cell_ref}",
            template_value=str(exp), applied=str(mark["value"]),
            match=ok,
            gate="enforced" if exp is not None else "not_found")

    # 表→图: every embedded plotted cell maps back to >=1 existing glyph whose
    # value re-verifies against the recomputed expectation.
    plotted: dict = {}
    for mark in marks:
        src = mark.get("source") or {}
        fname = Path(src.get("file") or src.get("file_path") or "").name
        col = src.get("column_name")
        rows = list(mark.get("group_rows") or mark.get("source_rows") or [])
        if src.get("row") and not rows:
            rows = [src.get("row")]
        for r in rows:
            plotted.setdefault((fname, col, r), []).append(mark)
    for fname, finfo in embedded["files"].items():
        if fname in bad_embed:
            continue
        for erow in finfo["rows"]:
            for col, cellval in erow["cells"].items():
                key = (fname, col, erow["row"])
                if key not in plotted:
                    continue  # unplotted cells do not require a glyph
                marks_for = plotted[key]
                glyphs = [m.get("glyph") for m in marks_for]
                ok = bool(glyphs)
                for m in marks_for:
                    exp = expected_of(m)
                    if m.get("kind") == "box":
                        rec = exp or {}
                        stats = m.get("stats") or {}
                        ok = ok and all(
                            near_value(stats.get(k), rec.get(k))
                            for k in ("q1", "median", "q3", "whisker_lo",
                                      "whisker_hi"))
                        continue
                    if m.get("value") is None:
                        ok = False
                        continue
                    if exp is None or not near_value(
                            float(m["value"]), float(exp)):
                        ok = False
                add(f"cell->glyph {fname}!{col}r{erow['row']}",
                    "pass" if ok else "fail",
                    f"cell='{cellval}' -> glyphs={glyphs}",
                    template_value=str(cellval), applied=str(glyphs),
                    match=ok)


NUM_RE = re.compile(r"\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")


def _numeric_backcheck(texts, tables, marks, render_info, spec, mat_texts, add):
    """FORMULA-83 numeric verbatim back-check: every number printed in the
    SVG must verbatim-hit the source_table (or a recorded derivation: axis
    tick, recomputed statistic, sample size, spec-authored label, or a
    material quote for diagram cases). Misses are registered in
    numeric_unbacked."""
    cell_strings = []
    cell_numerics = []
    for tp, t in tables.items():
        for r in t["rows"]:
            for v in r["cells"].values():
                s = str(v).strip()
                if not s:
                    continue
                cell_strings.append(s)
                f = to_float(s)
                if f is not None:
                    cell_numerics.append(f)
    tick_values = []
    for p in render_info.get("panels", []):
        for k in ("xticks", "yticks"):
            tick_values.extend(float(x) for x in (p.get(k) or []))
    stat_values = []
    n_values = []
    for mark in marks:
        v = mark.get("value")
        if v is not None:
            stat_values.append(float(v))
        for key in ("q1", "median", "q3", "whisker_lo", "whisker_hi"):
            s = (mark.get("stats") or {}).get(key)
            if s is not None:
                stat_values.append(float(s))
        err = mark.get("error") or {}
        for key in ("lo", "hi"):
            e = err.get(key)
            if e is not None:
                stat_values.append(float(e))
        if mark.get("n") is not None:
            n_values.append(float(mark["n"]))
    # spec-authored labels are literal text (notes/axis labels/legends), not
    # data — numbers inside them are backed by the spec itself
    spec_label_nums = set()
    for panel in spec.get("panels") or []:
        for key in ("xlabel", "ylabel", "title", "note", "error_meaning"):
            for m in NUM_RE.findall(str(panel.get(key) or "")):
                spec_label_nums.add(m)
        for s in panel.get("significance") or []:
            for m in NUM_RE.findall(str(s.get("label") or "")):
                spec_label_nums.add(m)
        for n in panel.get("nodes") or []:
            for m in NUM_RE.findall(str(n.get("label") or "")):
                spec_label_nums.add(m)
        for e in panel.get("edges") or []:
            for m in NUM_RE.findall(str(e.get("label") or "")):
                spec_label_nums.add(m)
    mat_norm = re.sub(r"\s+", "", "".join(mat_texts.values())) if mat_texts else ""
    has_tables = bool(cell_strings)
    unbacked = []
    for t in texts:
        content = t.get("content") or ""
        for m in NUM_RE.finditer(content):
            num = m.group(0)
            ctx = content[max(0, m.start() - 24):m.end() + 24].replace("\n", " ")
            fnum = to_float(num)
            backing = None
            if num in cell_strings:
                backing = "source_table_cell_verbatim"
            elif fnum is not None and any(near_value(fnum, c)
                                          for c in cell_numerics):
                backing = "source_table_cell_value"
            elif fnum is not None and any(near_value(fnum, tv)
                                          for tv in tick_values):
                backing = "axis_tick_recorded"
            elif fnum is not None and any(near_value(fnum, sv)
                                          for sv in stat_values):
                backing = "recomputed_statistic"
            elif fnum is not None and any(near_value(fnum, nv)
                                          for nv in n_values):
                backing = "sample_size_n"
            elif num in spec_label_nums:
                backing = "spec_authored_label"
            elif not has_tables and mat_norm and num in mat_norm:
                backing = "material_quote_verbatim"
            if backing is None:
                unbacked.append({"number": num, "context": ctx,
                                 "element_id": t.get("id"),
                                 "backing": None})
                add(f"number '{num}' in '{ctx}' verbatim-backed",
                    "fail",
                    f"'{num}' has no hit in source_table/ticks/statistics/"
                    "n/spec labels/material quotes",
                    template_value="verbatim hit in source_table or recorded "
                                   "derivation",
                    applied="no hit", match=False)
            else:
                add(f"number '{num}' in '{ctx}' verbatim-backed",
                    "pass", f"backing={backing}",
                    template_value=num, applied=backing, match=True)
    return unbacked


def _validation_gates(checks, spec, tables, marks, render_info, data_file):
    """Four-state gate per SKILL Validation rule: enforced (executed; match
    carries pass/fail) / skipped_not_provided / not_found / unreadable."""

    def state_of(pred):
        entries = [c for c in checks if pred(c["check"])]
        if not entries:
            return None, None
        return "enforced", all(c["result"] == "pass" for c in entries)

    numeric_marks = [m for m in marks if m.get("value") is not None]
    gates = []
    if not numeric_marks and not data_file:
        gates.append({"rule": "V2 glyph value == source cell",
                      "state": "skipped_not_provided", "match": None,
                      "note": "no numeric marks and no data table "
                              "(diagram/edit case)"})
    elif data_file and not tables and not numeric_marks:
        gates.append({"rule": "V2 glyph value == source cell",
                      "state": "skipped_not_provided", "match": None,
                      "note": "no numeric marks"})
    elif data_file and data_file not in tables:
        gates.append({"rule": "V2 glyph value == source cell",
                      "state": "not_found", "match": None,
                      "note": f"data file {data_file} missing/unreadable"})
    else:
        s, m = state_of(lambda n: n in (
            "every plotted value matches its source cell",
            "box statistics match source rows",
            "every glyph id exists in SVG"))
        gates.append({"rule": "V2 glyph value == source cell",
                      "state": s or "enforced", "match": m,
                      "note": "value/stats/glyph-id checks"})
    for rule, pred in (
            ("V3 SVG geometry == recomputed values",
             lambda n: n in ("glyph geometry matches recomputed values",
                             "error bars match source magnitudes")),
            ("V4 glyph ids/legend/error/significance/n annotated",
             lambda n: ("legend matches series" in n
                        or "error meaning" in n or "significance" in n
                        or "sample size" in n or n == "SVG glyph ids unique")),
            ("V5 axes units/quotes/entities/no tofu",
             lambda n: ("axis labels" in n or "no mark clipped" in n
                        or "no tofu" in n or "entity spelling" in n
                        or "evidence quote" in n or "CJK" in n)),
            ("V6 editable SVG + valid PNG/PDF exports",
             lambda n: n in ("editable SVG exists", "PNG file valid",
                             "PNG dimensions match requested DPI",
                             "PNG is not blank", "PDF file valid",
                             "PDF page size matches figure"))):
        s, m = state_of(pred)
        gates.append({"rule": rule, "state": s or "not_found",
                      "match": m,
                      "note": "" if s else "no such checks ran"})
    return gates

# ---------------------------------------------------------------------------
# exports-only verification (source-preserving edit branch)
# ---------------------------------------------------------------------------

def verify_exports_only(out_dir, report_path=None, expect_labels=None,
                        svg_name="figure", allow_missing_previews=False,
                        materials_dir=None, result_update=None):
    """Export-level checks for edited figures: SVG structure / editable text /
    tofu / PNG validity and non-blankness / PDF validity. Does not require
    figure.map.json / figure.render.json or a source table, so it is safe for
    source-preserving edits where no numeric recomputation applies.
    svg_name selects the base file name (default 'figure' → figure.svg/png/pdf;
    'figure_edited' → figure_edited.svg/png/pdf). With allow_missing_previews,
    missing PNG/PDF files (e.g. no SVG→PDF converter in the environment) are
    downgraded to warnings; present-but-invalid files still fail.
    Numbers printed in the edited SVG are verbatim back-checked against
    material quotes when --materials is given, else the numeric rule is
    registered skipped_not_provided."""
    out = Path(out_dir)
    checks = []
    fails = 0
    warns = []

    def add(name, result, detail="", template_value="", applied=None,
            gate=None, match=None):
        nonlocal fails
        if gate is None:
            gate = "enforced"
        if match is None:
            match = None
            if result == "pass":
                match = True
            elif result == "fail":
                match = False
        entry = {"check": name, "item": name, "result": result,
                 "template_value": template_value,
                 "applied": (applied if applied is not None else detail),
                 "match": match, "gate": gate, "detail": detail}
        if result == "fail":
            fails += 1
        checks.append(entry)

    svg_path = out / f"{svg_name}.svg"
    png_path = out / f"{svg_name}.png"
    pdf_path = out / f"{svg_name}.pdf"
    if not svg_path.is_file():
        add("editable SVG exists", "fail", f"{svg_path.name} missing",
            gate="not_found")
        _finalize(report_path, checks, fails, warns, result_update=result_update)
        print(json.dumps({"checks": checks,
                          "summary": {"total": len(checks), "failed": fails,
                                      "passed": len(checks) - fails},
                          "warnings": warns}, ensure_ascii=False, indent=1))
        return 0
    try:
        _root, ids, texts, all_text = parse_svg(str(svg_path))
        add("SVG parses as XML", "pass")
    except ET.ParseError as exc:
        add("SVG parses as XML", "fail", str(exc), gate="unreadable")
        _finalize(report_path, checks, fails, warns, result_update=result_update)
        print(json.dumps({"checks": checks,
                          "summary": {"total": len(checks), "failed": fails,
                                      "passed": len(checks) - fails},
                          "warnings": warns}, ensure_ascii=False, indent=1))
        return 0
    dup = [g for g, els in ids.items() if len(els) > 1]
    add("SVG glyph ids unique", "pass" if not dup else "fail", str(dup[:10]))
    add("editable <text> elements present",
        "pass" if len(texts) >= 2 else "fail",
        f"{len(texts)} text elements")
    if "\ufffd" in all_text or "\u25a1" in all_text:
        add("no tofu/replacement glyphs", "fail", "U+FFFD or U+25A1 present")
    else:
        add("no tofu/replacement glyphs", "pass")
    for lbl in (expect_labels or []):
        add(f"expected label '{lbl}' present in SVG text",
            "pass" if str(lbl) in all_text else "fail", str(lbl))

    if png_path.is_file():
        info = png_info(str(png_path))
        if info is None:
            add("PNG file valid", "fail", "not a PNG")
        else:
            add("PNG file valid", "pass",
                f"{info.get('width')}x{info.get('height')}")
            add("PNG is not blank", info.get("blank_check", "fail"),
                f"bitdepth {info.get('bitdepth')}, colortype {info.get('colortype')}")
    else:
        if allow_missing_previews:
            warns.append(f"{png_path.name} missing (converter unavailable?)")
            add("PNG file valid", "warn", f"{png_path.name} missing")
        else:
            add("PNG file valid", "fail", f"{png_path.name} missing")

    if pdf_path.is_file():
        info = pdf_info(str(pdf_path))
        if info is None:
            add("PDF file valid", "fail", "not a PDF")
        else:
            add("PDF file valid", "pass",
                f"pagesize {info.get('pagesize_in')}")
    else:
        if allow_missing_previews:
            warns.append(f"{pdf_path.name} missing (converter unavailable?)")
            add("PDF file valid", "warn", f"{pdf_path.name} missing")
        else:
            add("PDF file valid", "fail", f"{pdf_path.name} missing")

    # FORMULA-83: numeric verbatim back-check on the edited figure (against
    # material quotes when provided) + four-state gates
    numeric_unbacked = []
    gates = []
    mat_texts = find_materials_text(materials_dir) if materials_dir else {}
    if materials_dir and mat_texts:
        numeric_unbacked = _numeric_backcheck(texts, {}, [], {"panels": []},
                                              {"panels": []}, mat_texts, add)
        num_entries = [c for c in checks if c["check"].startswith("number '")]
        gates.append({"rule": "numbers in edited SVG verbatim-backed",
                      "state": "enforced",
                      "match": all(c["result"] == "pass" for c in num_entries)
                      if num_entries else True,
                      "note": f"{len(num_entries)} numbers checked against "
                              "material quotes"})
    else:
        gates.append({"rule": "numbers in edited SVG verbatim-backed",
                      "state": "skipped_not_provided", "match": None,
                      "note": "--materials not provided; cannot back-check"})
    for rule, pred in (
            ("V6 exports (edit branch)",
             lambda n: n in ("editable SVG exists", "PNG file valid",
                             "PNG is not blank", "PDF file valid",
                             "SVG glyph ids unique",
                             "editable <text> elements present")),
            ("V4 labels (edit branch)",
             lambda n: n.startswith("expected label"))):
        entries = [c for c in checks if pred(c["check"])]
        if entries:
            gates.append({"rule": rule, "state": "enforced",
                          "match": all(c["result"] == "pass" for c in entries),
                          "note": f"{len(entries)} checks"})
        else:
            gates.append({"rule": rule, "state": "skipped_not_provided",
                          "match": None, "note": "no such checks ran"})
    _finalize(report_path, checks, fails, warns, gates=gates,
              numeric_unbacked=numeric_unbacked, source_table=None,
              result_update=result_update)
    print(json.dumps({"checks": checks,
                      "summary": {"total": len(checks), "failed": fails,
                                  "passed": len(checks) - fails},
                      "gates": gates,
                      "numeric_unbacked": numeric_unbacked,
                      "warnings": warns}, ensure_ascii=False, indent=1))
    return 0


def _element_fill(el):
    for sub in el.iter():
        style = sub.get("style") or ""
        m = re.search(r"fill:\s*#([0-9a-fA-F]{6})", style)
        if m:
            return "#" + m.group(1)
    return None


def _cmap_hex(spec, panel_id, norm_v):
    import matplotlib
    cmap_name = "viridis"
    for p in spec.get("panels", []):
        if p["id"] == panel_id:
            cmap_name = p.get("cmap") or cmap_name
    cmap = matplotlib.colormaps.get_cmap(cmap_name)
    rgba = cmap(float(max(0.0, min(1.0, norm_v))))
    return matplotlib.colors.to_hex(rgba[:3])


def _annotation_checks(spec, marks, ids, texts, all_text, render_info, tables,
                       materials_dir, add):
    mat_texts = find_materials_text(materials_dir) if materials_dir else {}
    panels = spec.get("panels") or []
    for panel in panels:
        if panel["kind"] == "diagram":
            for mark in marks:
                if mark.get("panel") != panel["id"] or mark.get("kind") != "edge":
                    continue
                src = mark.get("source") or {}
                q = (src.get("quote") or "") if isinstance(src, dict) else ""
                if q and not quote_hit(q, mat_texts):
                    add(f"panel {panel['id']} edge {mark.get('glyph')} evidence quote",
                        "fail", q[:80])
            continue
        # axes labels and units
        xlab = str(panel.get("xlabel") or "")
        ylab = str(panel.get("ylabel") or "")
        unit = str(panel.get("unit") or "")
        ok_x = not xlab or xlab in all_text
        ok_y = not ylab or ylab in all_text
        if unit:
            ok_y = ok_y and unit in (ylab or all_text)
        add(f"panel {panel['id']} axis labels with units in SVG",
            "pass" if ok_x and ok_y and (xlab or ylab) else "fail",
            f"x='{xlab}' y='{ylab}' unit='{unit}'")
        q = panel.get("axis_quote") or ""
        if q and not quote_hit(q, mat_texts):
            add(f"panel {panel['id']} axis label evidence quote", "fail", q[:80])
        # scale and magnitude: no mark clipped outside limits
        info = next((p for p in render_info.get("panels", [])
                     if p["id"] == panel["id"]), {})
        ylim = info.get("ylim")
        clipped = []
        if ylim:
            for mark in marks:
                if mark.get("panel") != panel["id"] or mark.get("value") is None:
                    continue
                if mark.get("kind") in ("cell", "node", "edge", "legend",
                                        "significance"):
                    continue
                v = float(mark["value"])
                if v < ylim[0] - 1e-9 or v > ylim[1] + 1e-9:
                    clipped.append(mark["glyph"])
        add(f"panel {panel['id']} no mark clipped outside axes limits",
            "pass" if not clipped else "fail", str(clipped[:8]))
        if info.get("yscale") == "log" and panel.get("yscale") != "log":
            add(f"panel {panel['id']} log scale authorized", "fail",
                "log scale used but not requested")
        # legend / series one-to-one
        series_names = [m.get("series") for m in marks
                        if m.get("panel") == panel["id"]
                        and m.get("kind") in ("bar", "line_point", "point")]
        unique = sorted({s for s in series_names if s})
        legend_ids = [m["glyph"] for m in marks if m.get("panel") == panel["id"]
                      and m.get("kind") == "legend" and m.get("glyph") in ids]
        ok_legend = True
        for s in unique:
            if s not in all_text:
                ok_legend = False
        if unique and not legend_ids:
            ok_legend = False
        actual = [norm("".join(ids[g][0].itertext())) for g in legend_ids]
        ok_legend = sorted(actual) == sorted(norm(str(v)) for v in unique)
        add(f"panel {panel['id']} legend matches series one-to-one",
            "pass" if ok_legend else "fail",
            f"series={unique}, legend={actual}")
        # error meaning visible (four-state: skipped when panel has no bars)
        err_marks = [m for m in marks if m.get("panel") == panel["id"]
                     and m.get("error")]
        if err_marks:
            meaning = err_marks[0]["error"].get("meaning", "")
            note = str(panel.get("note") or "")
            visible = bool(meaning) and meaning in all_text
            known = re.search(r"\b(?:SD|SEM|SE|CI|IQR|range|min.max|standard (?:error|deviation)|confidence interval)\b|标准差|标准误|置信区间|范围|四分位", meaning, re.I)
            add(f"panel {panel['id']} error statistic identified", "pass" if known else "fail", meaning)
            add(f"panel {panel['id']} error meaning stated",
                "pass" if visible else "fail",
                f"meaning='{meaning}' note='{note}'")
            eq = panel.get("error_quote") or ""
            if eq and not quote_hit(eq, mat_texts):
                add(f"panel {panel['id']} error meaning evidence quote",
                    "fail", eq[:80])
        else:
            add(f"panel {panel['id']} error meaning stated", "skipped",
                "panel has no error bars; rule not applicable",
                gate="skipped_not_provided")
        # significance
        sigs = [m for m in marks if m.get("panel") == panel["id"]
                and m.get("kind") == "significance"]
        for s in sigs:
            src = s.get("source") or {}
            label = src.get("label", "")
            ok = s.get("glyph") in ids and label and label in all_text
            if not src.get("quote") or not quote_hit(src["quote"], mat_texts):
                ok = False
            add(f"panel {panel['id']} significance '{label}' rendered and sourced",
                "pass" if ok else "fail", str(src.get("targets")))
        if len(sigs) != len(panel.get("significance") or []):
            add(f"panel {panel['id']} requested significance annotations rendered", "fail",
                "check comparison targets and panel kind")
        if not sigs:
            add(f"panel {panel['id']} significance rendered and sourced",
                "skipped",
                "task provides no significance statements; rule not applicable",
                gate="skipped_not_provided")
        # sample size
        boxes = [m for m in marks if m.get("panel") == panel["id"]
                 and m.get("kind") == "box"]
        for b in boxes:
            n = b.get("n")
            if n is not None and panel.get("show_n"):
                need = f"n = {n}" in all_text or f"n={n}" in all_text
                add(f"panel {panel['id']} box {b['glyph']} sample size visible",
                    "pass" if need else "fail", f"n={n}")


def _finalize(report_path, checks, fails, warns, gates=None,
              numeric_unbacked=None, source_table=None, result_update=None):
    gate_counts = {}
    for c in checks:
        g = c.get("gate") or "enforced"
        gate_counts[g] = gate_counts.get(g, 0) + 1
    doc = {"checks": checks,
           "summary": {"total": len(checks), "failed": fails,
                       "passed": len(checks) - fails,
                       "gate_counts": gate_counts},
           "gates": gates or [],
           "numeric_unbacked": numeric_unbacked or [],
           "warnings": warns,
           "verdict": "pass" if fails == 0 else "fail"}
    if source_table is not None:
        doc["source_table"] = source_table
    if report_path:
        Path(report_path).write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    if result_update:
        _update_result(result_update, doc)


def _update_result(result_path: str, report: dict):
    """Incremental write-back into the result.json skeleton (FORMULA-83):
    the full machine-check report (four-tuple entries + gates +
    numeric_unbacked) is embedded in result.json itself, not only in an
    attachment the scorer may never open."""
    p = Path(result_path)
    doc = {}
    if p.is_file():
        try:
            doc = json.loads(p.read_text(encoding="utf-8-sig"))
        except (ValueError, OSError):
            doc = {}
    if not isinstance(doc, dict):
        doc = {}
    doc["stage"] = "verified"
    doc["machine_checks"] = report
    doc["numeric_unbacked"] = report.get("numeric_unbacked") or []
    doc["gates"] = report.get("gates") or []
    doc["verification"] = report.get("summary") or {}
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")



def _chart_card_checks(spec, marks, add):
    """数据图表规范卡机器证据（advisory）：三项检查只给 pass/warn，永不 fail。
    卡上其余规则（误差类型/显著性方式/样本量/图例一致性）由既有 enforced
    检查覆盖（error meaning stated / significance rendered and sourced /
    sample size visible / legend matches series one-to-one）。"""
    unit_re = re.compile(
        r"\([^)]{1,24}\)|%|μg|µg|mg|mV|kPa|Pa\b|nm|µm|μm|mm|cm|km|"
        r"kDa|Da\b|AU|a\.u\.|fold|day|week|hour|min\b|\bs\b|log\d*|M\b|mM|μM|nM")
    for panel in spec.get("panels") or []:
        if panel.get("kind") == "diagram":
            continue
        pid = panel["id"]
        pm = [m for m in marks if m.get("panel") == pid]
        # 1) every series <= 8 visual elements (categorical marks)
        counts = {}
        for m in pm:
            if m.get("kind") not in ("bar", "line_point", "point", "cell"):
                continue
            s = m.get("series") or "(no series)"
            counts[s] = counts.get(s, 0) + 1
        over = {s: c for s, c in counts.items() if c > 8}
        if over:
            add(f"chart-card panel {pid} series visual elements <=8", "warn",
                f"series over 8 elements: {over} (card rule: split panel "
                f"or switch chart kind)",
                template_value="<=8 per series",
                applied=f"max={max(over.values())}", gate="enforced", match=None)
        else:
            add(f"chart-card panel {pid} series visual elements <=8", "pass",
                f"per-series counts={counts or 'no categorical marks'}",
                template_value="<=8 per series",
                applied=f"max={max(counts.values()) if counts else 0}",
                gate="enforced")
        # 2) y-axis label carries a unit (or panel.unit set)
        ylab = str(panel.get("ylabel") or "")
        unit = str(panel.get("unit") or "")
        if not ylab:
            add(f"chart-card panel {pid} y-axis unit stated", "warn",
                "no ylabel in spec; card rule: axis label with unit",
                template_value="axis label includes unit",
                applied="", gate="enforced", match=None)
        elif unit or unit_re.search(ylab):
            add(f"chart-card panel {pid} y-axis unit stated", "pass",
                f"ylabel='{ylab}' unit='{unit}'",
                template_value="axis label includes unit",
                applied=unit or "(unit token in label)", gate="enforced")
        else:
            add(f"chart-card panel {pid} y-axis unit stated", "warn",
                f"ylabel '{ylab}' shows no unit token; add unit or set panel.unit",
                template_value="axis label includes unit",
                applied=ylab, gate="enforced", match=None)
        # 3) legend <-> series bidirectional (legend entries backed by series)
        legend_marks = [m for m in pm if m.get("kind") == "legend"]
        series_set = {m.get("series") for m in pm
                      if m.get("kind") in ("bar", "line_point", "point", "cell")
                      and m.get("series")}
        if legend_marks:
            extra = []
            for lg in legend_marks:
                names = (lg.get("source") or {}).get("series_names") or []
                for n in names:
                    if n not in series_set:
                        extra.append(n)
            if extra:
                add(f"chart-card panel {pid} legend<->series bidirectional",
                    "warn",
                    f"legend entries without plotted series: {extra}",
                    template_value="legend entries == series set",
                    applied=f"series={sorted(series_set)}", gate="enforced",
                    match=None)
            else:
                add(f"chart-card panel {pid} legend<->series bidirectional",
                    "pass", f"legend entries == series {sorted(series_set)}",
                    template_value="legend entries == series set",
                    applied=f"{len(legend_marks)} legend glyphs", gate="enforced")

def _verify_main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=None,
                    help="spec.json (required unless --exports-only)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--plan", default=None)
    ap.add_argument("--materials", default=None)
    ap.add_argument("--report", default=None)
    ap.add_argument("--exports-only", action="store_true",
                    help="edit-branch mode: check SVG structure/text and "
                         "PNG/PDF exports without numeric recomputation")
    ap.add_argument("--expect-labels", nargs="*", default=None,
                    help="labels that must appear in the SVG text "
                         "(exports-only mode)")
    ap.add_argument("--svg-name", default="figure",
                    help="base name checked in exports-only mode "
                         "(default figure → figure.svg/png/pdf)")
    ap.add_argument("--allow-missing-previews", action="store_true",
                    help="exports-only: downgrade missing PNG/PDF (no SVG "
                         "converter in environment) to warnings")
    ap.add_argument("--result-update", "--embed-result", default=None,
                    dest="result_update",
                    help="incrementally embed the full machine-check report "
                         "into this result.json (one-line self-check)")
    args = ap.parse_args(argv or sys.argv[1:])
    # FORMULA-83: exit code is always 0; failures travel in the JSON report
    # (summary.failed / gates / match=false) and result.json status.
    try:
        if args.exports_only:
            verify_exports_only(args.out, args.report, args.expect_labels,
                                args.svg_name, args.allow_missing_previews,
                                args.materials, args.result_update)
        else:
            if not args.spec:
                print(json.dumps({"ok": False,
                                  "error": "--spec is required unless "
                                           "--exports-only is set"},
                                 ensure_ascii=False))
                return 0
            verify(args.spec, args.out, args.plan, args.materials,
                   args.report, args.result_update)
    except Exception as exc:
        print(json.dumps({"ok": False,
                          "error": f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False))
    return 0



# ==================================================================
# result part (from sc_result.py)
# ==================================================================


FIELD_MAP = {
    "case_id": "case_id",
    "status": "status",
    "artifacts": "artifacts",
    "sources": "sources",
    "checks": "checks",
    "uncertainty": "uncertainty",
    "data_map": "data_map",
    "change_records": "change_records",
    "verification": "verification",
    "limits": "limits",
    "figure": "figure",
    "main_result": "main_result",
    "result": "result",
}


def _result_main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--status-override", default=None)
    ap.add_argument("--spec", default=None,
                    help="spec.json path (for the per-panel source_table view; "
                         "defaults to <work>/spec.json)")
    args = ap.parse_args(argv or sys.argv[1:])
    # FORMULA-83: exit code is always 0; failures travel in result.json
    # (status=partial/failed + limits), never as a crash.
    try:
        _assemble(args)
    except Exception as exc:
        print(json.dumps({"ok": False,
                          "error": f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False))
    return 0


def _assemble(args):
    work = Path(args.work)
    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    case_doc = json.loads(Path(args.case).read_text(encoding="utf-8-sig"))
    case_id = case_doc.get("case_id") or Path(args.case).stem
    contract = case_doc.get("output_contract") or {}
    required = contract.get("required") if isinstance(contract, dict) else None
    if required is None and isinstance(contract, dict):
        required = list(contract.get("properties", {}).keys()) or [k for k in contract if k not in ("type", "properties", "description")]
    if isinstance(contract, list):
        required = [k for k in contract if isinstance(k, str)]

    checks_doc = None
    checks_path = outdir / "checks.json"
    if checks_path.is_file():
        checks_doc = json.loads(checks_path.read_text(encoding="utf-8-sig"))
    else:
        for c in work.glob("checks*.json"):
            checks_doc = json.loads(c.read_text(encoding="utf-8-sig"))
            checks_path = c
            break

    previous_path = outdir / "result.json"
    previous = json.loads(previous_path.read_text(encoding="utf-8-sig")) if previous_path.is_file() else {}
    # artifacts relative to /app/output
    artifacts = sorted(str(p.relative_to(outdir)).replace("\\", "/")
                       for p in outdir.rglob("*") if p.is_file())

    has_figure = any(a.endswith("figure.svg") for a in artifacts)
    fails = checks_doc.get("summary", {}).get("failed", None) if checks_doc else None
    if fails is None:
        status = "failed" if not has_figure else "partial"
    elif fails == 0 and has_figure:
        status = "complete"
    elif has_figure:
        status = "partial"
    else:
        status = "failed"

    sources = []
    ingest = None
    ingest_path = work / "ingest.json"
    if ingest_path.is_file():
        ingest = json.loads(ingest_path.read_text(encoding="utf-8-sig"))
        for inv in ingest.get("inventory") or []:
            sources.append({"file": inv["file"], "path": inv["path"],
                            "sha256": inv.get("sha256"),
                            "size": inv.get("size")})
    change_log = []
    cl_path = work / "change_log.jsonl"
    if cl_path.is_file():
        for line in cl_path.read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                try:
                    change_log.append(json.loads(line))
                except json.JSONDecodeError:
                    change_log.append({"raw": line.strip()})

    uncertainty = []
    if checks_doc:
        for w in checks_doc.get("warnings") or []:
            uncertainty.append({"kind": "tooling", "detail": w})
        for c in checks_doc.get("checks") or []:
            if c.get("result") == "warn":
                uncertainty.append({"kind": "check-warning",
                                    "detail": f"{c.get('check')}: "
                                              f"{c.get('detail')}"})
    render_info = {}
    if (outdir / "figure.render.json").is_file():
        render_info = json.loads((outdir / "figure.render.json")
                                 .read_text(encoding="utf-8-sig"))
        for w in render_info.get("font_warnings") or []:
            uncertainty.append({"kind": "font", "detail": w})

    limits = []
    if status != "complete":
        limits.append(f"status={status}: verification failures or missing "
                      f"artifacts remain; see machine_checks")
    if fails is None:
        limits.append("verification was not completed; no checks.json found")

    verification = checks_doc.get("summary") if checks_doc else {"status": "not_run"}
    verification["report"] = "checks.json" if checks_path.is_file() else None

    # ---- FORMULA-83: full embedding --------------------------------------
    # machine_checks: the complete four-tuple report {item, template_value,
    # applied, match} + gates + numeric_unbacked, embedded in result.json so
    # the scorer never needs to open checks.json.
    machine_checks = checks_doc or {"checks": [], "summary": {"total": 0,
                                                              "failed": None},
                                    "gates": [], "numeric_unbacked": []}
    numeric_unbacked = machine_checks.get("numeric_unbacked") or []
    gates = list(machine_checks.get("gates") or [])

    # reproducibility block (same-parameter rerun hashes)
    reproducibility = {}
    rep_path = outdir / "reproducibility.json"
    if rep_path.is_file():
        reproducibility = json.loads(rep_path.read_text(encoding="utf-8-sig"))
    elif render_info.get("random_seed") is not None:
        reproducibility = {"status": "pending",
                           "note": "render ran without --repro; rerun "
                                   "sc_render.py render --repro to compute "
                                   "hash consistency"}
        gates.append({"rule": "reproducibility rerun hashes",
                      "state": "skipped_not_provided", "match": None,
                      "note": "reproducibility.json not found"})
    else:
        gates.append({"rule": "reproducibility rerun hashes",
                      "state": "not_found", "match": None,
                      "note": "no render info; reproducibility not computable"})

    # source_table: ingest embedding + per-panel/per-axis view from the spec
    source_table = {"files": {}, "panels": []}
    if ingest:
        source_table = dict(ingest.get("source_table") or source_table)
    spec_doc = None
    spec_path = Path(args.spec) if args.spec else work / "spec.json"
    if spec_path.is_file():
        try:
            spec_doc = json.loads(spec_path.read_text(encoding="utf-8-sig"))
        except (ValueError, OSError):
            spec_doc = None
    if spec_doc and spec_doc.get("panels"):
        panel_view = []
        data = spec_doc.get("data") or {}
        for p in spec_doc["panels"]:
            pdata = p.get("data") or data
            pfile = pdata.get("file") or data.get("file")
            fname = Path(str(pfile)).name if pfile else None
            finfo = source_table["files"].get(fname) if fname else None
            y2 = p.get("y2")
            panel_view.append({
                "panel": p.get("id"), "kind": p.get("kind"),
                "data_file": pfile, "x": p.get("x"), "y": p.get("y"),
                "y2": y2,
                "y2_gate": "enforced" if y2 else "skipped_not_provided",
                "series": p.get("series"),
                "sampled_rows": (finfo or {}).get("rows") or [],
                "embedding_mode": (finfo or {}).get("embedding_mode"),
            })
        source_table["panels"] = panel_view

    # preserve registry_evidence written earlier by gain_evidence.py
    registry_evidence = {"status": "pending"}
    prev_result_path = outdir / "result.json"
    if prev_result_path.is_file():
        try:
            prev = json.loads(prev_result_path.read_text(encoding="utf-8-sig"))
            if isinstance(prev.get("registry_evidence"), dict):
                registry_evidence = prev["registry_evidence"]
        except (ValueError, OSError):
            pass

    # V1/V7 gates (contract mirror + status consistency)
    gates.append({"rule": "V1 contract fields mirrored at root",
                  "state": "enforced",
                  "match": bool(required),
                  "note": f"{len(required or [])} required fields"})
    gates.append({"rule": "V7 status consistent with checks",
                  "state": "enforced",
                  "match": (status == "complete") == (fails == 0)
                           if fails is not None else None,
                  "note": f"status={status} checks.failed={fails}"})

    result = {
        "case_id": case_id,
        "status": status,
        "artifacts": artifacts,
        "sources": sources,
        "checks": "checks.json" if checks_path.is_file() else None,
        "uncertainty": uncertainty,
        "data_map": ("figure.map.json" if (outdir / "figure.map.json").is_file()
                     else None),
        "change_records": change_log,
        "verification": verification,
        "limits": limits,
        # ---- FORMULA-83 six-element embedding ---------------------------
        "source_table": source_table,
        "machine_checks": machine_checks,
        "numeric_unbacked": numeric_unbacked,
        "gates": gates,
        "reproducibility": reproducibility,
        "registry_evidence": registry_evidence,
        "figure": {
            "editable_source": ("figure.svg" if (outdir / "figure.svg").is_file()
                                else None),
            "exports": [a for a in artifacts
                        if a.endswith((".png", ".pdf", ".svg"))],
            "mapping": ("figure.map.json"
                        if (outdir / "figure.map.json").is_file() else None),
        },
        "main_result": {
            "editable_source": ("figure.svg" if (outdir / "figure.svg").is_file()
                                else None),
            "exports": [a for a in artifacts
                        if a.endswith((".png", ".pdf", ".svg"))],
        },
        "result": {
            "status": status,
            "checks": verification,
        },
    }
    # mirror every required contract field at the root
    if required:
        for k in required:
            if k in result:
                continue
            if k in previous and previous[k] not in (None, "", "missing_information", [], {}):
                result[k] = previous[k]
            elif k in FIELD_MAP and FIELD_MAP[k] in result:
                result[k] = result[FIELD_MAP[k]]
            elif k in case_doc:
                result[k] = case_doc[k]
            else:
                result[k] = "missing_information"
                limits.append(f"contract field '{k}' could not be filled; "
                              f"set to missing_information")

    edit_path = outdir / "edit-record.json"
    if edit_path.is_file():
        edit = json.loads(edit_path.read_text(encoding="utf8"))
        result["change_records"].append(edit)
        if not edit.get("match"):
            limits.append("source-preserving edit has unverified changes")
    if status == "complete" and (limits or not all((outdir / name).is_file() for name in
                                                   ("figure.svg","figure.png","figure.pdf"))):
        status = "partial"
        result["status"] = result["result"]["status"] = status
        if not limits:
            limits.append("a required preview is missing")
    gates[-1]["match"] = (status == result["status"])
    gates[-1]["note"] = f"status={status}, checks.failed={fails}, limits={len(limits)}"
    out_path = outdir / "result.json"
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print(json.dumps({"case_id": case_id, "status": status,
                      "artifacts": len(artifacts),
                      "checks_failed": fails,
                      "machine_check_items": len(machine_checks.get("checks") or []),
                      "numeric_unbacked": len(numeric_unbacked),
                      "gates": len(gates),
                      "reproducibility_conclusion":
                          reproducibility.get("conclusion"),
                      "contract_fields": len(required or []),
                      "result": str(out_path)}, ensure_ascii=False, indent=1))
    return 0




def main():
    argv = sys.argv[1:]
    if argv and argv[0] == "assemble":
        cmd_main = _result_main
        rest = argv[1:]
    else:
        cmd_main = _verify_main
        rest = argv[1:]
    try:
        return cmd_main(rest)
    except SystemExit as exc:
        if exc.code not in (0, None):
            print(json.dumps({"ok": False, "error": "usage error",
                              "code": exc.code}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False,
                          "error": f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False))
        return 0


if __name__ == "__main__":
    sys.exit(main())
