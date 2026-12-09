#!/usr/bin/env python3
"""
bio-pathway renderer: IR JSON -> layered editable SVG + PNG + PDF.

Biological mechanism / pathway layout: compartment bands stacked vertically
(extracellular -> membrane -> cytosol -> nucleus, as ordered in the IR), entities
placed inside their compartment ordered left-to-right by pathway rank, edges drawn
with SBGN-inspired glyphs (activation = open arrowhead, inhibition = T-bar,
catalysis/modification = circle at enzyme, binding = dot, transport = filled
arrowhead crossing compartment borders, feedback = curved path back to an earlier
node with +/- sign). Legend is auto-generated from the glyphs/shapes/colours
actually used (bidirectional with the figure). The full IR is embedded in
<metadata> so "figure -> data -> source" can be re-verified.

Pure-stdlib SVG generation; PNG/PDF via converter chain cairosvg -> chromium ->
inkscape -> rsvg-convert -> libreoffice -> matplotlib fallback.

Usage:
  python3 render.py --ir ir.json --out-dir out/ [--title T] [--font auto|NAME] [--dpi 200]
Exit code ALWAYS 0 (FORMULA-83): failures are reported inside render_report.json
("error" key) and bubbled into result.json (status/limits), never via exit code.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

MM2PX = 3.7795275590551185  # px per mm at 96 dpi (CSS)

# ---------------------------------------------------------- glyph conventions
EDGE_COLOR = {
    "activation": "#2ca02c",     # open arrowhead
    "inhibition": "#d62728",     # T-bar
    "binding":    "#444444",     # filled dot, no arrowhead
    "catalysis":  "#9467bd",     # circle at enzyme + open arrowhead
    "modification": "#8c564b",   # circle at enzyme + open arrowhead + state badge
    "recruitment": "#1f77b4",    # dashed + open arrowhead
    "transport":  "#ff7f0e",     # filled arrowhead crossing compartment border
    "conversion": "#444444",     # process square on edge + filled arrowhead
    "sequence":   "#555555",     # plain arrow
    "feedback":   "#e377c2",     # curved path back, +/- sign at target
    "containment": "#8c564b",    # dotted, no arrowhead
}
EDGE_NAME = {
    "activation": "激活 Activation", "inhibition": "抑制 Inhibition",
    "binding": "结合 Binding", "catalysis": "催化 Catalysis",
    "modification": "修饰 Modification", "recruitment": "募集 Recruitment",
    "transport": "转运 Transport", "conversion": "转化 Conversion",
    "sequence": "顺序 Sequence", "feedback": "反馈 Feedback",
    "containment": "包含 Containment",
}
# strength -> dash pattern
STRENGTH_DASH = {"direct": "", "indirect": "6,4", "inferred": "2,2"}

ENTITY_FILL = {
    "gene": "#dbe9f6", "mrna": "#dbe9f6", "protein": "#dbe9f6",
    "complex": "#e2efda", "family": "#fdf6e3", "cell_type": "#fdebd3",
    "ligand": "#fce8d5", "metabolite": "#fce8d5", "state": "#fff2c9",
    "note": "#ffffff",
}
ENTITY_NAME = {
    "gene": "基因 Gene", "mrna": "mRNA", "protein": "蛋白 Protein",
    "complex": "复合物 Complex", "family": "家族 Family",
    "cell_type": "细胞类型 Cell type", "ligand": "配体 Ligand",
    "metabolite": "代谢物 Metabolite", "state": "状态 State",
    "note": "注释 Note",
}
ENTITY_SHAPE = {
    "gene": "stadium", "mrna": "parallelogram", "protein": "rounded",
    "complex": "rounded2", "family": "dashed", "cell_type": "ellipse",
    "ligand": "circle", "metabolite": "circle", "state": "pill",
    "note": "note",
}

FONT_SIZE = 3.6       # mm (~10.2pt at 96dpi)
SMALL_FONT = 3.0
BADGE_FONT = 2.8
MARGIN = 12.0
COL_GAP = 12.0
ROW_GAP = 10.0
NODE_MIN_W = 20.0
NODE_MIN_H = 11.0
COMP_PAD = 6.0        # inner padding of compartment band
COMP_LABEL_W = 16.0   # width of compartment side label


def warn(msg):
    print("[render:warning]", msg, file=sys.stderr)


def fail(msg):
    print("[render:error]", msg, file=sys.stderr)
    sys.exit(1)


# ------------------------------------------------------------- text utils
def text_width_mm(s, font_mm=FONT_SIZE):
    w = 0.0
    for ch in s:
        if ord(ch) > 0x2E80:
            w += font_mm
        elif ch in "il.,'|:;! ":
            w += 0.30 * font_mm
        else:
            w += 0.55 * font_mm
    return w


def wrap_text(s, max_mm, font_mm=FONT_SIZE, max_lines=3):
    if not s:
        return [""]
    tokens = re.findall(r"[A-Za-z0-9%°.,;\-+/()]+|\s+|[\u4e00-\u9fff]|[^\s]", s)
    lines, cur = [], ""
    for i, tok in enumerate(tokens):
        cand = cur + tok
        if cur and text_width_mm(cand, font_mm) > max_mm:
            lines.append(cur.rstrip())
            cur = tok
            if len(lines) == max_lines:
                lines.append("…")
                return lines[:max_lines]
        else:
            cur = cand
    lines.append(cur.rstrip())
    return lines[:max_lines]


def find_cjk_font():
    candidates = []

    def add(name):
        name = re.sub(r"\s+", " ", name.strip())
        if not name or len(name) > 60:
            return
        for ch in name:
            o = ord(ch)
            if not ((32 <= o <= 126) or (0x3400 <= o <= 0x9FFF) or (0xF900 <= o <= 0xFAFF)):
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
            if os.path.exists(os.path.join(windir, "Fonts", name)):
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


# ------------------------------------------------------------ SVG builder
class SVG:
    def __init__(self, w_mm, h_mm, title, font_family):
        self.parts = []
        self.w, self.h, self.ff = w_mm, h_mm, font_family
        self.body = []
        self.title = title

    def open_group(self, gid, attrs=None):
        extra = "".join(' %s="%s"' % (k, str(v)) for k, v in (attrs or {}).items())
        self.body.append('<g id="%s"%s>' % (gid, extra))

    def close_group(self):
        self.body.append("</g>")

    def add(self, s):
        self.body.append(s)

    def metadata(self, ir_json):
        self.body.append('<metadata id="ir-metadata"><ir>%s</ir></metadata>'
                         % escape(ir_json))

    def count_groups(self):
        return sum(1 for s in self.body if isinstance(s, str) and s.startswith('<g '))

    def finish(self):
        head = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<svg xmlns="http://www.w3.org/2000/svg" width="%.2fmm" height="%.2fmm" '
                'viewBox="0 0 %.2f %.2f" font-family="%s" font-size="%.2f">'
                % (self.w, self.h, self.w, self.h, self.ff, FONT_SIZE))
        title = ('<title>%s</title>' % escape(self.title)) if self.title else ""
        return head + "\n" + title + "\n" + "\n".join(self.body) + "\n</svg>\n"


def rect(x, y, w, h, fill="#ffffff", stroke="#555555", sw=0.35, rx=1.5,
         dash=None, opacity=None):
    s = '<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%.2f" fill="%s" stroke="%s" stroke-width="%.2f"' % (
        x, y, w, h, rx, fill, stroke, sw)
    if dash:
        s += ' stroke-dasharray="%s"' % dash
    if opacity is not None:
        s += ' opacity="%.2f"' % opacity
    return s + "/>"


def text(x, y, s, size=FONT_SIZE, anchor="middle", italic=False, fill="#111111",
         bold=False, cls=None):
    t = '<text x="%.2f" y="%.2f" font-size="%.2f" text-anchor="%s" fill="%s"' % (
        x, y, size, anchor, fill)
    if italic:
        t += ' font-style="italic"'
    if bold:
        t += ' font-weight="bold"'
    if cls:
        t += ' class="%s"' % cls
    return t + ">" + escape(s) + "</text>"


def line(x1, y1, x2, y2, color, sw=0.45, dash=None):
    s = '<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="%.2f"' % (
        x1, y1, x2, y2, color, sw)
    if dash:
        s += ' stroke-dasharray="%s"' % dash
    return s + "/>"


def poly(points, fill="#ffffff", stroke="#444444", sw=0.4, dash=None):
    p = " ".join("%.2f,%.2f" % (x, y) for x, y in points)
    s = '<polygon points="%s" fill="%s" stroke="%s" stroke-width="%.2f"' % (
        p, fill, stroke, sw)
    if dash:
        s += ' stroke-dasharray="%s"' % dash
    return s + "/>"


def circle(cx, cy, r, fill="#ffffff", stroke="#444444", sw=0.4):
    return '<circle cx="%.2f" cy="%.2f" r="%.2f" fill="%s" stroke="%s" stroke-width="%.2f"/>' % (
        cx, cy, r, fill, stroke, sw)


def path(d, color, sw=0.45, dash=None, fill="none"):
    s = '<path d="%s" fill="%s" stroke="%s" stroke-width="%.2f"' % (d, fill, color, sw)
    if dash:
        s += ' stroke-dasharray="%s"' % dash
    return s + "/>"


# --------------------------------------------------------------- normalize
def normalize_ir(ir):
    for key in ("entities", "relations", "compartments", "steps", "legend"):
        if key not in ir:
            ir[key] = []
    for key in ("data", "meta", "layout"):
        if key not in ir:
            ir[key] = {}
    for key in ("encodings", "edit_log", "uncertainty"):
        if key not in ir:
            ir[key] = []
    return ir


PRIMARY_EDGES = {"activation", "inhibition", "catalysis", "modification",
                 "recruitment", "conversion", "sequence", "binding", "transport"}

compartment_of = {}   # entity id -> compartment id, set in main()
lane_used = {}        # compartment id -> number of lane edges drawn, reset in main()


def topo_rank(entities, relations):
    """Left-to-right rank per entity along primary edges (feedback/containment excluded)."""
    eids = [e["id"] for e in entities]
    indeg = {e: 0 for e in eids}
    adj = {e: [] for e in eids}
    for r in relations:
        if r.get("kind") in PRIMARY_EDGES and r["from"] in adj and r["to"] in adj \
                and r["to"] != r["from"]:
            adj[r["from"]].append(r["to"])
            indeg[r["to"]] += 1
    queue = [e for e in eids if indeg[e] == 0]
    rank = {}
    level = 0
    while queue:
        nxt = []
        for n in queue:
            rank[n] = level
            for m in adj[n]:
                indeg[m] -= 1
                if indeg[m] == 0:
                    nxt.append(m)
        queue = nxt
        level += 1
    rest = [e for e in eids if e not in rank]
    for e in rest:  # cycle: append at end (verify.py reports it)
        rank[e] = level
        level += 1
    return rank


def entity_size(e, italic):
    label = e.get("label", e["id"])
    lbl = ("? " if e.get("uncertain") else "") + label
    lines = wrap_text(lbl, 38.0, FONT_SIZE, max_lines=3)
    detail_lines = wrap_text(e.get("detail", ""), 38.0, SMALL_FONT, max_lines=2) \
        if e.get("detail") else []
    w = max(NODE_MIN_W, min(64.0, max([text_width_mm(x, FONT_SIZE) for x in lines] +
                                      [text_width_mm(x, SMALL_FONT) for x in detail_lines] +
                                      [0.0]) + 8.0))
    h = max(NODE_MIN_H, 5.2 * len(lines) + 4.0 * len(detail_lines) + 5.0)
    return w, h


def assign_layout(ir):
    """Returns {eid: [x, y, w, h]}, compartment band rects, canvas (w, h)."""
    meta = ir.get("meta", {})
    canvas = meta.get("canvas", {})
    cw = float(canvas.get("width_mm", 180))
    ents = ir.get("entities", [])
    comps = ir.get("compartments", []) or [
        {"id": "__default__", "label": "", "class": "generic"}]
    comp_by_id = {c["id"]: c for c in comps}
    rank = topo_rank(ents, ir.get("relations", []))
    members = {}
    for e in ents:
        cid = e.get("compartment") or "__default__"
        members.setdefault(cid, []).append(e)
    for cid, lst in members.items():
        lst.sort(key=lambda e: (rank.get(e["id"], 99), e["id"]))
    # assign row/col inside each compartment
    sizes = {e["id"]: entity_size(e, e.get("class") in ("gene", "mrna")) for e in ents}
    pos = {}
    bands = []   # [cid, y, h]
    y = MARGIN + (10.0 if meta.get("title") else 0.0)
    inner_w = cw - 2 * MARGIN - COMP_LABEL_W - 2 * COMP_PAD
    for c in comps:
        cid = c["id"]
        lst = members.get(cid, [])
        if not lst:
            bands.append([cid, y, 0.0])
            continue
        max_w = max(sizes[e["id"]][0] for e in lst)
        per_row = max(1, int((inner_w + COL_GAP) / (max_w + COL_GAP)))
        rows = [lst[i:i + per_row] for i in range(0, len(lst), per_row)]
        row_hs = [max(sizes[e["id"]][1] for e in row) for row in rows]
        band_h = COMP_PAD * 2 + sum(row_hs) + ROW_GAP * (len(rows) - 1) + 6.0
        bands.append([cid, y, band_h])
        yy = y + COMP_PAD + 2.0
        for row in rows:
            rh = max(sizes[e["id"]][1] for e in row)
            total_w = sum(sizes[e["id"]][0] for e in row) + COL_GAP * (len(row) - 1)
            xx = MARGIN + COMP_LABEL_W + COMP_PAD + max(0.0, (inner_w - total_w) / 2)
            for e in row:
                w, h = sizes[e["id"]]
                pos[e["id"]] = [xx, yy + (rh - h) / 2, w, h]
                xx += w + COL_GAP
            yy += rh + ROW_GAP
        y += band_h + 6.0
    ch = y - 6.0 + 6.0
    return pos, bands, comp_by_id, cw, ch


def strip_height(ir):
    """Extra canvas height for legend / annotation strips."""
    legend = ir.get("legend") or []
    used_kinds = {r.get("kind") for r in ir.get("relations", [])}
    used_classes = {e.get("class") for e in ir.get("entities", [])}
    used_states = {e["state"] for e in ir.get("entities", []) if e.get("state")}
    auto = len(used_kinds) + len(used_classes) + len(used_states)
    encs = [x for x in ir.get("encodings", []) if x.get("channel") in ("color", "width", "size", "shape")]
    n_items = auto + len(encs) + len(legend)
    rows = max(1, math.ceil(n_items / 3))
    lh = (4.0 + 6.5 + max(rows - 1, 0) * 6.0 + 4.0) if n_items else 0.0
    nh = 8.0 if (ir.get("uncertainty") or ir.get("edit_log")) else 0.0
    return lh + nh


# --------------------------------------------------------------- glyphs
def open_arrow(x, y, ang, size=2.6, color="#444444", sw=0.45):
    """V-shaped open arrowhead pointing along angle (radians)."""
    import math as m
    a1 = ang + m.pi - 0.42
    a2 = ang + m.pi + 0.42
    p1 = (x + size * m.cos(a1), y + size * m.sin(a1))
    p2 = (x + size * m.cos(a2), y + size * m.sin(a2))
    return ('<polyline points="%.2f,%.2f %.2f,%.2f %.2f,%.2f" fill="none" '
            'stroke="%s" stroke-width="%.2f"/>'
            % (p1[0], p1[1], x, y, p2[0], p2[1], color, sw))


def filled_arrow(x, y, ang, size=2.4, color="#444444"):
    import math as m
    a1 = ang + m.pi - 0.45
    a2 = ang + m.pi + 0.45
    p1 = (x + size * m.cos(a1), y + size * m.sin(a1))
    p2 = (x + size * m.cos(a2), y + size * m.sin(a2))
    return poly([p1, (x, y), p2], fill=color, stroke=color, sw=0.2)


def bar_head(x, y, ang, size=2.8, color="#444444", sw=0.6):
    """T-bar (inhibition) perpendicular to the edge direction."""
    import math as m
    a1 = ang + m.pi / 2
    p1 = (x + size * m.cos(a1), y + size * m.sin(a1))
    p2 = (x - size * m.cos(a1), y - size * m.sin(a1))
    return line(p1[0], p1[1], p2[0], p2[1], color, sw)


def trim_line(x1, y1, x2, y2, cut):
    """Shrink the line at its end by cut mm so glyphs sit on the node border."""
    import math as m
    dx, dy = x2 - x1, y2 - y1
    L = m.hypot(dx, dy)
    if L == 0:
        return x1, y1, x2, y2
    f = max(0.0, (L - cut) / L)
    return x1, y1, x1 + dx * f, y1 + dy * f


def edge_endpoints(pos, r):
    fx, fy, fw, fh = pos[r["from"]]
    tx, ty, tw, th = pos[r["to"]]
    return fx + fw / 2, fy + fh / 2, tx + tw / 2, ty + th / 2


def box_between(pos, x1, y1, x2, y2, skip):
    """True if any entity box (other than skip) intersects the corridor between
    the two points (straight-segment crossing test on the bounding boxes)."""
    xmin, xmax = min(x1, x2), max(x1, x2)
    ymin, ymax = min(y1, y2), max(y1, y2)
    for eid, (x, y, w, h) in pos.items():
        if eid in skip:
            continue
        bx1, by1, bx2, by2 = x, y, x + w, y + h
        if bx2 <= xmin or bx1 >= xmax or by2 <= ymin or by1 >= ymax:
            continue
        return True
    return False


def draw_edge(r, pos, ranks, cw, band_bottom):
    """Return (svg_fragments, sample, label_pos). Lane-routes edges that would
    cross intermediate entity boxes; feedback/backward edges curve via the right
    margin. Glyphs: SBGN-inspired (see module docstring)."""
    import math as m
    kind = r.get("kind", "sequence")
    color = (r.get("style") or {}).get("color") or EDGE_COLOR.get(kind, "#444444")
    strength = r.get("strength", "direct")
    dash = (r.get("style") or {}).get("dash") or STRENGTH_DASH.get(strength, "")
    sw = float((r.get("style") or {}).get("width", 0.5))
    x1, y1, x2, y2 = edge_endpoints(pos, r)
    fx, fy, fw, fh = pos[r["from"]]
    tx, ty, tw, th = pos[r["to"]]
    out = []
    backward = ranks.get(r["from"], 0) > ranks.get(r["to"], 0) and kind not in ("containment",)
    if kind == "feedback" or (backward and kind in PRIMARY_EDGES):
        # backward/feedback edges route through a lane below the source band and
        # enter the target from below (angle -pi/2); sign glyph at the target.
        y1b = fy + fh
        y2b = ty + th
        cid = compartment_of.get(r["from"], "")
        base = band_bottom.get(cid, None)
        if base is not None and base > max(y1b, y2b) + 3:
            n = lane_used.get(cid, 0)
            lane_y = base - 2.5 - 2.5 * n
            lane_used[cid] = n + 1
            out.append(line(x1, y1b, x1, lane_y, color, sw, dash))
            out.append(line(x1, lane_y, x2, lane_y, color, sw, dash))
            out.append(line(x2, lane_y, x2, y2b, color, sw, dash))
            sign = str(r.get("sign", "+1")) if kind == "feedback" else "+1"
            neg = (sign == "-1") or kind == "inhibition"
            if neg:
                out.append(bar_head(x2, y2b, -m.pi / 2, color=color, sw=sw + 0.2))
                out.append(text(x2 + 2.5, y2b - 4.0, "−", SMALL_FONT, fill=color))
            else:
                out.append(open_arrow(x2, y2b, -m.pi / 2, color=color, sw=sw))
                out.append(text(x2 + 2.5, y2b - 4.0, "+", SMALL_FONT, fill=color))
            return out, None, ((x1 + x2) / 2, lane_y - 1.5)
        # different bands: curve via the right margin (heads point left)
        d = "M %.2f %.2f C %.2f %.2f, %.2f %.2f, %.2f %.2f" % (
            x1, y1, cw - 14.0, y1, cw - 14.0, y2, x2, y2)
        out.append(path(d, color, sw, dash))
        sign = str(r.get("sign", "+1")) if kind == "feedback" else "+1"
        neg = (sign == "-1") or kind == "inhibition"
        if neg:
            out.append(bar_head(x2, y2, m.pi, color=color, sw=sw + 0.2))
            out.append(text(x2 - 6.0, y2 - 2.0, "−", SMALL_FONT, fill=color))
        else:
            out.append(open_arrow(x2, y2, m.pi, color=color, sw=sw))
            out.append(text(x2 - 6.0, y2 - 2.0, "+", SMALL_FONT, fill=color))
        return out, None, (cw - 12.0, (y1 + y2) / 2 + 1.2)
    # decide straight vs lane route
    same_row = abs(y1 - y2) < 2.0
    blocked = box_between(pos, x1, y1, x2, y2, {r["from"], r["to"]})
    src_bottom = band_bottom.get(compartment_of.get(r["from"], ""), fy + fh)
    lane_y = src_bottom - 2.5
    lane = False
    if not same_row or blocked:
        lane = True
    if lane and lane_y > min(y1, y2) + 2:
        cid = compartment_of.get(r["from"], "")
        n = lane_used.get(cid, 0)
        lane_y = src_bottom - 2.5 - 2.5 * n
        lane_used[cid] = n + 1
        # orthogonal route through a lane below the source band
        y1b = fy + fh
        y2b = ty + th
        if kind in ("containment", "binding"):
            out.append(line(x1, y1b, x1, lane_y, color, sw, dash))
            out.append(line(x1, lane_y, x2, lane_y, color, sw, dash))
            out.append(line(x2, lane_y, x2, y2b - 1.5, color, sw, dash))
            out.append(circle(x2, y2b - 2.6, 1.1, fill=color, stroke=color, sw=0.2))
            return out, ("line_dot", color, dash), ((x1 + x2) / 2, lane_y - 1.5)
        if kind == "catalysis" or kind == "modification":
            out.append(circle(x1, y1b, 1.5, fill="#ffffff", stroke=color, sw=sw))
            out.append(line(x1, y1b, x1, lane_y, color, sw, dash))
            out.append(line(x1, lane_y, x2, lane_y, color, sw, dash))
            out.append(line(x2, lane_y, x2, y2b, color, sw, dash))
            out.append(open_arrow(x2, y2b, -m.pi / 2, color=color, sw=sw))
            if kind == "modification" and r.get("mod"):
                out.append(text(x2 + 3.0, y2b - 4.0, r["mod"], BADGE_FONT, fill=color))
            return out, ("line_circle", color, dash), ((x1 + x2) / 2, lane_y - 1.5)
        if kind == "conversion":
            mx = (x1 + x2) / 2
            out.append(line(x1, y1b, x1, lane_y, color, sw, dash))
            out.append(line(x1, lane_y, mx - 2.5, lane_y, color, sw, dash))
            out.append(line(mx + 2.5, lane_y, x2, lane_y, color, sw, dash))
            out.append(rect(mx - 2.5, lane_y - 2.5, 5.0, 5.0, fill="#ffffff",
                            stroke=color, sw=sw, rx=0.6))
            out.append(line(x2, lane_y, x2, y2b, color, sw, dash))
            out.append(filled_arrow(x2, y2b, -m.pi / 2, color=color))
            return out, ("line_square", color, dash), ((x1 + x2) / 2, lane_y - 1.5)
        out.append(line(x1, y1b, x1, lane_y, color, sw, dash))
        out.append(line(x1, lane_y, x2, lane_y, color, sw, dash))
        out.append(line(x2, lane_y, x2, y2b, color, sw, dash))
        ang = -m.pi / 2  # final segment points up into the target
        if kind == "inhibition":
            out.append(bar_head(x2, y2b, ang, color=color, sw=sw + 0.2))
            return out, ("line_bar", color, dash), ((x1 + x2) / 2, lane_y - 1.5)
        if kind in ("activation", "recruitment"):
            out.append(open_arrow(x2, y2b, ang, color=color, sw=sw))
            return out, ("line_open", color, dash), ((x1 + x2) / 2, lane_y - 1.5)
        out.append(filled_arrow(x2, y2b, ang, color=color))
        return out, ("line_filled", color, dash), ((x1 + x2) / 2, lane_y - 1.5)
    # straight edge
    ang = m.atan2(y2 - y1, x2 - x1)
    if kind in ("containment", "binding"):
        lx1, ly1, lx2, ly2 = trim_line(x1, y1, x2, y2, 0.0)
        out.append(line(lx1, ly1, lx2, ly2, color, sw, dash))
        out.append(circle(x2 - 2.2 * m.cos(ang), y2 - 2.2 * m.sin(ang), 1.1,
                          fill=color, stroke=color, sw=0.2))
        return out, ("line_dot", color, dash), ((x1 + x2) / 2, (y1 + y2) / 2 - 1.6)
    if kind == "catalysis" or kind == "modification":
        cut = 5.5
        lx1, ly1, lx2, ly2 = trim_line(x1, y1, x2, y2, cut)
        out.append(line(lx1 + 3.0 * m.cos(ang), ly1 + 3.0 * m.sin(ang), lx2, ly2,
                        color, sw, dash))
        out.append(circle(x1 + 3.0 * m.cos(ang), y1 + 3.0 * m.sin(ang), 1.5,
                          fill="#ffffff", stroke=color, sw=sw))
        out.append(open_arrow(x2, y2, ang, color=color, sw=sw))
        if kind == "modification" and r.get("mod"):
            out.append(text(x2 + 3.0, y2 - 2.5, r["mod"], BADGE_FONT, fill=color))
        return out, ("line_circle", color, dash), ((x1 + x2) / 2, (y1 + y2) / 2 - 1.6)
    if kind == "conversion":
        cut = 5.5
        lx1, ly1, lx2, ly2 = trim_line(x1, y1, x2, y2, cut)
        mx, my = (lx1 + lx2) / 2, (ly1 + ly2) / 2
        out.append(line(lx1, ly1, mx - 2.5, my, color, sw, dash))
        out.append(line(mx + 2.5, my, lx2, ly2, color, sw, dash))
        out.append(rect(mx - 2.5, my - 2.5, 5.0, 5.0, fill="#ffffff", stroke=color,
                        sw=sw, rx=0.6))
        out.append(filled_arrow(x2, y2, ang, color=color))
        return out, ("line_square", color, dash), ((x1 + x2) / 2, (y1 + y2) / 2 - 1.6)
    cut = 3.5
    lx1, ly1, lx2, ly2 = trim_line(x1, y1, x2, y2, cut)
    out.append(line(lx1, ly1, lx2, ly2, color, sw, dash))
    if kind == "inhibition":
        out.append(bar_head(x2, y2, ang, color=color, sw=sw + 0.2))
        return out, ("line_bar", color, dash), ((x1 + x2) / 2, (y1 + y2) / 2 - 1.6)
    if kind in ("activation", "recruitment"):
        out.append(open_arrow(x2, y2, ang, color=color, sw=sw))
        return out, ("line_open", color, dash), ((x1 + x2) / 2, (y1 + y2) / 2 - 1.6)
    out.append(filled_arrow(x2, y2, ang, color=color))
    return out, ("line_filled", color, dash), ((x1 + x2) / 2, (y1 + y2) / 2 - 1.6)


# --------------------------------------------------------- entity drawing
def draw_entity(e, x, y, w, h):
    cls = e.get("class", "protein")
    fill = (e.get("style") or {}).get("fill") or ENTITY_FILL.get(cls, "#dbe9f6")
    stroke = (e.get("style") or {}).get("stroke") or "#4a6fa5"
    sw = 0.4
    dash = "4,3" if e.get("uncertain") else None
    if cls == "family":
        dash = dash or "5,3"
    shape = (e.get("style") or {}).get("shape") or ENTITY_SHAPE.get(cls, "rounded")
    italic = cls in ("gene", "mrna") or bool((e.get("style") or {}).get("italic"))
    out = []
    cx, cy = x + w / 2, y + h / 2
    if shape == "ellipse":
        out.append('<ellipse cx="%.2f" cy="%.2f" rx="%.2f" ry="%.2f" fill="%s" stroke="%s" stroke-width="%.2f"%s/>'
                   % (cx, cy, w / 2, h / 2, fill, stroke, sw,
                      (' stroke-dasharray="%s"' % dash) if dash else ""))
    elif shape == "circle":
        r = min(w, h) / 2
        out.append(circle(cx, cy, r, fill, stroke, sw))
    elif shape == "parallelogram":
        off = 5.0
        pts = [(x + off, y), (x + w, y), (x + w - off, y + h), (x, y + h)]
        out.append(poly(pts, fill=fill, stroke=stroke, sw=sw, dash=dash))
    elif shape == "pill":
        out.append(rect(x, y, w, h, fill, stroke, sw, rx=h / 2, dash=dash))
    elif shape == "rounded2":
        out.append(rect(x, y, w, h, fill, stroke, sw, rx=2.0, dash=dash))
        out.append(rect(x + 1.4, y + 1.4, w - 2.8, h - 2.8, fill="none",
                        stroke=stroke, sw=0.3, rx=1.4))
    elif shape == "dashed":
        out.append(rect(x, y, w, h, fill, stroke, sw, rx=2.0, dash="5,3"))
    elif shape == "stadium":
        out.append(rect(x, y, w, h, fill, stroke, sw, rx=min(w, h) / 2, dash=dash))
    elif shape == "note":
        return []
    else:
        out.append(rect(x, y, w, h, fill, stroke, sw, rx=2.0, dash=dash))
    label = e.get("label", e["id"])
    if e.get("uncertain"):
        label = "? " + label
    lines = wrap_text(label, w - 4.0, FONT_SIZE, max_lines=3)
    ly = cy - 2.6 * (len(lines) - 1) / 2 + 1.2
    for ln in lines:
        out.append(text(cx, ly, ln, FONT_SIZE, italic=italic))
        ly += 5.2
    if e.get("detail"):
        dl = wrap_text(e["detail"], w - 4.0, SMALL_FONT, max_lines=2)
        dy = cy + 2.6 * (len(lines)) / 2 + 2.0
        for ln in dl:
            out.append(text(cx, dy, ln, SMALL_FONT, fill="#555555"))
            dy += 4.0
    if e.get("state"):
        bw = text_width_mm(e["state"], BADGE_FONT) + 4.0
        out.append(rect(x + w - bw - 1.0, y - 3.0, bw, 4.6, "#fff2c9", "#b58900",
                        sw=0.3, rx=2.0))
        out.append(text(x + w - bw / 2 - 1.0, y + 0.6, e["state"], BADGE_FONT,
                        fill="#7a5c00"))
    if e.get("quantity", 1) > 1:
        out.append(text(x + w - 1.0, y + h + 3.0, "×%d" % e["quantity"], BADGE_FONT,
                        anchor="end", fill="#555555"))
    return "\n".join(out)


# ------------------------------------------------------------ chart mode
def nice_step(span, n):
    raw = span / max(n - 1, 1)
    mag = 10 ** math.floor(math.log10(max(raw, 1e-9)))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def fmt_num(v):
    if isinstance(v, int):
        return str(v)
    a = abs(v)
    if a == 0 or (a >= 0.01 and a < 10000):
        return ("%g" % round(v, 4))
    return "%.1e" % v


def render_chart(ir, svg, w_mm, h_mm):
    data = ir.get("data", {})
    series = data.get("series") or []
    axes = data.get("axes", {})
    kind = data.get("chart", "bar")
    if not series:
        svg.open_group("layer-chart-frame")
        svg.add(text(w_mm / 2, h_mm / 2, "（无数据系列）", FONT_SIZE, fill="#888888"))
        svg.close_group()
        return
    ml, mr, mt, mb = 30.0, 12.0, 14.0, 24.0
    pw, ph = w_mm - ml - mr, h_mm - mt - mb
    xs_all = [v for s in series for v in (s.get("x") or [])]
    ys_all = [v for s in series for v in (s.get("y") or [])]
    if not xs_all or not ys_all:
        return
    xmin, xmax = min(xs_all), max(xs_all)
    ymin, ymax = min(0.0, min(ys_all)), max(ys_all) * 1.12
    if xmax == xmin:
        xmax = xmin + 1
    if ymax == ymin:
        ymax = ymin + 1
    xstep = nice_step(xmax - xmin, 8)
    ystep = nice_step(ymax - ymin, 6)
    svg.open_group("layer-chart-frame")
    svg.add(rect(ml, mt, pw, ph, "#ffffff", "#888888", 0.3, rx=0.5))
    svg.add(text(ml + pw / 2, h_mm - 4.0,
                 "%s (%s)" % (axes.get("x_label", "x"), axes.get("x_unit", "")) if axes.get("x_unit") else axes.get("x_label", "x"),
                 SMALL_FONT + 0.3))
    svg.add(text(9.0, mt + ph / 2, axes.get("y_label", "y"), SMALL_FONT + 0.3))
    i = 0
    v = math.floor(xmin / xstep) * xstep
    while v <= xmax + 1e-9:
        gx = ml + (v - xmin) / (xmax - xmin) * pw
        svg.add(line(gx, mt, gx, mt + ph, "#dddddd", 0.25, "1,2"))
        svg.add(text(gx, mt + ph + 4.0, fmt_num(v), SMALL_FONT, fill="#666666"))
        v += xstep
        i += 1
        if i > 40:
            break
    i = 0
    v = math.floor(ymin / ystep) * ystep
    while v <= ymax + 1e-9:
        gy = mt + ph - (v - ymin) / (ymax - ymin) * ph
        svg.add(line(ml, gy, ml + pw, gy, "#dddddd", 0.25, "1,2"))
        svg.add(text(ml - 2.0, gy + 1.0, fmt_num(v), SMALL_FONT, anchor="end", fill="#666666"))
        v += ystep
        i += 1
        if i > 40:
            break
    svg.close_group()
    svg.open_group("layer-chart-series")
    n_series = len(series)
    for si, s in enumerate(series):
        xs = [float(v) for v in (s.get("x") or [])]
        ys = [float(v) for v in (s.get("y") or [])]
        color = (s.get("style") or {}).get("color") or "#1f77b4"
        if kind == "line":
            pts = []
            for xv, yv in zip(xs, ys):
                px = ml + (xv - xmin) / (xmax - xmin) * pw
                py = mt + ph - (yv - ymin) / (ymax - ymin) * ph
                pts.append((px, py))
                svg.add(circle(px, py, 1.1, fill=color, stroke=color, sw=0.2))
            for a, b in zip(pts, pts[1:]):
                svg.add(line(a[0], a[1], b[0], b[1], color, 0.5))
        else:
            span = xmax - xmin
            bw = min(0.8 / n_series, span * 0.7 / max(len(xs), 1)) * pw
            off = (si - (n_series - 1) / 2.0) * bw
            for xv, yv in zip(xs, ys):
                px = ml + (xv - xmin) / (xmax - xmin) * pw
                py = mt + ph - (yv - ymin) / (ymax - ymin) * ph
                by = mt + ph - (0 - ymin) / (ymax - ymin) * ph
                svg.add(rect(px + off - bw * 0.45, min(py, by), bw * 0.9,
                             abs(py - by), color, color, 0.2, rx=0.3))
    svg.close_group()
    svg.open_group("layer-chart-legend")
    lx = ml + 4.0
    for s in series:
        color = (s.get("style") or {}).get("color") or "#1f77b4"
        svg.add(rect(lx, mt + ph + 8.0, 4.0, 2.6, color, color, 0.2, rx=0.4))
        svg.add(text(lx + 6.0, mt + ph + 10.4, s.get("name", "series"), SMALL_FONT,
                     anchor="start"))
        lx += 8.0 + text_width_mm(s.get("name", "series"), SMALL_FONT)
    svg.close_group()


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
            color = (s.get("style") or {}).get("color")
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
    pos, bands, comps, cw, ch = assign_layout(ir)
    fig, ax = plt.subplots(figsize=(cw / 25.4, ch / 25.4))
    ax.set_xlim(0, cw)
    ax.set_ylim(ch, 0)
    ax.axis("off")
    for cid, by, bh in bands:
        if bh <= 0:
            continue
        ax.add_patch(FancyBboxPatch((MARGIN, by), cw - 2 * MARGIN, bh,
                                    boxstyle="round,pad=0.3", facecolor="#f7f9fc",
                                    edgecolor="#aaaaaa", linestyle=":"))
        c = comps.get(cid, {})
        if c.get("label"):
            ax.text(MARGIN + 2, by + bh - 3, c["label"], fontsize=7, color="#555555")
    comp_of = {e["id"]: (e.get("compartment") or "__default__") for e in ir["entities"]}
    band_bottom = {cid: by + bh for cid, by, bh in bands}
    lane_used = {}
    for r in ir["relations"]:
        if r["from"] not in pos or r["to"] not in pos:
            continue
        fx, fy, fw, fh = pos[r["from"]]
        tx, ty, tw, th = pos[r["to"]]
        x1, y1, x2, y2 = fx + fw / 2, fy + fh / 2, tx + tw / 2, ty + th / 2
        kind = r.get("kind", "sequence")
        color = (r.get("style") or {}).get("color") or EDGE_COLOR.get(kind, "#444444")
        dash = (r.get("style") or {}).get("dash") or STRENGTH_DASH.get(r.get("strength", "direct"), "")
        ls = "--" if dash else "-"
        same_row = abs(y1 - y2) < 2.0
        blocked = box_between(pos, x1, y1, x2, y2, {r["from"], r["to"]})
        if same_row and not blocked:
            pts = [(x1, y1), (x2, y2)]
        else:
            cid = comp_of.get(r["from"], "")
            n = lane_used.get(cid, 0)
            lane_used[cid] = n + 1
            lane_y = band_bottom.get(cid, max(y1, y2) + 6) - 2.5 - 2.5 * n
            y1b, y2b = fy + fh, ty + th
            pts = [(x1, y1b), (x1, lane_y), (x2, lane_y), (x2, y2b)]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=color, lw=1.2, ls=ls)
        px, py = pts[-2], pts[-1]
        ar = FancyArrowPatch(px, py, arrowstyle="-|>", mutation_scale=12,
                             color=color, linestyle=ls, lw=1.2)
        ax.add_patch(ar)
        if r.get("label"):
            if len(pts) == 2:
                mx, my = (pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2 - 1.5
            else:
                mids = pts[1:-1]
                mx = sum(p[0] for p in mids) / len(mids)
                my = sum(p[1] for p in mids) / len(mids) - 1.5
            ax.text(mx, my, r["label"], fontsize=6.5, ha="center", color=color)
    for e in ir["entities"]:
        x, y, w, h = pos[e["id"]]
        cls = e.get("class", "protein")
        fill = (e.get("style") or {}).get("fill") or ENTITY_FILL.get(cls, "#dbe9f6")
        if cls in ("ligand", "metabolite"):
            ax.add_patch(plt.Circle((x + w / 2, y + h / 2), min(w, h) / 2,
                                    facecolor=fill, edgecolor="#555555"))
        elif cls == "cell_type":
            ax.add_patch(plt.matplotlib.patches.Ellipse((x + w / 2, y + h / 2), w, h,
                                                        facecolor=fill, edgecolor="#555555"))
        else:
            ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3",
                                        facecolor=fill, edgecolor="#555555"))
        lbl = ("? " if e.get("uncertain") else "") + e.get("label", e["id"])
        style = "italic" if cls in ("gene", "mrna") else "normal"
        ax.text(x + w / 2, y + h / 2, lbl, ha="center", va="center", fontsize=8,
                style=style)
        if e.get("state"):
            ax.text(x + w - 1, y + h - 1, e["state"], ha="right", va="top",
                    fontsize=6, color="#7a5c00")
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
    try:
        import cairosvg
        cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), dpi=dpi)
        return "cairosvg"
    except Exception:
        pass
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
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


# -------------------------------------------------------------- legend
# relation kind -> legend sample glyph type
KIND_SAMPLE = {
    "activation": "line_open", "inhibition": "line_bar", "binding": "line_dot",
    "catalysis": "line_circle", "modification": "line_circle",
    "recruitment": "line_open", "transport": "line_filled",
    "conversion": "line_square", "sequence": "line_filled",
    "feedback": "line_open", "containment": "line_dot",
}


def legend_sample(kind, color, dash, x, y):
    """Small 16mm glyph sample line for the legend, centred at (x, y)."""
    if kind == "line_dot":
        return line(x - 6, y, x + 6, y, color, 0.5, dash) + circle(x + 6, y, 1.0, fill=color, stroke=color, sw=0.2)
    if kind == "line_bar":
        return line(x - 6, y, x + 6, y, color, 0.5, dash) + bar_head(x + 6, y, 0.0, color=color, sw=0.6)
    if kind == "line_open":
        return line(x - 6, y, x + 6, y, color, 0.5, dash) + open_arrow(x + 6, y, 0.0, color=color)
    if kind == "line_circle":
        return line(x - 6, y, x + 6, y, color, 0.5, dash) + circle(x - 6, y, 1.3, fill="#ffffff", stroke=color, sw=0.4) + open_arrow(x + 6, y, 0.0, color=color)
    if kind == "line_square":
        return line(x - 6, y, x - 3.6, y, color, 0.5, dash) + rect(x - 3.6, y - 1.8, 3.6, 3.6, "#ffffff", color, 0.4, rx=0.4) + line(x, y, x + 6, y, color, 0.5, dash) + filled_arrow(x + 6, y, 0.0, color=color)
    return line(x - 6, y, x + 6, y, color, 0.5, dash) + filled_arrow(x + 6, y, 0.0, color=color)


def entity_legend_sample(cls, x, y):
    if cls in ("ligand", "metabolite"):
        return circle(x, y, 2.6, ENTITY_FILL.get(cls, "#fce8d5"), "#555555", 0.35)
    if cls == "cell_type":
        return '<ellipse cx="%.2f" cy="%.2f" rx="5.2" ry="2.8" fill="%s" stroke="#555555" stroke-width="0.35"/>' % (x, y, ENTITY_FILL.get(cls, "#fdebd3"))
    if cls == "family":
        return rect(x - 5.2, y - 2.8, 10.4, 5.6, ENTITY_FILL.get(cls, "#fdf6e3"), "#555555", 0.35, rx=1.2, dash="3,2")
    if cls == "gene" or cls == "mrna":
        s = rect(x - 5.2, y - 2.8, 10.4, 5.6, ENTITY_FILL.get(cls, "#dbe9f6"), "#555555", 0.35, rx=2.8)
        return s + text(x, y + 1.1, "A", SMALL_FONT, italic=True)
    if cls == "complex":
        return rect(x - 5.2, y - 2.8, 10.4, 5.6, ENTITY_FILL.get(cls, "#e2efda"), "#555555", 0.35, rx=1.2) + rect(x - 3.8, y - 1.4, 7.6, 2.8, "none", "#555555", 0.25, rx=0.8)
    return rect(x - 5.2, y - 2.8, 10.4, 5.6, ENTITY_FILL.get(cls, "#dbe9f6"), "#555555", 0.35, rx=1.2)


def render_legend(ir, svg, w_mm, y0):
    """Auto legend from used relation kinds, entity classes, encodings + manual entries."""
    svg.open_group("layer-legend")
    y = y0 + 4.0
    svg.add(line(MARGIN, y0, w_mm - MARGIN, y0, "#cccccc", 0.3))
    svg.add(text(MARGIN + 1.0, y0 + 3.6, "图例 Legend", SMALL_FONT + 0.3, anchor="start",
                 fill="#444444", bold=True))
    y += 6.5
    items = []
    used_kinds = []
    for k in EDGE_NAME:
        if any(r.get("kind") == k for r in ir.get("relations", [])):
            used_kinds.append(k)
    for k in used_kinds:
        items.append(("edge", k, EDGE_NAME[k]))
    for cls in ENTITY_NAME:
        if any(e.get("class") == cls for e in ir.get("entities", [])):
            items.append(("shape", cls, ENTITY_NAME[cls]))
    states = sorted({e["state"] for e in ir.get("entities", []) if e.get("state")})
    for st in states:
        items.append(("state", st, "状态徽标 %s = 修饰状态" % st))
    for enc in ir.get("encodings", []):
        if enc.get("channel") in ("color", "width", "size", "shape") and enc.get("style"):
            sty = enc.get("style") or {}
            col = sty.get("color")
            label = "%s=%s %s" % (enc.get("target", ""), enc.get("value", ""),
                                  enc.get("unit", ""))
            if col:
                items.append(("swatch", col, label))
    for lg in ir.get("legend", []):
        sty = lg.get("style") or {}
        items.append(("swatch", sty.get("color", "#888888"), lg.get("key", "")))
    # 3 columns
    cols = 3
    col_w = (w_mm - 2 * MARGIN) / cols
    for i, it in enumerate(items):
        cx = MARGIN + (i % cols) * col_w + 14.0
        cy = y + (i // cols) * 6.0
        if it[0] == "edge":
            k = it[1]
            col = EDGE_COLOR.get(k, "#444444")
            dsh = "6,4" if k in ("recruitment", "feedback", "containment") else ""
            svg.add(legend_sample(KIND_SAMPLE.get(k, "line_filled"), col, dsh, cx, cy))
            svg.add(text(cx + 9.0, cy + 1.1, it[2], SMALL_FONT, anchor="start"))
        elif it[0] == "shape":
            svg.add(entity_legend_sample(it[1], cx, cy))
            svg.add(text(cx + 9.0, cy + 1.1, it[2], SMALL_FONT, anchor="start"))
        elif it[0] == "state":
            svg.add(rect(cx - 6.0, cy - 2.2, 8.0, 4.4, "#fff2c9", "#b58900", 0.3, rx=2.0))
            svg.add(text(cx - 2.0, cy + 1.1, it[1], BADGE_FONT, fill="#7a5c00"))
            svg.add(text(cx + 9.0, cy + 1.1, it[2], SMALL_FONT, anchor="start"))
        else:
            svg.add(rect(cx - 6.0, cy - 2.2, 8.0, 4.4, it[1], "#555555", 0.3, rx=0.6))
            svg.add(text(cx + 9.0, cy + 1.1, it[2], SMALL_FONT, anchor="start"))
    n_rows = math.ceil(len(items) / 3) if items else 0
    svg.close_group()
    return y0 + 4.0 + 6.5 + max(n_rows - 1, 0) * 6.0 + 4.0


# ------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Render bio-pathway IR to SVG/PNG/PDF")
    ap.add_argument("--ir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--title", default=None)
    ap.add_argument("--font", default="auto")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--result-update", default=None,
                    help="incrementally write export triples into result.json")
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        return _run(args, out_dir)
    except Exception as exc:  # FORMULA-83: never fail the harness via exit code
        report = {"error": "%s: %s" % (type(exc).__name__, exc),
                  "files": {}, "warnings": ["render crashed; see error key"]}
        try:
            (out_dir / "render_report.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
        if args.result_update:
            try:
                if not os.path.exists(args.result_update):
                    os.makedirs(os.path.dirname(os.path.abspath(args.result_update)),
                                exist_ok=True)
                    json.dump({"case_id": "unknown", "status": "partial"},
                              open(args.result_update, "w", encoding="utf-8"),
                              ensure_ascii=False, indent=1)
                res = json.load(open(args.result_update, encoding="utf-8-sig"))
                res.setdefault("limits", [])
                if isinstance(res.get("limits"), list):
                    res["limits"].append("render.py crashed: %s" % report["error"])
                res.setdefault("render_evidence", {})
                res["render_evidence"]["error"] = report["error"]
                json.dump(res, open(args.result_update, "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
            except Exception:
                pass
        print(json.dumps(report, ensure_ascii=False, indent=2), file=sys.stderr)
        return 0


def _run(args, out_dir):
    ir = normalize_ir(json.load(open(args.ir, encoding="utf-8")))
    title = args.title or ir.get("meta", {}).get("title") or ""
    font_family = args.font if args.font != "auto" else find_cjk_font()

    warnings = []
    kind = ir.get("meta", {}).get("figure_kind", "pathway")

    if kind == "chart":
        w_mm = float(ir.get("meta", {}).get("canvas", {}).get("width_mm", 160))
        h_mm = float(ir.get("meta", {}).get("canvas", {}).get("height_mm", 100))
        svg = SVG(w_mm, h_mm, title, font_family)
        render_chart(ir, svg, w_mm, h_mm)
    else:
        pos, bands, comp_by_id, cw, ch = assign_layout(ir)
        ch += strip_height(ir)
        if ch > 500:
            warnings.append("canvas height %.0f mm > 500 mm" % ch)
        svg = SVG(cw, ch, title, font_family)
        ranks = topo_rank(ir.get("entities", []), ir.get("relations", []))
        # title
        if title:
            svg.open_group("layer-frame")
            svg.add(text(cw / 2, MARGIN + 5.0, title, FONT_SIZE + 0.6, bold=True))
            svg.close_group()
        # compartments (semantic ids so verify.py can machine-check containment)
        svg.open_group("layer-frame")
        for cid, by, bh in bands:
            if bh <= 0:
                continue
            c = comp_by_id.get(cid, {})
            svg.open_group("compartment-%s" % cid)
            svg.add(rect(MARGIN, by, cw - 2 * MARGIN, bh, "#f7f9fc", "#aab3c0",
                         sw=0.35, rx=3.0, dash="3,3"))
            if c.get("label"):
                svg.add(text(MARGIN + COMP_LABEL_W / 2, by + bh / 2, c["label"],
                             SMALL_FONT, fill="#555555"))
            svg.close_group()
        svg.close_group()
        # relations (semantic ids + data-* for mechanical direction checks)
        global compartment_of, lane_used
        compartment_of = {e["id"]: (e.get("compartment") or "__default__")
                          for e in ir.get("entities", [])}
        lane_used = {}
        band_bottom = {cid: by + bh for cid, by, bh in bands}
        svg.open_group("layer-relations")
        edge_labels = []
        for r in ir.get("relations", []):
            if r["from"] not in pos or r["to"] not in pos:
                warnings.append("relation %s endpoint missing" % r.get("id"))
                continue
            frags, sample, lp = draw_edge(r, pos, ranks, cw, band_bottom)
            glyph = (sample[0] if sample else "") or {
                "inhibition": "line_bar", "binding": "line_dot",
                "containment": "line_dot", "catalysis": "line_circle",
                "modification": "line_circle", "conversion": "line_square",
                "activation": "line_open", "recruitment": "line_open",
                "feedback": "line_bar" if str(r.get("sign", "")) == "-1" else "line_open",
            }.get(r.get("kind", "sequence"), "line_filled")
            svg.open_group("edge-%s" % r.get("id"), {
                "data-from": r["from"], "data-to": r["to"],
                "data-kind": r.get("kind", "sequence"), "data-glyph": glyph})
            for f in frags:
                svg.add(f)
            svg.close_group()
            if r.get("label"):
                col = (r.get("style") or {}).get("color") or EDGE_COLOR.get(
                    r.get("kind", ""), "#444444")
                edge_labels.append((lp, r["label"], col))
        svg.close_group()
        # entities (semantic ids + data-compartment for containment check)
        svg.open_group("layer-entities")
        for e in ir.get("entities", []):
            if e["id"] not in pos:
                warnings.append("entity %s has no compartment" % e["id"])
                continue
            x, y, w, h = pos[e["id"]]
            svg.open_group("entity-%s" % e["id"], {
                "data-compartment": e.get("compartment") or "__default__",
                "data-class": e.get("class", "")})
            svg.add(draw_entity(e, x, y, w, h))
            svg.close_group()
        svg.close_group()
        # edge labels
        svg.open_group("layer-labels")
        for lp, label, col in edge_labels:
            svg.add(text(lp[0], lp[1], label, BADGE_FONT + 0.2, fill=col))
        svg.close_group()
        # legend + annotations
        y_end = render_legend(ir, svg, cw, ch - strip_height(ir))
        svg.open_group("layer-annotations")
        for u in ir.get("uncertainty", [])[:6]:
            item = u.get("item", "")
            svg.add(text(MARGIN + 1.0, y_end + 3.0, "? " + item[:60], SMALL_FONT,
                         anchor="start", fill="#b58900"))
            y_end += 4.0
        for lg in ir.get("edit_log", [])[:6]:
            svg.add(text(MARGIN + 1.0, y_end + 3.0,
                         "edit#%s: %s" % (lg.get("change_id", "?"), lg.get("action", "")),
                         SMALL_FONT, anchor="start", fill="#666666"))
            y_end += 4.0
        svg.close_group()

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

    report["warnings"] = warnings
    (out_dir / "render_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- FORMULA-83: machine-check triples {item, template_value, applied, match}
    svg_ok = svg_path.exists() and svg_path.stat().st_size > 512
    png_exists = os.path.exists(png_path)
    pdf_exists = os.path.exists(pdf_path)
    png_dims = png_size(png_path) if png_exists else None
    exports = [
        {"item": "editable_svg", "template_value": "layered SVG with entity-/edge-/"
         "compartment- ids, <metadata> IR, real <text>",
         "applied": "diagram.svg bytes=%d groups=%s" % (
             svg_path.stat().st_size if svg_ok else 0,
             svg.count_groups() if svg_ok else "n/a"),
         "match": svg_ok, "gate": "enforced"},
        {"item": "png_export", "template_value": "PNG >=%ddpi, header valid, nonblank" % args.dpi,
         "applied": "converter=%s pixels=%s" % (report.get("png_converter"), png_dims),
         "match": bool(png_exists and png_dims and png_dims[0] > 0 and png_dims[1] > 0),
         "gate": "enforced"},
        {"item": "pdf_export", "template_value": "vector PDF, %PDF- header",
         "applied": "converter=%s" % report.get("pdf_converter"),
         "match": pdf_exists, "gate": "enforced"},
    ]
    render_evidence = {"png_pixels": png_dims, "pdf_bytes": os.path.getsize(pdf_path)
                       if pdf_exists else None, "svg_bytes": svg_path.stat().st_size
                       if svg_ok else None, "png_converter": report.get("png_converter"),
                       "pdf_converter": report.get("pdf_converter"),
                       "font_family": font_family, "dpi": args.dpi,
                       "png_ok": bool(png_exists and png_dims), "pdf_ok": pdf_exists}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.result_update:
        if not os.path.exists(args.result_update):
            try:
                os.makedirs(os.path.dirname(os.path.abspath(args.result_update)),
                            exist_ok=True)
                skel = {"case_id": ir.get("meta", {}).get("case_id", "unknown"),
                        "status": "partial",
                        "note": "skeleton created by render.py (agent should have "
                                "written it first; see SKILL.md step 1)"}
                json.dump(skel, open(args.result_update, "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
            except Exception as e:
                print("[render:warning] cannot create result.json:", e,
                      file=sys.stderr)
        try:
            res = json.load(open(args.result_update, encoding="utf-8-sig"))
            res["exports"] = exports
            res["render_evidence"] = render_evidence
            res["stage"] = "render_done"
            json.dump(res, open(args.result_update, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            print("[render] result.json updated:", args.result_update)
        except Exception as e:
            print("[render:warning] result-update failed:", e, file=sys.stderr)
    # FORMULA-83: exit code always 0 — failures are signalled inside the report,
    # never through the exit code (a nonzero exit must not abort the harness run).
    return 0


if __name__ == "__main__":
    main()
