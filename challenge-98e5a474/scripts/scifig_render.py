# -*- coding: utf-8 -*-
"""Render a scifig figure spec and record the data -> mark map.

The spec is the single source of truth: it says which source file, which row
and which column feeds every mark.  This module only draws what the spec
declares and writes one manifest entry per mark (gid -> source row/column,
value, axis).  scifig_verify.py then re-reads the SVG and the source files to
check that the picture agrees with the data.
"""
import os
import textwrap
import warnings

import numpy as np
import matplotlib
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch, FancyArrowPatch, Patch
from matplotlib.lines import Line2D
from matplotlib.text import Text
from matplotlib.colors import Normalize, to_hex
from matplotlib.cm import ScalarMappable

import scifig_common as C

KIND_COLORS = {
    "protein": ("#bdd7e7", "#2b5d8c"),
    "gene": ("#c7e9c0", "#238b45"),
    "compound": ("#fdd0a2", "#a6561f"),
    "process": ("#e8e8e8", "#555555"),
    "cell": ("#d9d0f0", "#5b4a9e"),
    "tissue": ("#f3d1e3", "#8c3b68"),
    "condition": ("#fff2b2", "#8a7a00"),
    "other": ("#ffffff", "#333333"),
}
ARROW_STYLE = {"activates": "-|>", "inhibits": "-[", "induces": "-|>",
               "represses": "-[", "translocates": "-|>", "binds": "-",
               "converts": "-|>", "secreted": "-|>", "arrow": "-|>",
               "line": "-", "associates": "-"}


class Fig:
    """Bookkeeping for one figure: marks, derived values, texts, issues."""

    def __init__(self, spec, style):
        self.spec = spec
        self.style = style
        self.palette = list(style.get("palette", {}).get("colors", ["#0072B2"]))
        self.marks = []
        self.derived = []
        self.texts = []
        self.issues = []
        self.sources = {}
        self.fig = None
        self.handles = []      # (artist, label) collected for a shared legend
        self.axes_info = {}
        self.glyph_warnings = []

    def text(self, gid, s, kind, panel):
        self.texts.append({"gid": gid, "text": s, "kind": kind, "panel": panel})

    def mark(self, **kw):
        self.marks.append(kw)

    def color(self, j):
        return self.palette[j % len(self.palette)]

    def series_label(self, panel, s):
        ren = panel.get("series_labels") or {}
        return str(ren.get(s, s))

    def x_label(self, panel, x):
        ren = panel.get("x_labels") or {}
        return str(ren.get(str(x), x))

    def issue(self, level, check, panel, message):
        self.issues.append({"level": level, "check": check,
                            "panel": panel, "message": message})


# ------------------------------------------------------------------ data
def resolve_path(path, ctx):
    cands = [path]
    if ctx.get("spec_dir"):
        cands.append(os.path.join(ctx["spec_dir"], path))
    for extra in ctx.get("search_dirs", []):
        cands.append(os.path.join(extra, path))
        cands.append(os.path.join(extra, os.path.basename(path)))
    for c in cands:
        if os.path.isfile(c):
            return os.path.abspath(c)
    raise C.ScifigError("data file not found: %s (looked in %s)"
                        % (path, "; ".join(cands)))


def _passes(row, flt):
    col = flt.get("column") or flt.get("col")
    if col is None:
        raise C.ScifigError("filter needs 'column' plus equals/in/not_in")
    val = row.get(col)
    if val is None:
        val = row.get(str(col))
    sval = "" if val is None else str(val).strip()
    if "equals" in flt:
        return sval == str(flt["equals"]).strip()
    if "in" in flt:
        return sval in [str(v).strip() for v in flt["in"]]
    if "not_in" in flt:
        return sval not in [str(v).strip() for v in flt["not_in"]]
    raise C.ScifigError("filter needs 'equals', 'in' or 'not_in'")


def load_panel_source(panel, ctx):
    """Load the raw rows a panel reads; returns dict(file, sheet, header_row, rows, columns)."""
    d = panel.get("data") or {}
    inline = d.get("inline")
    if inline is not None:
        if not isinstance(inline, list) or not all(isinstance(r, dict) for r in inline):
            raise C.ScifigError("panel %s: data.inline must be a list of objects" % panel.get("id"))
        rows, columns = [], []
        for i, r in enumerate(inline):
            rec = dict(r)
            rec["_row"] = str(r.get("_row", "inline[%d]" % (i + 1)))
            rows.append(rec)
            for k in r:
                if k not in columns:
                    columns.append(k)
        ctx["sources_holder"].sources[panel.get("id")] = {"inline": True, "rows": rows}
        return {"file": None, "inline": True, "sheet": None, "header_row": None,
                "rows": rows, "columns": columns, "notes": []}
    if not d.get("file"):
        raise C.ScifigError("panel %s: data.file is missing (or use data.inline)"
                           % panel.get("id"))
    path = resolve_path(d["file"], ctx)
    header_row = int(d.get("header_row", 0))
    sheet = d.get("sheet")
    if isinstance(sheet, str) and sheet.isdigit():
        sheet = int(sheet)
    table = C.load_table(path, sheet, header_row)
    rows = table["rows"]
    dropped = {"filter": 0, "row_range": 0}
    if d.get("filter"):
        kept = [r for r in rows if _passes(r, d["filter"])]
        dropped["filter"] = len(rows) - len(kept)
        rows = kept
    if d.get("row_range"):
        a, b = d["row_range"]
        kept = [r for r in rows if a <= r["_row"] <= b]
        dropped["row_range"] = len(rows) - len(kept)
        rows = kept
    ctx["sources_holder"].sources[path] = {
        "file": os.path.basename(path), "path": path,
        "sha256": C.sha256_file(path), "sheet": table["sheet"],
        "header_row": header_row, "n_rows_total": len(table["rows"]),
        "n_rows_used": len(rows), "columns": table["columns"],
        "notes": table["notes"], "rows_dropped": dropped}
    return {"file": path, "inline": False, "sheet": table["sheet"],
            "header_row": header_row, "rows": rows,
            "columns": table["columns"], "notes": table["notes"]}


def _col(src, name):
    return C.find_column(src["columns"], name)


def _error(row, panel, src, m, cols):
    """Read error columns for one record; fills cols with the columns used."""
    lo = hi = None
    e = m.get("error")
    if e is not None:
        if isinstance(e, (int, float)) and not isinstance(e, bool):
            lo = hi = float(e)
        else:
            col = _col(src, e)
            cols["error"] = col
            v, flag = C.to_num(C.cell(row, col))
            if flag in ("ok", "censored"):
                lo = hi = v
    if m.get("error_low") is not None:
        col = _col(src, m["error_low"])
        cols["error_low"] = col
        v, flag = C.to_num(C.cell(row, col))
        lo = v if flag in ("ok", "censored") else None
    if m.get("error_high") is not None:
        col = _col(src, m["error_high"])
        cols["error_high"] = col
        v, flag = C.to_num(C.cell(row, col))
        hi = v if flag in ("ok", "censored") else None
    return lo, hi


def _extra(row, src, spec):
    """Read an optional size/color helper column."""
    if not spec or not spec.get("column"):
        return None
    v, flag = C.to_num(C.cell(row, _col(src, spec["column"])))
    return v if flag in ("ok", "censored") else None


def to_long(panel, src, ctx):
    """Normalise wide / long / inline tables to long-format records."""
    pid = panel["id"]
    m = panel.get("mapping") or {}
    rows = src["rows"]
    recs = []
    fmt = (panel.get("data") or {}).get("format")
    series_cols = m.get("series_columns")
    if fmt == "wide" or (fmt is None and series_cols):
        if not m.get("x"):
            raise C.ScifigError("panel %s: wide data needs mapping.x (category column)" % pid)
        xcol = _col(src, m["x"])
        if not series_cols:
            series_cols = {c: {"y": c} for c in src["columns"]
                          if c != xcol and not str(c).startswith("_")}
        if isinstance(series_cols, list):
            series_cols = {c: {"y": c} for c in series_cols}
        for r in rows:
            x = C.cell_str(r, xcol)
            for label, sc in series_cols.items():
                sc = sc if isinstance(sc, dict) else {"y": sc}
                ycol = _col(src, sc["y"])
                cols = {"x": xcol, "y": ycol}
                lo, hi = _error(r, panel, src, sc, cols)
                ncol = _col(src, sc["n"]) if sc.get("n") else None
                raw = C.cell(r, ycol)
                val, flag = C.to_num(raw)
                recs.append({
                    "panel": pid, "series": label, "x": x, "value": val, "flag": flag,
                    "raw_value": raw, "err_lo": lo, "err_hi": hi,
                    "error_type": sc.get("error_type") or m.get("error_type") or "sd",
                    "n": C.cell_str(r, ncol) if ncol else None,
                    "size_value": _extra(r, src, m.get("size")),
                    "color_value": _extra(r, src, m.get("color")),
                    "source": {"file": src["file"], "row": r["_row"], "inline": src["inline"],
                               "columns": cols, "n_column": ncol,
                               "quote": r.get("_quote")}})
    else:
        if not m.get("y"):
            raise C.ScifigError("panel %s: mapping.y (value column) is required" % pid)
        ycol = _col(src, m["y"])
        xcol = _col(src, m["x"]) if m.get("x") else None
        scol = _col(src, m["series"]) if m.get("series") else None
        ncol = _col(src, m["n"]) if m.get("n") else None
        for r in rows:
            raw = C.cell(r, ycol)
            val, flag = C.to_num(raw)
            cols = {"x": xcol, "y": ycol, "series": scol}
            lo, hi = _error(r, panel, src, m, cols)
            recs.append({
                "panel": pid,
                "series": C.cell_str(r, scol) if scol else (panel.get("series_name") or "data"),
                "x": C.cell_str(r, xcol) if xcol else None,
                "value": val, "flag": flag, "raw_value": raw,
                "err_lo": lo, "err_hi": hi,
                "error_type": m.get("error_type") or "sd",
                "n": C.cell_str(r, ncol) if ncol else None,
                "size_value": _extra(r, src, m.get("size")),
                "color_value": _extra(r, src, m.get("color")),
                "source": {"file": src["file"], "row": r["_row"], "inline": src["inline"],
                           "columns": cols, "n_column": ncol,
                           "quote": r.get("_quote")}})
    kept = []
    for r in recs:
        if r["flag"] in ("ok", "censored"):
            kept.append(r)
            wants_err = any(m.get(k) is not None for k in ("error", "error_low", "error_high"))
            if wants_err and r["err_lo"] is None and r["err_hi"] is None:
                ctx.issue("warn", "error_values", pid,
                          "row %s: value %r is drawn without an error bar because the error "
                          "column is empty or not numeric" % (r["source"]["row"], r["raw_value"]))
            if r["flag"] == "censored":
                ctx.issue("warn", "censored_values", pid,
                          "row %s: value %r is a detection limit; drawn at the limit"
                          % (r["source"]["row"], r["raw_value"]))
        else:
            ctx.issue("error", "numeric_values", pid,
                      "row %s: value %r is %s; row skipped"
                      % (r["source"]["row"], r["raw_value"],
                         "missing" if r["flag"] == "empty" else "not numeric"))
    return kept


def _ordered(recs, key, order, panel, fig):
    seen = []
    for r in recs:
        if r[key] not in seen:
            seen.append(r[key])
    if not order:
        return seen
    want = [o for o in order if o in seen]
    for o in order:
        if o not in seen:
            fig.issue("warn", "order", panel["id"],
                      "%s value %r in 'order' has no data" % (key, o))
    return want + [v for v in seen if v not in want]


def _fmt(v, panel):
    f = (panel.get("axes") or {}).get("value_format")
    if f:
        try:
            return f % v
        except (TypeError, ValueError):
            pass
    return C.format_float(v)


def _error_bar(ax, fig, x, val, lo, hi, horizontal, gid, cap_w=None):
    """Draw one error bar (line plus caps) with gids for later verification.

    cap_w is the cap half-width in x data units; when omitted it is derived
    from the current x range so caps stay short on any axis.
    """
    ec = fig.style["lines"]["error_color"]
    lw = fig.style["lines"]["error_lw"]
    if cap_w is None:
        x0, x1 = ax.get_xlim()
        span = abs(x1 - x0) or 1.0
        cap_w = span * float(fig.style["lines"].get("cap_range_frac", 0.012))
    if horizontal:
        y0, y1 = ax.get_ylim()
        cap_h = (abs(y1 - y0) or 1.0) * float(fig.style["lines"].get("cap_range_frac", 0.012))
        ax.hlines(val, val - lo, val + hi, color=ec, lw=lw, gid=gid)
        ax.vlines([val - lo, val + hi], val - cap_h, val + cap_h, color=ec, lw=lw, gid=gid + "-cap")
    else:
        ax.vlines(x, val - lo, val + hi, color=ec, lw=lw, gid=gid)
        ax.hlines([val - lo, val + hi], x - cap_w, x + cap_w, color=ec, lw=lw, gid=gid + "-cap")


def _pair(lo, hi):
    if lo is None and hi is None:
        return None, None
    lo = lo if lo is not None else hi
    hi = hi if hi is not None else lo
    return float(lo), float(hi)


def _register_errorbar(fig, pid, gid, s, r, val, lo, hi, base):
    fig.mark(gid=gid, panel=pid, kind="errorbar", series=s,
             series_label=fig.series_label(_panel_of(fig, pid), s), x_label=r["x"],
             value=val, err_lo=lo, err_hi=hi, base=base,
             error_type=r["error_type"], source=r["source"])


def _panel_of(fig, pid):
    return fig.axes_info[pid]["panel"]


# ------------------------------------------------------------------ panels
def draw_bars(ax, panel, recs, fig, horizontal=False):
    pid = panel["id"]
    m = panel.get("mapping") or {}
    order = panel.get("order") or {}
    cats = _ordered(recs, "x", order.get("x"), panel, fig)
    sers = _ordered(recs, "series", order.get("series"), panel, fig)
    k = len(sers)
    stacked = bool(m.get("stack"))
    group_w = float(m.get("group_width", 0.8))
    bw = group_w / k
    bar_w = bw * float(m.get("bar_width", 0.9))
    caps = [0.0] * len(cats) if stacked else None
    lookup, dups = {}, []
    for r in recs:
        key = (r["x"], r["series"])
        if key in lookup:
            dups.append(key)
        lookup[key] = r
    for key in dups:
        fig.issue("error", "duplicate_rows", pid,
                  "x=%r series=%r appears in more than one row; filter the rows or "
                  "aggregate them in the source data" % key)
    bw_geom = group_w if stacked else bw
    for j, s in enumerate(sers):
        col = fig.color(j)
        for i, c in enumerate(cats):
            r = lookup.get((c, s))
            if r is None:
                fig.issue("warn", "missing_cells", pid,
                          "no data for x=%r series=%r; nothing drawn" % (c, s))
                continue
            val = r["value"]
            base = caps[i] if stacked else 0.0
            pos = i if (stacked or k == 1) else i + (j - (k - 1) / 2.0) * bw
            gid = "mk-%s-%d-%d" % (pid, j, i)
            kw = dict(color=col, edgecolor=fig.style["axes"]["bar_edgecolor"],
                      linewidth=fig.style["axes"]["bar_edge_lw"], gid=gid)
            if horizontal:
                ax.barh(pos, val, height=bar_w, left=base, **kw)
            else:
                ax.bar(pos, val, width=bar_w, bottom=base, **kw)
            if stacked:
                caps[i] = base + val
            lo, hi = _pair(r["err_lo"], r["err_hi"])
            if lo is not None:
                _error_bar(ax, fig, pos, base + val, lo, hi, horizontal, "eb-%s-%d-%d" % (pid, j, i),
                           cap_w=bar_w * float(fig.style["lines"].get("cap_frac", 0.25)))
                _register_errorbar(fig, pid, "eb-%s-%d-%d" % (pid, j, i), s, r, val, lo, hi, base)
            fig.mark(gid=gid, panel=pid, kind="bar", series=s,
                     series_label=fig.series_label(panel, s), x_label=c,
                     x_label_display=fig.x_label(panel, c), value=val, base=base,
                     raw_value=r["raw_value"], flag=r["flag"], position=pos,
                     stacked=stacked, horizontal=horizontal, n=r["n"], source=r["source"])
            if m.get("value_labels"):
                va, top = "bottom", base + val + (hi or 0.0)
                if val < 0:
                    va, top = "top", base + val - (lo or 0.0)
                vgid = "vl-%s-%d-%d" % (pid, j, i)
                if horizontal:
                    ax.text(top, pos, _fmt(val, panel), ha="left" if val >= 0 else "right",
                            va="center", fontsize=fig.style["text"]["value_size"],
                            color=fig.style["text"]["value_color"], gid=vgid)
                else:
                    ax.text(pos, top, _fmt(val, panel), ha="center", va=va,
                            fontsize=fig.style["text"]["value_size"],
                            color=fig.style["text"]["value_color"], gid=vgid)
                fig.text(vgid, _fmt(val, panel), "value_label", pid)
    labels = [fig.x_label(panel, c) for c in cats]
    if horizontal:
        ax.set_yticks(range(len(cats)))
        ax.set_yticklabels(labels)
        ax.set_ylim(len(cats) - 0.5, -0.5)
    else:
        ax.set_xticks(range(len(cats)))
        ax.set_xticklabels(labels)
        ax.set_xlim(-0.5, len(cats) - 0.5)
    if k > 1:
        fig.handles.extend([(Patch(facecolor=fig.color(j), edgecolor=fig.style["axes"]["bar_edgecolor"],
                                   linewidth=fig.style["axes"]["bar_edge_lw"]),
                             fig.series_label(panel, s)) for j, s in enumerate(sers)])
    return {"categories": cats, "category_labels": labels, "series": sers, "bar_width": bw_geom,
            "stacked": stacked, "horizontal": horizontal, "recs": recs}


def draw_line(ax, panel, recs, fig, kind="line"):
    pid = panel["id"]
    m = panel.get("mapping") or {}
    order = panel.get("order") or {}
    sers = _ordered(recs, "series", order.get("series"), panel, fig)
    numeric_x = bool(recs) and all(C.is_number(r["x"]) for r in recs)
    cats = None if numeric_x else _ordered(recs, "x", order.get("x"), panel, fig)
    band = m.get("error_style") == "band"
    for j, s in enumerate(sers):
        col = fig.color(j)
        rs = [r for r in recs if r["series"] == s]
        if numeric_x:
            rs.sort(key=lambda r: C.to_num(r["x"])[0])
            xs = [C.to_num(r["x"])[0] for r in rs]
        else:
            rs.sort(key=lambda r: cats.index(r["x"]))
            xs = [float(cats.index(r["x"])) for r in rs]
        ys = [r["value"] for r in rs]
        use_band = band and all(r["err_lo"] is not None or r["err_hi"] is not None for r in rs)
        if use_band:
            lo = [r["value"] - (r["err_lo"] if r["err_lo"] is not None else r["err_hi"]) for r in rs]
            hi = [r["value"] + (r["err_hi"] if r["err_hi"] is not None else r["err_lo"]) for r in rs]
            bgid = "bd-%s-%d" % (pid, j)
            ax.fill_between(xs, lo, hi, color=col, alpha=fig.style["lines"]["band_alpha"],
                            lw=0, gid=bgid, zorder=1)
            fig.mark(gid=bgid, panel=pid, kind="band", series=s,
                     series_label=fig.series_label(panel, s),
                     points=[{"x": r["x"], "low": l, "high": h, "source": r["source"]}
                             for r, l, h in zip(rs, lo, hi)],
                     error_type=rs[0]["error_type"])
        elif band:
            fig.issue("warn", "band_incomplete", pid,
                      "series %r: an error band needs an error value on every point; "
                      "error bars are drawn instead" % s)
        if kind == "line":
            lgid = "ln-%s-%d" % (pid, j)
            ax.plot(xs, ys, color=col, lw=fig.style["lines"]["lw"], ls=fig.style["lines"]["ls"],
                    gid=lgid, zorder=2)
            fig.mark(gid=lgid, panel=pid, kind="line", series=s,
                     series_label=fig.series_label(panel, s),
                     points=[{"x": r["x"], "value": r["value"], "source": r["source"]} for r in rs])
        for i, r in enumerate(rs):
            gid = "mk-%s-%d-%d" % (pid, j, i)
            ms = fig.style["lines"]["markersize"]
            if r.get("size_value") is not None:
                ms = r["size_value"]
            ax.plot([xs[i]], [ys[i]], marker=fig.style["lines"]["marker"], markersize=ms,
                    color=col, linestyle="none", gid=gid, zorder=3)
            lo, hi = _pair(r["err_lo"], r["err_hi"])
            if lo is not None and not use_band:
                egid = "eb-%s-%d-%d" % (pid, j, i)
                _error_bar(ax, fig, xs[i], ys[i], lo, hi, False, egid)
                _register_errorbar(fig, pid, egid, s, r, ys[i], lo, hi, 0.0)
            fig.mark(gid=gid, panel=pid, kind="point", series=s,
                     series_label=fig.series_label(panel, s), x_label=r["x"], value=ys[i],
                     raw_value=r["raw_value"], flag=r["flag"], n=r["n"], source=r["source"],
                     x_numeric=xs[i] if numeric_x else None)
        if kind == "line":
            fig.handles.append((Line2D([], [], color=col, lw=fig.style["lines"]["legend_lw"],
                                       marker=fig.style["lines"]["marker"],
                                       markersize=fig.style["lines"]["markersize"]),
                                fig.series_label(panel, s)))
        else:
            fig.handles.append((Line2D([], [], color=col, linestyle="none",
                                       marker=fig.style["lines"]["marker"],
                                       markersize=fig.style["lines"]["markersize"]),
                                fig.series_label(panel, s)))
    if not numeric_x:
        ax.set_xticks(range(len(cats)))
        ax.set_xticklabels([fig.x_label(panel, c) for c in cats])
        ax.set_xlim(-0.5, len(cats) - 0.5)
    return {"categories": cats, "category_labels": [fig.x_label(panel, c) for c in cats] if cats else None,
            "series": sers, "numeric_x": numeric_x, "recs": recs}


def draw_scatter(ax, panel, recs, fig):
    pid = panel["id"]
    m = panel.get("mapping") or {}
    order = panel.get("order") or {}
    sers = _ordered(recs, "series", order.get("series"), panel, fig)
    sizer = m.get("size") or {}
    sizes = [r["size_value"] for r in recs if r.get("size_value") is not None]
    smin = min(sizes) if sizes else None
    srange = (max(sizes) - min(sizes)) if len(sizes) > 1 else 0.0
    colorer = m.get("color") or {}
    cvals = [r["color_value"] for r in recs if r.get("color_value") is not None]
    norm = None
    if colorer.get("column") and cvals:
        norm = Normalize(vmin=colorer.get("vmin", min(cvals)), vmax=colorer.get("vmax", max(cvals)))
        if colorer.get("symmetric"):
            a = max(abs(norm.vmin), abs(norm.vmax))
            norm = Normalize(vmin=-a, vmax=a)
    cmap = plt.get_cmap(colorer.get("cmap") or fig.style["palette"]["sequential"])
    for j, s in enumerate(sers):
        col = fig.color(j)
        rs = [r for r in recs if r["series"] == s]
        rs.sort(key=lambda r: C.to_num(r["x"])[0])
        for i, r in enumerate(rs):
            gid = "mk-%s-%d-%d" % (pid, j, i)
            ms = fig.style["lines"]["markersize"]
            if sizer.get("column") and r.get("size_value") is not None:
                frac = ((r["size_value"] - smin) / srange) if srange else 0.5
                ms = sizer.get("min_size", 2) + (sizer.get("max_size", 12) - sizer.get("min_size", 2)) * frac
            fc = col
            if norm is not None and r.get("color_value") is not None:
                fc = cmap(norm(r["color_value"]))
            x = C.to_num(r["x"])[0]
            ax.plot([x], [r["value"]], marker="o", markersize=ms, linestyle="none",
                    color=fc, gid=gid, zorder=3)
            lo, hi = _pair(r["err_lo"], r["err_hi"])
            if lo is not None:
                egid = "eb-%s-%d-%d" % (pid, j, i)
                _error_bar(ax, fig, x, r["value"], lo, hi, False, egid)
                _register_errorbar(fig, pid, egid, s, r, r["value"], lo, hi, 0.0)
            fig.mark(gid=gid, panel=pid, kind="point", series=s,
                     series_label=fig.series_label(panel, s), x_label=r["x"], value=r["value"],
                     raw_value=r["raw_value"], flag=r["flag"], n=r["n"], source=r["source"],
                     size_value=r.get("size_value"), color_value=r.get("color_value"),
                     color=to_hex(fc) if norm is not None else None, x_numeric=x)
        if not (sizer.get("column") and not sers[1:]) or len(sers) > 1:
            fig.handles.append((Line2D([], [], color=col, linestyle="none",
                                       marker=fig.style["lines"]["marker"],
                                       markersize=fig.style["lines"]["markersize"]),
                                fig.series_label(panel, s)))
    if m.get("trendline"):
        xs = np.array([C.to_num(r["x"])[0] for r in recs], dtype=float)
        ys = np.array([r["value"] for r in recs], dtype=float)
        ok = np.isfinite(xs) & np.isfinite(ys)
        if ok.sum() >= 2:
            b, a = np.polyfit(xs[ok], ys[ok], 1)
            x0, x1 = float(xs[ok].min()), float(xs[ok].max())
            tg = "trend-%s" % pid
            ax.plot([x0, x1], [a + b * x0, a + b * x1], color=fig.style["lines"]["trend_color"],
                    lw=fig.style["lines"]["trend_lw"], ls=fig.style["lines"]["trend_ls"],
                    gid=tg, zorder=2)
            fig.derived.append({"gid": tg, "panel": pid, "kind": "ols_trendline",
                                "slope": float(b), "intercept": float(a), "n": int(ok.sum()),
                                "note": "least-squares line computed by this skill "
                                        "(numpy.polyfit); it is not a value from the source"})
    if norm is not None:
        sm = ScalarMappable(norm=norm, cmap=cmap)
        cb = fig.fig.colorbar(sm, ax=ax, fraction=0.046, pad=0.03)
        cb.set_label(colorer.get("label") or colorer["column"],
                     fontsize=fig.style["axes"]["label_size"])
        cb.ax.tick_params(labelsize=fig.style["axes"]["tick_size"],
                          width=fig.style["axes"]["tick_lw"])
        cb.outline.set_linewidth(fig.style["axes"]["lw"])
    return {"categories": None, "series": sers, "numeric_x": True, "recs": recs}


def draw_box(ax, panel, recs, fig):
    pid = panel["id"]
    m = panel.get("mapping") or {}
    order = panel.get("order") or {}
    cats = _ordered(recs, "x", order.get("x"), panel, fig)
    sers = _ordered(recs, "series", order.get("series"), panel, fig)
    k = len(sers)
    bw = 0.8 / k
    whis = float(m.get("whis", 1.5))
    sb = fig.style["box"]
    for j, s in enumerate(sers):
        col = fig.color(j)
        data, positions, idx = [], [], []
        for i, c in enumerate(cats):
            vals = [r["value"] for r in recs if r["x"] == c and r["series"] == s]
            if not vals:
                fig.issue("warn", "missing_cells", pid,
                          "no data for x=%r series=%r; nothing drawn" % (c, s))
                continue
            data.append(vals)
            positions.append(i if k == 1 else i + (j - (k - 1) / 2.0) * bw)
            idx.append(i)
        if not data:
            continue
        bp = ax.boxplot(data, positions=positions, widths=bw * 0.7, whis=whis,
                        patch_artist=True, showfliers=bool(m.get("fliers", True)),
                        medianprops=dict(color=sb["median_color"], lw=sb["median_lw"]),
                        boxprops=dict(facecolor=col, edgecolor=sb["edge_color"], lw=sb["edge_lw"]),
                        whiskerprops=dict(color=sb["edge_color"], lw=sb["edge_lw"]),
                        capprops=dict(color=sb["edge_color"], lw=sb["edge_lw"]),
                        flierprops=dict(marker=sb["flier_marker"],
                                        markersize=fig.style["lines"]["markersize"],
                                        markerfacecolor=col, markeredgecolor=sb["edge_color"]))
        for n_, i in enumerate(idx):
            srcs = [r["source"] for r in recs if r["x"] == cats[i] and r["series"] == s]
            q1, q2, q3 = np.percentile(data[n_], [25, 50, 75])
            iqr = q3 - q1
            stats = {"q1": float(q1), "median": float(q2), "q3": float(q3),
                     "whislo": float(min(v for v in data[n_] if v >= q1 - whis * iqr)),
                     "whishi": float(max(v for v in data[n_] if v <= q3 + whis * iqr)),
                     "n": len(data[n_])}
            note = ("quartiles (numpy linear interpolation) and whiskers (%g x IQR) are "
                    "computed from the source replicates by this skill, not copied "
                    "from the source" % whis)
            ids = {"box": "bx", "median": "md"}
            bp["boxes"][n_].set_gid("bx-%s-%d-%d" % (pid, j, n_))
            fig.mark(gid="bx-%s-%d-%d" % (pid, j, n_), panel=pid, kind="box", series=s,
                     series_label=fig.series_label(panel, s), x_label=cats[i],
                     position=positions[n_], width=bw * 0.7, stats=stats, sources=srcs, note=note)
            bp["medians"][n_].set_gid("md-%s-%d-%d" % (pid, j, n_))
            fig.mark(gid="md-%s-%d-%d" % (pid, j, n_), panel=pid, kind="median", series=s,
                     series_label=fig.series_label(panel, s), x_label=cats[i],
                     value=stats["median"], stats=stats, sources=srcs, note=note)
            for w_ in range(2):
                ln = bp["whiskers"][n_ * 2 + w_]
                ln.set_gid("wh-%s-%d-%d-%d" % (pid, j, n_, w_))
                fig.mark(gid="wh-%s-%d-%d-%d" % (pid, j, n_, w_), panel=pid, kind="whisker",
                         series=s, series_label=fig.series_label(panel, s), x_label=cats[i],
                         value=stats["whislo"] if w_ == 0 else stats["whishi"],
                         stats=stats, sources=srcs, note=note)
            fl = bp["fliers"][n_]
            fl.set_gid("fl-%s-%d-%d" % (pid, j, n_))
            outs = [float(v) for v in data[n_] if v < stats["whislo"] or v > stats["whishi"]]
            fig.mark(gid="fl-%s-%d-%d" % (pid, j, n_), panel=pid, kind="fliers", series=s,
                     series_label=fig.series_label(panel, s), x_label=cats[i],
                     outliers=outs, stats=stats, sources=srcs, note=note)
        if k > 1:
            fig.handles.append((Line2D([], [], color=sb["edge_color"], marker="s",
                                       linestyle="none", markerfacecolor=col,
                                       markersize=fig.style["lines"]["legend_marker"]),
                                fig.series_label(panel, s)))
    ax.set_xticks(range(len(cats)))
    ax.set_xticklabels([fig.x_label(panel, c) for c in cats])
    ax.set_xlim(-0.5, len(cats) - 0.5)
    return {"categories": cats, "category_labels": [fig.x_label(panel, c) for c in cats], "series": sers, "recs": recs}


def _luminance(hexcolor):
    h = hexcolor.lstrip("#")
    r, g, b = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def draw_heatmap(ax, panel, src, fig):
    pid = panel["id"]
    d = panel.get("data") or {}
    m = panel.get("mapping") or {}
    if d.get("matrix"):
        mat = d["matrix"]
        rlabels = [str(x) for x in mat.get("rows", [])]
        clabels = [str(x) for x in mat.get("columns", [])]
        vals = [[v for v in row] for row in mat.get("values", [])]
        if len(vals) != len(rlabels) or any(len(r) != len(clabels) for r in vals):
            raise C.ScifigError("panel %s: matrix.values must have one row per 'rows' entry "
                                "and one value per 'columns' entry" % pid)
        row_ref = lambda ri: {"file": None, "row": "matrix row %d" % ri, "inline": True, "columns": None}
        source_rows = None
    else:
        if not src:
            raise C.ScifigError("panel %s: heatmap needs data.matrix or data.file" % pid)
        cols = src["columns"]
        rowcol = _col(src, m.get("row", cols[0]))
        use = m.get("columns") or [c for c in cols if c != rowcol and not str(c).startswith("_")]
        clabels = [_col(src, c) for c in use]
        rlabels = [C.cell_str(r, rowcol) for r in src["rows"]]
        vals = [[C.cell(r, c) for c in clabels] for r in src["rows"]]
        source_rows = src["rows"]
        row_ref = lambda ri: {"file": src["file"], "row": source_rows[ri]["_row"], "inline": False,
                              "columns": {"row": rowcol, "value": None}}
    cmap = plt.get_cmap(m.get("cmap") or fig.style["heatmap"]["cmap"])
    nums = [[C.to_num(v)[0] for v in row] for row in vals]
    flat = [v for row in nums for v in row if v is not None]
    if not flat:
        raise C.ScifigError("panel %s: heatmap has no numeric cells" % pid)
    vmin = m.get("vmin", min(flat))
    vmax = m.get("vmax", max(flat))
    if m.get("symmetric") and vmin < 0 < vmax:
        a = max(abs(vmin), abs(vmax))
        vmin, vmax = -a, a
    norm = Normalize(vmin=vmin, vmax=vmax)
    hs = fig.style["heatmap"]
    for ri, row in enumerate(vals):
        for ci, v in enumerate(row):
            num, flag = C.to_num(v)
            gid = "hv-%s-%d-%d" % (pid, ri, ci)
            ref = row_ref(ri)
            if ref["columns"] is not None:
                ref["columns"] = dict(ref["columns"], value=clabels[ci])
            if flag not in ("ok", "censored"):
                ax.add_patch(Rectangle((ci, ri), 1, 1, facecolor=hs["na_color"],
                                       edgecolor=hs["edge_color"], lw=hs["edge_lw"], gid=gid))
                fig.issue("warn", "missing_cells", pid,
                          "cell %r x %r value %r is not numeric; drawn as NA" % (
                              rlabels[ri], clabels[ci], v))
                fig.mark(gid=gid, panel=pid, kind="heatcell_na", x_label=rlabels[ri],
                         column=clabels[ci], raw_value=v, flag=flag, source=ref)
                continue
            face = to_hex(cmap(norm(num)))
            ax.add_patch(Rectangle((ci, ri), 1, 1, facecolor=face, edgecolor=hs["edge_color"],
                                   lw=hs["edge_lw"], gid=gid))
            if m.get("annotate", True):
                tgid = "ht-%s-%d-%d" % (pid, ri, ci)
                ax.text(ci + 0.5, ri + 0.5, _fmt(num, panel), ha="center", va="center",
                        fontsize=fig.style["text"]["value_size"],
                        color="#000000" if _luminance(face) > 0.5 else "#ffffff", gid=tgid)
                fig.text(tgid, _fmt(num, panel), "cell_label", pid)
            fig.mark(gid=gid, panel=pid, kind="heatcell", x_label=rlabels[ri],
                     column=clabels[ci], value=num, raw_value=v, flag=flag, color=face,
                     vmin=float(norm.vmin), vmax=float(norm.vmax), cmap=cmap.name, source=ref)
    ax.set_xlim(0, len(clabels))
    ax.set_ylim(len(rlabels), 0)
    ax.set_xticks([c + 0.5 for c in range(len(clabels))])
    ax.set_xticklabels([str((panel.get("column_labels") or {}).get(c, c)) for c in clabels])
    ax.set_yticks([r + 0.5 for r in range(len(rlabels))])
    ax.set_yticklabels([fig.x_label(panel, r) for r in rlabels])
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)
    sm = ScalarMappable(norm=norm, cmap=cmap)
    cb = fig.fig.colorbar(sm, ax=ax, fraction=0.046, pad=0.03)
    clabel = (panel.get("axes") or {}).get("clabel") or ""
    cb.set_label(clabel, fontsize=fig.style["axes"]["label_size"])
    if clabel:
        fig.text(None, clabel, "colorbar_label", pid)
    cb.ax.tick_params(labelsize=fig.style["axes"]["tick_size"], width=fig.style["axes"]["tick_lw"])
    cb.outline.set_linewidth(fig.style["axes"]["lw"])
    return {"categories": rlabels, "series": None, "numeric_x": False, "recs": []}


def draw_stats(ax, panel, info, fig):
    pid = panel["id"]
    stats = panel.get("stats") or []
    cats = info.get("categories") or []
    sers = info.get("series") or []
    bw = info.get("bar_width") or 0.8
    if stats and info.get("type") not in ("bar", "line", "dot", "box"):
        fig.issue("warn", "stats_position", pid, "stats brackets are only placed on categorical axes")
        return
    lo, hi = ax.get_ylim()
    h = (hi - lo) * 0.018
    for k, s in enumerate(stats):
        if "x" not in s or len(s["x"]) != 2:
            fig.issue("error", "stats_position", pid, "stats %d needs exactly two x values" % k)
            continue
        xs = []
        for x in s["x"]:
            if x not in cats:
                fig.issue("error", "stats_position", pid, "stats %d refers to unknown x=%r" % (k, x))
                xs = None
                break
            off = 0.0
            if s.get("series") in sers and len(sers) > 1 and not info.get("stacked"):
                off = (sers.index(s["series"]) - (len(sers) - 1) / 2.0) * bw
            xs.append(cats.index(x) + off)
        if xs is None:
            continue
        y = float(s.get("y", hi))
        gid = "st-%s-%d" % (pid, k)
        ax.plot([xs[0], xs[0], xs[1], xs[1]], [y, y + h, y + h, y],
                color=fig.style["lines"]["stats_color"], lw=fig.style["lines"]["stats_lw"],
                gid=gid, clip_on=False, zorder=4)
        txt = str(s.get("text", "*"))
        ax.text((xs[0] + xs[1]) / 2.0, y + h, txt, ha="center", va="bottom",
                fontsize=fig.style["text"]["stats_size"], gid=gid + "-t", clip_on=False)
        fig.text(gid + "-t", txt, "stats_label", pid)
        fig.mark(gid=gid, panel=pid, kind="stats", text=txt, x_from=s["x"][0],
                 x_to=s["x"][1], y=y, source=s.get("source"),
                 note="significance label copied from the source; its statistics are not recomputed")


def draw_annotations(ax, panel, info, fig):
    pid = panel["id"]
    for k, a in enumerate(panel.get("annotations") or []):
        gid = "an-%s-%d" % (pid, k)
        kw = dict(fontsize=fig.style["text"]["value_size"], color=fig.style["text"]["value_color"],
                  gid=gid)
        if a.get("xy"):
            kw["xycoords"] = "data"
        ax.text(a["x"], a["y"], str(a.get("text", "")), ha=a.get("ha", "center"),
                va=a.get("va", "center"), **kw)
        fig.text(gid, str(a.get("text", "")), "annotation", pid)
        fig.mark(gid=gid, panel=pid, kind="annotation", text=str(a.get("text", "")),
                 source=a.get("source"))


def draw_n_labels(ax, panel, info, fig):
    m = panel.get("mapping") or {}
    if not m.get("n"):
        return
    pid = panel["id"]
    cats = info.get("categories")
    sers = info.get("series") or []
    if cats is None:
        xs = sorted({r["x"] for r in info["recs"]}, key=lambda v: C.to_num(v)[0])
    else:
        xs = cats
    nmap = {}
    for r in info["recs"]:
        nmap.setdefault(r["x"], []).append(r["n"])
    off = float(m.get("n_label_offset", -0.3))
    for i, x in enumerate(xs):
        vals = [v for v in nmap.get(x, []) if v]
        if not vals:
            continue
        uniq = []
        for v in vals:
            if v not in uniq:
                uniq.append(v)
        label = "n=" + "/".join(uniq)
        gid = "nl-%s-%d" % (pid, i)
        if info.get("horizontal"):
            ax.text(off * 0.5, i, label, transform=ax.get_yaxis_transform(), ha="right",
                    va="center", fontsize=fig.style["text"]["n_size"], gid=gid)
        elif cats is None:
            ax.text(C.to_num(x)[0], off, label, transform=ax.get_xaxis_transform(),
                    ha="center", va="top", fontsize=fig.style["text"]["n_size"], gid=gid)
        else:
            ax.text(i, off, label, transform=ax.get_xaxis_transform(), ha="center", va="top",
                    fontsize=fig.style["text"]["n_size"], gid=gid)
        fig.text(gid, label, "n_label", pid)


def _auto_layout(panel):
    """Deterministic fallback layout for relationship schematics.

    If any node or compartment lacks its full geometry (x/y/w/h), the whole
    panel is laid out automatically: nodes are placed in declaration order in
    3 columns (a single cascade column when the panel edges form simple chains
    and there are no compartments), grouped into compartment bands; compartments
    without geometry get a band around their nodes. Everything stays inside the
    0-100 coordinate box (y grows downwards). The resulting geometry is written
    back so the resolved spec and the verification step always agree.
    """
    nodes = [dict(nd) for nd in (panel.get("nodes") or [])]
    comps = [dict(cp) for cp in (panel.get("compartments") or [])]
    if not nodes:
        return nodes, comps
    has = lambda d: all(k in d for k in ("x", "y", "w", "h"))
    # drop compartments that neither contain any node nor carry their own geometry
    comps = [cp for cp in comps if any(nd.get("in") == cp["id"] for nd in nodes) or has(cp)]
    if all(has(nd) for nd in nodes) and (not comps or all(has(cp) for cp in comps)):
        return nodes, comps
    NW, NH = 18.0, 8.0
    GX, GY = 4.0, 5.0
    edges = panel.get("edges") or []
    deg_out, deg_in = {}, {}
    for e in edges:
        deg_out[e.get("from")] = deg_out.get(e.get("from"), 0) + 1
        deg_in[e.get("to")] = deg_in.get(e.get("to"), 0) + 1
    chain = not comps and all(deg_out.get(nd["id"], 0) <= 1 and deg_in.get(nd["id"], 0) <= 1
                              for nd in nodes)
    if chain and len(nodes) <= 7:
        COLS = 1
    elif chain and len(nodes) <= 12:
        COLS = 2
    else:
        COLS = 3
    groups = []
    comp_ids = {cp["id"] for cp in comps}
    for cp in comps:
        idxs = [j for j, nd in enumerate(nodes) if nd.get("in") == cp["id"]]
        if idxs:
            groups.append((cp, idxs))
    free = [j for j, nd in enumerate(nodes) if nd.get("in") not in comp_ids]
    if free:
        groups.append((None, free))
    y = 3.0
    for cp, idxs in groups:
        x0 = 7.0 if cp is not None else 4.0
        y0 = y + (6.0 if cp is not None else 0.0)
        x, yc = x0, y0
        for k, j in enumerate(idxs):
            nd = nodes[j]
            nd["x"], nd["y"] = x, yc
            nd["w"], nd["h"] = NW, NH
            x += NW + GX
            if (k + 1) % COLS == 0:
                x, yc = x0, yc + NH + GY
        used_rows = (len(idxs) + COLS - 1) // COLS
        band_h = (y0 - y) + used_rows * NH + (used_rows - 1) * GY + 2.0
        if cp is not None:
            cp["x"], cp["y"] = 3.0, y
            cp["w"], cp["h"] = 94.0, band_h
        y = y + band_h + 4.0
    return nodes, comps


def draw_schematic(ax, panel, fig):
    pid = panel["id"]
    ax.set_xlim(0, 100)
    ax.set_ylim(100, 0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_xticks([])
    ax.set_yticks([])
    ss = fig.style["schematic"]
    ax._scifig_schematic = True
    nodes, comps = _auto_layout(panel)
    if nodes != (panel.get("nodes") or []):
        fig.issue("info", "auto_layout", pid,
                  "node/compartment coordinates were missing; a deterministic grid layout "
                  "was computed (recorded in figure_spec.json) instead of hand placement")
    edges = panel.get("edges") or []
    rects, patches, labels = {}, {}, []
    for i, cp in enumerate(comps):
        gid = "cp-%s-%d" % (pid, i)
        p = FancyBboxPatch((cp["x"], cp["y"]), cp["w"], cp["h"],
                           boxstyle="round,pad=0,rounding_size=2", facecolor=cp.get("color", "#f6f6f6"),
                           edgecolor=cp.get("edge_color", "#777777"), lw=ss["comp_lw"],
                           gid=gid, zorder=1)
        ax.add_patch(p)
        rects[gid] = (cp["x"], cp["y"], cp["w"], cp["h"])
        patches[cp["id"]] = p
        lab = str(cp.get("label") or "")
        if lab:
            ax.text(cp["x"] + 1.5, cp["y"] + 1.0, lab, ha="left", va="top", style="italic",
                    fontsize=fig.style["text"]["comp_size"], color="#444444",
                    gid="cl-%s-%d" % (pid, i), zorder=5)
            fig.text("cl-%s-%d" % (pid, i), lab, "compartment_label", pid)
        fig.mark(gid=gid, panel=pid, kind="compartment", node_id=cp["id"], label=lab,
                 rect=list(rects[gid]), source=cp.get("source"))
    for i, nd in enumerate(nodes):
        gid = "nd-%s-%d" % (pid, i)
        fc, ec = KIND_COLORS.get(nd.get("kind", "other"), KIND_COLORS["other"])
        p = FancyBboxPatch((nd["x"], nd["y"]), nd["w"], nd["h"],
                           boxstyle="round,pad=0,rounding_size=1.5", facecolor=nd.get("color", fc),
                           edgecolor=ec, lw=ss["node_lw"], gid=gid, zorder=3)
        ax.add_patch(p)
        rects[gid] = (nd["x"], nd["y"], nd["w"], nd["h"])
        patches[nd["id"]] = p
        label = str(nd.get("label") or nd["id"])
        t = ax.text(nd["x"] + nd["w"] / 2.0, nd["y"] + nd["h"] / 2.0, label, ha="center",
                    va="center", fontsize=fig.style["text"]["node_size"],
                    style="italic" if nd.get("style") == "italic" else "normal", color="#111111",
                    gid="nl-%s-%d" % (pid, i), zorder=6, linespacing=1.15)
        labels.append((t, nd))
        fig.text("nl-%s-%d" % (pid, i), label, "node_label", pid)
        fig.mark(gid=gid, panel=pid, kind="node", node_id=nd["id"], label=label,
                 rect=list(rects[gid]), entity_kind=nd.get("kind"), in_compartment=nd.get("in"),
                 source=nd.get("source"), style=nd.get("style"))
    for i, ed in enumerate(edges):
        a, b = ed.get("from"), ed.get("to")
        if a not in patches or b not in patches:
            raise C.ScifigError("panel %s: edge %d connects unknown node %r -> %r" % (pid, i, a, b))
        gid = "ed-%s-%d" % (pid, i)
        ra, rb = rects["nd-%s-%d" % (pid, _index(nodes, a))], rects["nd-%s-%d" % (pid, _index(nodes, b))]
        start = tuple(ed["start"]) if ed.get("start") else (ra[0] + ra[2] / 2.0, ra[1] + ra[3] / 2.0)
        end = tuple(ed["end"]) if ed.get("end") else (rb[0] + rb[2] / 2.0, rb[1] + rb[3] / 2.0)
        kind = ed.get("kind", "line")
        if kind not in ARROW_STYLE:
            raise C.ScifigError("unknown relation kind %r for %s -> %s" % (kind, a, b))
        p = FancyArrowPatch(start, end, arrowstyle=ARROW_STYLE.get(kind, "-|>"),
                            mutation_scale=ss["arrow_scale"], lw=ss["edge_lw"],
                            color=ed.get("color", "#222222"),
                            connectionstyle="arc3,rad=%s" % ed.get("rad", 0.0),
                            shrinkA=0, shrinkB=0, patchA=patches[a], patchB=patches[b],
                            gid=gid, zorder=4)
        ax.add_patch(p)
        lab = str(ed.get("label") or "")
        if lab:
            mx = (start[0] + end[0]) / 2.0 + ed.get("label_dx", 0.0)
            my = (start[1] + end[1]) / 2.0 + ed.get("label_dy", -1.5)
            ax.text(mx, my, lab, ha="center", va="center", fontsize=fig.style["text"]["edge_size"],
                    gid="el-%s-%d" % (pid, i), zorder=7,
                    bbox=dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none"))
            fig.text("el-%s-%d" % (pid, i), lab, "edge_label", pid)
        fig.mark(gid=gid, panel=pid, kind="edge", edge_from=a, edge_to=b, label=lab,
                 arrow=kind, source=ed.get("source"))
    fig.axes_info[pid]["node_labels"] = labels
    return {"categories": None, "series": None, "numeric_x": False, "recs": []}


def _index(nodes, node_id):
    for i, n in enumerate(nodes):
        if n["id"] == node_id:
            return i
    raise C.ScifigError("unknown node %r" % node_id)


# ------------------------------------------------------------------ figure
def default_grid(n):
    return {1: [1, 1], 2: [1, 2], 3: [1, 3], 4: [2, 2]}.get(n) or ([2, 3] if n <= 6 else [(n + 2) // 3, 3])


def setup_axes(ax, panel, fig):
    axes = panel.get("axes") or {}
    st = fig.style["axes"]
    for key, setter in (("xlabel", ax.set_xlabel), ("ylabel", ax.set_ylabel)):
        if axes.get(key):
            setter(axes[key], fontsize=st["label_size"])
            fig.text(None, axes[key], key, panel["id"])
    if axes.get("title"):
        ax.set_title(axes["title"], fontsize=st["title_size"], loc="left")
        fig.text(None, axes["title"], "title", panel["id"])
    if axes.get("xlim"):
        ax.set_xlim(axes["xlim"])
    if axes.get("ylim"):
        ax.set_ylim(axes["ylim"])
    for key, setter in (("xscale", ax.set_xscale), ("yscale", ax.set_yscale)):
        if axes.get(key):
            setter(axes[key])
    if axes.get("xticks"):
        ax.set_xticks(axes["xticks"])
    if axes.get("yticks"):
        ax.set_yticks(axes["yticks"])
    if "spine_top" in axes:
        ax.spines["top"].set_visible(bool(axes["spine_top"]))
    if "spine_right" in axes:
        ax.spines["right"].set_visible(bool(axes["spine_right"]))
    rot = axes.get("rot", 0)
    if rot:
        for t in ax.get_xticklabels():
            t.set_rotation(rot)
            t.set_ha("right" if rot > 0 else "left")
    if axes.get("grid"):
        ax.grid(True, axis=axes["grid"], color=st["grid_color"], lw=st["grid_lw"],
                alpha=st["grid_alpha"], zorder=0)
        ax.set_axisbelow(True)


def prepare(spec, style, ctx=None):
    """Pass 1: load data for every panel and collect every string to be drawn."""
    ctx = dict(ctx or {})
    fig = Fig(spec, style)
    ctx["sources_holder"] = fig
    for k, panel in enumerate(spec.get("panels") or []):
        panel["id"] = str(panel.get("id") or ("p%d" % (k + 1)))
        pid = panel["id"]
        ptype = panel.get("type", "bar")
        if ptype not in ("bar", "barh", "line", "dot", "scatter", "box", "heatmap", "schematic"):
            raise C.ScifigError("panel %s: unknown type %r" % (pid, ptype))
        if ptype == "schematic":
            src, recs = None, []
        elif ptype == "heatmap":
            src = None if (panel.get("data") or {}).get("matrix") else load_panel_source(panel, ctx)
            recs = []
        else:
            src = load_panel_source(panel, ctx)
            recs = to_long(panel, src, fig)
        fig.axes_info[pid] = {"panel": panel, "src": src, "recs": recs, "type": ptype}
    return fig


def strings_for(fig):
    out = []
    for pid, inf in fig.axes_info.items():
        panel, recs, t = inf["panel"], inf["recs"], inf["type"]
        axes = panel.get("axes") or {}
        for key in ("xlabel", "ylabel", "title", "clabel"):
            if axes.get(key):
                out.append(str(axes[key]))
        for s in recs:
            if s["x"] is not None and t in ("bar", "barh", "line", "dot", "box"):
                out.append(fig.x_label(panel, s["x"]))
            if t in ("bar", "barh", "line", "dot", "box", "scatter") and len({r["series"] for r in recs}) > 1:
                out.append(fig.series_label(panel, s["series"]))
            if (panel.get("mapping") or {}).get("n") and s["n"]:
                out.append("n=" + str(s["n"]))
        if t == "heatmap":
            src = inf["src"]
            for key in ("rows", "columns"):
                for v in ((panel.get("data") or {}).get("matrix") or {}).get(key, []) or []:
                    out.append(str(v))
            if src:
                out.extend(fig.x_label(panel, C.cell_str(r, _col(src, (panel.get("mapping") or {}).get("row", src["columns"][0])))) for r in src["rows"])
        for nd in panel.get("nodes") or []:
            out.append(str(nd.get("label") or nd["id"]))
        for cp in panel.get("compartments") or []:
            out.append(str(cp.get("label") or ""))
        for ed in panel.get("edges") or []:
            out.append(str(ed.get("label") or ""))
        for s in panel.get("stats") or []:
            out.append(str(s.get("text") or ""))
        for a in panel.get("annotations") or []:
            out.append(str(a.get("text") or ""))
        out.append(str(panel.get("label") or ""))
    for key in ("title", "watermark"):
        if fig.spec.get(key):
            out.append(str(fig.spec[key]))
    return [s for s in out if s]


def draw_all(fig, axs):
    for ax, (pid, inf) in zip(axs, fig.axes_info.items()):
        panel, src, recs, t = inf["panel"], inf["src"], inf["recs"], inf["type"]
        if t in ("bar", "barh"):
            info = draw_bars(ax, panel, recs, fig, horizontal=(t == "barh"))
        elif t == "line":
            info = draw_line(ax, panel, recs, fig, kind="line")
        elif t == "dot":
            info = draw_line(ax, panel, recs, fig, kind="dot")
        elif t == "scatter":
            info = draw_scatter(ax, panel, recs, fig)
        elif t == "box":
            info = draw_box(ax, panel, recs, fig)
        elif t == "heatmap":
            info = draw_heatmap(ax, panel, src, fig)
        else:
            info = draw_schematic(ax, panel, fig)
        setup_axes(ax, panel, fig)
        info["type"] = t
        inf["info"] = info
        if t not in ("heatmap", "schematic"):
            draw_n_labels(ax, panel, info, fig)
            draw_stats(ax, panel, info, fig)
        draw_annotations(ax, panel, info, fig)
        lab = panel.get("label")
        if lab:
            # the bold panel letter shares the title slot so the layout engine
            # reserves space for it (a free-floating text would cover tick labels)
            title = str((panel.get("axes") or {}).get("title") or "")
            text = str(lab) + ("  " + title if title else "")
            ax.set_title(text, fontsize=fig.style["text"]["panel_size"], fontweight="bold", loc="left")
            ax.title.set_gid("pl-%s" % pid)
            fig.text("pl-%s" % pid, text, "panel_label", pid)


def finish_legends(fig):
    shared = (fig.spec.get("legend") or {}).get("shared")
    per = [p for p in (fig.spec["panels"]) if not (p.get("legend") or {}).get("hide")
           and (fig.axes_info[p["id"]]["type"] not in ("heatmap", "schematic"))]
    if shared:
        seen, handles, labels = set(), [], []
        for h, l in fig.handles:
            if l not in seen:
                seen.add(l)
                handles.append(h)
                labels.append(l)
        if handles:
            loc = "outside lower center" if fig.spec.get("title") else "outside upper center"
            fig.fig.legend(handles, labels, loc=loc, ncol=min(len(labels), 5),
                           fontsize=fig.style["text"]["legend_size"], frameon=fig.style["legend"]["frame"],
                           title=fig.spec["legend"].get("title") or None,
                           title_fontsize=fig.style["text"]["legend_size"])
    else:
        for p in per:
            inf = fig.axes_info[p["id"]]
            hs, ls, seen = [], [], set()
            for h, l in fig.handles:
                if l in {fig.series_label(p, s) for s in inf["info"].get("series") or []} and l not in seen:
                    seen.add(l)
                    hs.append(h)
                    ls.append(l)
            if hs:
                loc = (p.get("legend") or {}).get("loc", fig.style["legend"]["loc"])
                ax = inf["ax"]
                ax.legend(hs, ls, loc=loc, fontsize=fig.style["text"]["legend_size"],
                          frameon=fig.style["legend"]["frame"], ncol=(p.get("legend") or {}).get("ncol", 1),
                          title=(p.get("legend") or {}).get("title") or None,
                          title_fontsize=fig.style["text"]["legend_size"])


def fit_text(fig, minsizes):
    """Shrink schematic node labels until they fit their boxes; report overlaps."""
    for _ in range(8):
        fig.fig.canvas.draw()
        renderer = fig.fig.canvas.get_renderer()
        changed = False
        for pid, inf in fig.axes_info.items():
            for t, nd in inf.get("node_labels", []):
                ax = inf["ax"]
                ext = t.get_window_extent(renderer)
                box = ax.transData.transform([[nd["x"], nd["y"]], [nd["x"] + nd["w"], nd["y"] + nd["h"]]])
                if (ext.width > abs(box[1][0] - box[0][0]) - 2 or ext.height > abs(box[1][1] - box[0][1]) - 2):
                    size = t.get_fontsize()
                    if size > minsizes["node"] + 0.01:
                        t.set_fontsize(max(minsizes["node"], size - 0.5))
                        changed = True
                    else:
                        txt = t.get_text()
                        if "\n" not in txt and len(txt) > 4:
                            t.set_text(textwrap.fill(txt, max(4, len(txt) // 2 + 1)))
                            changed = True
        if not changed:
            break
    fig.fig.canvas.draw()


def drawn_texts(fig):
    """Text artists that are actually drawn: ticks, axis labels, titles,
    legend entries, annotated texts and figure texts (not stale objects)."""
    out = []
    for ax in fig.fig.axes:
        if not ax.get_visible():
            continue
        # tick labels beyond the view limits are kept by matplotlib but not drawn
        for axis, labels in ((ax.xaxis, ax.get_xticklabels()), (ax.yaxis, ax.get_yticklabels())):
            lo, hi = sorted(axis.get_view_interval())
            locs = list(axis.get_ticklocs())
            for i, t in enumerate(labels):
                if i < len(locs) and lo - 1e-9 <= locs[i] <= hi + 1e-9:
                    out.append(t)
        out.extend([ax.xaxis.label, ax.yaxis.label, ax.title, ax._left_title, ax._right_title])
        out.extend(ax.texts)
        leg = ax.get_legend()
        if leg is not None:
            out.extend(leg.texts)
            if leg.get_title():
                out.append(leg.get_title())
    out.extend(fig.fig.texts)
    leg = fig.fig.legends[0] if fig.fig.legends else None
    if leg is not None:
        out.extend(leg.texts)
        if leg.get_title():
            out.append(leg.get_title())
    return out


def text_checks(fig):
    """Overlap and clipping checks on every drawn text artist (display units -> pt)."""
    issues = []
    f = fig.fig
    renderer = f.canvas.get_renderer()
    dpi = f.dpi
    items = []
    for t in drawn_texts(fig):
        s = t.get_text()
        if not s or not s.strip() or not t.get_visible():
            continue
        try:
            bb = t.get_window_extent(renderer)
        except Exception:  # noqa: BLE001
            continue
        if bb.width <= 0 or bb.height <= 0:
            continue
        in_legend = t.get_gid() is None and t.axes is not None and t.axes.get_legend() is not None and \
            any(t is x for x in t.axes.get_legend().texts)
        items.append((t, bb, in_legend, s))
    W, H = f.bbox.width, f.bbox.height
    for t, bb, leg, s in items:
        if bb.x0 < -1 or bb.y0 < -1 or bb.x1 > W + 1 or bb.y1 > H + 1:
            issues.append({"level": "error", "check": "text_clipped", "panel": None,
                          "message": "text %r lies outside the figure canvas and is cut off; "
                                     "enlarge size_mm, shorten the label or adjust the layout" % s[:60]})
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            if a[2] and b[2]:
                continue
            ov = Bbox_overlap(a[1], b[1])
            if ov * (72.0 / dpi) ** 2 > 1.0:
                issues.append({"level": "warn", "check": "text_overlap", "panel": None,
                               "message": "text %r overlaps text %r (%.1f pt^2); move the labels "
                                          "or rotate the tick labels" % (a[3][:30], b[3][:30],
                                                                         ov * (72.0 / dpi) ** 2)})
    return issues


def Bbox_overlap(a, b):
    w = min(a.x1, b.x1) - max(a.x0, b.x0)
    h = min(a.y1, b.y1) - max(a.y0, b.y0)
    return w * h if w > 0 and h > 0 else 0.0


def watermark(fig):
    wm = fig.spec.get("watermark")
    if wm:
        fig.fig.text(0.99, 0.01, str(wm), ha="right", va="bottom", fontsize=fig.style["text"]["watermark_size"],
                     color="#999999", alpha=0.9, gid="watermark")
        fig.text("watermark", str(wm), "watermark", None)


def title(fig):
    t = fig.spec.get("title")
    if t:
        fig.fig.suptitle(str(t), fontsize=fig.style["text"]["figure_title_size"])
        fig.text("suptitle", str(t), "figure_title", None)
