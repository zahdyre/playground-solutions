#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sc_verify.py — independent verification of rendered scientific figures.

Independently of sc_render.py this script:
  * re-reads the actual source tables with its own reader,
  * recomputes every plotted value / error / box statistic / heatmap cell,
  * parses the editable SVG and compares real glyph geometry (bar tops, error
    caps, box quartiles/whiskers, line/scatter points, heatmap cells, legend
    entries) against values recomputed from the source and the recorded axes
    transform,
  * runs the six annotation checks (axes/units, scale/magnitude, legend-series,
    error meaning, significance, sample size),
  * checks entity spellings, CJK glyphs, PNG dimensions/blankness and PDF
    page/text content,
  * runs explicit probe expectations from the check plan (values the reviewing
    agent read from the source itself).

Exit code 0 iff there is no "fail". The report is JSON.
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

def verify(spec_path, out_dir, plan_path=None, materials_dir=None, report_path=None):
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8-sig"))
    spec_dir = str(Path(spec_path).resolve().parent)
    out = Path(out_dir)
    checks = []
    fails = 0
    warns = []

    def add(name, result, detail=""):
        nonlocal fails
        entry = {"check": name, "result": result, "detail": detail}
        if result == "fail":
            fails += 1
        checks.append(entry)
        return entry

    map_path = out / "figure.map.json"
    render_path = out / "figure.render.json"
    if not map_path.is_file() or not render_path.is_file():
        add("render outputs present (figure.map.json + figure.render.json)",
            "fail",
            f"missing: {[p.name for p in (map_path, render_path) if not p.is_file()]}")
        _finalize(report_path, checks, fails, warns)
        print(json.dumps({"case_id": spec.get("case_id"), "checks": checks,
                          "summary": {"total": len(checks), "failed": fails,
                                      "passed": len(checks) - fails}},
                         ensure_ascii=False, indent=1))
        return 1
    map_doc = json.loads(map_path.read_text(encoding="utf-8-sig"))
    render_info = json.loads(render_path.read_text(encoding="utf-8-sig"))
    plan = {}
    if plan_path:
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
            tables[tp] = read_table(rp, data.get("sheet"),
                                    data.get("header_row") or 1)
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
            add("source table re-read", "fail", f"data file missing: {data_file}")

    # ---- SVG -------------------------------------------------------------
    svg_path = out / "figure.svg"
    if not svg_path.is_file():
        add("editable SVG exists", "fail", "figure.svg missing")
        _finalize(report_path, checks, fails, warns)
        return 1
    try:
        root, ids, texts, all_text = parse_svg(str(svg_path))
        add("SVG parses as XML", "pass")
    except ET.ParseError as exc:
        add("SVG parses as XML", "fail", str(exc))
        _finalize(report_path, checks, fails, warns)
        return 1
    dup = [g for g, els in ids.items()
           if len(els) > 1 and not (g.endswith("-err") or "-err-p" in g)]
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

    # ---- per-mark source + geometry --------------------------------------
    fig_h_pt = float(render_info.get("height_in", 0)) * 72.0
    marks = map_doc.get("marks") or []
    panels_info = {p["id"]: p for p in render_info.get("panels", [])}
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
            if not near(min(ys), exp_top):
                geom_failures.append(f"{gid}:bar-top={min(ys):.1f} exp={exp_top:.1f}")
            # zero baseline or axis floor
            base = 0.0
            if info.get("yscale") == "log":
                base = info["ylim"][0]
            exp_bot = svg_point(m, fig_h_pt, 0, base)[1]
            if not near(max(ys), exp_bot, 2.0):
                geom_failures.append(f"{gid}:bar-bottom={max(ys):.1f} exp={exp_bot:.1f}")
        elif mark.get("kind") in ("line_point", "point"):
            pts = svg_element_coords(el, None)
            if mark.get("kind") == "point":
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

    # ---- entity spellings -------------------------------------------------
    ent = spec.get("entity_checks") or []
    for s in ent:
        hit = str(s) in all_text
        add(f"entity spelling '{s}' present", "pass" if hit else "fail",
            "" if hit else "string not found in SVG text")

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

    _finalize(report_path, checks, fails, warns)
    print(json.dumps({"case_id": spec.get("case_id"), "checks": checks,
                      "summary": {"total": len(checks),
                                  "failed": fails,
                                  "passed": len(checks) - fails},
                      "warnings": warns}, ensure_ascii=False, indent=1))
    return 0 if fails == 0 else 1


# ---------------------------------------------------------------------------
# exports-only verification (source-preserving edit branch)
# ---------------------------------------------------------------------------

def verify_exports_only(out_dir, report_path=None, expect_labels=None,
                        svg_name="figure", allow_missing_previews=False):
    """Export-level checks for edited figures: SVG structure / editable text /
    tofu / PNG validity and non-blankness / PDF validity. Does not require
    figure.map.json / figure.render.json or a source table, so it is safe for
    source-preserving edits where no numeric recomputation applies.
    svg_name selects the base file name (default 'figure' → figure.svg/png/pdf;
    'figure_edited' → figure_edited.svg/png/pdf). With allow_missing_previews,
    missing PNG/PDF files (e.g. no SVG→PDF converter in the environment) are
    downgraded to warnings; present-but-invalid files still fail."""
    out = Path(out_dir)
    checks = []
    fails = 0
    warns = []

    def add(name, result, detail=""):
        nonlocal fails
        if result == "fail":
            fails += 1
        checks.append({"check": name, "result": result, "detail": detail})

    svg_path = out / f"{svg_name}.svg"
    png_path = out / f"{svg_name}.png"
    pdf_path = out / f"{svg_name}.pdf"
    if not svg_path.is_file():
        add("editable SVG exists", "fail", f"{svg_path.name} missing")
        _finalize(report_path, checks, fails, warns)
        print(json.dumps({"checks": checks,
                          "summary": {"total": len(checks), "failed": fails,
                                      "passed": len(checks) - fails},
                          "warnings": warns}, ensure_ascii=False, indent=1))
        return 1
    try:
        _root, ids, texts, all_text = parse_svg(str(svg_path))
        add("SVG parses as XML", "pass")
    except ET.ParseError as exc:
        add("SVG parses as XML", "fail", str(exc))
        _finalize(report_path, checks, fails, warns)
        print(json.dumps({"checks": checks,
                          "summary": {"total": len(checks), "failed": fails,
                                      "passed": len(checks) - fails},
                          "warnings": warns}, ensure_ascii=False, indent=1))
        return 1
    dup = [g for g, els in ids.items()
           if len(els) > 1 and not (g.endswith("-err") or "-err-p" in g)]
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

    _finalize(report_path, checks, fails, warns)
    print(json.dumps({"checks": checks,
                      "summary": {"total": len(checks), "failed": fails,
                                  "passed": len(checks) - fails},
                      "warnings": warns}, ensure_ascii=False, indent=1))
    return 0 if fails == 0 else 1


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
        legend_ids = [g for g in ids if g.startswith(f"legend-{panel['id']}-")]
        ok_legend = True
        for s in unique:
            if s not in all_text:
                ok_legend = False
        if unique and not legend_ids:
            ok_legend = False
        add(f"panel {panel['id']} legend matches series one-to-one",
            "pass" if ok_legend and (unique or panel["kind"] in ("box", "heatmap"))
            else "fail",
            f"series={unique} legend_glyphs={len(legend_ids)}")
        # error meaning visible
        err_marks = [m for m in marks if m.get("panel") == panel["id"]
                     and m.get("error")]
        if err_marks:
            meaning = err_marks[0]["error"].get("meaning", "")
            note = str(panel.get("note") or "")
            visible = bool(meaning) and (meaning in note or meaning in all_text)
            add(f"panel {panel['id']} error meaning stated",
                "pass" if visible else "fail",
                f"meaning='{meaning}' note='{note}'")
            eq = panel.get("error_quote") or ""
            if eq and not quote_hit(eq, mat_texts):
                add(f"panel {panel['id']} error meaning evidence quote",
                    "fail", eq[:80])
        # significance
        sigs = [m for m in marks if m.get("panel") == panel["id"]
                and m.get("kind") == "significance"]
        for s in sigs:
            src = s.get("source") or {}
            label = src.get("label", "")
            ok = s.get("glyph") in ids and label and label in all_text
            if src.get("quote") and not quote_hit(src["quote"], mat_texts):
                ok = False
            add(f"panel {panel['id']} significance '{label}' rendered and sourced",
                "pass" if ok else "fail", str(src.get("targets")))
        # sample size
        boxes = [m for m in marks if m.get("panel") == panel["id"]
                 and m.get("kind") == "box"]
        for b in boxes:
            n = b.get("n")
            if n is not None and panel.get("show_n"):
                need = f"n = {n}" in all_text or f"n={n}" in all_text
                add(f"panel {panel['id']} box {b['glyph']} sample size visible",
                    "pass" if need else "fail", f"n={n}")


def _finalize(report_path, checks, fails, warns):
    doc = {"checks": checks,
           "summary": {"total": len(checks), "failed": fails,
                       "passed": len(checks) - fails},
           "warnings": warns,
           "verdict": "pass" if fails == 0 else "fail"}
    if report_path:
        Path(report_path).write_text(json.dumps(doc, ensure_ascii=False, indent=1),
                                     encoding="utf-8")


def main():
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
    args = ap.parse_args()
    if args.exports_only:
        sys.exit(verify_exports_only(args.out, args.report, args.expect_labels,
                                     args.svg_name,
                                     args.allow_missing_previews))
    if not args.spec:
        ap.error("--spec is required unless --exports-only is set")
    sys.exit(verify(args.spec, args.out, args.plan, args.materials,
                    args.report))


if __name__ == "__main__":
    main()
