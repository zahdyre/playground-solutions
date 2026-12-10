#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""deckkit 闁?a PowerPoint deck engine built on the Python standard library only.
Subcommands (all exit 0; failures are reported as JSON with ok=false):
  inspect --pptx T.pptx [--json out.json]
  build   --template T.pptx --plan plan.json -o out.pptx [--keep-existing-slides]
  edit    --start S.pptx --edits edits.json -o out.pptx
  render  --pptx out.pptx --out-dir dir/
  verify  --pptx out.pptx [--plan plan.json] [--template T.pptx] [--embed-result r.json]
Design notes for readers of this file:
  * A .pptx is an OPC zip package. We copy the template zip and only add/replace the
    parts a new slide needs, so masters/layouts/theme stay byte-identical.
  * Placeholders on a slide are written as <p:ph type= idx=> WITHOUT <a:xfrm>, so all
    geometry / font size / colour is inherited from the layout (template compliance).
  * Text runs carry no typeface unless the plan sets "font"; then both <a:latin> and
    <a:ea> are written so CJK resolves correctly.
  * Only stdlib imports are required. win32com is an optional, lazily imported hook in
    `render`; when absent we fall back to PowerShell COM or report no_renderer.
"""
import hashlib
import importlib
import json
import os
import posixpath
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import traceback
import zipfile
import zlib
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as _xml_escape
VERSION = "1.0.0"
NS = { "a": "http://schemas.openxmlformats.org/drawingml/2006/main", "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
R_EMBED = "{%s}embed" % NS["r"]
R_ID = "{%s}id" % NS["r"]
R_LINK = "{%s}link" % NS["r"]
# keep the original prefixes when ElementTree re-serialises an edited slide
for _p, _u in NS.items():
    ET.register_namespace(_p, _u)
RT = { "slide": NS["r"] + "/slide", "layout": NS["r"] + "/slideLayout", "master": NS["r"] + "/slideMaster", "notes_master": NS["r"] + "/notesMaster",
    "notes_slide": NS["r"] + "/notesSlide",
    "theme": NS["r"] + "/theme",
    "image": NS["r"] + "/image",
    "pres_props": NS["r"] + "/presProps",
    "view_props": NS["r"] + "/viewProps",
    "table_styles": NS["r"] + "/tableStyles",
}
CT_SLIDE = "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"
CT_NOTES_SLIDE = "application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"
CT_NOTES_MASTER = "application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"
CT_THEME = "application/vnd.openxmlformats-officedocument.theme+xml"
CT_IMAGE = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
            "bmp": "image/bmp", "svg": "image/svg+xml", "emf": "image/x-emf", "wmf": "image/x-wmf"}
XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
SPTREE_HEAD = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
               '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
               '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')
EMU_IN = 914400.0
TITLE_TYPES = ("title", "ctrTitle")
BODY_TYPES = ("obj", "body", "tx")
SPECIAL_TYPES = ("dt", "ftr", "sldNum", "sldImg", "hdr")
HELP = """deckkit %s 闁?stdlib-only PowerPoint engine
  inspect --pptx T.pptx [--json out.json]
  build   --template T.pptx --plan plan.json -o out.pptx [--keep-existing-slides]
  edit    --start S.pptx --edits edits.json -o out.pptx
  render  --pptx out.pptx --out-dir dir/
  verify  --pptx out.pptx [--plan plan.json] [--template T.pptx] [--embed-result r.json]
Plan: {"slides":[{"layout":"Title and Content"|0,"title":..,"subtitle":..,"body":..| [..],
        "body2":..,"caption":..,"footer":..,"slide_number":true,"notes":..,
        "image":"x.png","images":[..],"image_box":[x,y,w,h]}]}
Edits: [{"slide_index":0|"match_title":"..","old":"..","new":".."}]
""" % VERSION


# --------------------------------------------------------------------------- #
# small utilities
# --------------------------------------------------------------------------- #
def q(tag):
    """'p:sld' -> '{namespace}sld' for ElementTree."""
    pre, local = tag.split(":")
    return "{%s}%s" % (NS[pre], local)

def sha256(data):
    """Hex sha256 of bytes."""
    return hashlib.sha256(data).hexdigest()

def inches(emu):
    """EMU -> inches rounded to 4 decimals (None passes through)."""
    if emu is None: return None
    return round(float(emu) / EMU_IN, 4)

def sanitize_text(s):
    """Drop control chars that are illegal in XML; keep tabs/newlines as spaces."""
    s = "" if s is None else str(s)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = "".join(ch for ch in s if ch == "\n" or ch == "\t" or ord(ch) >= 32)
    return s.replace("\x00", "")

def esc(s):
    """XML-escape text (attributes and text nodes)."""
    return _xml_escape(sanitize_text(s), {'"': "&quot;"})

def as_paragraphs(value):
    """str | [str] | [[str]] -> flat list of paragraph strings."""
    if value is None: return []
    if isinstance(value, str): return sanitize_text(value).split("\n")
    out = []
    for item in value:
        if isinstance(item, str): out.extend(sanitize_text(item).split("\n"))
        elif isinstance(item, (list, tuple)):
            out.extend(as_paragraphs(list(item)))
        else:
            out.append(sanitize_text(str(item)))
    return out

def read_json(path):
    """Load JSON from disk (utf-8-sig tolerates a BOM)."""
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)

def write_json(path, obj):
    """Write JSON atomically (utf-8, pretty, CJK kept literal)."""
    d = os.path.dirname(os.path.abspath(path))
    if d and not os.path.isdir(d): os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)

def emit(obj):
    """Print a JSON result on stdout, always UTF-8 even on a GBK console."""
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    try:
        print(text)
    except UnicodeEncodeError:
        print(json.dumps(obj, ensure_ascii=True, indent=2))

def fail(command, error, message=None, **extra):
    """Uniform failure envelope (never raises, always ok=false)."""
    obj = {"ok": False, "command": command, "error": error}
    if message: obj["message"] = message
    obj.update(extra)
    return obj


# --------------------------------------------------------------------------- #
# package model
# --------------------------------------------------------------------------- #
def rels_name(part):
    """Part name -> its .rels part name ('' means the package root)."""
    if part in ("", "/"): return "_rels/.rels"
    d, b = posixpath.split(part)
    return posixpath.join(d, "_rels", b + ".rels")

def rels_owner(rels_part):
    """Inverse of rels_name."""
    if rels_part == "_rels/.rels": return ""
    d, b = posixpath.split(rels_part)
    return posixpath.join(posixpath.dirname(d), b[:-5])

def resolve_target(part, target):
    """Resolve an internal relationship target against its owner part."""
    if target.startswith("/"): return target.lstrip("/")
    base = posixpath.dirname(part)
    return posixpath.normpath(posixpath.join(base, target)) if base else target

def relpath(from_part, to_part):
    """Relative target for a relationship from `from_part` to `to_part`."""
    return posixpath.relpath(to_part, posixpath.dirname(from_part) or ".")

class Package:
    """A .pptx OPC package held as an ordered name -> bytes map."""
    def __init__(self):
        self.parts = {}
        self.order = []
        self._ct = None  # (defaults [[ext, ct]], overrides [[/part, ct]])
    @classmethod
    def load(cls, path):
        """Read every zip entry into memory (raises on a corrupt file)."""
        pkg = cls()
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
            if bad: raise ValueError("corrupt zip entry: %s" % bad)
            for info in z.infolist():
                if info.is_dir(): continue
                pkg.parts[info.filename] = z.read(info.filename)
                pkg.order.append(info.filename)
        if "[Content_Types].xml" not in pkg.parts: raise ValueError("not an OPC package: [Content_Types].xml missing")
        return pkg
    def add(self, name, data, replace=True):
        """Add/replace a part."""
        if name in self.parts and not replace: raise KeyError("part exists: %s" % name)
        if name not in self.parts: self.order.append(name)
        self.parts[name] = data
    def remove(self, name):
        """Remove a part if present."""
        if name in self.parts:
            del self.parts[name]
            if name in self.order: self.order.remove(name)
    def save(self, path):
        """Write the package atomically; [Content_Types].xml is written first."""
        names = [n for n in self.order if n in self.parts]
        for n in self.parts:
            if n not in names: names.append(n)
        if "[Content_Types].xml" in names:
            names.remove("[Content_Types].xml")
            names.insert(0, "[Content_Types].xml")
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix=".pptx", dir=os.path.dirname(os.path.abspath(path)) or ".")
        os.close(fd)
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for n in names:
                    z.writestr(n, self.parts[n])
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp): os.remove(tmp)
    # ---- relationships ---------------------------------------------------- #
    def rels(self, part):
        """Return a list of {Id,Type,Target,TargetMode} for a part ([] if none)."""
        name = rels_name(part)
        if name not in self.parts: return []
        root = ET.fromstring(self.parts[name])
        out = []
        for r in root:
            if r.tag != "{%s}Relationship" % REL_NS: continue
            out.append({"Id": r.get("Id"), "Type": r.get("Type"), "Target": r.get("Target"), "TargetMode": r.get("TargetMode")})
        return out
    def set_rels(self, part, rels):
        """Serialise the relationship list back into <part>.rels (delete if empty)."""
        name = rels_name(part)
        if not rels:
            self.remove(name)
            return
        lines = [XML_DECL, '<Relationships xmlns="%s">' % REL_NS]
        for r in rels:
            mode = ' TargetMode="External"' if r.get("TargetMode") == "External" else ""
            lines.append('<Relationship Id="%s" Type="%s" Target="%s"%s/>' % (r["Id"], r["Type"], esc(r["Target"]), mode))
        lines.append("</Relationships>")
        self.add(name, "".join(lines).encode("utf-8"))
    def next_rel_id(self, part):
        """Smallest unused rIdN for a part."""
        used = {r["Id"] for r in self.rels(part)}
        i = 1
        while "rId%d" % i in used:
            i += 1
        return "rId%d" % i
    def add_rel(self, part, rtype, target, mode=None):
        """Append one relationship and return its Id."""
        rid = self.next_rel_id(part)
        rels = self.rels(part)
        rels.append({"Id": rid, "Type": rtype, "Target": target, "TargetMode": "External" if mode == "External" else None})
        self.set_rels(part, rels)
        return rid
    # ---- content types ---------------------------------------------------- #
    def ct(self):
        """Lazy (defaults, overrides) parse of [Content_Types].xml."""
        if self._ct is None:
            root = ET.fromstring(self.parts["[Content_Types].xml"])
            defaults, overrides = [], []
            for el in root:
                if el.tag == "{%s}Default" % CT_NS: defaults.append([el.get("Extension", "").lower(), el.get("ContentType", "")])
                elif el.tag == "{%s}Override" % CT_NS:
                    overrides.append([el.get("PartName", ""), el.get("ContentType", "")])
            self._ct = [defaults, overrides]
        return self._ct
    def ct_has_override(self, part):
        """True if an Override exists for the part."""
        key = "/" + part.lstrip("/")
        return any(o[0].lower() == key.lower() for o in self.ct()[1])
    def ct_add_override(self, part, content_type):
        """Register (or update) a part content type."""
        key = "/" + part.lstrip("/")
        for o in self.ct()[1]:
            if o[0].lower() == key.lower():
                o[1] = content_type
                return
        self.ct()[1].append([key, content_type])
    def ct_remove_override(self, part):
        """Drop the Override for a removed part."""
        key = ("/" + part.lstrip("/")).lower()
        self.ct()[1][:] = [o for o in self.ct()[1] if o[0].lower() != key]
    def ct_ensure_default(self, ext, content_type):
        """Ensure a Default exists for an extension."""
        ext = ext.lower()
        for d in self.ct()[0]:
            if d[0] == ext: return
        self.ct()[0].append([ext, content_type])
    def ct_save(self):
        """Serialise content types (Defaults first, then Overrides)."""
        defaults, overrides = self.ct()
        lines = [XML_DECL, '<Types xmlns="%s">' % CT_NS]
        for ext, ct in defaults:
            lines.append('<Default Extension="%s" ContentType="%s"/>' % (esc(ext), esc(ct)))
        for part, ct in overrides:
            lines.append('<Override PartName="%s" ContentType="%s"/>' % (esc(part), esc(ct)))
        lines.append("</Types>")
        self.add("[Content_Types].xml", "".join(lines).encode("utf-8"))

def xml_root(pkg, part):
    """Parse a part as XML (raises ET.ParseError on malformed XML)."""
    return ET.fromstring(pkg.parts[part])

def max_number(names, pattern):
    """Largest integer captured by pattern in names, or 0."""
    best = 0
    for n in names:
        m = re.match(pattern, n)
        if m: best = max(best, int(m.group(1)))
    return best


# --------------------------------------------------------------------------- #
# template introspection (masters / layouts / placeholders / theme)
# --------------------------------------------------------------------------- #
def part_text(root):
    """All a:t text of a p:sp, paragraph by paragraph."""
    body = root.find("p:txBody", NS)
    if body is None: return ""
    paras = []
    for p in body.findall("a:p", NS):
        buf = []
        for node in p:
            if node.tag in ("{%s}r" % NS["a"], "{%s}fld" % NS["a"]):
                t = node.find("a:t", NS)
                if t is not None and t.text: buf.append(t.text)
        paras.append("".join(buf))
    return "\n".join(paras)

def shape_ph(sp):
    """Return (type, idx) of a shape's placeholder, or None."""
    ph = sp.find("p:nvSpPr/p:nvPr/p:ph", NS)
    if ph is None: return None
    idx = ph.get("idx")
    return (ph.get("type") or "obj", int(idx) if idx is not None else None)

def shape_geom(sp):
    """Return (off{x,y}, ext{cx,cy}, inherited_bool) reading only p:spPr/a:xfrm."""
    xfrm = sp.find("p:spPr/a:xfrm", NS)
    if xfrm is None: return None, None, True
    off = xfrm.find("a:off", NS)
    ext = xfrm.find("a:ext", NS)
    o = {"x": int(off.get("x", 0)), "y": int(off.get("y", 0))} if off is not None else None
    e = {"cx": int(ext.get("cx", 0)), "cy": int(ext.get("cy", 0))} if ext is not None else None
    return o, e, False

def presentation_slides(pkg):
    """Ordered [(sldId, slide_part)] from p:presentation/p:sldIdLst."""
    root = xml_root(pkg, "ppt/presentation.xml")
    rels = {r["Id"]: r for r in pkg.rels("ppt/presentation.xml")}
    out = []
    lst = root.find("p:sldIdLst", NS)
    if lst is None: return out
    for el in lst.findall("p:sldId", NS):
        rid = el.get(R_ID)
        rel = rels.get(rid)
        if rel and rel.get("TargetMode") != "External": out.append((el, resolve_target("ppt/presentation.xml", rel["Target"])))
    return out

def masters(pkg):
    """Ordered master part names from sldMasterIdLst (falls back to rels)."""
    root = xml_root(pkg, "ppt/presentation.xml")
    rels = {r["Id"]: r for r in pkg.rels("ppt/presentation.xml")}
    parts = []
    lst = root.find("p:sldMasterIdLst", NS)
    if lst is not None:
        for el in lst:
            rel = rels.get(el.get(R_ID))
            if rel: parts.append(resolve_target("ppt/presentation.xml", rel["Target"]))
    if not parts: parts = [resolve_target("ppt/presentation.xml", r["Target"]) for r in rels.values() if r["Type"] == RT["master"]]
    return parts

def theme_part_of(pkg, master_part):
    """Theme part related to a master (or None)."""
    for r in pkg.rels(master_part):
        if r["Type"] == RT["theme"]: return resolve_target(master_part, r["Target"])
    return None

def layout_records(pkg):
    """All layouts in master order with resolved inherited placeholder geometry."""
    out = []
    for mi, master_part in enumerate(masters(pkg)):
        master_root = xml_root(pkg, master_part) if master_part in pkg.parts else None
        master_phs, master_by_idx = {}, {}
        if master_root is not None:
            for sp in master_root.iter(q("p:sp")):
                key = shape_ph(sp)
                if key:
                    master_phs.setdefault(key[0], shape_geom(sp)[:2])
                    if key[1] is not None: master_by_idx.setdefault(key[1], shape_geom(sp)[:2])
        rels = {r["Id"]: r for r in pkg.rels(master_part)}
        lst = master_root.find("p:sldLayoutIdLst", NS) if master_root is not None else None
        parts = []
        if lst is not None:
            for el in lst:
                rel = rels.get(el.get(R_ID))
                if rel: parts.append(resolve_target(master_part, rel["Target"]))
        if not parts: parts = [resolve_target(master_part, r["Target"]) for r in rels.values() if r["Type"] == RT["layout"]]
        for part in parts:
            if part not in pkg.parts: continue
            root = xml_root(pkg, part)
            cSld = root.find("p:cSld", NS)
            phs = []
            for sp in root.iter(q("p:sp")):
                key = shape_ph(sp)
                if not key: continue
                off, ext, inherited = shape_geom(sp)
                if off is None and key[0] in master_phs:
                    moff, mext = master_phs[key[0]]
                    off, ext, inherited = moff, mext, True
                if off is None and key[1] is not None and key[1] in master_by_idx:
                    moff, mext = master_by_idx[key[1]]
                    off, ext, inherited = moff, mext, True
                phs.append({"type": key[0], "idx": key[1], "off": off, "ext": ext, "inherited": inherited, "is_title": key[0] in TITLE_TYPES,
                            "is_footer": key[0] == "ftr",
                            "is_slide_number": key[0] == "sldNum",
                            "is_date": key[0] == "dt"})
            out.append({"index": len(out), "master_index": mi, "master_part": master_part,
                        "part": part, "name": cSld.get("name") if cSld is not None else None,
                        "type": root.get("type"), "placeholders": phs})
    return out

def theme_info(pkg):
    """Theme name, major/minor latin+ea fonts and accent1-6 colours."""
    mparts = masters(pkg)
    if not mparts: return None
    tpart = theme_part_of(pkg, mparts[0])
    if not tpart or tpart not in pkg.parts: return None
    root = xml_root(pkg, tpart)
    te = root.find("a:themeElements", NS)
    fonts = te.find("a:fontScheme", NS)
    scheme = te.find("a:clrScheme", NS)
    def font(node):
        if node is None: return {"latin": None, "ea": None, "cs": None}
        return {k: (node.find("a:" + k, NS).get("typeface") if node.find("a:" + k, NS) is not None else None) for k in ("latin", "ea", "cs")}
    accents = {}
    for i in range(1, 7):
        node = scheme.find("a:accent%d" % i, NS) if scheme is not None else None
        val = None
        if node is not None:
            srgb = node.find("a:srgbClr", NS)
            sysc = node.find("a:sysClr", NS)
            val = srgb.get("val") if srgb is not None else (sysc.get("lastClr") if sysc is not None else None)
        accents["accent%d" % i] = val
    return {"part": tpart, "name": root.get("name"), "major": font(fonts.find("a:majorFont", NS) if fonts is not None else None),
            "minor": font(fonts.find("a:minorFont", NS) if fonts is not None else None),
            "accents": accents,
            "color_scheme": scheme.get("name") if scheme is not None else None,
            "font_scheme": fonts.get("name") if fonts is not None else None}

def slide_titles(pkg):
    """[(slide_index, title_text, slide_part)] for existing slides."""
    out = []
    for i, (el, part) in enumerate(presentation_slides(pkg)):
        title = ""
        if part in pkg.parts:
            root = xml_root(pkg, part)
            for sp in root.iter(q("p:sp")):
                key = shape_ph(sp)
                if key and key[0] in TITLE_TYPES:
                    title = part_text(sp)
                    break
        out.append({"index": i, "title": title, "part": part, "sld_id": el.get("id")})
    return out


# --------------------------------------------------------------------------- #
# inspect
# --------------------------------------------------------------------------- #
def cmd_inspect(args):
    """Parse a deck and report size, masters, layouts, placeholders, theme, slides."""
    path = args.get("pptx")
    if not path or not os.path.isfile(path): return fail("inspect", "pptx_not_found", path)
    try:
        pkg = Package.load(path)
    except Exception as e:
        return fail("inspect", "unreadable", str(e), file=path)
    try:
        pres = xml_root(pkg, "ppt/presentation.xml")
    except Exception as e:
        return fail("inspect", "bad_presentation_xml", str(e), file=path)
    sz = pres.find("p:sldSz", NS)
    cx = int(sz.get("cx")) if sz is not None else None
    cy = int(sz.get("cy")) if sz is not None else None
    lays = layout_records(pkg)
    for lay in lays:
        for ph in lay["placeholders"]:
            ph["geom_in"] = {"x": inches(ph["off"]["x"]) if ph["off"] else None, "y": inches(ph["off"]["y"]) if ph["off"] else None,
                             "cx": inches(ph["ext"]["cx"]) if ph["ext"] else None,
                             "cy": inches(ph["ext"]["cy"]) if ph["ext"] else None}
    themes = theme_info(pkg)
    slides = slide_titles(pkg)
    result = { "ok": True, "command": "inspect", "version": VERSION, "file": os.path.abspath(path), "slide_size": { "cx": cx, "cy": cy,
            "width_in": inches(cx), "height_in": inches(cy),
            "ratio": (round(cx / cy, 4) if cx and cy else None),
            "type": sz.get("type") if sz is not None else None,
        },
        "masters": len(masters(pkg)),
        "master_parts": masters(pkg),
        "layout_count": len(lays),
        "layouts": lays,
        "theme": themes,
        "slides": {"count": len(slides), "items": slides},
        "thumbnails": sorted(n for n in pkg.parts if n.startswith("docProps/")),
    }
    if args.get("json"): write_json(args["json"], result)
    return result


# --------------------------------------------------------------------------- #
# build
# --------------------------------------------------------------------------- #
def choose_layout(lays, value):
    """Resolve a plan 'layout' (name or 0-based index) to a layout record."""
    if value is None: return None, "layout_missing"
    if isinstance(value, bool): return None, "layout_invalid"
    if isinstance(value, int) or (isinstance(value, str) and value.strip().isdigit()):
        i = int(value)
        if 0 <= i < len(lays): return lays[i], None
        return None, "layout_index_out_of_range"
    name = str(value)
    for lay in lays:
        if lay["name"] == name: return lay, None
    for lay in lays:
        if (lay["name"] or "").casefold() == name.casefold(): return lay, None
    return None, "layout_not_found"

def pick_placeholder(lay, kind, used):
    """Choose an unused layout placeholder for a semantic slot (title/body/...)."""
    phs = [p for p in lay["placeholders"] if p["type"] not in ("dt", "sldImg", "hdr")]
    if kind == "title": cands = [p for p in phs if p["type"] in TITLE_TYPES]
    elif kind == "subtitle":
        cands = [p for p in phs if p["type"] == "subTitle"] + [p for p in phs if p["type"] in BODY_TYPES]
    elif kind == "caption":
        cands = [p for p in phs if p["type"] == "subTitle"] + [p for p in phs if p["type"] in BODY_TYPES]
    elif kind == "body":
        cands = [p for p in phs if p["type"] in BODY_TYPES and p["type"] != "subTitle"]
    elif kind == "body2":
        cands = [p for p in phs if p["type"] in BODY_TYPES and p["type"] != "subTitle"]
    elif kind == "footer":
        cands = [p for p in lay["placeholders"] if p["type"] == "ftr"]
    elif kind == "slide_number":
        cands = [p for p in lay["placeholders"] if p["type"] == "sldNum"]
    else:
        cands = []
    for p in cands:
        if (p["type"], p["idx"]) not in used: return p
    return None

def _text_runs(paragraphs, font, size=None):
    """Build <a:p> paragraphs; optional explicit latin+ea typeface (Chinese safe)."""
    out = []
    for text in paragraphs:
        if text == "":
            out.append('<a:p><a:endParaRPr lang="zh-CN"/></a:p>')
            continue
        attrs = ' lang="zh-CN" altLang="en-US"'
        if size: attrs += ' sz="%d"' % int(size * 100)
        inner = ""
        if font: inner = '<a:latin typeface="%s"/><a:ea typeface="%s"/>' % (esc(font), esc(font))
        out.append('<a:p><a:r><a:rPr%s>%s</a:rPr><a:t>%s</a:t></a:r></a:p>' % (attrs, inner, esc(text)))
    return "".join(out)

def _ph_shape(shape_id, name, ph_type, ph_idx, body_xml, xfrm=""):
    """A placeholder <p:sp>; xfrm stays empty so geometry is inherited."""
    phattr = ""
    if ph_type and ph_type != "obj": phattr += ' type="%s"' % ph_type
    if ph_idx is not None: phattr += ' idx="%d"' % ph_idx
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr><a:spLocks noGrp="1"/>'
            '</p:cNvSpPr><p:nvPr><p:ph%s/></p:nvPr></p:nvSpPr><p:spPr>%s</p:spPr>'
            '<p:txBody><a:bodyPr/><a:lstStyle/>%s</p:txBody></p:sp>'
            % (shape_id, esc(name), phattr, xfrm, body_xml))

def _guid(seed):
    """Deterministic {8-4-4-4-12} GUID string (ST_Guid requires the dashes)."""
    h = hashlib.md5(seed.encode("utf-8")).hexdigest().upper()
    return "{%s-%s-%s-%s-%s}" % (h[:8], h[8:12], h[12:16], h[16:20], h[20:32])

def _sldnum_shape(shape_id, name, ph, number):
    """Slide-number placeholder using a live <a:fld type='slidenum'>."""
    guid = _guid("sldnum-%s-%s" % (name, number))
    body = ('<a:p><a:fld id="%s" type="slidenum"><a:rPr lang="zh-CN"/><a:t>%d</a:t></a:fld>' '<a:endParaRPr lang="zh-CN"/></a:p>' % (guid, number))
    return _ph_shape(shape_id, name, ph["type"], ph["idx"], body)

def _pic_shape(shape_id, rid, name, descr, box):
    """A <p:pic> bound to a media relationship."""
    return ('<p:pic><p:nvPicPr><p:cNvPr id="%d" name="%s" descr="%s"/><p:cNvPicPr>'
            '<a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            '<p:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            '<p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
            % (shape_id, esc(name), esc(descr), rid, box[0], box[1], box[2], box[3]))

def slide_xml(shapes_xml):
    """Wrap shapes into a minimal, schema-valid <p:sld> part."""
    return (XML_DECL + '<p:sld xmlns:a="%s" xmlns:r="%s" xmlns:p="%s"><p:cSld><p:spTree>%s%s'
            '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'
            % (NS["a"], NS["r"], NS["p"], SPTREE_HEAD, shapes_xml))

def notes_xml(paragraphs, font):
    """A <p:notes> part with the slide-image and notes-body placeholders."""
    body = _text_runs(paragraphs, font) or '<a:p><a:endParaRPr lang="zh-CN"/></a:p>'
    sldimg = ('<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide Image Placeholder 1"/>'
              '<p:cNvSpPr><a:spLocks noGrp="1" noRot="1" noChangeAspect="1"/></p:cNvSpPr>'
              '<p:nvPr><p:ph type="sldImg"/></p:nvPr></p:nvSpPr><p:spPr/></p:sp>')
    noteph = ('<p:sp><p:nvSpPr><p:cNvPr id="3" name="Notes Placeholder 2"/><p:cNvSpPr>'
              '<a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr>'
              '</p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/>%s</p:txBody></p:sp>' % body)
    return (XML_DECL + '<p:notes xmlns:a="%s" xmlns:r="%s" xmlns:p="%s"><p:cSld><p:spTree>%s%s%s'
            '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>'
            % (NS["a"], NS["r"], NS["p"], SPTREE_HEAD, sldimg, noteph))
NOTES_MASTER_XML = ( XML_DECL + '<p:notesMaster xmlns:a="%s" xmlns:r="%s" xmlns:p="%s"><p:cSld><p:bg>'
    '<p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg><p:spTree>%s'
    '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide Image Placeholder 1"/><p:cNvSpPr>'
    '<a:spLocks noGrp="1" noRot="1" noChangeAspect="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldImg"/>'
    '</p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="381000" y="685800"/><a:ext cx="6096000" cy="3429000"/>'
    '</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:sp>'
    '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Notes Placeholder 2"/><p:cNvSpPr><a:spLocks noGrp="1"/>'
    '</p:cNvSpPr><p:nvPr><p:ph type="body" sz="quarter" idx="1"/></p:nvPr></p:nvSpPr><p:spPr>'
    '<a:xfrm><a:off x="381000" y="4343400"/><a:ext cx="6096000" cy="4114800"/></a:xfrm>'
    '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/>'
    '<a:p><a:endParaRPr lang="zh-CN"/></a:p></p:txBody></p:sp></p:spTree></p:cSld>'
    '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
    'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" '
    'folHlink="folHlink"/><p:notesStyle><a:lvl1pPr marL="0" algn="l" defTabSz="914400" rtl="0" '
    'eaLnBrk="1" latinLnBrk="0" hangingPunct="1"><a:defRPr sz="1200" kern="1200">'
    '<a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/>'
    '<a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl1pPr></p:notesStyle>'
    '</p:notesMaster>'
)

def image_size(path):
    """Read PNG/JPEG/GIF pixel size with stdlib only; None if unknown."""
    with open(path, "rb") as f:
        b = f.read()
    if b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) >= 24: return struct.unpack(">II", b[16:24])
    if b[:6] in (b"GIF87a", b"GIF89a") and len(b) >= 10: return struct.unpack("<HH", b[6:10])
    if b[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(b):
            if b[i] != 0xFF:
                i += 1
                continue
            marker = b[i + 1]
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seglen = struct.unpack(">H", b[i + 2:i + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", b[i + 5:i + 9])
                return (w, h)
            i += 2 + seglen
    return None

def fit_box(iw, ih, box):
    """Contain-fit an image inside [x,y,w,h] EMU, centred."""
    x, y, w, h = box
    if iw <= 0 or ih <= 0: return box
    s = min(float(w) / iw, float(h) / ih)
    nw, nh = int(iw * s), int(ih * s)
    return (x + (w - nw) // 2, y + (h - nh) // 2, nw, nh)

def drop_slide_parts(pkg, slide_part):
    """Remove a slide, its notesSlide(s), rels and content-type overrides."""
    for rel in pkg.rels(slide_part):
        if rel["Type"] == RT["notes_slide"] and rel.get("TargetMode") != "External":
            sub = resolve_target(slide_part, rel["Target"])
            for r2 in pkg.rels(sub):
                pass
            pkg.remove(sub)
            pkg.remove(rels_name(sub))
            pkg.ct_remove_override(sub)
    pkg.remove(slide_part)
    pkg.remove(rels_name(slide_part))
    pkg.ct_remove_override(slide_part)

def strip_existing_slides(pkg):
    """Delete every sldIdLst entry plus its part/rels/notes/content-type."""
    root = xml_root(pkg, "ppt/presentation.xml")
    rels = pkg.rels("ppt/presentation.xml")
    lst = root.find("p:sldIdLst", NS)
    keep_ids, removed_parts = [], []
    if lst is not None:
        for el in list(lst):
            rid = el.get(R_ID)
            rel = next((r for r in rels if r["Id"] == rid), None)
            if rel:
                part = resolve_target("ppt/presentation.xml", rel["Target"])
                drop_slide_parts(pkg, part)
                removed_parts.append(part)
            lst.remove(el)
            keep_ids.append(rid)
    pkg.set_rels("ppt/presentation.xml", [r for r in rels if r["Id"] not in keep_ids])
    return removed_parts

def set_sld_id_list(pkg, entries):
    """Rewrite <p:sldIdLst> (entries = [(id, rId)]) with byte-surgery on presentation.xml."""
    text = pkg.parts["ppt/presentation.xml"].decode("utf-8")
    block = ""
    if entries: block = "<p:sldIdLst>" + "".join('<p:sldId id="%d" r:id="%s"/>' % e for e in entries) + "</p:sldIdLst>"
    text = re.sub(r"<p:sldIdLst\s*/>|<p:sldIdLst>.*?</p:sldIdLst>", "", text, count=1, flags=re.S)
    if block:
        anchors = ["</p:notesMasterIdLst>", "</p:sldMasterIdLst>", "<p:sldSz", "<p:notesSz"]
        for a in anchors:
            if a in text:
                text = text.replace(a, block + a if a.startswith("<p:") else a + block, 1)
                break
        else:
            text = re.sub(r"(<p:presentation\b[^>]*>)", r"\1" + block, text, count=1)
    pkg.add("ppt/presentation.xml", text.encode("utf-8"))

def ensure_notes_master(pkg):
    """Return the notesMaster part, synthesising one (and its theme rel) if absent."""
    for rel in pkg.rels("ppt/presentation.xml"):
        if rel["Type"] == RT["notes_master"]:
            part = resolve_target("ppt/presentation.xml", rel["Target"])
            if part in pkg.parts: return part
    part = "ppt/notesMasters/notesMaster1.xml"
    n = 1
    while part in pkg.parts:
        n += 1
        part = "ppt/notesMasters/notesMaster%d.xml" % n
    pkg.add(part, (NOTES_MASTER_XML % (NS["a"], NS["r"], NS["p"], SPTREE_HEAD)).encode("utf-8"))
    pkg.ct_add_override(part, CT_NOTES_MASTER)
    base_theme = theme_part_of(pkg, masters(pkg)[0]) if masters(pkg) else None
    if base_theme:
        # PowerPoint rejects a notes master sharing the slide master's theme part, so
        # give it a private byte-identical copy (themeN.xml) like PowerPoint itself does.
        tn = max_number(list(pkg.parts), r"^ppt/theme/theme(\d+)\.xml$") + 1
        tcopy = "ppt/theme/theme%d.xml" % tn
        pkg.add(tcopy, pkg.parts[base_theme])
        pkg.ct_add_override(tcopy, CT_THEME)
        pkg.add_rel(part, RT["theme"], relpath(part, tcopy))
    rid = pkg.add_rel("ppt/presentation.xml", RT["notes_master"], relpath("ppt/presentation.xml", part))
    text = pkg.parts["ppt/presentation.xml"].decode("utf-8")
    if "<p:notesMasterIdLst>" not in text:
        tag = '<p:notesMasterIdLst><p:notesMasterId r:id="%s"/></p:notesMasterIdLst>' % rid
        anchor = "</p:sldMasterIdLst>"
        text = text.replace(anchor, anchor + tag, 1) if anchor in text else re.sub(r"(<p:presentation\b[^>]*>)", r"\1" + tag, text, count=1)
        pkg.add("ppt/presentation.xml", text.encode("utf-8"))
    return part

def cmd_build(args):
    """Copy the template zip and append plan slides; masters/layouts/theme untouched."""
    cmd = "build"
    template, plan_path, out = args.get("template"), args.get("plan"), args.get("o") or args.get("out")
    if not template or not os.path.isfile(template): return fail(cmd, "template_not_found", template)
    if not plan_path or not os.path.isfile(plan_path): return fail(cmd, "plan_not_found", plan_path)
    if not out: return fail(cmd, "output_required", "pass -o out.pptx")
    try:
        plan = read_json(plan_path)
    except Exception as e:
        return fail(cmd, "plan_invalid_json", str(e), plan=plan_path)
    pages = plan.get("slides", plan.get("pages")) if isinstance(plan, dict) else None
    if not isinstance(pages, list): return fail(cmd, "plan_invalid", "plan must be an object with a 'slides' array")
    try:
        pkg = Package.load(template)
        lays = layout_records(pkg)
    except Exception as e:
        return fail(cmd, "template_unreadable", str(e), template=template)
    if not lays: return fail(cmd, "template_has_no_layouts", template=template)
    # template evidence BEFORE: sha256 of every master / layout / theme part
    probe = Package.load(template)
    pat = r"ppt/(slideMasters/slideMaster|slideLayouts/slideLayout|theme/theme)\d+\.xml$"
    before = {n: sha256(probe.parts[n]) for n in probe.parts if re.match(pat, n)}
    if not args.get("keep-existing-slides"): strip_existing_slides(pkg)
    existing = presentation_slides(pkg)
    slide_no = max_number(list(pkg.parts), r"^ppt/slides/slide(\d+)\.xml$")
    notes_no = max_number(list(pkg.parts), r"^ppt/notesSlides/notesSlide(\d+)\.xml$")
    media_no = max_number(list(pkg.parts), r"^ppt/media/[^/]*?(\d+)\.[A-Za-z0-9]+$")
    sld_ids = [int(el.get("id")) for el, _ in existing if (el.get("id") or "").isdigit()]
    next_sld_id = max([256] + [i + 1 for i in sld_ids])
    pres_entries = [(int(el.get("id")), el.get(R_ID)) for el, _ in existing]
    plan_dir = os.path.dirname(os.path.abspath(plan_path))
    font_default = plan.get("font") if isinstance(plan, dict) else None
    slides_out, warnings, notes_master = [], [], None
    for pi, page in enumerate(pages):
        if not isinstance(page, dict): return fail(cmd, "plan_invalid", "slide %d is not an object" % pi)
        lay, err = choose_layout(lays, page.get("layout", page.get("layout_index")))
        if lay is None:
            return fail(cmd, err or "layout_not_found", "slide %d layout=%r" % (pi, page.get("layout")), available=[l["name"] for l in lays])
        font = page.get("font") or font_default
        size = page.get("font_size") or page.get("size")
        used, shapes, sid, title_text = set(), [], 2, ""
        def put(kind, value, shape_name):
            """Add one placeholder shape with inherited geometry (no xfrm)."""
            nonlocal sid, title_text
            paras = as_paragraphs(value)
            if not paras or all(p == "" for p in paras): return
            ph = pick_placeholder(lay, kind, used)
            if ph is None:
                warnings.append({"slide": pi, "warning": "no_placeholder_for_%s" % kind, "layout": lay["name"]})
                return
            used.add((ph["type"], ph["idx"]))
            if kind == "slide_number": shapes.append(_sldnum_shape(sid, shape_name, ph, pi + 1))
            else:
                shapes.append(_ph_shape(sid, shape_name, ph["type"], ph["idx"], _text_runs(paras, font, size if kind == "title" else None)))
                if kind == "title": title_text = "\n".join(paras)
            sid += 1
        if page.get("title"):
            put("title", page["title"], "Title %d" % sid)
            if len(str(page["title"])) > 80: warnings.append({"slide": pi, "warning": "title_long", "chars": len(str(page["title"]))})
        if page.get("subtitle"): put("subtitle", page["subtitle"], "Subtitle %d" % sid)
        if page.get("body") is not None: put("body", page["body"], "Content %d" % sid)
        if page.get("body2") is not None: put("body2", page["body2"], "Content %d" % sid)
        if page.get("caption"): put("caption", page["caption"], "Caption %d" % sid)
        if page.get("footer"): put("footer", page["footer"], "Footer %d" % sid)
        if page.get("slide_number"): put("slide_number", "x", "Slide Number %d" % sid)
        # layout rel first (rId1), then image rels, then notes
        slide_part = "ppt/slides/slide%d.xml" % (slide_no + 1)
        pkg.set_rels(slide_part, [{"Id": "rId1", "Type": RT["layout"], "Target": relpath(slide_part, lay["part"])}])
        img_specs = ([page["image"]] if page.get("image") else []) + list(page.get("images") or [])
        for k, spec in enumerate(img_specs):
            src = spec if isinstance(spec, str) else spec.get("path")
            if not src: return fail(cmd, "image_invalid", "slide %d image entry %d" % (pi, k))
            src = src if os.path.isabs(src) else os.path.join(plan_dir, src)
            if not os.path.isfile(src): return fail(cmd, "image_not_found", src, slide=pi)
            ext = os.path.splitext(src)[1].lower().lstrip(".") or "png"
            if ext not in CT_IMAGE: return fail(cmd, "image_type_unsupported", ext, slide=pi)
            media_no += 1
            media_part = "ppt/media/deckkit_image%d.%s" % (media_no, ext)
            pkg.add(media_part, open(src, "rb").read())
            pkg.ct_ensure_default(ext, CT_IMAGE[ext])
            rid = pkg.add_rel(slide_part, RT["image"], relpath(slide_part, media_part))
            wh = image_size(src) or (4, 3)
            if isinstance(spec, dict) and spec.get("box"): box = [int(float(v) * EMU_IN) for v in spec["box"]]
            elif isinstance(page.get("image_box"), list) and k == 0:
                box = [int(float(v) * EMU_IN) for v in page["image_box"]]
            else:
                box = [int(0.575 * 12192000), int(1.55 * EMU_IN), int(0.40 * 12192000), int(0.60 * 6858000)]
            shapes.append(_pic_shape(sid, rid, "Picture %d" % sid, page.get("image_alt") or os.path.basename(src), fit_box(wh[0], wh[1], box)))
            sid += 1
        pkg.add(slide_part, slide_xml("".join(shapes)).encode("utf-8"))
        pkg.ct_add_override(slide_part, CT_SLIDE)
        notes_text = as_paragraphs(page.get("notes"))
        notes_len = len("\n".join(notes_text)) if notes_text else 0
        if notes_text and any(notes_text):
            notes_master = notes_master or ensure_notes_master(pkg)
            notes_no += 1
            npart = "ppt/notesSlides/notesSlide%d.xml" % notes_no
            pkg.add(npart, notes_xml(notes_text, font).encode("utf-8"))
            pkg.ct_add_override(npart, CT_NOTES_SLIDE)
            pkg.set_rels(npart, [{"Id": "rId1", "Type": RT["notes_slide"], "Target": relpath(npart, slide_part)},
                                 {"Id": "rId2", "Type": RT["notes_master"], "Target": relpath(npart, notes_master)}])
            pkg.add_rel(slide_part, RT["notes_slide"], relpath(slide_part, npart))
        rid = pkg.add_rel("ppt/presentation.xml", RT["slide"], relpath("ppt/presentation.xml", slide_part))
        pres_entries.append((next_sld_id, rid))
        next_sld_id, slide_no = next_sld_id + 1, slide_no + 1
        text_all = "\n".join(t for t in [str(page.get("title") or ""), str(page.get("subtitle") or ""), "\n".join(as_paragraphs(page.get("body"))),
                                         "\n".join(as_paragraphs(page.get("body2"))),
                                         "\n".join(as_paragraphs(page.get("caption")))] if t)
        slides_out.append({"index": pi, "layout": lay["name"], "layout_part": lay["part"], "part": slide_part,
                           "title": title_text, "text_chars": len(text_all), "notes_chars": notes_len,
                           "images": len(img_specs), "placeholders": len(used)})
    set_sld_id_list(pkg, pres_entries)
    pkg.ct_save()
    try:
        pkg.save(out)
    except Exception as e:
        return fail(cmd, "write_failed", str(e), out=out)
    # template evidence AFTER (re-open the produced file, never reuse build state)
    after_pkg = Package.load(out)
    after = {n: sha256(after_pkg.parts[n]) for n in after_pkg.parts if re.match(pat, n)}
    preservation, all_same = {}, True
    for key, sub in (("masters", "slideMasters/"), ("layouts", "slideLayouts/"), ("theme", "theme/")):
        rows = [{"part": n, "before": before[n], "after": after.get(n), "unchanged": before[n] == after.get(n)} for n in sorted(before) if sub in n]
        preservation[key] = rows
        all_same = all_same and all(r["unchanged"] for r in rows)
    result = {"ok": True, "command": cmd, "version": VERSION, "template": os.path.abspath(template), "plan": os.path.abspath(plan_path),
              "out": os.path.abspath(out), "pages": len(slides_out), "total_slides": len(pres_entries),
              "kept_existing_slides": bool(args.get("keep-existing-slides")), "slides": slides_out,
              "totals": {"pages": len(slides_out), "text_chars": sum(s["text_chars"] for s in slides_out),
                         "notes_chars": sum(s["notes_chars"] for s in slides_out),
                         "images": sum(s["images"] for s in slides_out),
                         "notes_slides": sum(1 for s in slides_out if s["notes_chars"] > 0)},
              "template_preservation": preservation, "template_preserved": all_same,
              "warnings": warnings, "slide_size": None}
    try:
        sz = xml_root(after_pkg, "ppt/presentation.xml").find("p:sldSz", NS)
        if sz is not None:
            result["slide_size"] = {"cx": int(sz.get("cx")), "cy": int(sz.get("cy")),
                                    "width_in": inches(int(sz.get("cx"))), "height_in": inches(int(sz.get("cy")))}
    except Exception:
        pass
    return result


# --------------------------------------------------------------------------- #
# edit (surgical run-level text replacement)
# --------------------------------------------------------------------------- #
def slide_index_map(pkg):
    """0-based index -> (sldId element, slide part)."""
    return {i: (el, part) for i, (el, part) in enumerate(presentation_slides(pkg))}

def iter_text_runs(root):
    """Yield (sp_element, run_index, a:t element, current_text) in document order."""
    idx = 0
    for sp in root.iter(q("p:sp")):
        body = sp.find("p:txBody", NS)
        if body is None: continue
        run_no = 0
        for p in body.findall("a:p", NS):
            for node in p:
                if node.tag in ("{%s}r" % NS["a"], "{%s}fld" % NS["a"]):
                    t = node.find("a:t", NS)
                    if t is not None:
                        yield sp, run_no, t, t.text or ""
                        run_no += 1
        idx += 1

def slide_text_dump(root):
    """Per-shape text snapshot used for edit before/after evidence."""
    out = []
    for sp in root.iter(q("p:sp")):
        ph = shape_ph(sp)
        name_el = sp.find("p:nvSpPr/p:cNvPr", NS)
        out.append({"name": name_el.get("name") if name_el is not None else "", "ph": {"type": ph[0], "idx": ph[1]} if ph else None,
                    "text": part_text(sp)})
    return out

def cmd_edit(args):
    """Copy a start deck and replace text at run level; all-or-nothing on misses."""
    cmd = "edit"
    start, edits_path, out = args.get("start"), args.get("edits"), args.get("o") or args.get("out")
    if not start or not os.path.isfile(start): return fail(cmd, "start_not_found", start)
    if not edits_path or not os.path.isfile(edits_path): return fail(cmd, "edits_not_found", edits_path)
    if not out: return fail(cmd, "output_required", "pass -o out.pptx")
    try:
        spec = read_json(edits_path)
    except Exception as e:
        return fail(cmd, "edits_invalid_json", str(e))
    edits = spec.get("edits") if isinstance(spec, dict) else spec
    if not isinstance(edits, list) or not edits: return fail(cmd, "edits_invalid", "expected a non-empty array (or {edits:[...]})")
    try:
        pkg = Package.load(start)
    except Exception as e:
        return fail(cmd, "start_unreadable", str(e))
    if not args.get("keep_meta"): pass
    before_pkg = Package.load(start)
    smap = slide_index_map(pkg)
    title_cache = {}
    for i, (el, part) in slides_iter(pkg):
        title_cache[i] = ""
        if part in pkg.parts:
            for sp in xml_root(pkg, part).iter(q("p:sp")):
                key = shape_ph(sp)
                if key and key[0] in TITLE_TYPES:
                    title_cache[i] = part_text(sp)
                    break
    applied = []
    for ei, ed in enumerate(edits):
        if not isinstance(ed, dict) or "old" not in ed or "new" not in ed: return fail(cmd, "edits_invalid", "edit %d needs 'old' and 'new'" % ei)
        old, new = str(ed["old"]), sanitize_text(str(ed["new"]))
        target = None
        if ed.get("slide_index") is not None:
            i = int(ed["slide_index"])
            if i not in smap: return fail(cmd, "edit_rejected", "slide_index %d out of range" % i, edit_index=ei, hits=0)
            target = i
        elif ed.get("match_title") is not None:
            needle = str(ed["match_title"])
            hits = [i for i, t in title_cache.items() if t.strip() == needle.strip()]
            if not hits: hits = [i for i, t in title_cache.items() if needle in t]
            if len(hits) != 1:
                return fail(cmd, "edit_rejected", "match_title %r matched %d slides" % (needle, len(hits)), edit_index=ei, hits=0, matched=hits)
            target = hits[0]
        else:
            return fail(cmd, "edits_invalid", "edit %d needs slide_index or match_title" % ei)
        part = smap[target][1]
        root = xml_root(pkg, part)
        hits, changes = 0, []
        for sp, run_no, t, text in iter_text_runs(root):
            if old and old in text:
                n = text.count(old)
                hits += n
                name_el = sp.find("p:nvSpPr/p:cNvPr", NS)
                changes.append({"slide_index": target, "shape": name_el.get("name") if name_el is not None else "",
                                "run_index": run_no, "before": text, "after": text.replace(old, new)})
                t.text = text.replace(old, new)
        if hits == 0: return fail(cmd, "edit_rejected", "old text not found at run level", edit_index=ei, slide_index=target, old=old, hits=0)
        pkg.add(part, ET.tostring(root, encoding="utf-8", xml_declaration=True))
        applied.append({"edit_index": ei, "slide_index": target, "slide_part": part, "hits": hits, "changes": changes})
    # before / after text snapshots of touched slides
    touched = sorted({a["slide_index"] for a in applied})
    before_txt, after_txt = [], []
    for i in touched:
        part = smap[i][1]
        before_txt.append({"slide_index": i, "title": title_cache.get(i, ""), "shapes": slide_text_dump(xml_root(before_pkg, part))})
        after_txt.append({"slide_index": i, "title": slide_title_of(pkg, part), "shapes": slide_text_dump(xml_root(pkg, part))})
    # no content-type changes: edit only rewrites existing slide parts
    try:
        pkg.save(out)
    except Exception as e:
        return fail(cmd, "write_failed", str(e), out=out)
    # structural diff: every part outside the edited slides must be byte-identical
    out_pkg = Package.load(out)
    edited_parts = {smap[i][1] for i in touched}
    diffs = []
    for name in sorted(set(before_pkg.parts) | set(out_pkg.parts)):
        if name in edited_parts: continue
        a = before_pkg.parts.get(name)
        b = out_pkg.parts.get(name)
        if a is None or b is None or sha256(a) != sha256(b):
            diffs.append({"part": name, "status": "added" if a is None else ("removed" if b is None else "changed"),
                          "before": sha256(a) if a is not None else None,
                          "after": sha256(b) if b is not None else None})
    changed_runs = [c for a in applied for c in a["changes"]]
    return { "ok": True, "command": cmd, "version": VERSION, "start": os.path.abspath(start), "edits": os.path.abspath(edits_path),
        "out": os.path.abspath(out),
        "edits_applied": len(applied),
        "hits": sum(a["hits"] for a in applied),
        "applied": applied,
        "changed_runs": changed_runs,
        "before": before_txt,
        "after": after_txt,
        "edited_parts": sorted(edited_parts),
        "structural_diffs_outside_edits": diffs,
        "verdict": "pass" if not diffs else "fail",
    }

def slides_iter(pkg):
    """Enumerate (index, (sldId, part))."""
    for i, pair in enumerate(presentation_slides(pkg)):
        yield i, pair

def slide_title_of(pkg, part):
    """Title text of one slide part."""
    if part not in pkg.parts: return ""
    for sp in xml_root(pkg, part).iter(q("p:sp")):
        key = shape_ph(sp)
        if key and key[0] in TITLE_TYPES: return part_text(sp)
    return ""


# --------------------------------------------------------------------------- #
# render (soffice / libreoffice / unoconv / PowerPoint COM)
# --------------------------------------------------------------------------- #
def pdf_page_count(path):
    """Count PDF pages from /Type /Page, falling back to inflating streams."""
    data = open(path, "rb").read()
    n = len(re.findall(rb"/Type\s*/Page(?![s])", data))
    if n: return n
    for m in re.finditer(rb"stream\r?\n", data):
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0: continue
        try:
            chunk = zlib.decompress(data[start:end])
        except Exception:
            continue
        n += len(re.findall(rb"/Type\s*/Page(?![s])", chunk))
    return n

def which_renderer(name):
    """Locate a CLI renderer on PATH or in common install dirs."""
    p = shutil.which(name)
    if p: return p
    cands = [r"C:\Program Files\LibreOffice\program\%s.exe" % name, r"C:\Program Files (x86)\LibreOffice\program\%s.exe" % name,
             "/usr/bin/%s" % name, "/usr/local/bin/%s" % name,
             "/Applications/LibreOffice.app/Contents/MacOS/%s" % name]
    for c in cands:
        if os.path.isfile(c): return c
    return None

def _run(cmd, timeout=300):
    """Run a subprocess, returning (ok, stdout+stderr)."""
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, text=True, encoding="utf-8", errors="replace")
        return p.returncode == 0, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)

def _pngs_in(d):
    """Sorted PNG files in a directory."""
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(".png"))

def render_soffice(exe, pptx, out_dir):
    """LibreOffice headless -> PDF, then pdftoppm (if present) -> per-slide PNG."""
    ok, log = _run([exe, "--headless", "--norestore", "--convert-to", "pdf", "--outdir", out_dir, os.path.abspath(pptx)])
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    if not (ok and os.path.isfile(pdf)): return None, {"renderer": os.path.basename(exe), "status": "failed", "log": log[-2000:]}
    pages = pdf_page_count(pdf)
    pngs = []
    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm:
        ok2, log2 = _run([pdftoppm, "-r", "110", "-png", pdf, os.path.join(out_dir, "slide")])
        if ok2: pngs = _pngs_in(out_dir)
    return {"renderer": os.path.basename(exe), "status": "ok", "pdf": pdf, "pages": pages, "pngs": pngs, "png_count": len(pngs),
            "png_note": None if pngs else "pdftoppm unavailable; PDF only"}, None

def render_unoconv(exe, pptx, out_dir):
    """unoconv -> PDF (PNG conversion is not attempted)."""
    ok, log = _run([exe, "-f", "pdf", "-o", out_dir, os.path.abspath(pptx)])
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    if not (ok and os.path.isfile(pdf)): return None, {"renderer": "unoconv", "status": "failed", "log": log[-2000:]}
    return {"renderer": "unoconv", "status": "ok", "pdf": pdf, "pages": pdf_page_count(pdf), "pngs": [], "png_count": 0,
            "png_note": "unoconv cannot export per-slide PNG"}, None

def render_com_win32(pptx, out_dir):
    """PowerPoint COM via pywin32 (optional, lazily imported) -> PDF + one PNG per slide."""
    try:
        # optional accelerator only: imported by name so the module graph stays stdlib
        pythoncom = importlib.import_module("pythoncom")
        win32 = importlib.import_module("win32com.client")
    except Exception as e:
        return None, {"renderer": "powerpoint_com", "status": "unavailable", "reason": "pywin32 not importable: %s" % e}
    pdf = os.path.join(out_dir, "deck.pdf")
    pngs = []
    app = pres = None
    try:
        pythoncom.CoInitialize()
        app = win32.DispatchEx("PowerPoint.Application")
        try:
            app.DisplayAlerts = 1  # ppAlertsNone: never block on a repair prompt
        except Exception:
            pass
        pres = app.Presentations.Open(os.path.abspath(pptx), True, False, False)
        count = int(pres.Slides.Count)
        pres.SaveAs(pdf, 32)  # ppSaveAsPDF
        for i in range(1, count + 1):
            path = os.path.join(out_dir, "slide%02d.png" % i)
            pres.Slides(i).Export(path, "PNG", 1920, 1080)
            pngs.append(path)
        pres.Close()
        app.Quit()
        return {"renderer": "powerpoint_com", "status": "ok", "pdf": pdf, "pages": count,
                "pngs": pngs, "png_count": len(pngs), "slides_count": count}, None
    except Exception as e:
        for obj, meth in ((pres, "Close"), (app, "Quit")):
            try:
                if obj is not None: getattr(obj, meth)()
            except Exception:
                pass
        return None, {"renderer": "powerpoint_com", "status": "failed", "reason": str(e)}

def render_com_powershell(pptx, out_dir):
    """PowerPoint COM through PowerShell (keeps deck.py stdlib-only)."""
    ps = shutil.which("powershell") or shutil.which("pwsh")
    if not ps or os.name != "nt": return None, {"renderer": "powerpoint_com_ps", "status": "unavailable"}
    pdf = os.path.join(out_dir, "deck.pdf")
    script = r'''
$ErrorActionPreference = "Stop"
$app = New-Object -ComObject PowerPoint.Application
try { $app.DisplayAlerts = 1 } catch {}
$pres = $app.Presentations.Open("%s", $true, $false, $false)
$pres.SaveAs("%s", 32)
$n = $pres.Slides.Count
for ($i = 1; $i -le $n; $i++) {
  $pres.Slides($i).Export(("%s\slide{0:D2}.png" -f $i), "PNG", 1920, 1080)
}
Write-Output ("PAGES=" + $n)
$pres.Close()
$app.Quit()
''' % (os.path.abspath(pptx), pdf, out_dir)
    fd, tmp = tempfile.mkstemp(suffix=".ps1")
    os.close(fd)
    with open(tmp, "w", encoding="utf-8-sig") as f:
        f.write(script)
    try:
        ok, log = _run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", tmp], timeout=300)
    finally:
        if os.path.exists(tmp): os.remove(tmp)
    if not ok or not os.path.isfile(pdf): return None, {"renderer": "powerpoint_com_ps", "status": "failed", "log": log[-1500:]}
    m = re.search(r"PAGES=(\d+)", log)
    return {"renderer": "powerpoint_com_ps", "status": "ok", "pdf": pdf, "pages": int(m.group(1)) if m else pdf_page_count(pdf),
            "pngs": _pngs_in(out_dir), "png_count": len(_pngs_in(out_dir))}, None

def cmd_render(args):
    """Try each renderer in turn; report honestly when none is available."""
    cmd = "render"
    pptx, out_dir = args.get("pptx"), args.get("out-dir") or args.get("out_dir")
    if not pptx or not os.path.isfile(pptx): return fail(cmd, "pptx_not_found", pptx)
    if not out_dir: return fail(cmd, "out_dir_required", "pass --out-dir dir/")
    out_dir = os.path.abspath(out_dir)
    pptx = os.path.abspath(pptx)
    os.makedirs(out_dir, exist_ok=True)
    attempts = []
    if os.environ.get("DECKKIT_DISABLE_RENDERERS"):
        attempts.append({"renderer": "all", "status": "skipped", "reason": "DECKKIT_DISABLE_RENDERERS is set"})
    else:
        for name in ("soffice", "libreoffice"):
            exe = which_renderer(name)
            if not exe:
                attempts.append({"renderer": name, "status": "not_found"})
                continue
            res, err = render_soffice(exe, pptx, out_dir)
            attempts.append(err or {"renderer": name, "status": "ok", "pages": res["pages"]})
            if res:
                res["attempts"] = attempts
                res["command"] = cmd
                res["ok"] = True
                res["out_dir"] = os.path.abspath(out_dir)
                return res
        exe = shutil.which("unoconv")
        if not exe: attempts.append({"renderer": "unoconv", "status": "not_found"})
        else:
            res, err = render_unoconv(exe, pptx, out_dir)
            attempts.append(err or {"renderer": "unoconv", "status": "ok"})
            if res:
                res["attempts"] = attempts
                res["command"] = cmd
                res["ok"] = True
                return res
        res, err = render_com_win32(pptx, out_dir)
        attempts.append(err or {"renderer": "powerpoint_com", "status": "ok", "pages": res["pages"]})
        if res:
            res["attempts"] = attempts
            res["command"] = cmd
            res["ok"] = True
            return res
        res, err = render_com_powershell(pptx, out_dir)
        attempts.append(err or {"renderer": "powerpoint_com_ps", "status": "ok"})
        if res:
            res["attempts"] = attempts
            res["command"] = cmd
            res["ok"] = True
            return res
    return {"ok": False, "command": cmd, "status": "no_renderer", "verdict": "degraded",
            "pptx": os.path.abspath(pptx), "out_dir": os.path.abspath(out_dir),
            "attempts": attempts,
            "message": "no usable renderer (soffice/libreoffice/unoconv/PowerPoint COM)"}


# --------------------------------------------------------------------------- #
# verify (independent re-open; never reuses build state)
# --------------------------------------------------------------------------- #
def _ct_cover(pkg, part):
    """True if [Content_Types].xml covers the part."""
    ext = os.path.splitext(part)[1].lower().lstrip(".")
    defaults, overrides = pkg.ct()
    if part.endswith(".rels"): return any(d[0] == "rels" for d in defaults)
    if any(o[0].lower() == ("/" + part).lower() for o in overrides): return True
    return any(d[0] == ext for d in defaults)

def _item(name, template_value, applied, match, gate="enforced", detail=None):
    """One {item, template_value, applied, match, gate} machine-check record."""
    it = {"item": name, "template_value": template_value, "applied": applied, "match": match, "gate": gate}
    if detail is not None: it["detail"] = detail
    return it

def cmd_verify(args):
    """Re-open the produced pptx and check structure, inheritance, text and template hashes."""
    cmd = "verify"
    path = args.get("pptx")
    items = []
    if not path or not os.path.isfile(path):
        return {"ok": False, "command": cmd, "verdict": "fail", "gate": "not_found",
                "pptx": path, "checks": [_item("file_exists", args.get("template"), False, False, "not_found")],
                "summary": {"total": 1, "matched": 0, "failed": 1}}
    try:
        pkg = Package.load(path)
        zf_ok = True
        zmsg = "zipfile.testzip() -> None"
    except Exception as e:
        return {"ok": False, "command": cmd, "verdict": "fail", "gate": "unreadable", "pptx": os.path.abspath(path),
                "checks": [_item("zip_readable", None, False, False, "unreadable", str(e))],
                "summary": {"total": 1, "matched": 0, "failed": 1}, "error": "unreadable"}
    items.append(_item("zip_integrity", "valid OPC zip", zmsg, zf_ok))
    # 1. every XML part well-formed
    bad = []
    for name, data in pkg.parts.items():
        if name.endswith(".xml") or name.endswith(".rels"):
            try:
                ET.fromstring(data)
            except Exception as e:
                bad.append("%s: %s" % (name, e))
    items.append(_item("xml_wellformed", "all XML parse", "%d bad" % len(bad), not bad, detail=bad[:10] or None))
    # 2. content types cover every part
    uncovered = [n for n in pkg.parts if n != "[Content_Types].xml" and not _ct_cover(pkg, n)]
    items.append(_item("content_types_cover_parts", "every part covered",
                       "%d uncovered" % len(uncovered), not uncovered, detail=uncovered[:10] or None))
    # 3. sldIdLst count == slide parts actually present
    try:
        root = xml_root(pkg, "ppt/presentation.xml")
        lst = root.find("p:sldIdLst", NS)
        n_ids = len(lst.findall("p:sldId", NS)) if lst is not None else 0
    except Exception:
        n_ids = -1
    all_slide_parts = sorted(n for n in pkg.parts if re.match(r"^ppt/slides/slide\d+\.xml$", n))
    slide_parts = [p for _, p in presentation_slides(pkg) if p in pkg.parts]
    items.append(_item("sldIdLst_count", "len(sldIdLst) == slide parts", "%d ids / %d slide parts" % (n_ids, len(all_slide_parts)),
                       n_ids == len(all_slide_parts) and n_ids >= 0))
    # 4. relationships: targets exist, owners exist, no dangling/orphan rels
    problems = []
    for name in list(pkg.parts):
        if not name.endswith(".rels"): continue
        owner = rels_owner(name)
        if owner and owner not in pkg.parts:
            problems.append("%s: owner part missing" % name)
            continue
        for rel in pkg.rels(owner):
            if rel.get("TargetMode") == "External": continue
            target = resolve_target(owner, rel["Target"])
            if target not in pkg.parts: problems.append("%s -> %s missing" % (name, target))
    items.append(_item("no_orphan_rels", "all rel targets/owners exist", "%d problems" % len(problems), not problems, detail=problems[:10] or None))
    # 5. every slide rels points at an existing layout
    slide_layouts, missing_layout = {}, []
    for part in slide_parts:
        lay = None
        for rel in pkg.rels(part):
            if rel["Type"] == RT["layout"]: lay = resolve_target(part, rel["Target"])
        if not lay or lay not in pkg.parts: missing_layout.append(part)
        slide_layouts[part] = lay
    items.append(_item("slide_layout_links", "each slide -> existing layout", "%d missing" % len(missing_layout), not missing_layout,
                       detail=missing_layout or None))
    # 6. placeholders: type/idx exist in layout AND no explicit xfrm on the slide
    ph_bad, xfrm_bad, ph_total = [], [], 0
    for part in slide_parts:
        lay = slide_layouts.get(part)
        if not lay: continue
        lroot = xml_root(pkg, lay)
        lphs = {(shape_ph(sp)[0], shape_ph(sp)[1]) for sp in lroot.iter(q("p:sp")) if shape_ph(sp)}
        ltypes = {t for t, _ in lphs}
        for sp in xml_root(pkg, part).iter(q("p:sp")):
            key = shape_ph(sp)
            if not key: continue
            ph_total += 1
            if key not in lphs and not (key[0] in SPECIAL_TYPES and key[0] in ltypes): ph_bad.append({"slide": part, "ph": key, "layout": lay})
            if sp.find("p:spPr/a:xfrm", NS) is not None: xfrm_bad.append({"slide": part, "ph": key})
    items.append(_item("placeholder_in_layout", "ph (type,idx) exists in layout",
                       "%d placeholders, %d unmatched" % (ph_total, len(ph_bad)), not ph_bad,
                       gate="enforced" if slide_parts else "skipped_not_provided",
                       detail=ph_bad[:10] or None))
    items.append(_item("placeholder_no_xfrm", "slide ph carries no <a:xfrm>", "%d explicit xfrm" % len(xfrm_bad), not xfrm_bad,
                       gate="enforced" if slide_parts else "skipped_not_provided",
                       detail=xfrm_bad[:10] or None))
    # 7. media: every r:embed resolves + part exists
    img_bad, img_total = [], 0
    for part in slide_parts:
        rels = {r["Id"]: r for r in pkg.rels(part)}
        for node in xml_root(pkg, part).iter(q("a:blip")):
            img_total += 1
            rid = node.get(R_EMBED)
            rel = rels.get(rid)
            if not rel or resolve_target(part, rel["Target"]) not in pkg.parts: img_bad.append({"slide": part, "rId": rid})
    items.append(_item("image_embed_valid", "each a:blip r:embed -> media part", "%d images, %d broken" % (img_total, len(img_bad)), not img_bad,
                       detail=img_bad[:10] or None))
    # 8. U+FFFD anywhere in slide/notes text
    fffd = []
    for part in slide_parts + sorted(n for n in pkg.parts if n.startswith("ppt/notesSlides/")):
        if "\ufffd" in pkg.parts[part].decode("utf-8", "replace"): fffd.append(part)
    items.append(_item("cjk_no_replacement_char", "no U+FFFD in slide/notes XML", "%d parts with U+FFFD" % len(fffd), not fffd, detail=fffd or None))
    # 9. plan conformance (text / layout / notes / image count)
    plan_path = args.get("plan")
    gate = "enforced"
    if not plan_path: gate = "skipped_not_provided"
    if plan_path and not os.path.isfile(plan_path): gate = "not_found"
    plan_checks = []
    if gate == "enforced":
        try:
            plan = read_json(plan_path)
            pages = plan.get("slides", plan.get("pages"))
            lays = layout_records(pkg)
            if not isinstance(pages, list): raise ValueError("plan has no slides array")
            if len(pages) != len(slide_parts):
                plan_checks.append({"item": "page_count", "match": False, "template_value": len(pages), "applied": len(slide_parts)})
            for i, page in enumerate(pages):
                if i >= len(slide_parts): break
                part = slide_parts[i]
                lay, err = choose_layout(lays, page.get("layout", page.get("layout_index")))
                if lay is None:
                    plan_checks.append({"item": "slide%d_layout" % i, "match": False, "template_value": page.get("layout"), "applied": None})
                    continue
                got_lay = slide_layouts.get(part)
                plan_checks.append({"item": "slide%d_layout" % i, "match": got_lay == lay["part"], "template_value": lay["name"], "applied": got_lay})
                root_s = xml_root(pkg, part)
                shp = {shape_ph(sp): part_text(sp) for sp in root_s.iter(q("p:sp")) if shape_ph(sp)}
                expect = {}
                used = set()
                for kind, key in (("title", "title"), ("subtitle", "subtitle"), ("body", "body"),
                                  ("body2", "body2"), ("caption", "caption"), ("footer", "footer"),
                                  ("slide_number", "slide_number")):
                    val = page.get(key)
                    if val is None or val == "" or val == []: continue
                    if kind == "slide_number": val = str(i + 1)
                    ph = pick_placeholder(lay, kind, used)
                    if ph is None: continue
                    used.add((ph["type"], ph["idx"]))
                    expect[(ph["type"], ph["idx"])] = "\n".join(as_paragraphs(val))
                ok_text = all(shp.get(k, "") == v for k, v in expect.items()) and all(shp.get(k, "") == "" for k in shp if k not in expect)
                plan_checks.append({"item": "slide%d_text" % i, "match": ok_text, "template_value": {"%s/%s" % k: v for k, v in expect.items()},
                                    "applied": {"%s/%s" % k: v for k, v in shp.items()}})
                notes_want = "\n".join(as_paragraphs(page.get("notes")))
                notes_got = ""
                for rel in pkg.rels(part):
                    if rel["Type"] == RT["notes_slide"]:
                        np = resolve_target(part, rel["Target"])
                        if np in pkg.parts:
                            for sp in xml_root(pkg, np).iter(q("p:sp")):
                                key2 = shape_ph(sp)
                                if key2 and key2[0] == "body": notes_got = part_text(sp)
                if notes_want:
                    plan_checks.append({"item": "slide%d_notes" % i, "match": notes_got == notes_want,
                                        "template_value": notes_want, "applied": notes_got})
                want_img = (1 if page.get("image") else 0) + len(page.get("images") or [])
                got_img = len(list(root_s.iter(q("p:pic"))))
                plan_checks.append({"item": "slide%d_images" % i, "match": want_img == got_img, "template_value": want_img, "applied": got_img})
            bad_plan = [c for c in plan_checks if not c["match"]]
            items.append(_item("plan_conformance", "text/layout/notes/images match plan",
                               "%d/%d sub-checks pass" % (len(plan_checks) - len(bad_plan), len(plan_checks)),
                               not bad_plan, detail=bad_plan[:8] or None))
        except Exception as e:
            items.append(_item("plan_conformance", "plan readable", str(e), None, gate="unreadable"))
    else:
        items.append(_item("plan_conformance", "plan provided", None, None, gate=gate))
    # 10. template preservation (masters / layouts / theme)
    tpl = args.get("template")
    tgate = "enforced"
    diffs = []
    if not tpl: tgate = "skipped_not_provided"
    elif not os.path.isfile(tpl):
        tgate = "not_found"
    if tgate == "enforced":
        try:
            tpkg = Package.load(tpl)
            keys = [n for n in tpkg.parts if re.match(r"ppt/(slideMasters/slideMaster|slideLayouts/slideLayout|theme/theme)\d+\.xml$", n)]
            for n in sorted(keys):
                if n not in pkg.parts: diffs.append({"part": n, "status": "removed"})
                elif sha256(pkg.parts[n]) != sha256(tpkg.parts[n]):
                    diffs.append({"part": n, "status": "changed", "before": sha256(tpkg.parts[n]), "after": sha256(pkg.parts[n])})
            items.append(_item("template_parts_unchanged", "%d master/layout/theme parts" % len(keys),
                               "%d changed" % len(diffs), not diffs, detail=diffs[:10] or None))
        except Exception as e:
            items.append(_item("template_parts_unchanged", "template readable", str(e), None, gate="unreadable"))
    else:
        items.append(_item("template_parts_unchanged", "template provided", None, None, gate=tgate))
    failed = [i for i in items if i["match"] is False]
    verdict = "pass" if not failed else "fail"
    result = { "ok": not failed, "command": cmd, "version": VERSION, "pptx": os.path.abspath(path),
        "plan": os.path.abspath(plan_path) if plan_path else None,
        "template": os.path.abspath(tpl) if tpl else None,
        "verdict": verdict,
        "checks": items,
        "summary": {"total": len(items), "matched": sum(1 for i in items if i["match"] is True), "failed": len(failed),
                    "skipped": sum(1 for i in items if i["gate"] == "skipped_not_provided"),
                    "not_found": sum(1 for i in items if i["gate"] == "not_found"),
                    "unreadable": sum(1 for i in items if i["gate"] == "unreadable")},
        "plan_checks": plan_checks if gate == "enforced" else [],
        "slide_count": len(slide_parts),
        "masters": len(masters(pkg)),
        "layouts": len(layout_records(pkg)),
    }
    if args.get("embed-result"):
        target = args["embed-result"]
        merged = {}
        if os.path.isfile(target):
            try:
                merged = read_json(target)
                if not isinstance(merged, dict): merged = {"previous": merged}
            except Exception:
                merged = {}
        merged["verification"] = result
        write_json(target, merged)
        result["embedded_result"] = os.path.abspath(target)
    return result


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def parse_args(argv):
    """Tiny permissive parser: --key value pairs, --flag booleans, first token = command."""
    if not argv: return None, {}
    cmd = argv[0]
    args, i = {}, 1
    while i < len(argv):
        tok = argv[i]
        if tok.startswith("-") and tok != "-" and len(tok) > 1:
            key = tok.lstrip("-")
            if "=" in key: key, val = key.split("=", 1)
            elif i + 1 < len(argv) and not (argv[i + 1].startswith("-") and len(argv[i + 1]) > 1 and not re.match(r"^-?\d", argv[i + 1])):
                i += 1
                val = argv[i]
            else:
                val = True
            args[key.replace("_", "-")] = val
        i += 1
    return cmd, args
HANDLERS = {"inspect": cmd_inspect, "build": cmd_build, "edit": cmd_edit, "render": cmd_render, "verify": cmd_verify}

def main(argv=None):
    """Dispatch a subcommand; every path returns 0 (failures live in the JSON)."""
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    cmd, args = parse_args(argv)
    if not cmd or cmd in ("-h", "--help", "help"):
        emit({"ok": True, "command": "help", "version": VERSION, "usage": HELP, "commands": list(HANDLERS)})
        return 0
    handler = HANDLERS.get(cmd)
    if handler is None:
        emit(fail(cmd, "unknown_command", "known: %s" % ", ".join(HANDLERS), usage=HELP))
        return 0
    try:
        result = handler(args)
    except Exception as e:
        result = fail(cmd, "internal_error", "%s: %s" % (type(e).__name__, e), traceback=traceback.format_exc(limit=6))
    if isinstance(result, dict) and args.get("json") and cmd != "inspect":
        try:
            write_json(args["json"], result)
        except Exception as e:
            result["json_write_error"] = str(e)
    emit(result)
    return 0
if __name__ == "__main__": sys.exit(main())