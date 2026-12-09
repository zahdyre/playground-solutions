# -*- coding: utf-8 -*-
"""Shared utilities for the scifig toolkit.

Only the Python standard library is required for most helpers; openpyxl is
needed for .xlsx input and matplotlib for fonts/rendering (imported lazily).
"""
import csv
import hashlib
import json
import math
import os
import re

NA_TOKENS = {"", "na", "n/a", "nan", "none", "null", "n.d.", "nd", "-", "--",
             "—", "–", "not available", "not detected"}
CENSOR_RE = re.compile(r"^([<>≤≥])\s*([+-]?\d*\.?\d+(?:[eE][+-]?\d+)?)$")
NUM_RE = re.compile(r"^([+-]?)(\d{1,3}(?:,\d{3})+|\d+)(\.\d*)?([eE][+-]?\d+)?$")


class ScifigError(Exception):
    """Raised for problems the agent must fix in the spec or the data."""


# ---------------------------------------------------------------- hashing / io
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def dump_json(obj, path):
    _ensure_parent(path)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def dump_csv(rows, path, fields=None):
    _ensure_parent(path)
    if fields is None:
        fields = []
        for r in rows:
            for k in r.keys():
                if k not in fields:
                    fields.append(k)
    # utf-8-sig keeps Chinese headers readable when the CSV is opened in Excel
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore",
                           lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: _csv_cell(r.get(k, "")) for k in fields})


def _csv_cell(v):
    if v is None:
        return ""
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, float):
        return format_float(v)
    return v


def _ensure_parent(path):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def format_float(v, sig=6):
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if float(v).is_integer() and abs(v) < 1e15:
        return str(int(v))
    return ("%.*g" % (sig, v))


# ---------------------------------------------------------------- numbers
def to_num(v):
    """Convert a table cell to a number.

    Returns (value, flag). flag is one of
      'ok'        plain number
      'censored'  value written as '<x' or '>x' (limit); value is the limit
      'empty'     missing / NA token
      'text'      present but not numeric
    """
    if v is None:
        return None, "empty"
    if isinstance(v, bool):
        return None, "text"
    if isinstance(v, (int, float)):
        if isinstance(v, float) and math.isnan(v):
            return None, "empty"
        return float(v), "ok"
    s = str(v).strip()
    if s.lower() in NA_TOKENS:
        return None, "empty"
    s = s.replace("\u2212", "-").replace("\u2013", "-")
    if "±" in s:
        s = s.split("±")[0]
    s2 = s.replace(",", "").replace(" ", "")
    m = CENSOR_RE.match(s2)
    if m:
        return float(m.group(2)), "censored"
    m = NUM_RE.match(s2)
    if not m:
        return None, "text"
    sign = -1.0 if m.group(1) == "-" else 1.0
    digits = m.group(2).replace(",", "")
    frac = m.group(3) or ""
    exp = m.group(4) or ""
    try:
        return sign * float(digits + frac + exp), "ok"
    except ValueError:
        return None, "text"


def is_number(v):
    return to_num(v)[1] in ("ok", "censored")


# ---------------------------------------------------------------- tables
def _decode(raw):
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace"), "utf-8"


def _sniff_delimiter(line):
    counts = {d: line.count(d) for d in (",", "\t", ";", "|")}
    best = max(counts, key=lambda d: counts[d])
    return best if counts[best] > 0 else ","


def _unique(names):
    out, seen = [], {}
    for n in names:
        i = seen.get(n, 0)
        out.append(n if i == 0 else "%s_%d" % (n, i + 1))
        seen[n] = i + 1
    return out


def _table_from_rows(raw_rows, header_row, sheet, path, notes):
    if header_row < 0 or header_row >= len(raw_rows):
        raise ScifigError("%s: header_row=%d is outside the file (%d rows)"
                          % (path, header_row, len(raw_rows)))
    header_raw = raw_rows[header_row]
    width = max((len(r) for r in raw_rows), default=0)
    header = []
    for j in range(width):
        h = header_raw[j] if j < len(header_raw) else None
        h = "" if h is None else str(h).strip().replace("\n", " ")
        header.append(h if h else "col%d" % (j + 1))
    header = _unique(header)
    rows = []
    for i, r in enumerate(raw_rows[header_row + 1:]):
        if all(c is None or str(c).strip() == "" for c in r):
            continue
        rec = {header[j]: (r[j] if j < len(r) else None) for j in range(width)}
        rec["_row"] = i
        if sheet is not None:
            rec["_sheet_row"] = header_row + i + 2
        rows.append(rec)
        if len(r) > width:
            notes.append("row %d has %d cells, more than the header (%d)"
                         % (header_row + i + 2, len(r), width))
    return {"file": path, "sheet": sheet, "header_row": header_row,
            "columns": header, "rows": rows, "notes": notes}


def load_table(path, sheet=None, header_row=0):
    """Load a delimited text, .xlsx or .json table.

    Each data row is returned as a dict of {column: raw cell}; the 0-based
    data-row index is stored under '_row' (and the 1-based Excel row under
    '_sheet_row' for spreadsheets) so every mark can point back to its row.
    """
    if not os.path.isfile(path):
        raise ScifigError("data file not found: %s" % path)
    ext = os.path.splitext(path)[1].lower()
    notes = []
    if ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError:
            raise ScifigError("%s: reading .xlsx needs openpyxl "
                              "(pip install openpyxl); export the sheet as CSV "
                              "if it cannot be installed" % path)
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        if sheet is None:
            ws = wb.worksheets[0]
        elif isinstance(sheet, int):
            ws = wb.worksheets[sheet]
        else:
            if sheet not in wb.sheetnames:
                raise ScifigError("%s: sheet %r not found; sheets: %s"
                                  % (path, sheet, wb.sheetnames))
            ws = wb[sheet]
        raw_rows = [list(r) for r in ws.iter_rows(values_only=True)]
        if sheet is None:
            sheet = ws.title
        wb.close()
        return _table_from_rows(raw_rows, header_row, sheet, path, notes)
    if ext == ".json":
        obj = read_json(path)
        if isinstance(obj, dict) and isinstance(obj.get("rows"), list):
            cols = [str(c) for c in obj.get("columns", [])]
            raw_rows = [cols] + [list(r) for r in obj["rows"]]
            header_row = 0
        elif isinstance(obj, list):
            cols = []
            for d in obj:
                if isinstance(d, dict):
                    for k in d.keys():
                        if k not in cols:
                            cols.append(k)
            raw_rows = [cols] + [[d.get(c) if isinstance(d, dict) else None
                                  for c in cols] for d in obj]
            header_row = 0
        else:
            raise ScifigError("%s: JSON table must be a list of objects or "
                              "{columns, rows}" % path)
        return _table_from_rows(raw_rows, header_row, None, path, notes)
    with open(path, "rb") as f:
        raw = f.read()
    text, enc = _decode(raw)
    if enc not in ("utf-8-sig", "utf-8"):
        notes.append("decoded as %s" % enc)
    lines = text.splitlines()
    if ext in (".md",) or (lines and re.match(r"^\s*\|.*\|\s*$", lines[0])):
        raw_rows = []
        for ln in lines:
            ln = ln.strip()
            if not ln.startswith("|"):
                continue
            cells = [c.strip() for c in ln.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            raw_rows.append(cells)
        notes.append("parsed as a markdown pipe table")
    else:
        delim = _sniff_delimiter(lines[header_row]) if lines else ","
        raw_rows = [next(csv.reader([ln], delimiter=delim))
                    if ln.strip() else [] for ln in lines]
    return _table_from_rows(raw_rows, header_row, None, path, notes)


def find_column(columns, name):
    if name is None:
        raise ScifigError("mapping refers to a column named None")
    if name in columns:
        return name
    norm = {c.replace(" ", "").lower(): c for c in columns}
    key = str(name).replace(" ", "").lower()
    if key in norm:
        return norm[key]
    raise ScifigError("column %r not found; available columns: %s"
                      % (name, ", ".join(columns)))


def cell(row, col):
    v = row.get(col)
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    return v


def cell_str(row, col):
    v = cell(row, col)
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


# ---------------------------------------------------------------- styles
def deep_merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_styles(presets_path):
    return read_json(presets_path)


def resolve_style(spec, styles):
    s = spec.get("style") or {}
    preset = s.get("preset") or "default"
    if preset not in styles:
        raise ScifigError("unknown style preset %r; available: %s"
                          % (preset, ", ".join(sorted(styles))))
    st = deep_merge(styles["default"], styles[preset])
    return deep_merge(st, s.get("overrides") or {})


# ---------------------------------------------------------------- text / fonts
def is_cjk_char(ch):
    o = ord(ch)
    return (0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or
            0x3000 <= o <= 0x303F or 0xFF00 <= o <= 0xFFEF or
            0x20000 <= o <= 0x2FA1F)


def has_cjk(s):
    return any(is_cjk_char(c) for c in (s or ""))


def font_catalog():
    """{family: font file path} for every family matplotlib can see."""
    from matplotlib import font_manager as fm
    cat = {}
    for f in fm.fontManager.ttflist:
        cat.setdefault(f.name, f.fname)
    return cat


def charmap(path):
    from matplotlib.ft2font import FT2Font
    try:
        return set(FT2Font(str(path)).get_charmap().keys())
    except Exception:
        return set()


def pick_fonts(strings, style):
    """Choose font families that cover every character drawn in the figure.

    Returns {families, missing_chars, has_cjk, candidates}.
    """
    text = "".join(s or "" for s in strings)
    chars = {c for c in text if not c.isspace() and ord(c) >= 32}
    fam_style = style.get("font", {})
    serif = fam_style.get("mode", "sans") == "serif"
    order = list(fam_style.get("serif" if serif else "sans", [])) + \
        list(fam_style.get("cjk", []))
    cat = font_catalog()
    seen, tried = set(), []
    for fam in order:
        if fam in seen or fam not in cat:
            continue
        seen.add(fam)
        cmap = charmap(cat[fam])
        cov = sum(1 for c in chars if ord(c) in cmap)
        tried.append({"family": fam, "file": cat[fam],
                      "coverage": round(cov / max(1, len(chars)), 4)})
    tried.sort(key=lambda t: -t["coverage"])
    full = [t["family"] for t in tried if t["coverage"] >= 1.0]
    if full:
        families, missing = [full[0]], []
    else:
        # matplotlib >= 3.6 falls back per glyph through a family list
        families, covered = [], set()
        for t in tried[:4]:
            cmap = charmap(t["file"])
            gain = {c for c in chars if ord(c) in cmap} - covered
            if gain:
                covered |= gain
                families.append(t["family"])
        missing = sorted(c for c in chars if c not in covered)
    return {"families": families or ["DejaVu Sans"],
            "missing_chars": missing,
            "has_cjk_text": has_cjk(text),
            "serif": serif,
            "candidates": tried[:8]}
