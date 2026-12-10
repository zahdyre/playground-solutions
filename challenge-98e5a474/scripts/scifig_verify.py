# -*- coding: utf-8 -*-
"""Independent checks: read the exported SVG and the source files again and
confirm that what is drawn agrees with the data (figure -> data -> figure).

Nothing here trusts the renderer's in-memory numbers: the geometry comes from
the SVG file, the expected values are re-read from the source table (or the
inline transcription in the spec), and the axis window is taken from the axes
background patch that matplotlib wrote into the SVG.
"""
import math
import os
import re
import xml.etree.ElementTree as ET

import scifig_common as C

SVG_NS = "{http://www.w3.org/2000/svg}"
XLINK = "{http://www.w3.org/1999/xlink}href"
TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
TRANSFORM = re.compile(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)")
GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon",
         "κ": "kappa", "λ": "lambda", "μ": "mu", "σ": "sigma", "τ": "tau",
         "ω": "omega", "Δ": "delta", "µ": "mu"}


# ------------------------------------------------------------------ matrices
def _mul(p, q):
    """p * q for (a,b,c,d,e,f) matrices."""
    a1, b1, c1, d1, e1, f1 = p
    a2, b2, c2, d2, e2, f2 = q
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2,
            a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def _apply(m, x, y):
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


IDENT = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def parse_transform(s):
    m = IDENT
    if not s:
        return m
    for name, args in TRANSFORM.findall(s):
        v = [float(x) for x in re.split(r"[ ,]+", args.strip()) if x]
        if name == "matrix" and len(v) == 6:
            t = tuple(v)
        elif name == "translate":
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0.0)
        elif name == "scale":
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate":
            a = math.radians(v[0])
            ca, sa = math.cos(a), math.sin(a)
            t = (ca, sa, -sa, ca, 0, 0)
            if len(v) == 3:
                cx, cy = v[1], v[2]
                t = _mul(_mul((1, 0, 0, 1, cx, cy), t), (1, 0, 0, 1, -cx, -cy))
        elif name == "skewX":
            t = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        else:
            t = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
        m = _mul(m, t)
    return m


# ------------------------------------------------------------------ paths
def parse_path(d):
    return _parse(d)


def _parse(d):
    allp, onp, subs = [], [], []
    tokens = TOKEN.findall(d)
    i = 0
    cmd = None
    x = y = 0.0
    sx = sy = 0.0
    prev_cmd = None
    prev_ctrl = None
    cur = []

    def flush():
        if cur:
            subs.append(list(cur))
            del cur[:]

    def num(k):
        return float(tokens[i + k])

    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
            if cmd in "Zz":
                flush()
                x, y = sx, sy
                prev_cmd = cmd
                continue
        elif cmd is None:
            break
        rel = cmd.islower()
        c = cmd.upper()
        ox, oy = (x, y) if rel else (0.0, 0.0)
        if c == "M":
            x, y = ox + num(0), oy + num(1)
            i += 2
            sx, sy = x, y
            flush()
            cur = [(x, y)]
            allp.append((x, y))
            onp.append((x, y))
            cmd = "l" if rel else "L"  # subsequent pairs are implicit lineto
        elif c == "L":
            x, y = ox + num(0), oy + num(1)
            i += 2
            cur.append((x, y))
            allp.append((x, y))
            onp.append((x, y))
        elif c == "H":
            x = ox + num(0)
            i += 1
            cur.append((x, y))
            allp.append((x, y))
            onp.append((x, y))
        elif c == "V":
            y = oy + num(0)
            i += 1
            cur.append((x, y))
            allp.append((x, y))
            onp.append((x, y))
        elif c == "C":
            p1 = (ox + num(0), oy + num(1))
            p2 = (ox + num(2), oy + num(3))
            p = (ox + num(4), oy + num(5))
            i += 6
            allp.extend([p1, p2, p])
            onp.append(p)
            cur.append(p)
            prev_ctrl = p2
            x, y = p
        elif c == "S":
            p2 = (ox + num(0), oy + num(1))
            p = (ox + num(2), oy + num(3))
            i += 4
            allp.extend([p2, p])
            onp.append(p)
            cur.append(p)
            prev_ctrl = p2
            x, y = p
        elif c == "Q":
            p1 = (ox + num(0), oy + num(1))
            p = (ox + num(2), oy + num(3))
            i += 4
            allp.extend([p1, p])
            onp.append(p)
            cur.append(p)
            prev_ctrl = p1
            x, y = p
        elif c == "T":
            p = (ox + num(0), oy + num(1))
            i += 2
            allp.append(p)
            onp.append(p)
            cur.append(p)
            x, y = p
        else:
            i += 1
        prev_cmd = cmd
    flush()
    return allp, onp, subs


def _bbox(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return [min(xs), min(ys), max(xs), max(ys)]


def _union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _local(tag):
    return tag.split("}")[-1] if "}" in tag else tag


# ------------------------------------------------------------------ svg model
class Svg:
    def __init__(self, path):
        self.path = path
        self.text_raw = open(path, "r", encoding="utf-8").read()
        self.root = ET.fromstring(self.text_raw)
        self.ids = {}        # id -> {"bbox", "points", "style", "tag", "text", "uses", "children"}
        self.defs = {}       # id of def element -> local points
        self.texts = []      # {"text", "x", "y", "style", "in_text_group"}
        self._collect_defs(self.root)
        self._walk(self.root, IDENT, None)
        self.width_pt = self._len(self.root.get("width"))
        self.height_pt = self._len(self.root.get("height"))
        vb = self.root.get("viewBox")
        if vb:
            p = [float(v) for v in vb.split()]
            if not self.width_pt:
                self.width_pt, self.height_pt = p[2], p[3]

    @staticmethod
    def _len(s):
        if not s:
            return None
        m = re.match(r"^\s*([-+.\d]+)\s*(pt|px|mm|in)?", s)
        if not m:
            return None
        v = float(m.group(1))
        unit = m.group(2) or "pt"
        return v * {"pt": 1.0, "px": 0.75, "mm": 72 / 25.4, "in": 72.0}[unit]

    def _element_points(self, el, m):
        """Geometry of one drawable element in the coordinates of matrix m."""
        tag = _local(el.tag)
        pts, style = [], el.get("style", "")
        if tag == "path" and el.get("d"):
            allp, onp, subs = _parse(el.get("d"))
            pts = [_apply(m, *p) for p in allp]
            ends = ([_apply(m, *p) for p in onp] if onp else [])
            return pts, ends, subs, style, "path"
        if tag in ("rect",):
            x, y, w, h = (float(el.get(k, 0)) for k in ("x", "y", "width", "height"))
            pts = [_apply(m, *p) for p in [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]]
            return pts, pts, [[(x, y), (x + w, y), (x + w, y + h), (x, y + h)]], style, "rect"
        if tag in ("circle", "ellipse"):
            cx, cy = float(el.get("cx", 0)), float(el.get("cy", 0))
            rx = float(el.get("r", el.get("rx", 0)))
            ry = float(el.get("r", el.get("ry", rx)))
            pts = [_apply(m, *p) for p in [(cx - rx, cy - ry), (cx + rx, cy + ry)]]
            return pts, pts, [], style, tag
        if tag == "line":
            p = [_apply(m, float(el.get("x1", 0)), float(el.get("y1", 0))),
                 _apply(m, float(el.get("x2", 0)), float(el.get("y2", 0)))]
            return p, p, [p], style, "line"
        if tag in ("polyline", "polygon"):
            raw = [float(v) for v in re.split(r"[ ,]+", el.get("points", "").strip()) if v]
            p = [_apply(m, raw[k], raw[k + 1]) for k in range(0, len(raw) - 1, 2)]
            return p, p, [p], style, tag
        return pts, pts, [], style, tag

    def _collect_defs(self, el, in_defs=False):
        tag = _local(el.tag)
        if tag == "defs":
            in_defs = True
        if tag == "text":
            return
        if in_defs and el.get("id"):
            m = IDENT
            # accumulate transforms of the defs chain (identity for matplotlib output)
            pts, ends, subs, style, _ = self._element_points(el, m)
            self.defs[el.get("id")] = pts
        for ch in el:
            self._collect_defs(ch, in_defs)

    def _walk(self, el, m, parent_group_id):
        tag = _local(el.tag)
        gid = el.get("id")
        if tag == "defs":
            return None
        m_local = parse_transform(el.get("transform"))
        m_here = _mul(m, m_local)
        if tag == "text":
            s = "".join(el.itertext()).strip()
            x = float(el.get("x", 0) or 0)
            y = float(el.get("y", 0) or 0)
            m_text = m_here
            px, py = _apply(m_text, x, y)
            self.texts.append({"text": s, "x": px, "y": py, "style": el.get("style", ""),
                              "group": parent_group_id})
            return None
        if tag == "use":
            href = el.get(XLINK) or el.get("href") or ""
            ref = href.lstrip("#")
            pts = self.defs.get(ref, [])
            ux, uy = float(el.get("x", 0) or 0), float(el.get("y", 0) or 0)
            m_use = _mul(_mul(m, (1, 0, 0, 1, ux, uy)), parse_transform(el.get("transform")))
            placed = [_apply(m_use, *p) for p in pts]
            return {"points": placed, "ends": placed, "style": el.get("style", ""), "tag": "use"}
        boxes, points, ends, subs, styles = [], [], [], [], []
        if tag in ("path", "rect", "circle", "ellipse", "line", "polyline", "polygon"):
            pts, endp, sb, style, _ = self._element_points(el, m)
            styles.append(style)
            boxes.append(_bbox(pts) if pts else None)
            points.extend(pts)
            ends.extend(endp)
            subs.extend(sb)
        for ch in el:
            r = self._walk(ch, m_here, gid or parent_group_id)
            if r:
                styles.extend(r.get("styles", []))
                boxes.append(_bbox(r["points"]) if r["points"] else None)
                points.extend(r["points"])
                ends.extend(r.get("ends", []))
                if r.get("text") is not None:
                    pass
        res = {"points": points, "ends": ends, "style": el.get("style", ""), "tag": tag,
               "bbox": _union(boxes), "styles": styles}
        if gid:
            res["texts"] = [t for t in self.texts if t["group"] == gid]
            self.ids[gid] = res
        return res


# ------------------------------------------------------------------ helpers
def _dist_to_rect(p, r):
    dx = max(r[0] - p[0], 0.0, p[0] - r[2])
    dy = max(r[1] - p[1], 0.0, p[1] - r[3])
    return math.hypot(dx, dy)


def _pt_in_rect(p, r, tol=0.0):
    return r[0] - tol <= p[0] <= r[2] + tol and r[1] - tol <= p[1] <= r[3] + tol


def _rect_inside(a, b, tol=1.5):
    return (a[0] >= b[0] - tol and a[1] >= b[1] - tol and
            a[2] <= b[2] + tol and a[3] <= b[3] + tol)


def _rect_overlap_area(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def _y_to_value(svg_y, rect, ylim, scale):
    frac = (rect[1] + rect[3] - svg_y) / rect[3]
    if scale == "log":
        return math.exp(math.log(ylim[0]) + frac * (math.log(ylim[1]) - math.log(ylim[0])))
    return ylim[0] + frac * (ylim[1] - ylim[0])


def _x_to_value(svg_x, rect, xlim, scale):
    frac = (svg_x - rect[0]) / rect[2]
    if scale == "log":
        return math.exp(math.log(xlim[0]) + frac * (math.log(xlim[1]) - math.log(xlim[0])))
    return xlim[0] + frac * (xlim[1] - xlim[0])


def _value_to_y(v, rect, ylim, scale):
    if scale == "log":
        frac = (math.log(v) - math.log(ylim[0])) / (math.log(ylim[1]) - math.log(ylim[0]))
    else:
        frac = (v - ylim[0]) / (ylim[1] - ylim[0])
    return rect[1] + rect[3] - frac * rect[3]


def _x_to_px(v, rect, xlim, scale):
    if scale == "log":
        frac = (math.log(v) - math.log(xlim[0])) / (math.log(xlim[1]) - math.log(xlim[0]))
    else:
        frac = (v - xlim[0]) / (xlim[1] - xlim[0])
    return rect[0] + frac * rect[2]


def normalize_name(s):
    s = str(s or "").lower()
    for k, v in GREEK.items():
        s = s.replace(k.lower(), v)
    return re.sub(r"[\s\-_.,:()\[\]/·]", "", s)


def read_text_file(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        try:
            import pymupdf
        except ImportError:
            try:
                import fitz as pymupdf
            except ImportError:
                import shutil, subprocess
                if shutil.which("pdftotext"):
                    res = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", path, "-"],
                                         capture_output=True, timeout=45)
                    if res.returncode == 0:
                        return res.stdout.decode("utf-8", "replace").split("\f")
                return None
        with pymupdf.open(path) as doc:
            return [page.get_text() for page in doc]
    if ext in (".txt", ".md", ".csv", ".tsv", ".json", ".xml", ".html", ".htm", ""):
        with open(path, "rb") as f:
            raw = f.read()
        for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
            try:
                return [raw.decode(enc)]
            except UnicodeDecodeError:
                continue
    return None


# ------------------------------------------------------------------ source re-read
class SourceReader:
    """Re-reads the source tables (fresh from disk) for verification."""

    def __init__(self, resolved, search_dirs):
        self.resolved = resolved
        self.search_dirs = search_dirs or []
        self._tables = {}
        self.issues = []
        self.sources = {s["path"]: s for s in resolved.get("sources", []) if s.get("path")}

    def _table(self, path):
        if path in self._tables:
            return self._tables[path]
        real = path
        if not os.path.isfile(real):
            for d in self.search_dirs:
                cand = os.path.join(d, path)
                if os.path.isfile(cand):
                    real = cand
                    break
        if not os.path.isfile(real):
            for d in self.search_dirs:
                cand = os.path.join(d, os.path.basename(path))
                if os.path.isfile(cand):
                    real = cand
                    break
        if not os.path.isfile(real):
            self.issues.append({"level": "error", "check": "source_available",
                                "message": "source file %s is not available for re-reading" % path})
            self._tables[path] = None
            return None
        meta = self.sources.get(path, {})
        if meta.get("sha256") and C.sha256_file(real) != meta["sha256"]:
            self.issues.append({"level": "error", "check": "source_version",
                                "message": "source file %s changed since rendering (sha256 differs)" % path})
        tbl = C.load_table(real, meta.get("sheet"), meta.get("header_row", 0))
        tbl["_by_row"] = {r["_row"]: r for r in tbl["rows"]}
        self._tables[path] = tbl
        return tbl

    def value(self, ref):
        """Return the source value for a mark's source reference."""
        if not ref:
            return None, "no source reference"
        if ref.get("inline") or not ref.get("file"):
            inline = self._inline_row(ref)
            if inline is None:
                return None, "inline row %s not found" % ref.get("row")
            v, flag = C.to_num(C.cell(inline, ref["columns"]["y"])) if ref.get("columns") else (None, "empty")
            return v, flag
        tbl = self._table(ref["file"])
        if tbl is None:
            return None, "source unavailable"
        row = tbl["_by_row"].get(ref.get("row"))
        if row is None:
            return None, "row %s not in source" % ref.get("row")
        if not ref.get("columns") or not ref["columns"].get("y"):
            return None, "no value column recorded"
        v, flag = C.to_num(C.cell(row, ref["columns"]["y"]))
        return v, flag

    def _inline_row(self, ref):
        pid = ref.get("panel")
        for p in self.resolved["spec"].get("panels", []):
            for r in (p.get("data") or {}).get("inline") or []:
                if str(r.get("_row", "")) == str(ref.get("row")):
                    return r
        return None

    def values_for(self, refs):
        out = []
        for r in refs:
            v, flag = self.value(dict(r, panel=None))
            if flag in ("ok", "censored") and v is not None:
                out.append(v)
        return out

    def cell_value(self, ref):
        tbl = self._table(ref["file"])
        if tbl is None:
            return None, "source unavailable"
        row = tbl["_by_row"].get(ref.get("row"))
        if row is None:
            return None, "row not found"
        return C.to_num(C.cell(row, ref["columns"]["value"]))


# ------------------------------------------------------------------ main check
def check(svg_path, resolved, search_dirs=None, font_report=None, text_issues=None):
    svg = Svg(svg_path)
    checks = []
    reader = SourceReader(resolved, search_dirs)

    def add(cid, status, detail, **kw):
        c = {"id": cid, "status": status, "detail": detail}
        c.update(kw)
        checks.append(c)

    # ---- editable source file
    text_groups = [g for g in svg.ids if g.startswith("text_")]
    outlined = 0
    for g in text_groups:
        if not svg.ids[g].get("texts"):
            outlined += 1
    live_texts = len(svg.texts)
    if live_texts > 0 and outlined == 0:
        add("editable_svg_text", "pass",
            "SVG keeps %d text objects as live <text>; no text was converted to outlines" % live_texts)
    elif outlined:
        add("editable_svg_text", "fail",
            "%d of %d text objects are stored as outlines (paths) and cannot be edited as text" % (
                outlined, len(text_groups)))
    else:
        add("editable_svg_text", "fail", "the SVG contains no text objects")

    # ---- figure size
    w_mm = svg.width_pt * 25.4 / 72.0
    h_mm = svg.height_pt * 25.4 / 72.0
    want = resolved["figure"]["size_mm"]
    if abs(w_mm - want[0]) <= 0.5 and abs(h_mm - want[1]) <= 0.5:
        add("figure_size", "pass", "%.1f x %.1f mm (target %.1f x %.1f mm)" % (
            w_mm, h_mm, want[0], want[1]), width_mm=round(w_mm, 2), height_mm=round(h_mm, 2))
    else:
        add("figure_size", "fail", "%.1f x %.1f mm differs from target %.1f x %.1f mm" % (
            w_mm, h_mm, want[0], want[1]), width_mm=round(w_mm, 2), height_mm=round(h_mm, 2))

    # ---- font coverage
    if font_report is not None:
        if font_report.get("missing_chars"):
            add("font_coverage", "fail",
                "no installed font covers: %s (glyphs would render as boxes)" % " ".join(
                    font_report["missing_chars"][:20]))
        else:
            add("font_coverage", "pass", "all drawn characters are covered by %s" % (
                ", ".join(font_report.get("families", []))))
    gw = [t for t in (text_issues or []) if t.get("check") == "glyph_missing"]
    if gw:
        add("glyph_render", "fail", "matplotlib reported missing glyphs: %s" % gw[0]["message"])
    elif font_report is not None:
        add("glyph_render", "pass", "no missing-glyph warnings while drawing")

    # ---- text layout
    clipped = [t for t in (text_issues or []) if t.get("check") == "text_clipped"]
    overlap = [t for t in (text_issues or []) if t.get("check") == "text_overlap"]
    add("text_not_clipped", "pass" if not clipped else "fail",
        "all labels lie inside the canvas" if not clipped else clipped[0]["message"], count=len(clipped))
    add("text_overlap", "pass" if not overlap else "warn",
        "no overlapping labels" if not overlap else overlap[0]["message"], count=len(overlap))

    # ---- panels
    marks = resolved.get("marks", [])
    by_panel = {}
    for mk in marks:
        by_panel.setdefault(mk.get("panel"), []).append(mk)
    svg.panel_order = [pid for pid in resolved["figure"]["panels"]
                       if resolved["figure"]["panels"][pid].get("type") != "schematic" or True]
    for pid, pinfo in resolved["figure"]["panels"].items():
        rect = _axes_rect(svg, pid)
        if rect is None:
            add("axes_window:%s" % pid, "fail", "axes background not found in the SVG")
            continue
        want_rect = pinfo.get("axes_rect_pt")
        if want_rect and max(abs(a - b) for a, b in zip(rect, want_rect)) > 1.0:
            add("axes_window:%s" % pid, "warn",
                "axes box in SVG %s differs from the recorded window %s" % (
                    [round(v, 1) for v in rect], [round(v, 1) for v in want_rect]))
        pinfo["rect"] = rect
        xlim, ylim = pinfo["xlim"], pinfo["ylim"]
        xscale, yscale = pinfo.get("xscale", "linear"), pinfo.get("yscale", "linear")
        pm = by_panel.get(pid, [])
        n_ok = n_bad = n_skip = 0
        worst = 0.0
        examples = []
        for mk in pm:
            kind = mk.get("kind")
            gid = mk.get("gid")
            geom = svg.ids.get(gid)
            if kind in ("line", "band", "stats", "annotation", "edge", "compartment", "node", "fliers"):
                continue
            if geom is None or geom.get("bbox") is None:
                n_skip += 1
                examples.append("%s not found in SVG" % gid)
                continue
            if kind in ("errorbar", "whisker", "heatcell", "heatcell_na"):
                continue
            exp, flag = _expected_value(mk, reader)
            if exp is None:
                n_skip += 1
                examples.append("%s: %s" % (gid, flag))
                continue
            got, pos_err = _measured_value(kind, geom, rect, ylim, yscale, mk, xlim, xscale)
            if got is None:
                n_skip += 1
                continue
            rng = ylim[1] - ylim[0] if yscale == "linear" else math.log(ylim[1] / ylim[0])
            if isinstance(exp, tuple):  # box: (q1, q3)
                err = max(abs(g - e) for g, e in zip(got, exp)) / (rng if rng else 1.0)
            else:
                err = abs(got - exp) / (rng if rng else 1.0)
            worst = max(worst, err)
            ok = err <= 0.006 and (pos_err is None or pos_err <= 1.5)
            if ok:
                n_ok += 1
            else:
                n_bad += 1
                if len(examples) < 4:
                    examples.append("%s: drawn %s vs source %s (row %s)" % (
                        gid,
                        C.format_float(got) if not isinstance(got, tuple) else [C.format_float(g) for g in got],
                        C.format_float(exp) if not isinstance(exp, tuple) else [C.format_float(e) for e in exp],
                        (mk.get("source") or {}).get("row")))
        total = n_ok + n_bad + n_skip
        if pinfo.get("type") in ("schematic", "heatmap"):
            pass
        elif n_bad == 0 and n_skip == 0 and total:
            add("data_encoding:%s" % pid, "pass",
                "%d marks agree with the source rows (max deviation %.3g of the axis range)" % (
                    total, worst), marks=total)
        elif n_bad == 0:
            add("data_encoding:%s" % pid, "warn",
                "%d marks agree with the source; %d could not be re-read (%s)" % (
                    n_ok, n_skip, "; ".join(examples[:3])), marks=n_ok, skipped=n_skip)
        else:
            add("data_encoding:%s" % pid, "fail",
                "%d of %d data marks disagree with the source rows: %s" % (
                    n_bad, total, "; ".join(examples[:4])), marks=total, failed=n_bad)
        if pinfo.get("type") != "schematic":
            _check_derived(pid, pinfo, pm, svg, rect, reader, add)
        _check_labels(pid, pinfo, svg, resolved, add, reader)

    _check_entities(resolved, svg, reader, add)
    _check_schematic(resolved, svg, add)
    _check_legend(resolved, svg, add)
    for iss in reader.issues:
        add(iss["check"], "fail", iss["message"])

    levels = {"pass": 0, "warn": 0, "fail": 0}
    for c in checks:
        levels[c["status"]] = levels.get(c["status"], 0) + 1
    return {"checks": checks, "summary": levels,
            "status": "fail" if levels["fail"] else ("warn" if levels["warn"] else "pass")}


def _axes_rect(svg, pid):
    """Bounding box (pt, y down) of the axes background patch of one panel.

    matplotlib names the axes groups axes_1, axes_2, ... in drawing order, which
    is the panel order of the spec; the first path inside is the background.
    """
    k = svg.panel_order.index(pid) if pid in svg.panel_order else None
    if k is None:
        return None
    for el in svg.root.iter():
        if _local(el.tag) == "g" and el.get("id") == "axes_%d" % (k + 1):
            for ch in el:
                if _local(ch.tag) == "g" and (ch.get("id") or "").startswith("patch_"):
                    for p in ch.iter():
                        if _local(p.tag) == "path" and p.get("d"):
                            allp, _, _ = _parse(p.get("d"))
                            pts = [_apply(parse_transform(p.get("transform")), *q) for q in allp]
                            x0, y0, x1, y1 = _bbox(pts)
                            return [x0, y0, x1 - x0, y1 - y0]
    return None


def _expected_value(mk, reader):
    kind = mk.get("kind")
    if kind in ("heatcell", "heatcell_na"):
        return None, "colour checked separately"
    if kind == "box":
        vals = reader.values_for(mk.get("sources") or [])
        if len(vals) < 2:
            return None, "source replicates unavailable"
        import numpy as np
        q1, q3 = np.percentile(vals, [25, 75])
        return (q1, q3), None
    if kind == "median":
        vals = reader.values_for(mk.get("sources") or [])
        if not vals:
            return None, "source replicates unavailable"
        import numpy as np
        return float(np.percentile(vals, 50)), None
    if kind == "whisker":
        return None, "checked with the box"
    v, flag = reader.value(mk.get("source"))
    if flag not in ("ok", "censored"):
        return None, "source value %s" % flag
    if kind == "bar":
        return v + float(mk.get("base") or 0.0), None
    return v, None


def _measured_value(kind, geom, rect, ylim, yscale, mk, xlim, xscale):
    b = geom["bbox"]
    horizontal = bool(mk.get("horizontal"))
    if kind == "box":
        top = _y_to_value(b[1], rect, ylim, yscale)
        bot = _y_to_value(b[3], rect, ylim, yscale)
        return (bot, top), None
    if kind == "median":
        return _y_to_value((b[1] + b[3]) / 2.0, rect, ylim, yscale), None
    if kind == "bar":
        if horizontal:
            got = _x_to_value(b[2] if not _negative(mk) else b[0], rect, xlim, xscale)
            pos_err = abs(_y_to_value((b[1] + b[3]) / 2.0, rect, ylim, yscale) - float(mk.get("position") or 0.0)) * rect[3] / max(1e-9, (ylim[1] - ylim[0]))
            return got, pos_err
        got = _y_to_value(b[1] if not _negative(mk) else b[3], rect, ylim, yscale)
        cx = (b[0] + b[2]) / 2.0
        pos_err = abs(cx - _x_to_px(float(mk.get("position") or 0.0), rect, xlim, xscale))
        return got, pos_err
    if kind == "point":
        cx, cy = (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0
        v = _y_to_value(cy, rect, ylim, yscale)
        if mk.get("x_numeric"):
            pe = abs(cx - _x_to_px(mk["x_numeric"], rect, xlim, xscale))
            return v, pe
        return v, None
    return None, None


def _negative(mk):
    try:
        return float(mk.get("value") or 0.0) < 0
    except (TypeError, ValueError):
        return False


def _check_derived(pid, pinfo, pm, svg, rect, reader, add):
    for mk in pm:
        kind = mk.get("kind")
        gid = mk.get("gid")
        geom = svg.ids.get(gid)
        if kind == "errorbar" and geom is not None:
            lo = _y_to_value(geom["bbox"][3], rect, pinfo["ylim"], pinfo.get("yscale", "linear"))
            hi = _y_to_value(geom["bbox"][1], rect, pinfo["ylim"], pinfo.get("yscale", "linear"))
            want_lo = mk["value"] - mk["err_lo"]
            want_hi = mk["value"] + mk["err_hi"]
            rng = pinfo["ylim"][1] - pinfo["ylim"][0]
            if abs(lo - want_lo) <= 0.006 * rng and abs(hi - want_hi) <= 0.006 * rng:
                continue
            add("errorbars:%s" % pid, "fail",
                "%s spans %.6g-%.6g but value %s +/- %s/%s implies %.6g-%.6g" % (
                    gid, lo, hi, mk["value"], mk["err_lo"], mk["err_hi"], want_lo, want_hi))
        if kind == "band" and geom is not None:
            pts = geom["points"]
            byx = {}
            for x, y in pts:
                byx.setdefault(round(x, 1), []).append(y)
            bad = 0
            for p_ in mk["points"]:
                if p_["x"] is None:
                    continue
                want_lo = _value_to_y(p_["low"], rect, pinfo["ylim"], pinfo.get("yscale", "linear"))
                want_hi = _value_to_y(p_["high"], rect, pinfo["ylim"], pinfo.get("yscale", "linear"))
                # the nearest column of vertices must span the band
                if not byx:
                    continue
                near = min(byx, key=lambda k: abs(k - _x_to_px(float(p_["x"]), rect, pinfo["xlim"], pinfo.get("xscale", "linear"))))
                ys = byx[near]
                rng = rect[3]
                if abs(min(ys) - want_hi) > 0.006 * rng or abs(max(ys) - want_lo) > 0.006 * rng:
                    bad += 1
            if bad:
                add("band:%s" % pid, "fail",
                    "%s: %d band vertices disagree with value +/- error" % (gid, bad))
        if kind in ("heatcell",) and geom is not None:
            exp, flag = reader.cell_value(mk.get("source"))
            if exp is None:
                add("heatmap_values:%s" % pid, "warn",
                    "%s value could not be re-read (%s)" % (gid, flag))
                continue
            import matplotlib.pyplot as plt
            from matplotlib.colors import Normalize, to_hex
            cmap = plt.get_cmap(mk["cmap"])
            want = to_hex(cmap(Normalize(vmin=mk["vmin"], vmax=mk["vmax"])(exp)))
            got = _fill_color(geom["style"])
            for st in geom.get("styles", []):
                got = got or _fill_color(st)
            if got and got.lower() != want.lower():
                add("heatmap_values:%s" % pid, "fail",
                    "%s is filled %s but the source value %s maps to %s" % (gid, got, exp, want))
            elif not got:
                add("heatmap_values:%s" % pid, "warn", "%s has no fill colour to check" % gid)


def svg_style_of(svg, gid):
    return svg.ids.get(gid, {}).get("style", "")


def _fill_color(style):
    m = re.search(r"fill:\s*(#[0-9a-fA-F]{6})", style or "")
    return m.group(1) if m else None


def _check_labels(pid, pinfo, svg, resolved, add, reader):
    strings = {t["text"].strip() for t in svg.texts}
    norm = {normalize_name(s): s for s in strings}
    panel = pinfo.get("panel_spec") or {}
    axes = panel.get("axes") or {}
    missing = []
    for key in ("xlabel", "ylabel", "clabel"):
        want = axes.get(key)
        if want and str(want).strip() not in strings:
            missing.append("%s=%r" % (key, want))
    if missing:
        add("axis_labels:%s" % pid, "fail", "axis labels not found in the SVG: %s" % "; ".join(missing))
    elif axes.get("xlabel") or axes.get("ylabel"):
        add("axis_labels:%s" % pid, "pass", "axis labels present as editable text")
    unitless = []
    x_numeric = resolved["figure"]["panels"][pid].get("numeric_x", False)
    for key in ("xlabel", "ylabel"):
        lab = axes.get(key)
        if not lab:
            continue
        if axes.get("dimensionless") or (key == "xlabel" and not x_numeric):
            continue
        if not re.search(r"[（(\[［/／]", str(lab)) and str(lab).strip():
            unitless.append("%s=%r" % (key, lab))
    if unitless and resolved["figure"]["panels"][pid].get("type") in ("bar", "barh", "line", "dot", "scatter", "box"):
        add("units:%s" % pid, "warn",
            "axis label without a unit in brackets (write 'x (unit)' or set axes.dimensionless=true): %s"
            % "; ".join(unitless))
    elif axes.get("xlabel") or axes.get("ylabel"):
        add("units:%s" % pid, "pass", "axis labels carry units or are declared dimensionless")
    cats = pinfo.get("categories") or []
    have = {normalize_name(t["text"]) for t in svg.texts}
    cats = pinfo.get("category_labels") or cats
    missing_cats = [c for c in cats if normalize_name(c) not in have]
    if missing_cats:
        add("category_labels:%s" % pid, "fail", "tick labels missing in the SVG: %s" % ", ".join(missing_cats))
    elif cats:
        add("category_labels:%s" % pid, "pass", "%d category labels present" % len(cats))
    nlab = [mk for mk in resolved.get("marks", []) if mk.get("panel") == pid and mk.get("n")]
    if nlab:
        want_n = {"n=" + str(v) for v in {mk["n"] for mk in nlab}}
        have_n = {normalize_name(t["text"]) for t in svg.texts}
        miss = [w for w in want_n if normalize_name(w) not in have_n]
        if miss:
            add("sample_size:%s" % pid, "warn",
                "n values %s are not printed on the figure; state them in the caption" % ", ".join(miss))
        else:
            add("sample_size:%s" % pid, "pass", "sample sizes printed on the figure")
    err = [mk for mk in resolved.get("marks", []) if mk.get("panel") == pid and mk.get("kind") == "errorbar"]
    if err:
        kinds = sorted({mk.get("error_type") or "sd" for mk in err})
        add("errorbars:%s" % pid, "pass",
            "%d error bars drawn; their meaning (%s) must be stated in the caption" % (
                len(err), ", ".join(kinds)), error_types=kinds)


def _check_legend(resolved, svg, add):
    labels = [t["text"].strip() for t in svg.texts]
    for pid, pinfo in resolved["figure"]["panels"].items():
        panel = pinfo.get("panel_spec") or {}
        sers = pinfo.get("series") or []
        if len(sers) < 2 or (panel.get("legend") or {}).get("hide"):
            continue
        want = []
        for s in sers:
            ren = panel.get("series_labels") or {}
            want.append(str(ren.get(s, s)))
        miss = [w for w in want if w.strip() not in labels]
        if miss:
            add("legend:%s" % pid, "fail", "legend entries missing for series: %s" % ", ".join(miss))
        else:
            add("legend:%s" % pid, "pass", "legend lists all %d series in mapping order" % len(want),
                entries=want)


def _check_entities(resolved, svg, reader, add):
    spec = resolved["spec"]
    drawn = {normalize_name(t["text"]) for t in svg.texts}
    entities = spec.get("entities") or []
    missing = [e.get("name") for e in entities if normalize_name(e.get("name", "")) not in drawn]
    if entities:
        add("entities_drawn", "fail" if missing else "pass",
            "Matched complete labels; missing: %s" % missing)
    cache = {}
    refs = [(e.get("name", ""), e.get("source") or {}) for e in entities]
    for mark in resolved.get("marks", []):
        if mark.get("kind") in ("node", "edge", "compartment"):
            refs.append((mark["gid"], mark.get("source") or {}))
    for item, src in refs:
        file = src.get("file") or spec.get("source_file")
        quote = src.get("quote")
        if not file or not quote:
            add("source:" + item, "warn", "Provide the original file and quoted passage or record visual review")
            continue
        if file not in cache:
            path = next((os.path.join(d, file) for d in reader.search_dirs if os.path.isfile(os.path.join(d, file))), None)
            try:
                cache[file] = read_text_file(path) if path else None
            except (OSError, ValueError, RuntimeError):
                cache[file] = None
        pages = cache[file]
        if not pages:
            add("source:" + item, "fail", "Cited source cannot be opened or extracted: " + file)
            continue
        page = src.get("page")
        if str(page).isdigit() and str(file).lower().endswith(".pdf"):
            pages = pages[int(page)-1:int(page)]
        norm = lambda value: "".join(str(value).split())
        hit = any(norm(quote) in norm(text) for text in pages)
        add("source:" + item, "pass" if hit else "fail", "Quote located in %s: %s" % (file, hit))
    for e in entities:
        if e.get("style") == "italic" and not any(normalize_name(t["text"]) == normalize_name(e["name"]) and
                                                   "italic" in t["style"] for t in svg.texts):
            add("gene_italics", "warn", "Check the font style for " + e["name"])

def _check_schematic(resolved, svg, add):
    marks = resolved.get("marks", [])
    nodes = [m for m in marks if m.get("kind") == "node"]
    comps = [m for m in marks if m.get("kind") == "compartment"]
    edges = [m for m in marks if m.get("kind") == "edge"]
    if not nodes:
        return
    rects = {}
    bad = []
    for nd in nodes:
        g = svg.ids.get(nd["gid"])
        if g is None or g.get("bbox") is None:
            bad.append("%s not found" % nd["gid"])
            continue
        rects[nd["gid"]] = g["bbox"]
    for cp in comps:
        g = svg.ids.get(cp["gid"])
        if g and g.get("bbox") is not None:
            rects[cp["gid"]] = g["bbox"]
    for nd in nodes:
        r = rects.get(nd["gid"])
        if r is None:
            continue
        want = nd["rect"]
        pinfo = resolved["figure"]["panels"][nd["panel"]]
        rect = pinfo.get("rect")
        if rect is None:
            continue
        wx0 = rect[0] + want[0] / 100.0 * rect[2]
        wy0 = rect[1] + want[1] / 100.0 * rect[3]
        wx1 = rect[0] + (want[0] + want[2]) / 100.0 * rect[2]
        wy1 = rect[1] + (want[1] + want[3]) / 100.0 * rect[3]
        if max(abs(r[0] - wx0), abs(r[1] - wy0), abs(r[2] - wx1), abs(r[3] - wy1)) > 2.0:
            bad.append("%s drawn at %s, expected %s" % (nd["node_id"], [round(v, 1) for v in r],
                                                        [round(v, 1) for v in (wx0, wy0, wx1, wy1)]))
        inner = nd.get("in_compartment")
        if inner:
            gid = None
            for cp in comps:
                if cp.get("node_id") == inner:
                    gid = cp["gid"]
            if gid and gid in rects and not _rect_inside(r, rects[gid], 2.0):
                bad.append("%s lies outside compartment %s" % (nd["node_id"], inner))
    overlaps = []
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            a, b = rects.get(nodes[i]["gid"]), rects.get(nodes[j]["gid"])
            if a and b and _rect_overlap_area(a, b) > 4.0:
                overlaps.append("%s/%s" % (nodes[i]["node_id"], nodes[j]["node_id"]))
    if overlaps:
        bad.append("overlapping nodes: %s" % ", ".join(overlaps[:5]))
    add("schematic_layout", "fail" if bad else "pass",
        "; ".join(bad[:4]) if bad else "%d nodes placed as declared, no overlaps" % len(nodes))
    bad_e = []
    for ed in edges:
        g = svg.ids.get(ed["gid"])
        if g is None or not g.get("ends"):
            bad_e.append("%s not found" % ed["gid"])
            continue
        gid_a = "nd-%s-%d" % (ed["panel"], _node_index(resolved, ed["panel"], ed["edge_from"]))
        gid_b = "nd-%s-%d" % (ed["panel"], _node_index(resolved, ed["panel"], ed["edge_to"]))
        ra, rb = rects.get(gid_a), rects.get(gid_b)
        if not ra or not rb:
            continue
        pts = g["ends"]
        ca = ((ra[0] + ra[2]) / 2.0, (ra[1] + ra[3]) / 2.0)
        cb = ((rb[0] + rb[2]) / 2.0, (rb[1] + rb[3]) / 2.0)
        ux, uy = cb[0] - ca[0], cb[1] - ca[1]
        norm = math.hypot(ux, uy) or 1.0
        ux, uy = ux / norm, uy / norm
        far = max(pts, key=lambda p: (p[0] - ca[0]) * ux + (p[1] - ca[1]) * uy)
        near = min(pts, key=lambda p: (p[0] - ca[0]) * ux + (p[1] - ca[1]) * uy)
        if _dist_to_rect(near, ra) > 4.0:
            bad_e.append("%s does not start at %s" % (ed["gid"], ed["edge_from"]))
        if _dist_to_rect(far, rb) > 4.0:
            bad_e.append("%s does not point at %s" % (ed["gid"], ed["edge_to"]))
    add("schematic_edges", "fail" if bad_e else "pass",
        "; ".join(bad_e[:4]) if bad_e else "%d edges connect the declared nodes in the declared direction" % len(edges))


def _node_index(resolved, pid, node_id):
    for k, nd in enumerate(resolved["spec"]["panels"]):
        if nd["id"] == pid:
            for i, n in enumerate(nd.get("nodes") or []):
                if n["id"] == node_id:
                    return i
    return -1


# ------------------------------------------------------------------ CLI
def main(argv=None):
    """Standalone verify: --embed-result re-runs the independent checks on an
    EXISTING output (no re-render, so source-preserving edits are kept) and
    embeds the report into result.json:

        python3 scripts/scifig_verify.py --embed-result --outdir /app/output

    Single exit: always returns 0; failures are written into result.json
    (status/stage/traceback), never a non-zero exit code."""
    import argparse
    import time
    import traceback
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--embed-result", action="store_true",
                    help="re-check an existing output and embed the verify report into result.json")
    ap.add_argument("--svg", default=None, help="SVG to re-check (default: discovered from result.json export_files)")
    ap.add_argument("--outdir", default=None, help="output directory (default: directory of --svg, else '.')")
    ap.add_argument("--result", default=None, help="result.json path (default: <outdir>/result.json)")
    ap.add_argument("--search-dirs", nargs="*", default=None,
                    help="extra directories for source files (default: /input, outdir, cwd)")
    args = ap.parse_args(argv)
    if not args.embed_result:
        print("scifig_verify: use --embed-result to re-check an existing output and embed the report; exit 0")
        return 0
    t0 = time.time()
    outdir = os.path.abspath(args.outdir or (os.path.dirname(args.svg) if args.svg else "."))
    result_path = os.path.abspath(args.result or os.path.join(outdir, "result.json"))
    try:
        import render_svg as RS  # lazy: render_svg imports scifig_verify lazily too
        result = RS._read_json(result_path) or {}
        resolved = RS._read_json(os.path.join(outdir, "figure_spec.json"))
        if resolved is None:
            reason = "figure_spec.json 不存在于 %s；机检核对对象不存在，逐组登记 not_found" % outdir
            result.update({"status": "failed", "stage": "verify",
                           "error": "figure_spec.json missing for --embed-result"})
            result["machine_checks"] = {g["id"]: {k: v for k, v in g.items() if k != "id"}
                                        for g in RS._degenerate_groups("not_found", reason)}
            result["numeric_checks"] = {k: v for k, v in
                                        RS._group({"gate": "not_found", "warn": True,
                                                   "gate_note": reason}, [], "numeric_checks").items()
                                        if k != "id"}
            C.dump_json(result, result_path)
            print("VERIFY DEGRADED: %s (honest status written, exit 0)" % reason)
            return 0
        svg_path = args.svg
        if not svg_path:
            for e in result.get("export_files", []):
                if e.get("format") == "svg":
                    cand = os.path.join(outdir, e["path"])
                    if os.path.isfile(cand):
                        svg_path = cand
                        break
        if not svg_path:
            cand = os.path.join(outdir, (resolved.get("figure_id") or "figure") + ".svg")
            svg_path = cand
        search_dirs = list(args.search_dirs) if args.search_dirs else ["/input", outdir, os.getcwd()]
        # carry over render-time layout findings (text_overlap/text_clipped/
        # glyph_missing need a renderer; they cannot be recomputed here) from
        # the previous checks.json so re-verification never silently drops them
        prev_checks = C.read_json(os.path.join(outdir, "checks.json")) or {}
        carry = []
        id_map = {"text_clipped": "text_clipped", "text_overlap": "text_overlap",
                  "glyph_render": "glyph_missing"}
        for c in prev_checks.get("checks", []):
            if c.get("id") in id_map and c.get("status") != "pass":
                carry.append({"check": id_map[c["id"]],
                              "message": "%s (carried over from the last render; re-check visually after an edit)" % (
                                  c.get("detail") or "")})
        # re-run the independent checks on the CURRENT SVG (no re-render)
        report = check(svg_path, resolved, search_dirs,
                       font_report=(resolved.get("fonts") or None),
                       text_issues=carry or None)
        C.dump_json(report, os.path.join(outdir, "checks.json"))
        result["checks"] = report
        C.dump_json(result, result_path)
        pre = dict(result)  # keep the previous registry for double-run comparison
        RS.assemble_report(result_path, outdir, resolved, report, svg_path,
                           search_dirs, t0, pre)
        return 0
    except Exception as e:  # noqa: BLE001
        try:
            cur = RS._read_json(result_path) if "RS" in dir() else (C.read_json(result_path) or {})
            if not isinstance(cur, dict):
                cur = {}
            cur.update({"status": "failed", "stage": "verify", "error": str(e),
                        "traceback": traceback.format_exc()[-1500:],
                        "uncertainty": (cur.get("uncertainty") or []) + [
                            "scifig_verify.py --embed-result failed; honest state written; exit code stays 0"]})
            C.dump_json(cur, result_path)
        except Exception:  # noqa: BLE001
            pass
        print("VERIFY DEGRADED: %s (honest state written, exit 0)" % e)
        return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
