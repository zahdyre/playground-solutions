#!/usr/bin/env python3
"""
sci-graphical-abstract / sci-diagram renderer: IR JSON -> layered editable SVG + PNG + PDF.
figure_kind "graphical_abstract" is laid out as panels: phases = panels
(question/methods/results/conclusion) occupy one row each; entities assigned
to a panel via a containment relation (or a matching panel_role) share that
row; unassigned entities get their own row below the panels instead of
crashing the layout.

Edge routing (v2): same-row edges are staggered so parallel lines never
overlap; a same-row edge with a box in between fans out through the inter-row
gap; cross-row edges between non-adjacent rows run through column-gap
corridors, so no line ever cuts through a box. Edge congestion (>5 edges on
one row pair) is reported as a warning.

v3 (FORMULA-83): for figure_kind "graphical_abstract" each panel row is
wrapped in a semantic zone group `<g id="zone-<role>" data-zone="<role>">`
(question/methods/results/conclusion) and the panel points of the phase are
rendered as editable text INSIDE that zone group, so scripts/svg_audit.py can
machine-check that every panel point lands in its own data-zone. Unassigned
entities get data-zone="note". The same convention is required for
model-written SVGs (docs/SCHEMA.md).

Pure-stdlib SVG generation (layered groups, embedded IR in <metadata>),
with a converter chain for PNG/PDF: cairosvg -> chromium -> inkscape ->
rsvg-convert -> libreoffice (PDF) -> matplotlib fallback.

Usage:
  python3 render.py --ir ir.json --out-dir out/ [--title T] [--font auto|NAME] [--dpi 200]
Exit code 0 on success, 1 on IR errors, 2 when only SVG could be produced.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

MM2PX = 3.7795275590551185  # px per mm at 96 dpi (CSS)

# ---------------------------------------------------------------- palette
ENTITY_FILL = {
    "unit":      "#dbe9f6",   # apparatus units (light blue)
    "vessel":    "#dbe9f6",
    "port":      "#f0f0f0",
    "reagent":   "#fdebd3",   # materials / reagents (light orange)
    "material":  "#fdebd3",
    "feed":      "#fdebd3",
    "waste":     "#e8e3f4",
    "step":      "#e2efda",   # process steps (light green)
    "decision":  "#fce8d5",   # decision diamond
    "start":     "#cfe8cf",
    "stop":      "#f2d0d0",
    "phase":     "#d9e8f5",   # technical-route phase
    "milestone": "#fff2c9",
    "series":    "#e6e6e6",   # chart series
    "note":      "#fdf6e3",
    "molecule":  "#f3e8f6",   # molecules (redraw tasks)
    "cell":      "#e8f0e8",
    "compartment": "#eef3f8", # subcellular compartments (redraw tasks)
}
FLOW_COLOR = {
    "material_flow": "#1f77b4",
    "energy_flow":   "#d62728",
    "signal_flow":   "#2ca02c",
    "sequence":      "#444444",
    "dependency":    "#7f7f7f",
    "loop_back":     "#9467bd",
    "containment":   "#8c564b",
}
FLOW_DASH = {
    "material_flow": "",
    "energy_flow":   "",
    "signal_flow":   "",
    "sequence":      "",
    "dependency":    "6,4",
    "loop_back":     "4,3",
    "containment":   "1,3",
}
KIND_LABEL = {
    "material_flow": "物料流", "energy_flow": "能量流", "signal_flow": "信息流",
    "sequence": "顺序", "dependency": "依赖", "loop_back": "回流/循环",
    "containment": "包含",
}
NODE_MIN_W = 22.0   # mm
NODE_MIN_H = 12.0
ROW_GAP = 14.0
COL_GAP = 16.0
FONT_SIZE = 3.6     # mm (~10.2pt at 96dpi: 3.6mm * 3.7795 = 13.6px)
SMALL_FONT = 3.0
MARGIN = 12.0


_LAYOUT_WARNINGS = []


def warn(msg):
    _LAYOUT_WARNINGS.append(msg)
    print("[render:warning]", msg, file=sys.stderr)


def fail(msg):
    print("[render:error]", msg, file=sys.stderr)
    sys.exit(1)


# ------------------------------------------------------------- text utils
def text_width_mm(s, font_mm=FONT_SIZE):
    """Rough width: CJK glyph ~= 1.0 em, latin ~= 0.52 em."""
    w = 0.0
    for ch in s:
        if ord(ch) > 0x2E80:
            w += font_mm
        elif ch in "il.,'|:;! ":
            w += 0.30 * font_mm
        else:
            w += 0.55 * font_mm
    return w


def wrap_text(s, max_mm, font_mm=FONT_SIZE, max_lines=4):
    """Token-aware greedy wrap; latin runs and CJK chars stay whole."""
    if not s:
        return [""]
    tokens = re.findall(r"[A-Za-z0-9%°.,;\-+/]+|\s+|[\u4e00-\u9fff]|[^\s]", s)
    lines, cur = [], ""
    truncated = False
    for i, tok in enumerate(tokens):
        cand = cur + tok
        if cur and text_width_mm(cand, font_mm) > max_mm:
            lines.append(cur.rstrip())
            cur = tok
            if len(lines) == max_lines:
                truncated = True
                # consume the rest of the tokens
                if "".join(tokens[i + 1:]).strip():
                    truncated = True
                break
        else:
            cur = cand
    else:
        truncated = False
    if truncated:
        last = lines[-1].rstrip()
        lines[-1] = (last + "…") if last else "…"
    else:
        if cur.strip():
            lines.append(cur.rstrip())
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    return lines or [""]


# ------------------------------------------------------------ font search
def find_cjk_font():
    """Return a font-family string preferring installed CJK fonts."""
    candidates = []

    def add(name):
        name = re.sub(r"\s+", " ", name.strip())
        if not name or len(name) > 60:
            return
        for ch in name:
            o = ord(ch)
            ok = (32 <= o <= 126) or (0x3400 <= o <= 0x4DBF) or \
                 (0x4E00 <= o <= 0x9FFF) or (0xF900 <= o <= 0xFAFF)
            if not ok:
                return
        if name not in candidates:
            candidates.append(name)

    try:
        out = subprocess.run(["fc-list", ":lang=zh", "family"],
                             capture_output=True, timeout=20).stdout
        for chunk in out.decode("utf-8", errors="ignore").replace(",", "\n").split("\n"):
            add(chunk)
    except Exception:
        pass
    if os.name == "nt":
        windir = os.environ.get("WINDIR", r"C:\Windows")
        for name in ("msyh.ttc", "msyh.ttf", "simhei.ttf", "simsun.ttc"):
            p = os.path.join(windir, "Fonts", name)
            if os.path.exists(p):
                add(name.split(".")[0])
    preferred = ["Noto Sans CJK SC", "Source Han Sans SC", "Source Han Sans CN",
                 "WenQuanYi Zen Hei", "WenQuanYi Micro Hei", "Microsoft YaHei",
                 "SimHei", "PingFang SC", "Hiragino Sans GB", "Noto Sans SC"]
    ordered = [c for c in preferred if any(c.lower() in x.lower() for x in candidates)]
    for c in candidates:
        if c not in ordered:
            ordered.append(c)
    ordered = ordered[:10]
    ordered.append("sans-serif")
    return ", ".join("'%s'" % f for f in ordered)


def strip_height(ir):
    """Extra canvas height (mm) reserved for legend/annotation strips."""
    legend = ir.get("legend") or []
    lh = (3.0 + 4.6 * len(legend) + 4.0) if legend else 0.0
    nh = 7.5 if (ir.get("uncertainty") or ir.get("edit_log")) else 0.0
    return lh + nh


# ----------------------------------------------------------------- layout
def normalize_ir(ir):
    for key in ("entities", "relations", "steps", "phases", "legend"):
        if key not in ir:
            ir[key] = []
    if "data" not in ir:
        ir["data"] = {}
    if "meta" not in ir:
        ir["meta"] = {}
    if "layout" not in ir:
        ir["layout"] = {}
    if "uncertainty" not in ir:
        ir["uncertainty"] = []
    if "edit_log" not in ir:
        ir["edit_log"] = []
    return ir


def topological_order(entities, relations):
    """Order entities along primary flow edges (Kahn), stable by id."""
    eids = [e["id"] for e in entities]
    indeg = {e: 0 for e in eids}
    adj = {e: [] for e in eids}
    primary = ("material_flow", "energy_flow", "sequence", "signal_flow")
    for r in relations:
        if r.get("kind") in primary and r["from"] in adj and r["to"] in adj and r["to"] != r["from"]:
            adj[r["from"]].append(r["to"])
            indeg[r["to"]] += 1
    queue = [e for e in eids if indeg[e] == 0]
    order = []
    while queue:
        n = queue.pop(0)
        order.append(n)
        for m in adj[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                queue.append(m)
    if len(order) < len(eids):          # cycles: append remaining in id order
        for e in eids:
            if e not in order:
                order.append(e)
    return order


def entity_size(e):
    label = e.get("label", e["id"])
    label_w = 40.0
    lines = wrap_text(label, label_w, FONT_SIZE, max_lines=3)
    detail_lines = wrap_text(e.get("detail", ""), label_w, SMALL_FONT, max_lines=2) \
        if e.get("detail") else []
    w = max(NODE_MIN_W, min(70.0, max(
        [text_width_mm(x, FONT_SIZE) for x in lines] +
        [text_width_mm(x, SMALL_FONT) for x in detail_lines] +
        [0.0]) + 8.0))
    h = max(NODE_MIN_H, 5.0 * len(lines) + 4.2 * len(detail_lines) + 5.0)
    return w, h


def assign_positions(ir):
    """Returns {eid: [x, y, w, h]} (mm, top-left) and canvas (w, h)."""
    kind = ir.get("meta", {}).get("figure_kind", "process")
    ents = {e["id"]: e for e in ir["entities"]}
    pos = {}
    explicit = {}
    for e in ir["entities"]:
        if isinstance(e.get("row"), int) and isinstance(e.get("col"), int):
            explicit[e["id"]] = (e["row"], e["col"])

    cols = {}   # eid -> column
    rows = {}   # eid -> row
    if kind == "apparatus":
        order = topological_order(ir["entities"], ir["relations"])
        # extra entities not on the main chain follow in id order
        seen = set(order)
        for e in ir["entities"]:
            if e["id"] not in seen:
                order.append(e["id"])
        for i, eid in enumerate(order):
            cols[eid] = i
            rows[eid] = 0
    elif kind in ("route", "graphical_abstract"):
        phases = sorted((p for p in ir.get("phases", [])), key=lambda p: p.get("no", 0))
        for ri, ph in enumerate(phases):
            rows[ph["id"]] = ri
            cols[ph["id"]] = 0
        # entities belonging to a phase share the row: via containment
        # (panel -> entity), or via panel_role matching the phase role
        phase_of = {}
        for r in ir["relations"]:
            if r.get("kind") == "containment" and r["from"] in ents and r["to"] in ents:
                phase_of[r["to"]] = r["from"]
        role_of_phase = {ph.get("role"): ph["id"] for ph in phases if ph.get("role")}
        nrows = (max(rows.values()) + 1) if rows else 0
        extra = 0
        for e in ir["entities"]:
            if e["id"] in rows:
                continue
            p = phase_of.get(e["id"])
            if p is None and e.get("panel_role") in role_of_phase:
                p = role_of_phase[e["panel_role"]]
            if p in rows:
                cols[e["id"]] = max([cols[x] for x in rows
                                     if rows[x] == rows[p]]) + 1
                rows[e["id"]] = rows[p]
            else:
                # unassigned entity: give it its own row below the panels so
                # the layout never crashes and no node is silently dropped
                rows[e["id"]] = nrows + extra
                cols[e["id"]] = 0
                extra += 1
                warn("entity %s has no containing panel; placed on its own row %d"
                     % (e["id"], rows[e["id"]]))
    else:  # process / flowchart / redraw
        steps = sorted(ir.get("steps", []), key=lambda s: s.get("no", 0))
        # main chain: steps in order; parallel steps share a row
        next_row = {}   # step no -> row
        for s in steps:
            sid = s.get("id")
            row = len([x for x in steps if x.get("no", 0) < s.get("no", 0)])
            par = s.get("parallel_with")
            if par is not None and par in next_row:
                row = next_row[par]
            rows[sid] = row
            cols[sid] = 0
            if isinstance(s.get("branch"), int) and s["branch"] > 0:
                cols[sid] = s["branch"]
            next_row[s.get("no")] = row
        # non-step entities: chain after steps, or containment rows
        chain = [e["id"] for e in ir["entities"] if e["id"] not in rows]
        for i, eid in enumerate(chain):
            rows[eid] = len(set(next_row.values())) + 1 + i
            cols[eid] = 0

    # explicit overrides win
    for eid, (r, c) in explicit.items():
        rows[eid] = r
        cols[eid] = c

    # v3 (FORMULA-83): panel points block height per row (graphical_abstract)
    # so each row band reserves space for the point text rendered inside the
    # data-zone group; points are machine-checked by svg_audit afterwards.
    row_pt_h = {}
    if kind == "graphical_abstract":
        for ph in ir.get("phases", []):
            pid = ph.get("id")
            if pid not in rows:
                continue
            nlines = 0
            for p in ph.get("points") or []:
                nlines += len(wrap_text("• " + p, 150.0, SMALL_FONT, max_lines=999))
            if nlines:
                row_pt_h[rows[pid]] = 3.3 * nlines + 2.5

    # geometry: measure per row/col
    cell = {}   # (row, col) -> [x, y, w, h]
    row_max_h = {}
    col_max_w = {}
    for e in ir["entities"]:
        w, h = entity_size(e)
        row_max_h[rows[e["id"]]] = max(row_max_h.get(rows[e["id"]], 0), h)
        col_max_w[cols[e["id"]]] = max(col_max_w.get(cols[e["id"]], 0), w)
    for r, ph in row_pt_h.items():
        row_max_h[r] = row_max_h.get(r, 0) + ph
    x_cursor = {}
    y_cursor = {}
    x = MARGIN
    for c in sorted(col_max_w):
        x_cursor[c] = x
        x += col_max_w[c] + COL_GAP
    y = MARGIN + (12.0 if ir.get("meta", {}).get("title") or False else 0.0)
    for r in sorted(row_max_h):
        y_cursor[r] = y
        y += row_max_h[r] + ROW_GAP
    for e in ir["entities"]:
        w, h = entity_size(e)
        r, c = rows[e["id"]], cols[e["id"]]
        x0 = x_cursor[c] + (col_max_w[c] - w) / 2.0
        y0 = y_cursor[r] + (row_max_h[r] - h) / 2.0
        pos[e["id"]] = [x0, y0, w, h]
    canvas_w = x_cursor[max(cols.values())] + col_max_w[max(cols.values())] + MARGIN
    canvas_h = y_cursor[max(rows.values())] + row_max_h[max(rows.values())] + MARGIN + 10.0
    row_bands = {r: (y_cursor[r], y_cursor[r] + row_max_h[r]) for r in row_max_h}
    col_bands = {c: (x_cursor[c], x_cursor[c] + col_max_w[c]) for c in col_max_w}
    return pos, (canvas_w, canvas_h), rows, row_bands, col_bands, row_pt_h


# ------------------------------------------------------------------- SVG
MARKER_ID = {k: "arr_%s" % k for k in FLOW_COLOR}
FONT_WEIGHT = 400


class SVG:
    def __init__(self, w_mm, h_mm, title, font_family):
        self.w = w_mm * MM2PX
        self.h = h_mm * MM2PX
        self.font = font_family
        self.parts = []
        self.parts.append('<?xml version="1.0" encoding="UTF-8"?>')
        self.parts.append(
            '<svg xmlns="http://www.w3.org/2000/svg" width="%.2fmm" height="%.2fmm" '
            'viewBox="0 0 %.2f %.2f" font-family="%s" font-size="%.2f">'
            % (w_mm, h_mm, self.w, self.h, escape(font_family, {'"': '&quot;'}), FONT_SIZE * MM2PX)
        )
        self.parts.append('<defs>')
        for k, color in FLOW_COLOR.items():
            self.parts.append(
                '<marker id="%s" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
                'markerHeight="7" orient="auto-start-reverse">'
                '<path d="M 0 0 L 10 5 L 0 10 z" fill="%s"/></marker>' % (MARKER_ID[k], color)
            )
        self.parts.append('</defs>')
        self.parts.append('<rect id="bg" x="0" y="0" width="%.2f" height="%.2f" fill="#ffffff"/>' % (self.w, self.h))
        self.parts.append('<g id="layer-frame">')
        self.parts.append('<rect x="1.5" y="1.5" width="%.2f" height="%.2f" fill="none" '
                          'stroke="#bbbbbb" stroke-width="1"/>' % (self.w - 3, self.h - 3))
        if title:
            tsize = 4.2
            tw = text_width_mm(title, tsize)
            if tw > w_mm - 16.0:
                tsize = max(3.0, tsize * (w_mm - 16.0) / tw)
            self.parts.append('<text x="%.2f" y="%.2f" font-size="%.2f" font-weight="bold" '
                              'text-anchor="middle" fill="#111111">%s</text>'
                              % (self.w / 2, 5.0 * MM2PX, tsize * MM2PX, escape(title)))
        self.parts.append('</g>')

    def group(self, name, attrs=None):
        a = ""
        if attrs:
            a = " " + " ".join('%s="%s"' % (k, escape(str(v), {'"': '&quot;'}))
                               for k, v in attrs.items())
        self.parts.append('<g id="%s"%s>' % (name, a))

    def end_group(self):
        self.parts.append('</g>')

    def metadata(self, ir_json):
        self.parts.append('<metadata id="ir-metadata">%s</metadata>'
                          % escape(ir_json, {'"': '&quot;'}))

    def text(self, x, y, s, size=FONT_SIZE, anchor="middle", fill="#111111",
             weight=400, halos=True, lines=None):
        xp, yp = x * MM2PX, y * MM2PX
        sp = size * MM2PX
        lines = lines or [s]
        n = len(lines)
        y0 = yp - (n - 1) * sp * 0.5 + sp * 0.35
        for i, ln in enumerate(lines):
            yy = y0 + i * sp * 1.05
            if halos:
                self.parts.append('<text x="%.2f" y="%.2f" font-size="%.2f" text-anchor="%s" '
                                  'fill="#ffffff" stroke="#ffffff" stroke-width="3" '
                                  'paint-order="stroke" font-weight="%d">%s</text>'
                                  % (xp, yy, sp, anchor, weight, escape(ln)))
            self.parts.append('<text x="%.2f" y="%.2f" font-size="%.2f" text-anchor="%s" '
                              'fill="%s" font-weight="%d">%s</text>'
                              % (xp, yy, sp, anchor, fill, weight, escape(ln)))

    def box(self, e, x, y, w, h, fill, stroke="#555555", rx=2.5, dashed=False):
        xp, yp, wp, hp = x * MM2PX, y * MM2PX, w * MM2PX, h * MM2PX
        d = ' stroke-dasharray="4,3"' if dashed else ''
        self.parts.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f" '
                          'fill="%s" stroke="%s" stroke-width="1.2"%s/>'
                          % (xp, yp, wp, hp, rx * MM2PX, fill, stroke, d))

    def diamond(self, x, y, w, h, fill):
        xp, yp, wp, hp = x * MM2PX, y * MM2PX, w * MM2PX, h * MM2PX
        self.parts.append('<polygon points="%.2f,%.2f %.2f,%.2f %.2f,%.2f %.2f,%.2f" '
                          'fill="%s" stroke="#555555" stroke-width="1.2"/>'
                          % (xp + wp / 2, yp, xp + wp, yp + hp / 2, xp + wp / 2, yp + hp,
                             xp, yp + hp / 2, fill))

    def circle(self, cx, cy, r_mm, fill, stroke="#555555"):
        self.parts.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="%s" stroke="%s" '
                          'stroke-width="1"/>' % (cx * MM2PX, cy * MM2PX, r_mm * MM2PX, fill, stroke))

    def line(self, x1, y1, x2, y2, color, width=1.4, dash="", arrow=None, style=None):
        a = ' marker-end="url(#%s)"' % MARKER_ID[arrow] if arrow in MARKER_ID else ""
        d = (' stroke-dasharray="%s"' % dash) if dash else ""
        self.parts.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" '
                          'stroke-width="%.2f"%s%s/>'
                          % (x1 * MM2PX, y1 * MM2PX, x2 * MM2PX, y2 * MM2PX, color, width, d, a))

    def polyline(self, pts, color, width=1.4, dash="", arrow=None):
        a = ' marker-end="url(#%s)"' % MARKER_ID[arrow] if arrow in MARKER_ID else ""
        d = (' stroke-dasharray="%s"' % dash) if dash else ""
        pstr = " ".join("%.2f,%.2f" % (x * MM2PX, y * MM2PX) for x, y in pts)
        self.parts.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="%.2f" '
                          'stroke-linejoin="round"%s%s/>' % (pstr, color, width, d, a))

    def path(self, d, color, width=1.4, dash="", arrow=None):
        a = ' marker-end="url(#%s)"' % MARKER_ID[arrow] if arrow in MARKER_ID else ""
        dd = (' stroke-dasharray="%s"' % dash) if dash else ""
        self.parts.append('<path d="%s" fill="none" stroke="%s" stroke-width="%.2f"%s%s/>'
                          % (d, color, width, dd, a))

    def finish(self):
        self.parts.append('</svg>')
        return "\n".join(self.parts)


def _corridor_x(fcx, tcx, col_bands, idx):
    """Pick an x inside a vertical column gap (boxes never span column gaps),
    between the two columns when possible, staggered per edge index so several
    edges sharing a corridor do not overlap."""
    xs = sorted(col_bands.keys())
    gaps = []
    for i in range(len(xs) - 1):
        g0, g1 = col_bands[xs[i]][1], col_bands[xs[i + 1]][0]
        if g1 - g0 >= 6.0:
            gaps.append((g0, g1))
    if not gaps:
        return max(fcx, tcx) + 14.0 + 1.2 * idx
    lo, hi = min(fcx, tcx), max(fcx, tcx)
    cand = [g for g in gaps if g[0] + 2.0 < hi and g[1] - 2.0 > lo]
    pick = cand[0] if cand else min(gaps, key=lambda g: abs((g[0] + g[1]) / 2 - (lo + hi) / 2))
    g0, g1 = pick
    xm = (g0 + g1) / 2
    span = max(1.0, (g1 - g0) / 2 - 2.0)
    xm += ((idx % 5) - 2) * (span / 2.5)
    return min(g1 - 2.0, max(g0 + 2.0, xm))


def edge_points(pos, frm, to, rows, row_bands, col_bands, rkind, idx=0):
    """Orthogonal polyline from frm box to to box (mm). Same-row edges are
    staggered vertically; a same-row edge with a box in between fans out
    through the inter-row gap; cross-row edges between non-adjacent rows run
    through column-gap corridors so no line ever cuts through a box."""
    fx, fy, fw, fh = pos[frm]
    tx, ty, tw, th = pos[to]
    fcx, tcx = fx + fw / 2, tx + tw / 2
    fcy, tcy = fy + fh / 2, ty + th / 2
    fr, tr = rows.get(frm), rows.get(to)
    if not col_bands or not row_bands or fr is None or tr is None:
        return [(fcx, fcy), (tcx, tcy)]
    if rkind == "loop_back":
        x_left = min(col_bands.keys()) - 9.0 - 1.2 * idx
        return [(fcx, fy), (fcx, fy - 4.0), (x_left, fy - 4.0),
                (x_left, tcy), (tx, tcy)]
    if fr == tr:
        if tx >= fx + fw:
            blocked = any(pos[e2][0] > fx + fw - 0.5 and pos[e2][0] + pos[e2][2] < tx - 0.5
                          for e2 in pos if rows.get(e2) == fr and e2 not in (frm, to))
        elif tx + tw <= fx:
            blocked = any(pos[e2][0] > tx + tw - 0.5 and pos[e2][0] + pos[e2][2] < fx - 0.5
                          for e2 in pos if rows.get(e2) == fr and e2 not in (frm, to))
        else:
            blocked = False
        if blocked:
            # fan out through the inter-row gap so the line never crosses boxes
            rs_sorted = sorted(row_bands.keys())
            i_fr = rs_sorted.index(fr)
            if i_fr + 1 < len(rs_sorted):
                gy = row_bands[fr][1] + 2.0 + (idx % 4) * 1.6
                if tx >= fx + fw:
                    return [(fx + fw, fcy), (fx + fw, gy), (tcx, gy), (tcx, ty + th)]
                return [(fx, fcy), (fx, gy), (tcx + tw, gy), (tcx + tw, ty)]
            gy = row_bands[fr][0] - 2.0 - (idx % 4) * 1.6
            if tx >= fx + fw:
                return [(fx + fw, fcy), (fx + fw, gy), (tcx, gy), (tcx, ty)]
            return [(fx, fcy), (fx, gy), (tcx + tw, gy), (tcx + tw, ty + th)]
        # unblocked same-row edge: stagger vertically so parallel lines do not
        # overlap (clamped inside the from-box span)
        dy = ((idx % 5) - 2) * 1.5
        dy = min(dy, fh / 2 - 1.2)
        dy = max(dy, -(fh / 2 - 1.2))
        if tx >= fx + fw:
            return [(fx + fw, fcy + dy), (tx, fcy + dy)]
        if tx + tw <= fx:
            return [(fx, fcy + dy), (tx + tw, fcy + dy)]
        ymid = fy - 4.0 - 1.6 * idx
        return [(fcx, fy), (fcx, ymid), (tcx, ymid), (tcx, ty + th)]
    rs_sorted = sorted(row_bands.keys())
    xc = _corridor_x(fcx, tcx, col_bands, idx)
    if tr > fr:  # target below
        if fr + 1 == tr:  # adjacent rows: hop inside the shared gap
            gap_y = (row_bands[fr][1] + row_bands[tr][0]) / 2 + ((idx % 5) - 2) * 1.5
            if abs(fcx - tcx) < 0.5:
                return [(fcx, fy + fh), (fcx, ty)]
            return [(fcx, fy + fh), (fcx, gap_y), (tcx, gap_y), (tcx, ty)]
        # far rows: vertical corridors in column gaps, hops inside inter-row gaps
        i_fr = rs_sorted.index(fr)
        y_out = row_bands[fr][1] + 2.0 + (idx % 3) * 1.5
        if i_fr + 1 < len(rs_sorted):
            gap_below = row_bands[rs_sorted[i_fr + 1]][0] - row_bands[fr][1]
            y_out = min(y_out, row_bands[fr][1] + gap_below * 0.45)
        y_in = row_bands[tr][0] - 2.0 - (idx % 3) * 1.5
        return [(fcx, fy + fh), (fcx, y_out), (xc, y_out),
                (xc, y_in), (tcx, y_in), (tcx, ty)]
    # target above
    if tr + 1 == fr:  # adjacent rows: hop inside the shared gap
        gap_y = (row_bands[tr][1] + row_bands[fr][0]) / 2 + ((idx % 5) - 2) * 1.5
        if abs(fcx - tcx) < 0.5:
            return [(fcx, fy), (fcx, ty + th)]
        return [(fcx, fy), (fcx, gap_y), (tcx, gap_y), (tcx, ty + th)]
    i_fr = rs_sorted.index(fr)
    y_out = row_bands[fr][0] - 2.0 - (idx % 3) * 1.5
    y_in = row_bands[tr][1] + 2.0 + (idx % 3) * 1.5
    if i_fr > 0:  # keep the exit hop inside the gap ABOVE fr (row fr-1)
        gap_above = row_bands[fr][0] - row_bands[rs_sorted[i_fr - 1]][1]
        y_out = max(y_out, row_bands[fr][0] - gap_above * 0.45)
    return [(fcx, fy), (fcx, y_out), (xc, y_out),
            (xc, y_in), (tcx, y_in), (tcx, ty + th)]


def edge_label_pos(pts):
    """Label on the first segment; offset sideways so text never sits on the line."""
    (x1, y1), (x2, y2) = pts[0], pts[1]
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    if abs(x2 - x1) >= abs(y2 - y1):
        return mx, my - 1.8
    return mx + 2.4, my


def zone_map(ir, rows):
    """row -> data-zone role（graphical_abstract 才有；其余图型返回 {}）。
    面板行取 phase role（question/methods/results/conclusion），无面板归属的
    独立行标 data-zone="note"。"""
    if ir.get("meta", {}).get("figure_kind") != "graphical_abstract":
        return {}
    zm = {}
    for ph in ir.get("phases", []):
        if ph.get("id") in rows:
            zm[rows[ph["id"]]] = ph.get("role") or "note"
    for r in set(rows.values()):
        zm.setdefault(r, "note")
    return zm


def render_boxflow(ir, svg, pos, rows, row_bands, col_bands, row_pt_h=None):
    ents = {e["id"]: e for e in ir["entities"]}
    # congestion guard: warn when several edges share the same row pair so the
    # stagger offsets may no longer be able to separate them
    pair_count = {}
    for r in ir["relations"]:
        if r["from"] in rows and r["to"] in rows:
            pair = tuple(sorted((rows[r["from"]], rows[r["to"]])))
            pair_count[pair] = pair_count.get(pair, 0) + 1
    for pair, n in pair_count.items():
        if n > 5:
            warn("edge congestion: %d edges share rows %s; consider explicit "
                 "row/col in IR or model-written SVG routing" % (n, pair))
    svg.group("layer-relations")
    for i, r in enumerate(ir["relations"]):
        if r["from"] not in pos or r["to"] not in pos:
            warn("relation %s references unknown node" % r.get("id", r))
            continue
        kind = r.get("kind", "sequence")
        color = r.get("style", {}).get("color") or FLOW_COLOR.get(kind, "#444444")
        dash = r.get("style", {}).get("dash") or FLOW_DASH.get(kind, "")
        arrow = None if r.get("style", {}).get("arrow") is False else kind
        pts = edge_points(pos, r["from"], r["to"], rows, row_bands, col_bands, kind, i)
        if len(pts) == 2:
            svg.line(*pts[0], *pts[1], color, dash=dash, arrow=arrow)
        else:
            svg.polyline(pts, color, dash=dash, arrow=arrow)
        if r.get("label"):
            lx, ly = edge_label_pos(pts)
            svg.text(lx, ly, r["label"], size=SMALL_FONT, fill=color)
    svg.end_group()

    svg.group("layer-entities")
    zm = zone_map(ir, rows)
    if zm:
        # v3 (FORMULA-83): wrap each panel row in its own data-zone group so
        # svg_audit can verify Q/M/R/C zone placement mechanically
        for r in sorted(set(rows.values())):
            svg.group("zone-" + zm[r], {"data-zone": zm[r]})
            for e in ir["entities"]:
                if rows[e["id"]] != r:
                    continue
                x, y, w, h = pos[e["id"]]
                cat = e.get("category", "unit")
                fill = e.get("style", {}).get("fill") or ENTITY_FILL.get(cat, "#eeeeee")
                if cat == "decision":
                    svg.diamond(x, y, w, h, fill)
                else:
                    svg.box(e, x, y, w, h, fill, dashed=e.get("uncertain", False))
                # ports
                for p in e.get("ports", []) or []:
                    side = p.get("side", "right")
                    px = x + w / 2
                    py = y + h / 2
                    if side == "right":
                        px = x + w
                    elif side == "left":
                        px = x
                    elif side == "top":
                        py = y
                    elif side == "bottom":
                        py = y + h
                    svg.circle(px, py, 1.1, "#ffffff")
            svg.end_group()
    else:
        for e in ir["entities"]:
            x, y, w, h = pos[e["id"]]
            cat = e.get("category", "unit")
            fill = e.get("style", {}).get("fill") or ENTITY_FILL.get(cat, "#eeeeee")
            if cat == "decision":
                svg.diamond(x, y, w, h, fill)
            else:
                svg.box(e, x, y, w, h, fill, dashed=e.get("uncertain", False))
            # ports
            for p in e.get("ports", []) or []:
                side = p.get("side", "right")
                px = x + w / 2
                py = y + h / 2
                if side == "right":
                    px = x + w
                elif side == "left":
                    px = x
                elif side == "top":
                    py = y
                elif side == "bottom":
                    py = y + h
                svg.circle(px, py, 1.1, "#ffffff")
    svg.end_group()

    phases_by_row = {}
    for ph in ir.get("phases", []):
        if ph.get("id") in rows:
            phases_by_row[rows[ph["id"]]] = ph
    row_pt_h = row_pt_h or {}

    def draw_label(e):
        x, y, w, h = pos[e["id"]]
        label = e.get("label", e["id"])
        detail = e.get("detail")
        if e.get("quantity") and int(e["quantity"]) > 1:
            label = label + " ×%s" % int(e["quantity"])
        lines = wrap_text(label, w - 3.0, FONT_SIZE, max_lines=3)
        if detail:
            lines += wrap_text(detail, w - 3.0, SMALL_FONT, max_lines=2)
        nlines = len(lines)
        y0 = y + h / 2 - (nlines - 1) * FONT_SIZE * 0.55 + FONT_SIZE * 0.38
        for li, ln in enumerate(lines):
            svg.text(x + w / 2, y0 + li * FONT_SIZE * 1.08, ln,
                     size=(SMALL_FONT if detail and li >= nlines - 2 else FONT_SIZE),
                     halos=False)
        nid = e.get("no")
        if nid is not None:
            svg.text(x + 2.2, y + 3.2, str(nid), size=SMALL_FONT, anchor="start",
                     fill="#333333", weight=700)
        if e.get("uncertain"):
            svg.text(x + w - 1.8, y + 3.2, "?", size=SMALL_FONT, anchor="end", fill="#c0392b")

    svg.group("layer-labels")
    if zm:
        # v3 (FORMULA-83): labels and the panel points block are rendered
        # INSIDE the matching data-zone group, so every panel point is
        # machine-checkable as "landing in its zone"
        for r in sorted(set(rows.values())):
            svg.group("zone-" + zm[r], {"data-zone": zm[r]})
            for e in ir["entities"]:
                if rows[e["id"]] == r:
                    draw_label(e)
            ph = phases_by_row.get(r)
            pts = (ph.get("points") or []) if ph else []
            if pts:
                ents_r = [e for e in ir["entities"] if rows[e["id"]] == r]
                if ents_r:
                    x0 = min(pos[e["id"]][0] for e in ents_r)
                    x1 = max(pos[e["id"]][0] + pos[e["id"]][2] for e in ents_r)
                else:
                    x0, x1 = MARGIN, svg.w / MM2PX - MARGIN
                lines = []
                for p in pts:
                    lines += wrap_text("• " + p, x1 - x0, SMALL_FONT, max_lines=999)
                y = row_bands[r][1] - (3.3 * len(lines) + 2.5) + 1.6
                for li, ln in enumerate(lines):
                    svg.text(x0, y + li * 3.3, ln, size=SMALL_FONT, anchor="start",
                             fill="#111111", halos=False)
            svg.end_group()
    else:
        for e in ir["entities"]:
            draw_label(e)
    svg.end_group()

    # legend and annotations live in a reserved strip below the drawing
    legend = ir.get("legend") or []
    canvas_w = svg.w / MM2PX
    canvas_h = svg.h / MM2PX
    entry_h = 4.6
    legend_band = (3.0 + entry_h * len(legend) + 4.0) if legend else 0.0
    notes = []
    for u in ir.get("uncertainty", [])[:3]:
        item = u.get("item", "")
        issue = u.get("issue", "")
        dec = u.get("decision", "")
        txt = "未定: " + item
        if issue:
            txt += "（" + issue + "）"
        if dec:
            txt += "；处置: " + dec
        notes.append(txt)
    if ir.get("edit_log"):
        el = ir["edit_log"][0]
        notes.append("改动 %d 处: %s" % (len(ir["edit_log"]), el.get("after", "")))
    note_band = 7.5 if notes else 0.0
    legend_top = canvas_h - legend_band

    if legend:
        svg.group("layer-legend")
        svg.box({"id": "legend-box"}, MARGIN + 2.0, legend_top, 46.0,
                legend_band - 2.0, "#fafafa", stroke="#cccccc")
        for i, lg in enumerate(legend):
            y0 = legend_top + 4.0 + i * entry_h
            color = lg.get("style", {}).get("color", "#444444")
            dash = lg.get("style", {}).get("dash", "")
            if lg.get("glyph") == "box":
                svg.box({"id": "lg"}, MARGIN + 3.5, y0 - 1.4, 5.0, 2.8, color,
                        stroke="#555555", rx=0.8)
            elif lg.get("glyph") == "diamond":
                svg.diamond(MARGIN + 4.5, y0 - 1.2, 4.5, 2.4, color)
            else:
                svg.line(MARGIN + 3.0, y0, MARGIN + 9.0, y0, color, dash=dash,
                         arrow=lg.get("kind"))
            svg.text(MARGIN + 11.5, y0, lg.get("key", ""), size=SMALL_FONT,
                     anchor="start")
        svg.end_group()

    if notes:
        svg.group("layer-annotations")
        nx = MARGIN + 52.0
        nw = canvas_w - MARGIN * 2 - 52.0
        ny = legend_top - 3.0 if legend else canvas_h - 4.0
        lines = wrap_text("注意: " + "；".join(notes), nw, SMALL_FONT, max_lines=2)
        for li, ln in enumerate(lines):
            svg.text(nx, ny - (len(lines) - 1 - li) * 3.2, ln, size=SMALL_FONT,
                     anchor="start", fill="#8a6d3b", halos=False)
        svg.end_group()


def nice_step(span, n):
    """Pick a step from 1/2/2.5/5 x 10^k so that span/step <= n*1.2."""
    if span <= 0:
        return 1
    raw = span / max(n, 1)
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw:
            return m * mag
    return 10 * mag


def render_chart(ir, svg):
    data = ir.get("data", {})
    series = data.get("series") or []
    axes = data.get("axes", {})
    chart = data.get("chart", "bar")
    xlabel = axes.get("x_label", "")
    ylabel = axes.get("y_label", "")
    margin_l, margin_r, margin_t, margin_b = 26.0, 12.0, 12.0, 18.0
    W = svg.w / MM2PX
    H = svg.h / MM2PX
    plot_w = W - margin_l - margin_r
    plot_h = H - margin_t - margin_b
    xs_all, ys_all, yhi_all, ylo_all = [], [], [], []
    for s in series:
        xs_all += [float(v) for v in s.get("x", [])]
        ys_all += [float(v) for v in s.get("y", [])]
        errs = [float(v) for v in (s.get("yerr") or [])]
        if errs and len(errs) == len(s.get("y", [])):
            yhi_all += [y + e for y, e in zip(ys_all[-len(errs):], errs)]
            ylo_all += [y - e for y, e in zip(ys_all[-len(errs):], errs)]
    if not xs_all or not ys_all:
        warn("chart has no numeric data; nothing plotted")
        return
    xmin, xmax = min(xs_all), max(xs_all)
    ymin = min(ys_all + ylo_all + [0])
    ymax = max(ys_all + yhi_all)
    if ymin == ymax:
        ymin, ymax = ymin - 1, ymax + 1
    headroom = (ymax - ymin) * 0.08
    ymax += headroom
    if xmin == xmax:
        xmin, xmax = xmin - 1, xmax + 1
    if chart != "line" and len(xs_all) >= 2:
        # pad the x range so the outer bars (incl. error caps) fit inside
        n = max(len(s.get("x", [])) for s in series)
        span = xmax - xmin
        cell = span / (n - 1) if n > 1 else 1.0
        pad = cell * 0.5 * max(len(series), 1)
        xmin, xmax = xmin - pad, xmax + pad
    xran = xmax - xmin
    yran = ymax - ymin

    def px(xv):
        return margin_l + (xv - xmin) / xran * plot_w

    def py(yv):
        return margin_t + plot_h - (yv - ymin) / yran * plot_h

    svg.group("layer-chart-frame")
    svg.line(margin_l, margin_t + plot_h, W - margin_r, margin_t + plot_h, "#333333", 1.2)
    svg.line(margin_l, margin_t, margin_l, margin_t + plot_h, "#333333", 1.2)
    # x ticks: category values for bars, linear ticks for lines
    if chart != "line":
        xticks = sorted(set(xs_all))
    else:
        nxt = min(8, max(3, int(plot_w / 30)))
        xticks = [xmin + xran * i / nxt for i in range(nxt + 1)]
    for xv in xticks:
        svg.line(px(xv), margin_t + plot_h, px(xv), margin_t + plot_h + 1.4, "#666666", 0.8)
        svg.text(px(xv), margin_t + plot_h + 3.4, fmt_num(xv), size=SMALL_FONT)
    nyt = min(6, max(3, int(plot_h / 24)))
    ystep = nice_step(yran, nyt - 1)
    yv = math.ceil(ymin / ystep) * ystep
    while yv <= ymax + 1e-9:
        svg.line(margin_l - 1.4, py(yv), margin_l, py(yv), "#666666", 0.8)
        svg.text(margin_l - 2.6, py(yv), fmt_num(yv), size=SMALL_FONT, anchor="end")
        yv += ystep
    if xlabel:
        xfull = xlabel + (" (%s)" % axes["x_unit"]) if axes.get("x_unit") else xlabel
        svg.text(margin_l + plot_w / 2, H - 4.0, xfull, size=SMALL_FONT)
    if ylabel:
        yfull = ylabel + (" (%s)" % axes["y_unit"]) if axes.get("y_unit") else ylabel
        svg.text(1.2, margin_t + plot_h / 2, yfull, size=SMALL_FONT, anchor="start",
                 fill="#333333")
    svg.end_group()

    svg.group("layer-chart-series")
    palette = ["#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#8c564b"]
    nseries = len(series)
    for si, s in enumerate(series):
        color = s.get("style", {}).get("color") or palette[si % len(palette)]
        xs = [float(v) for v in s.get("x", [])]
        ys = [float(v) for v in s.get("y", [])]
        errs = [float(v) for v in (s.get("yerr") or [])]
        offset = 0.0
        if chart == "line":
            pts = " ".join("%.2f,%.2f" % (px(x) * MM2PX, py(y) * MM2PX) for x, y in zip(xs, ys))
            svg.parts.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="1.6" '
                             'stroke-linejoin="round"/>' % (pts, color))
            for x, y in zip(xs, ys):
                svg.circle(px(x), py(y), 1.0, color, stroke=color)
        else:  # bars
            if len(xs) == 1:
                bar_w = plot_w * 0.25
            else:
                span = max(xs) - min(xs)
                cell = span / (len(xs) - 1) if len(xs) > 1 else 1.0
                bar_w = min(plot_w / max(len(xs), 1) * 0.55, cell * 0.8) / max(nseries, 1)
            offset = (si - (nseries - 1) / 2.0) * bar_w
            show_vals = sum(len(s.get("x", [])) for s in series) <= 12
            for x, y in zip(xs, ys):
                xc = px(x) + offset
                y0 = py(0 if (ymin <= 0 <= ymax) else ymin)
                svg.box({"id": "bar"}, xc - bar_w / 2, min(py(y), y0), bar_w,
                        abs(y0 - py(y)), color, stroke=color)
                if show_vals:
                    svg.text(xc, min(py(y), y0) - 1.4, fmt_num(y), size=2.6, fill="#333333",
                             halos=False)
        if errs and len(errs) == len(xs):
            for x, y, e in zip(xs, ys, errs):
                yhi, ylo = py(y + e), py(y - e)
                xp = px(x) + offset
                svg.line(xp, yhi, xp, ylo, color, 1.0)
                svg.line(xp - 1.0, yhi, xp + 1.0, yhi, color, 1.0)
                svg.line(xp - 1.0, ylo, xp + 1.0, ylo, color, 1.0)
    svg.end_group()

    svg.group("layer-chart-legend")
    legend = ir.get("legend") or []
    lx = W - 52.0
    ly = H - 12.0
    for i, lg in enumerate(legend):
        color = lg.get("style", {}).get("color", "#444444")
        svg.line(lx, ly + i * 4.4, lx + 6.0, ly + i * 4.4, color)
        svg.text(lx + 8.0, ly + i * 4.4, lg.get("key", ""), size=SMALL_FONT, anchor="start")
    svg.end_group()


def fmt_num(v):
    a = abs(v)
    if a == 0:
        return "0"
    if a >= 10000 or a < 0.001:
        return "%.1e" % v
    return ("%g" % round(v, 4))


# ------------------------------------------------- matplotlib fallback
def render_matplotlib_fallback(ir, out_dir, font_family, dpi):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
    except ImportError:
        return None
    fam = font_family.split(",")[0].strip("'")
    plt.rcParams["font.family"] = [fam, "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    if ir.get("meta", {}).get("figure_kind") == "chart":
        data = ir.get("data", {})
        series = data.get("series") or []
        axes = data.get("axes", {})
        fig, ax = plt.subplots(figsize=(8, 5))
        labels = None
        for si, s in enumerate(series):
            xs = [float(v) for v in s.get("x", [])]
            ys = [float(v) for v in s.get("y", [])]
            errs = [float(v) for v in (s.get("yerr") or [])] or None
            color = s.get("style", {}).get("color")
            if data.get("chart") == "line":
                ax.errorbar(xs, ys, yerr=errs, label=s.get("name"), color=color, marker="o")
            else:
                labels = labels or [str(x) for x in xs]
                span = (max(xs) - min(xs)) if len(xs) > 1 else 1
                w = min(0.8 / max(len(series), 1), span * 0.8 / max(len(xs), 1))
                off = (si - (len(series) - 1) / 2.0) * w
                ax.bar([x + off for x in xs], ys, width=w * 0.9, yerr=errs,
                       label=s.get("name"), color=color)
        ax.set_xlabel(axes.get("x_label", ""))
        ax.set_ylabel(axes.get("y_label", ""))
        ax.legend()
        ax.grid(axis="y", linestyle=":", alpha=0.6)
        fig.savefig(os.path.join(out_dir, "diagram.png"), dpi=dpi, facecolor="white",
                    bbox_inches="tight")
        fig.savefig(os.path.join(out_dir, "diagram.pdf"), facecolor="white",
                    bbox_inches="tight")
        plt.close(fig)
        return "matplotlib"

    ents = {e["id"]: e for e in ir["entities"]}
    pos, (cw, ch), rows, row_bands, col_bands, row_pt_h = assign_positions(ir)
    fig, ax = plt.subplots(figsize=(cw / 25.4, ch / 25.4))
    ax.set_xlim(0, cw)
    ax.set_ylim(ch, 0)
    ax.axis("off")
    for r in ir["relations"]:
        if r["from"] not in pos or r["to"] not in pos:
            continue
        fx, fy, fw, fh = pos[r["from"]]
        tx, ty, tw, th = pos[r["to"]]
        kind = r.get("kind", "sequence")
        color = r.get("style", {}).get("color") or FLOW_COLOR.get(kind, "#444444")
        dash = r.get("style", {}).get("dash") or FLOW_DASH.get(kind, "")
        ls = "--" if dash else "-"
        ar = FancyArrowPatch((fx + fw / 2, fy + fh / 2), (tx + tw / 2, ty + th / 2),
                             arrowstyle="-|>", mutation_scale=12, color=color, linestyle=ls, lw=1.2)
        ax.add_patch(ar)
        if r.get("label"):
            ax.text((fx + fw / 2 + tx + tw / 2) / 2, (fy + fh / 2 + ty + th / 2) / 2 - 1.5,
                    r["label"], fontsize=7, ha="center", color=color)
    for e in ir["entities"]:
        x, y, w, h = pos[e["id"]]
        cat = e.get("category", "unit")
        fill = e.get("style", {}).get("fill") or ENTITY_FILL.get(cat, "#eeeeee")
        if cat == "decision":
            ax.add_patch(plt.Polygon([(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h),
                                      (x, y + h / 2)], closed=True, facecolor=fill,
                                     edgecolor="#555555"))
        else:
            ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3",
                                        facecolor=fill, edgecolor="#555555"))
        ax.text(x + w / 2, y + h / 2, e.get("label", e["id"]), ha="center", va="center",
                fontsize=8)
    fig.savefig(os.path.join(out_dir, "diagram.png"), dpi=dpi, bbox_inches="tight",
                facecolor="white")
    fig.savefig(os.path.join(out_dir, "diagram.pdf"), bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return "matplotlib"


# ------------------------------------------------------------- converters
def find_exe(names):
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def png_from_svg(svg_path, png_path, dpi, font_family):
    scale = dpi / 96.0
    # 1. cairosvg
    try:
        import cairosvg
        cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), dpi=dpi)
        return "cairosvg"
    except Exception:
        pass
    # 2. chromium headless screenshot
    for chrome in ("chromium", "chromium-browser", "google-chrome", "chrome"):
        exe = find_exe([chrome])
        if not exe:
            continue
        try:
            subprocess.run([exe, "--headless", "--disable-gpu", "--no-sandbox",
                            "--force-device-scale-factor=%.4f" % scale,
                            "--screenshot=%s" % png_path,
                            "--window-size=%d,%d" % (int(svg_w_mm(svg_path) * 3.7795),
                                                     int(svg_h_mm(svg_path) * 3.7795)),
                            "file://" + str(svg_path)],
                           check=True, timeout=120, capture_output=True)
            if os.path.exists(png_path):
                return "chromium"
        except Exception:
            pass
    # 3. inkscape
    exe = find_exe(["inkscape"])
    if exe:
        try:
            subprocess.run([exe, "--export-type=png", "--export-dpi=%d" % dpi,
                            "--export-filename=%s" % png_path, str(svg_path)],
                           check=True, timeout=120, capture_output=True)
            if os.path.exists(png_path):
                return "inkscape"
        except Exception:
            pass
    # 4. rsvg-convert
    exe = find_exe(["rsvg-convert"])
    if exe:
        try:
            subprocess.run([exe, "-z", "%.4f" % scale, "-o", str(png_path), str(svg_path)],
                           check=True, timeout=120, capture_output=True)
            if os.path.exists(png_path):
                return "rsvg-convert"
        except Exception:
            pass
    return None


def pdf_from_svg(svg_path, pdf_path, font_family):
    try:
        import cairosvg
        cairosvg.svg2pdf(url=str(svg_path), write_to=str(pdf_path))
        return "cairosvg"
    except Exception:
        pass
    for chrome in ("chromium", "chromium-browser", "google-chrome", "chrome"):
        exe = find_exe([chrome])
        if not exe:
            continue
        try:
            subprocess.run([exe, "--headless", "--disable-gpu", "--no-sandbox",
                            "--print-to-pdf=%s" % pdf_path, "file://" + str(svg_path)],
                           check=True, timeout=120, capture_output=True)
            if os.path.exists(pdf_path):
                return "chromium"
        except Exception:
            pass
    exe = find_exe(["inkscape"])
    if exe:
        try:
            subprocess.run([exe, "--export-type=pdf", "--export-filename=%s" % pdf_path,
                            str(svg_path)], check=True, timeout=120, capture_output=True)
            if os.path.exists(pdf_path):
                return "inkscape"
        except Exception:
            pass
    exe = find_exe(["rsvg-convert"])
    if exe:
        try:
            subprocess.run([exe, "-f", "pdf", "-o", str(pdf_path), str(svg_path)],
                           check=True, timeout=120, capture_output=True)
            if os.path.exists(pdf_path):
                return "rsvg-convert"
        except Exception:
            pass
    exe = find_exe(["libreoffice", "soffice"])
    if exe:
        try:
            subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir",
                            str(pdf_path.parent), str(svg_path)],
                           check=True, timeout=180, capture_output=True)
            target = pdf_path.parent / (svg_path.stem + ".pdf")
            if target.exists():
                if target != pdf_path:
                    shutil.move(str(target), str(pdf_path))
                return "libreoffice"
        except Exception:
            pass
    return None


def svg_w_mm(path):
    m = re.search(rb'width="([\d.]+)mm"', open(path, "rb").read())
    return float(m.group(1)) if m else 210.0


def svg_h_mm(path):
    m = re.search(rb'height="([\d.]+)mm"', open(path, "rb").read())
    return float(m.group(1)) if m else 297.0


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(26)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w = int.from_bytes(head[16:20], "big")
    h = int.from_bytes(head[20:24], "big")
    return w, h


# ------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Render sci-diagram IR to SVG/PNG/PDF")
    ap.add_argument("--ir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--title", default=None)
    ap.add_argument("--font", default="auto")
    ap.add_argument("--dpi", type=int, default=200)
    args = ap.parse_args()

    ir = normalize_ir(json.load(open(args.ir, encoding="utf-8")))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title or ir.get("meta", {}).get("title") or ""
    font_family = args.font if args.font != "auto" else find_cjk_font()

    warnings = []
    kind = ir.get("meta", {}).get("figure_kind", "process")

    if kind == "chart":
        w_mm = float(ir.get("meta", {}).get("canvas", {}).get("width_mm", 160))
        h_mm = float(ir.get("meta", {}).get("canvas", {}).get("height_mm", 100))
        svg = SVG(w_mm, h_mm, title, font_family)
        render_chart(ir, svg)
    else:
        pos, (cw, ch), rows, row_bands, col_bands, row_pt_h = assign_positions(ir)
        ch += strip_height(ir)
        svg = SVG(cw, ch, title, font_family)
        render_boxflow(ir, svg, pos, rows, row_bands, col_bands, row_pt_h)

    svg.metadata(json.dumps(ir, ensure_ascii=False))
    svg_path = out_dir / "diagram.svg"
    svg_path.write_text(svg.finish(), encoding="utf-8")

    report = {"files": {"svg": str(svg_path), "svg_bytes": svg_path.stat().st_size},
              "font_family": font_family, "dpi": args.dpi, "warnings": warnings}

    png_path = out_dir / "diagram.png"
    pdf_path = out_dir / "diagram.pdf"
    converter = png_from_svg(svg_path, png_path, args.dpi, font_family)
    if converter:
        report["png_converter"] = converter
        report["files"]["png"] = str(png_path)
        sz = png_size(png_path)
        if sz:
            report["png_pixels"] = list(sz)
    else:
        warnings.append("no SVG->PNG converter found")
    conv2 = pdf_from_svg(svg_path, pdf_path, font_family)
    if conv2:
        report["pdf_converter"] = conv2
        report["files"]["pdf"] = str(pdf_path)
    else:
        warnings.append("no SVG->PDF converter found")

    # matplotlib fallback for missing raster/vector exports
    if not converter or not conv2:
        used = render_matplotlib_fallback(ir, out_dir, font_family, args.dpi)
        if used:
            report["fallback"] = used
            report["files"]["png"] = str(png_path)
            report["files"]["pdf"] = str(pdf_path)
            report["png_converter"] = report.get("png_converter") or "matplotlib"
            report["pdf_converter"] = report.get("pdf_converter") or "matplotlib"
        else:
            warnings.append("matplotlib fallback unavailable")

    report["warnings"] = sorted(set(list(_LAYOUT_WARNINGS) + warnings))
    (out_dir / "render_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not os.path.exists(png_path) or not os.path.exists(pdf_path):
        sys.exit(2)
    sys.exit(0 if not warnings else 0)


if __name__ == "__main__":
    main()
