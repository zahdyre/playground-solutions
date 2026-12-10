#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""deckkit —a PowerPoint deck engine built on the Python standard library only.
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
VERSION = "1.1.0"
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
HELP = """deckkit %s — stdlib-only PowerPoint deck engine for template adaptation
  case     --case case.json [--json out.json]
  skeleton --case case.json --out result.json
  inspect  --pptx T.pptx [--json out.json]
  dump     --pptx S.pptx [--json out.json] [--brief]
  build    --template T.pptx --plan plan.json -o out.pptx [--keep-existing-slides]
           [--allow-layout-fallback] [--skip-missing-images]
  edit     --start S.pptx --edits edits.json -o out.pptx
  render   --pptx out.pptx --out-dir dir/ [--json out.json] [--embed-result r.json]
  audit    --pptx D.pptx --template T.pptx [--plan plan.json] [--max-slides N]
           [--start-deck S.pptx] [--source material.txt] [--render render.json]
           [--case case.json] [--embed-result result.json] [--json audit.json]
  verify   --pptx D.pptx [--plan plan.json] [--template T.pptx] [--case case.json]
           [--render render.json] [--embed-result result.json] [--json verify.json]
Plan: {"max_slides":9,"defaults":{"footer":"..","slide_number":true},
       "type_scale":{"title":44,"body":32,"caption":14},
       "tradeoffs":[{"dropped":"..","reason":"..","source":"start.pptx#slide7"}],
       "slides":[{"layout":"Title Slide"|0,"title":..,"subtitle":..,"body":..| [..],
        "body2":..,"caption":..,"footer":..,"slide_number":true,"notes":..,
        "image":"x.png","images":[..],"image_box":[x,y,w,h],"claim":..,
        "evidence":[{"quote":..,"source_loc":..}],"migrated_from":[0]}]}
Edits: [{"slide_index":0|"match_title":"..","old":"..","new":".."}]
All commands exit 0; failures are JSON with ok=false.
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
                    # fixed timestamp: the same inputs must produce the same bytes
                    info = zipfile.ZipInfo(n, date_time=(1980, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = 0o600 << 16
                    z.writestr(info, self.parts[n])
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
# shared typography / geometry helpers (used by inspect, dump, build, audit)
# --------------------------------------------------------------------------- #
CAPTION_RE = re.compile(r"^\s*(图|表|Figure|Fig\.?|Table)\s*([0-9]+)")
FIGURE_REF_RE = re.compile(r"(图|表|Figure|Fig\.?|Table)\s*([0-9]+)")
NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?%?")
TITLE_SLOT = ("title", "ctrTitle")
DEFAULT_SCALE = {"title": 44.0, "body": 28.0, "subtitle": 28.0, "caption": 14.0,
                 "footer": 12.0, "slide_number": 12.0}

def _sz(node):
    """Point size from an *Pr/@sz attribute (hundredths of a point), or None."""
    if node is None: return None
    v = node.get("sz")
    if v is None: return None
    try: return int(v) / 100.0
    except (TypeError, ValueError): return None

def _flag(node, attr):
    """Tri-state boolean attribute (None when absent)."""
    if node is None: return None
    v = node.get(attr)
    if v is None: return None
    return v in ("1", "true", "on")

def _typeface(node, tag):
    """@typeface of a:latin / a:ea inside a run or defRPr."""
    if node is None: return None
    el = node.find(tag, NS)
    return el.get("typeface") if el is not None else None

def _color(node):
    """'1F3864' | 'scheme:accent1' | None for a run/defRPr fill."""
    if node is None: return None
    fill = node.find("a:solidFill", NS)
    if fill is None: return None
    srgb = fill.find("a:srgbClr", NS)
    if srgb is not None: return srgb.get("val")
    sch = fill.find("a:schemeClr", NS)
    if sch is not None: return "scheme:" + (sch.get("val") or "")
    return None

def para_text(p):
    """Text of one a:p, turning a:br into a newline."""
    buf = []
    for node in p:
        if node.tag in ("{%s}r" % NS["a"], "{%s}fld" % NS["a"]):
            t = node.find("a:t", NS)
            if t is not None and t.text: buf.append(t.text)
        elif node.tag == "{%s}br" % NS["a"]:
            buf.append("\n")
    return "".join(buf)

def para_runs(p):
    """Run-level records of one a:p (size/bold/italic/colour/typeface per run)."""
    out = []
    for node in p:
        if node.tag in ("{%s}r" % NS["a"], "{%s}fld" % NS["a"]):
            rpr = node.find("a:rPr", NS)
            t = node.find("a:t", NS)
            out.append({"text": (t.text or "") if t is not None else "",
                        "size": _sz(rpr), "bold": _flag(rpr, "b"), "italic": _flag(rpr, "i"),
                        "color": _color(rpr), "font_latin": _typeface(rpr, "a:latin"),
                        "font_ea": _typeface(rpr, "a:ea"),
                        "field": node.get("type") if node.tag == "{%s}fld" % NS["a"] else None})
        elif node.tag == "{%s}br" % NS["a"]:
            out.append({"text": "\n", "break": True})
    return out

def shape_paragraphs(el):
    """[(level, text, [runs])] for a shape's a:txBody."""
    body = el.find("p:txBody", NS)
    if body is None: return []
    out = []
    for p in body.findall("a:p", NS):
        ppr = p.find("a:pPr", NS)
        lvl = 0
        if ppr is not None and (ppr.get("lvl") or "").isdigit(): lvl = int(ppr.get("lvl"))
        out.append((lvl, para_text(p), para_runs(p)))
    return out

def shape_text(el):
    """Full text of a shape, paragraphs joined by \\n."""
    return "\n".join(p[1] for p in shape_paragraphs(el))

def master_style_pt(pkg, master_part, role):
    """lvl1 defRPr size of slideMaster titleStyle/bodyStyle/otherStyle."""
    if not master_part or master_part not in pkg.parts: return None
    try:
        root = xml_root(pkg, master_part)
    except Exception:
        return None
    tx = root.find("p:txStyles", NS)
    if tx is None: return None
    tag = {"title": "p:titleStyle", "body": "p:bodyStyle"}.get(role, "p:otherStyle")
    node = tx.find(tag, NS)
    if node is None: return None
    return _sz(node.find("a:lvl1pPr/a:defRPr", NS))

def layout_ph_pt(pkg, lay, ph):
    """Effective point size of a layout placeholder: (pt, 'layout'|'master'|'unknown')."""
    if not lay: return None, "unknown"
    part = lay.get("part")
    if part and part in pkg.parts:
        try:
            root = xml_root(pkg, part)
        except Exception:
            root = None
        if root is not None:
            for sp in root.iter(q("p:sp")):
                key = shape_ph(sp)
                if not key or key[0] != ph.get("type"): continue
                if ph.get("idx") is not None and key[1] != ph.get("idx"): continue
                body = sp.find("p:txBody", NS)
                if body is None: continue
                s = _sz(body.find("a:lstStyle/a:lvl1pPr/a:defRPr", NS))
                if s: return s, "layout"
                for p in body.findall("a:p", NS):
                    for node in p:
                        if node.tag in ("{%s}r" % NS["a"], "{%s}fld" % NS["a"]):
                            s = _sz(node.find("a:rPr", NS))
                            if s: return s, "layout"
                break
    role = "title" if ph.get("type") in TITLE_SLOT else ("other" if ph.get("type") in SPECIAL_TYPES else "body")
    s = master_style_pt(pkg, lay.get("master_part"), role)
    return (s, "master") if s else (None, "unknown")

def paragraph_pt(pkg, lay, sp, p):
    """Effective size of one paragraph: run > pPr > shape > layout > master."""
    best = None
    for node in p:
        if node.tag in ("{%s}r" % NS["a"], "{%s}fld" % NS["a"]):
            s = _sz(node.find("a:rPr", NS))
            if s and (best is None or s > best): best = s
    if best: return best, "run"
    ppr = p.find("a:pPr", NS)
    s = _sz(ppr.find("a:defRPr", NS)) if ppr is not None else None
    if s: return s, "ppr"
    body = sp.find("p:txBody", NS)
    s = _sz(body.find("a:lstStyle/a:lvl1pPr/a:defRPr", NS)) if body is not None else None
    if s: return s, "shape"
    key = shape_ph(sp)
    if key and lay: return layout_ph_pt(pkg, lay, {"type": key[0], "idx": key[1]})
    return None, "unknown"

def shape_pt(pkg, lay, sp):
    """Effective point size of a slide shape: (pt, source)."""
    body = sp.find("p:txBody", NS)
    vals = []
    if body is not None:
        for p in body.findall("a:p", NS):
            s, src = paragraph_pt(pkg, lay, sp, p)
            if s: vals.append((s, src))
    if vals:
        s, src = max(vals, key=lambda v: v[0])
        return s, src
    return None, "unknown"

def template_scale(pkg, lay):
    """Template-derived type scale for one layout (title / body / caption / footer)."""
    out = dict(DEFAULT_SCALE)
    src = {}
    for ph in (lay.get("placeholders") or []):
        t = ph.get("type")
        s, ssrc = layout_ph_pt(pkg, lay, ph)
        if not s: continue
        if t in TITLE_SLOT and "title" not in src:
            out["title"], src["title"] = s, ssrc
        elif t == "subTitle" and "subtitle" not in src:
            out["subtitle"], src["subtitle"] = s, ssrc
        elif t in ("obj", "body") and "body" not in src:
            out["body"], src["body"] = s, ssrc
        elif t in ("ftr", "sldNum", "dt") and "footer" not in src:
            out["footer"], src["footer"] = s, ssrc
    cap = int(round(out["body"] * 0.45 / 2.0)) * 2
    out["caption"] = float(max(12, min(18, cap)))
    out["slide_number"] = out["footer"]
    out["source"] = src
    return out

def geom_of(el):
    """(off, ext, explicit) for p:sp / p:pic / p:graphicFrame."""
    xfrm = el.find("p:spPr/a:xfrm", NS)
    if xfrm is None: xfrm = el.find("p:xfrm", NS)
    if xfrm is None: return None, None, False
    off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
    if off is None or ext is None: return None, None, False
    try:
        o = {"x": int(off.get("x", 0)), "y": int(off.get("y", 0))}
        e = {"cx": int(ext.get("cx", 0)), "cy": int(ext.get("cy", 0))}
    except (TypeError, ValueError):
        return None, None, False
    return o, e, True

def geom_json(off, ext):
    """Geometry record with EMU and inches (None-safe)."""
    if not off or not ext: return None
    return {"x": off["x"], "y": off["y"], "cx": ext["cx"], "cy": ext["cy"],
            "x_in": inches(off["x"]), "y_in": inches(off["y"]),
            "w_in": inches(ext["cx"]), "h_in": inches(ext["cy"])}

def resolve_geom(pkg, lay, sp):
    """Geometry of a slide shape, falling back to the matching layout placeholder."""
    off, ext, explicit = geom_of(sp)
    if off and ext: return off, ext, "slide", explicit
    key = shape_ph(sp)
    if key and lay:
        for ph in lay.get("placeholders") or []:
            if ph.get("type") == key[0] and (key[1] is None or ph.get("idx") == key[1]):
                if ph.get("off") and ph.get("ext"):
                    return ph["off"], ph["ext"], "layout", explicit
    return None, None, "unknown", explicit

def layout_of_slide(pkg, part):
    """Layout part targeted by a slide's first slideLayout relationship (or None)."""
    for rel in pkg.rels(part):
        if rel["Type"] == RT["layout"] and rel.get("TargetMode") != "External":
            return resolve_target(part, rel["Target"])
    return None

def notes_of_slide(pkg, part):
    """Notes body text of a slide ('' when there is no notesSlide)."""
    for rel in pkg.rels(part):
        if rel["Type"] == RT["notes_slide"] and rel.get("TargetMode") != "External":
            np = resolve_target(part, rel["Target"])
            if np not in pkg.parts: continue
            try:
                root = xml_root(pkg, np)
            except Exception:
                continue
            for sp in root.iter(q("p:sp")):
                key = shape_ph(sp)
                if key and key[0] == "body": return part_text(sp)
    return ""

def char_em(ch):
    """Approximate advance width of one character in em units."""
    o = ord(ch)
    if o < 128:
        if ch in "ilj.,:;'|!()[]": return 0.33
        if ch in "MW@%&": return 0.9
        if ch.isupper(): return 0.68
        return 0.53
    return 1.0

def text_em(s):
    """Approximate width of a string in em units."""
    return sum(char_em(c) for c in (s or ""))

def _iceil(x):
    """Integer ceiling without importing math."""
    i = int(x)
    return i if abs(x - i) < 1e-9 else i + 1

def estimate_fit(paragraphs, pt, w_in, h_in, l_ins=0.1, r_ins=0.1, t_ins=0.05, b_ins=0.05, line_factor=1.22):
    """Estimate whether text at `pt` fits a box (chars x size budget, no font metrics)."""
    if not pt or pt <= 0 or not w_in or not h_in:
        return {"pt": pt, "lines": None, "need_in": None, "box_in": None, "ratio": None,
                "overflow": None, "chars_per_line": None}
    usable_w = max(0.05, w_in - l_ins - r_ins)
    usable_h = max(0.05, h_in - t_ins - b_ins)
    cpl = usable_w * 72.0 / pt
    lines = 0
    chars = 0
    for p in paragraphs:
        p = p or ""
        chars += len(p)
        if not p:
            lines += 1
            continue
        lines += max(1, _iceil(text_em(p) / cpl))
    need = lines * pt * line_factor / 72.0
    return {"pt": round(pt, 2), "lines": lines, "chars": chars,
            "need_in": round(need, 3), "box_in": round(usable_h, 3),
            "ratio": round(need / usable_h, 3), "overflow": need > usable_h + 1e-6,
            "chars_per_line": round(cpl, 1)}

def estimate_capacity(w_in, h_in, pt):
    """How many characters a box holds at `pt` (CJK and Latin estimates)."""
    if not pt or not w_in or not h_in: return None
    usable_w = max(0.05, w_in - 0.2)
    usable_h = max(0.05, h_in - 0.1)
    cpl = usable_w * 72.0 / pt
    lines = int(usable_h / (pt * 1.22 / 72.0))
    return {"pt": round(pt, 2), "lines": lines,
            "chars_cjk": int(cpl * lines), "chars_latin": int(cpl * 1.9 * lines)}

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
        # capacity: how many characters each placeholder holds at the template's own size
        cap = {}
        for ph in lay["placeholders"]:
            if not ph.get("off") or not ph.get("ext"): continue
            pt, src = layout_ph_pt(pkg, lay, ph)
            if not pt: pt = DEFAULT_SCALE["title" if ph["type"] in TITLE_SLOT else "body"]
            c = estimate_capacity(inches(ph["ext"]["cx"]), inches(ph["ext"]["cy"]), pt)
            if c:
                c["pt_source"] = src
                cap["%s/%s" % (ph["type"], ph["idx"] if ph["idx"] is not None else "")] = c
        lay["capacity"] = cap
        lay["type_scale"] = template_scale(pkg, lay)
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
# dump (per-slide contract: layout, placeholders, shapes, runs, notes, pictures)
# --------------------------------------------------------------------------- #
def sp_name(el):
    """cNvPr/@name of any shape kind."""
    for path in ("p:nvSpPr/p:cNvPr", "p:nvPicPr/p:cNvPr", "p:nvGraphicFramePr/p:cNvPr"):
        node = el.find(path, NS)
        if node is not None: return node.get("name") or ""
    return ""

def sp_id(el):
    """cNvPr/@id of any shape kind."""
    for path in ("p:nvSpPr/p:cNvPr", "p:nvPicPr/p:cNvPr", "p:nvGraphicFramePr/p:cNvPr"):
        node = el.find(path, NS)
        if node is not None:
            v = node.get("id")
            return int(v) if v and v.isdigit() else None
    return None

def shape_kind(el):
    """Semantic kind used by dump/audit: title|subtitle|body|caption|footer|slide_number|..."""
    tag = el.tag
    if tag == q("p:pic"): return "picture"
    if tag == q("p:grpSp"): return "group"
    if tag == q("p:graphicFrame"):
        return "table" if el.find(".//a:tbl", NS) is not None else "object"
    ph = shape_ph(el)
    if ph:
        t = ph[0]
        if t in TITLE_SLOT: return "title"
        if t == "subTitle": return "subtitle"
        if t == "ftr": return "footer"
        if t == "sldNum": return "slide_number"
        if t == "dt": return "date"
        if t == "sldImg": return "slide_image"
        if t in ("obj", "body", "tx"):
            text = shape_text(el)
            if CAPTION_RE.match(text.strip() or ""): return "caption"
            return "body"
        return "placeholder"
    return "textbox" if el.find("p:txBody", NS) is not None else "shape"

def image_size_bytes(b):
    """PNG/JPEG/GIF/BMP pixel size from bytes (stdlib only); None if unknown."""
    if b[:8] == b"\x89PNG\r\n\x1a\n" and len(b) >= 24: return struct.unpack(">II", b[16:24])
    if b[:6] in (b"GIF87a", b"GIF89a") and len(b) >= 10: return struct.unpack("<HH", b[6:10])
    if b[:2] == b"BM" and len(b) >= 26:
        return struct.unpack("<ii", b[18:26])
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

def picture_record(pkg, slide_part, el, index):
    """Geometry + native aspect of a p:pic, including distortion flag."""
    off, ext, _ = geom_of(el)
    blip = el.find("p:blipFill/a:blip", NS)
    rid = blip.get(R_EMBED) if blip is not None else None
    rel = next((r for r in pkg.rels(slide_part) if r["Id"] == rid), None)
    media = resolve_target(slide_part, rel["Target"]) if rel and rel.get("TargetMode") != "External" else None
    native = None
    if media and media in pkg.parts: native = image_size_bytes(pkg.parts[media])
    disp = round(float(ext["cx"]) / ext["cy"], 4) if ext and ext.get("cy") else None
    nat = round(float(native[0]) / native[1], 4) if native and native[1] else None
    dev = round(abs(disp / nat - 1.0), 5) if disp and nat else None
    descr = None
    c = el.find("p:nvPicPr/p:cNvPr", NS)
    if c is not None: descr = c.get("descr")
    return {"index": index, "name": sp_name(el), "kind": "picture",
            "extent": geom_json(off, ext), "aspect": disp,
            "native_px": {"w": native[0], "h": native[1]} if native else None,
            "native_aspect": nat, "deviation": dev,
            "distorted": (dev is not None and dev > 0.02),
            "rid": rid, "media_part": media, "descr": descr}

def shape_record(pkg, lay, el, index, brief=False):
    """One shape of a slide, with runs and inherited geometry."""
    off, ext, gsrc, explicit = resolve_geom(pkg, lay, el)
    kind = shape_kind(el)
    paras = shape_paragraphs(el)
    runs = [r for p in paras for r in p[2]]
    pt, pt_src = shape_pt(pkg, lay, el) if kind not in ("picture", "group", "table", "object") else (None, "unknown")
    rec = {"index": index, "shape_id": sp_id(el), "name": sp_name(el), "kind": kind,
           "text": "\n".join(p[1] for p in paras),
           "geometry": geom_json(off, ext), "geometry_source": gsrc,
           "explicit_xfrm": bool(explicit), "pt": pt, "pt_source": pt_src,
           "placeholder": None}
    ph = shape_ph(el) if el.tag == q("p:sp") else None
    if ph:
        rec["placeholder"] = {"type": ph[0], "idx": ph[1]}
    if not brief:
        rec["paragraphs"] = [{"level": p[0], "text": p[1]} for p in paras]
        rec["runs"] = runs
        rec["font_latin"] = next((r.get("font_latin") for r in runs if r.get("font_latin")), None)
        rec["font_ea"] = next((r.get("font_ea") for r in runs if r.get("font_ea")), None)
        rec["font_inherited"] = rec["font_latin"] is None and rec["font_ea"] is None
        rec["explicit_sizes"] = sorted({r["size"] for r in runs if r.get("size")})
        rec["fields"] = [r.get("field") for r in runs if r.get("field")]
    return rec

def cmd_dump(args):
    """Export every slide: layout, placeholders, shapes, runs, notes and pictures."""
    path = args.get("pptx")
    if not path or not os.path.isfile(path): return fail("dump", "pptx_not_found", path)
    try:
        pkg = Package.load(path)
    except Exception as e:
        return fail("dump", "unreadable", str(e), file=path)
    try:
        pres = xml_root(pkg, "ppt/presentation.xml")
    except Exception as e:
        return fail("dump", "bad_presentation_xml", str(e), file=path)
    brief = bool(args.get("brief"))
    sz = pres.find("p:sldSz", NS)
    cx = int(sz.get("cx")) if sz is not None else None
    cy = int(sz.get("cy")) if sz is not None else None
    lays = layout_records(pkg)
    by_part = {l["part"]: l for l in lays}
    slides, totals = [], {"text_chars": 0, "notes_chars": 0, "pictures": 0,
                          "distorted": 0, "explicit_xfrm": 0, "explicit_sizes": 0}
    for i, (el, part) in enumerate(presentation_slides(pkg)):
        if part not in pkg.parts: continue
        try:
            root = xml_root(pkg, part)
        except Exception as e:
            slides.append({"index": i, "part": part, "error": "bad_slide_xml: %s" % e})
            continue
        lay_part = layout_of_slide(pkg, part)
        lay = by_part.get(lay_part)
        tree = root.find("p:cSld/p:spTree", NS)
        shapes, pics, phs = [], [], []
        for k, node in enumerate(list(tree) if tree is not None else []):
            if node.tag not in (q("p:sp"), q("p:pic"), q("p:graphicFrame"), q("p:grpSp")):
                continue
            rec = shape_record(pkg, lay, node, len(shapes), brief=brief)
            if rec["kind"] == "picture":
                pr = picture_record(pkg, part, node, len(shapes))
                pics.append(pr)
                rec.update({"aspect": pr["aspect"], "native_px": pr["native_px"],
                            "native_aspect": pr["native_aspect"], "deviation": pr["deviation"],
                            "distorted": pr["distorted"], "media_part": pr["media_part"]})
                totals["pictures"] += 1
                if pr["distorted"]: totals["distorted"] += 1
            if rec["explicit_xfrm"]: totals["explicit_xfrm"] += 1
            if rec.get("explicit_sizes"): totals["explicit_sizes"] += len(rec["explicit_sizes"])
            if rec["placeholder"]:
                phs.append({"type": rec["placeholder"]["type"], "idx": rec["placeholder"]["idx"],
                            "shape_index": rec["index"], "name": rec["name"],
                            "geometry": rec["geometry"], "explicit_xfrm": rec["explicit_xfrm"],
                            "pt": rec["pt"], "pt_source": rec["pt_source"]})
            shapes.append(rec)
        notes = notes_of_slide(pkg, part)
        text_chars = sum(len(s.get("text") or "") for s in shapes)
        totals["text_chars"] += text_chars
        totals["notes_chars"] += len(notes)
        slides.append({"index": i, "part": part, "layout_name": lay["name"] if lay else None,
                       "layout_index": lay["index"] if lay else None, "layout_part": lay_part,
                       "placeholder_count": len(phs), "placeholders": phs,
                       "shape_count": len(shapes), "shapes": shapes,
                       "pictures": pics, "notes": notes, "notes_chars": len(notes),
                       "has_notes": bool(notes.strip()), "text_chars": text_chars,
                       "distorted_pictures": sum(1 for p in pics if p["distorted"])})
    result = {"ok": True, "command": "dump", "version": VERSION, "file": os.path.abspath(path),
              "slide_size": {"cx": cx, "cy": cy, "width_in": inches(cx), "height_in": inches(cy),
                             "ratio": round(cx / cy, 4) if cx and cy else None},
              "layouts": [{"index": l["index"], "name": l["name"],
                           "placeholders": [{"type": p["type"], "idx": p["idx"]} for p in l["placeholders"]]}
                          for l in lays],
              "slide_count": len(slides), "slides": slides,
              "summary": {"slides": len(slides), "text_chars": totals["text_chars"],
                          "notes_chars": totals["notes_chars"], "pictures": totals["pictures"],
                          "distorted_pictures": totals["distorted"], "brief": brief,
                          "explicit_xfrm_shapes": totals["explicit_xfrm"],
                          "explicit_size_runs": totals["explicit_sizes"],
                          "slides_with_notes": sum(1 for s in slides if s.get("has_notes")),
                          "layouts_used": sorted({s.get("layout_name") for s in slides if s.get("layout_name")})}}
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

def best_layout(lays, page):
    """Closest layout when a plan names one the template does not have (degradation)."""
    need = 1 + (1 if page.get("body2") is not None else 0)
    def score(l):
        phs = l["placeholders"]
        title = any(p["type"] in TITLE_SLOT for p in phs)
        bodies = len([p for p in phs if p["type"] in BODY_TYPES and p["type"] != "subTitle"])
        sub = any(p["type"] == "subTitle" for p in phs)
        s = 10 if title else 0
        s += min(bodies, need) * 3
        if page.get("subtitle") and sub: s += 5
        if bodies < need: s -= 5
        return s
    return sorted(lays, key=score, reverse=True)[0]

def caption_mode(lay, page):
    """Where a caption goes: separate placeholder | append_body | append_body2 | none."""
    if not page.get("caption"): return "none"
    body_phs = [p for p in lay["placeholders"] if p["type"] in BODY_TYPES and p["type"] != "subTitle"]
    has_sub = any(p["type"] == "subTitle" for p in lay["placeholders"])
    taken = (1 if page.get("body") is not None else 0) + (1 if page.get("body2") is not None else 0)
    if has_sub or (len(body_phs) - taken) > 0: return "separate"
    if page.get("body2") is not None: return "append_body2"
    if page.get("body") is not None: return "append_body"
    return "separate"

def _text_runs(paragraphs, font, size=None, sizes=None, bullets=None):
    """Build <a:p> paragraphs; optional explicit latin+ea typeface (Chinese safe).
    `sizes` gives a per-paragraph size override; `bullets[i] is False` adds <a:buNone/>."""
    out = []
    for i, text in enumerate(paragraphs):
        sz = sizes[i] if sizes and i < len(sizes) else size
        ppr = "<a:pPr><a:buNone/></a:pPr>" if (bullets and i < len(bullets) and bullets[i] is False) else ""
        if text == "":
            out.append('<a:p>%s<a:endParaRPr lang="zh-CN"/></a:p>' % ppr)
            continue
        attrs = ' lang="zh-CN" altLang="en-US"'
        if sz: attrs += ' sz="%d"' % int(sz * 100)
        inner = ""
        if font: inner = '<a:latin typeface="%s"/><a:ea typeface="%s"/>' % (esc(font), esc(font))
        out.append('<a:p>%s<a:r><a:rPr%s>%s</a:rPr><a:t>%s</a:t></a:r></a:p>' % (ppr, attrs, inner, esc(text)))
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
    """Read PNG/JPEG/GIF/BMP pixel size with stdlib only; None if unknown."""
    with open(path, "rb") as f:
        return image_size_bytes(f.read())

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
    defaults = plan.get("defaults") if isinstance(plan.get("defaults"), dict) else {}
    scale_override = plan.get("type_scale") if isinstance(plan.get("type_scale"), dict) else {}
    scales = {}
    for l in lays:
        sc = template_scale(pkg, l)
        for k, v in scale_override.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool): sc[k] = float(v)
        scales[l["name"]] = sc
    def page_value(page, key, default=None):
        """Page-level value when present, else the plan default."""
        return page[key] if key in page else default
    slides_out, warnings, notes_master = [], [], None
    for pi, page in enumerate(pages):
        if not isinstance(page, dict): return fail(cmd, "plan_invalid", "slide %d is not an object" % pi)
        lay, err = choose_layout(lays, page.get("layout", page.get("layout_index")))
        if lay is None and args.get("allow-layout-fallback"):
            lay = best_layout(lays, page)
            warnings.append({"slide": pi, "warning": "layout_remapped", "from": page.get("layout"),
                             "to": lay["name"], "reason": err or "layout_not_found"})
        if lay is None:
            return fail(cmd, err or "layout_not_found", "slide %d layout=%r" % (pi, page.get("layout")), available=[l["name"] for l in lays])
        font = page.get("font") or font_default
        scale = scales.get(lay["name"]) or template_scale(pkg, lay)
        page_sizes = page.get("sizes") if isinstance(page.get("sizes"), dict) else {}
        used, shapes, sid, title_text = set(), [], 2, ""
        slot_log = []
        def slot_size(kind, ph):
            """Explicit size only where pure inheritance would break the template ladder."""
            v = page_sizes.get(kind)
            if kind == "body2" and not isinstance(v, (int, float)): v = page_sizes.get("body")
            if isinstance(v, (int, float)) and not isinstance(v, bool): return float(v), "plan"
            if kind == "title" and isinstance(page.get("font_size"), (int, float)):
                return float(page["font_size"]), "plan"
            if kind == "caption":
                inherited, _src = layout_ph_pt(pkg, lay, ph)
                want = scale.get("caption") or DEFAULT_SCALE["caption"]
                if inherited is None or inherited > want + 0.01: return want, "template_caption"
            return None, "inherit"
        def put(kind, value, shape_name, sizes=None, bullets=None, raw=False):
            """Add one placeholder shape with inherited geometry (no xfrm)."""
            nonlocal sid, title_text
            paras = list(value) if raw else as_paragraphs(value)
            if not paras or all(p == "" for p in paras): return
            ph = pick_placeholder(lay, kind, used)
            if ph is None:
                warnings.append({"slide": pi, "warning": "no_placeholder_for_%s" % kind, "layout": lay["name"]})
                return
            used.add((ph["type"], ph["idx"]))
            if kind == "slide_number":
                shapes.append(_sldnum_shape(sid, shape_name, ph, pi + 1))
                slot_log.append({"slot": kind, "ph": "%s/%s" % (ph["type"], ph["idx"]), "pt": None, "size_source": "field"})
                sid += 1
                return
            size, src = slot_size(kind, ph)
            shapes.append(_ph_shape(sid, shape_name, ph["type"], ph["idx"], _text_runs(paras, font, size, sizes, bullets)))
            if kind == "title": title_text = "\n".join(paras)
            eff = size or scale.get("body" if kind in ("body", "body2") else kind) or scale.get("body")
            if ph.get("off") and ph.get("ext") and eff and kind not in ("footer", "slide_number", "date"):
                est = estimate_fit(paras, eff, inches(ph["ext"]["cx"]), inches(ph["ext"]["cy"]))
                if est["overflow"]:
                    warnings.append({"slide": pi, "warning": "text_overflow_budget", "slot": kind,
                                     "chars": est["chars"], "pt": eff, "need_in": est["need_in"],
                                     "box_in": est["box_in"], "ratio": est["ratio"]})
            slot_log.append({"slot": kind, "ph": "%s/%s" % (ph["type"], ph["idx"]), "pt": eff, "size_source": src})
            sid += 1
        if page.get("title"):
            put("title", page["title"], "Title %d" % sid)
            if len(str(page["title"])) > 80: warnings.append({"slide": pi, "warning": "title_long", "chars": len(str(page["title"]))})
        if page.get("subtitle"): put("subtitle", page["subtitle"], "Subtitle %d" % sid)
        caption_value = page.get("caption")
        mode = caption_mode(lay, page)
        caption_append = mode in ("append_body", "append_body2")
        cap_pt = scale.get("caption") or DEFAULT_SCALE["caption"]
        if page.get("body") is not None:
            paras = as_paragraphs(page["body"])
            sizes = bullets = None
            if mode == "append_body":
                paras = paras + [str(caption_value)]
                sizes = [None] * (len(paras) - 1) + [cap_pt]
                bullets = [None] * (len(paras) - 1) + [False]
            put("body", paras, "Content %d" % sid, sizes=sizes, bullets=bullets, raw=True)
        if page.get("body2") is not None:
            paras = as_paragraphs(page["body2"])
            sizes = bullets = None
            if mode == "append_body2":
                paras = paras + [str(caption_value)]
                sizes = [None] * (len(paras) - 1) + [cap_pt]
                bullets = [None] * (len(paras) - 1) + [False]
            put("body2", paras, "Content %d" % sid, sizes=sizes, bullets=bullets, raw=True)
        if caption_value and mode == "separate":
            put("caption", caption_value, "Caption %d" % sid)
        footer = page_value(page, "footer", defaults.get("footer"))
        if footer: put("footer", footer, "Footer %d" % sid)
        slide_no_on = page_value(page, "slide_number", defaults.get("slide_number", False))
        if slide_no_on: put("slide_number", "x", "Slide Number %d" % sid)
        # layout rel first (rId1), then image rels, then notes
        slide_part = "ppt/slides/slide%d.xml" % (slide_no + 1)
        pkg.set_rels(slide_part, [{"Id": "rId1", "Type": RT["layout"], "Target": relpath(slide_part, lay["part"])}])
        img_specs = ([page["image"]] if page.get("image") else []) + list(page.get("images") or [])
        img_added = 0
        for k, spec in enumerate(img_specs):
            src = spec if isinstance(spec, str) else spec.get("path")
            if not src: return fail(cmd, "image_invalid", "slide %d image entry %d" % (pi, k))
            src = src if os.path.isabs(src) else os.path.join(plan_dir, src)
            if not os.path.isfile(src):
                if args.get("skip-missing-images"):
                    warnings.append({"slide": pi, "warning": "image_missing", "path": src})
                    continue
                return fail(cmd, "image_not_found", src, slide=pi)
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
            img_added += 1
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
                           "images": img_added, "image_specs": len(img_specs), "placeholders": len(used), "slots": slot_log,
                           "footer": footer, "slide_number": bool(slide_no_on),
                           "caption": page.get("caption") or "",
                           "migrated_from": page.get("migrated_from") or [],
                           "warnings": [w for w in warnings if w.get("slide") == pi]})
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
                         "warnings": len(warnings),
                         "notes_slides": sum(1 for s in slides_out if s["notes_chars"] > 0)},
              "template_preservation": preservation, "template_preserved": all_same,
              "type_scale": scales, "warnings": warnings, "slide_size": None}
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

def _cmd_render(args):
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

def cmd_render(args):
    """Render and (optionally) embed the render record + preview artifacts into result.json."""
    res = _cmd_render(args)
    if args.get("embed-result") and isinstance(res, dict):
        target = args["embed-result"]
        merged = {}
        if os.path.isfile(target):
            try:
                m = read_json(target)
                merged = m if isinstance(m, dict) else {"previous": m}
            except Exception:
                merged = {}
        rec = {"ok": bool(res.get("ok")), "status": res.get("status") or ("ok" if res.get("ok") else "failed"),
               "renderer": res.get("renderer"), "pages": res.get("pages"), "pdf": res.get("pdf"),
               "pngs": res.get("pngs") or [], "png_count": res.get("png_count") or len(res.get("pngs") or []),
               "attempts": res.get("attempts") or [], "out_dir": res.get("out_dir"),
               "message": res.get("message")}
        merged["render"] = rec
        arts = [x for x in [rec.get("pdf")] + list(rec.get("pngs") or []) if x]
        old = [a for a in (merged.get("artifacts") or []) if isinstance(a, str)]
        merged["artifacts"] = _uniq(old + arts)
        write_json(target, merged)
        res["embedded_result"] = os.path.abspath(target)
    return res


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
                defaults = plan.get("defaults") if isinstance(plan.get("defaults"), dict) else {}
                cmode = caption_mode(lay, page)
                for kind, key in (("title", "title"), ("subtitle", "subtitle"), ("body", "body"),
                                  ("body2", "body2"), ("caption", "caption"), ("footer", "footer"),
                                  ("slide_number", "slide_number")):
                    val = page.get(key, defaults.get(key))
                    if kind == "caption" and cmode != "separate": continue
                    if val is None or val == "" or val == []: continue
                    if kind == "slide_number": val = str(i + 1)
                    ph = pick_placeholder(lay, kind, used)
                    if ph is None: continue
                    used.add((ph["type"], ph["idx"]))
                    paras = as_paragraphs(val)
                    if kind == "body" and cmode == "append_body": paras = paras + [str(page.get("caption"))]
                    if kind == "body2" and cmode == "append_body2": paras = paras + [str(page.get("caption"))]
                    expect[(ph["type"], ph["idx"])] = "\n".join(paras)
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
        "file": os.path.abspath(args["json"]) if args.get("json") else None,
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
        # deck facts (re-read from the file, never from build state)
        d = build_deliverable(pkg, path, tpl, merged.get("render"))
        merged["deliverable"] = d
        # slides: plan fields merged with what the deck really holds
        plan_obj = None
        if plan_path and os.path.isfile(plan_path):
            try:
                candidate = read_json(plan_path)
                if isinstance(candidate, dict): plan_obj = candidate
            except Exception:
                plan_obj = None
        pages = (plan_obj.get("slides", plan_obj.get("pages")) or []) if isinstance(plan_obj, dict) else []
        if pages:
            merged["slides"] = slide_records(pages, pkg, {l["part"]: l for l in layout_records(pkg)})
        gates = merged.get("gates") if isinstance(merged.get("gates"), dict) else {}
        gates["verify"] = "enforced"
        if args.get("case"):
            gates["contract"] = _gate_from_path(args["case"], "case")
        merged["gates"] = gates
        merged["checks"] = {"audit": (merged.get("consistency_check") or {}).get("summary"),
                            "verify": result["summary"],
                            "render": (merged.get("render") or {}).get("status")}
        case_obj = None
        if args.get("case") and os.path.isfile(args["case"]):
            try: case_obj = read_json(args["case"])
            except Exception: case_obj = None
        contract = (case_obj or {}).get("output_contract") or merged.get("output_contract") or {}
        merged = contract_fill(merged, contract)
        if case_obj and case_obj.get("case_id") and not merged.get("case_id"):
            merged["case_id"] = case_obj["case_id"]
        if args.get("render"):
            rmeta = _render_meta(args.get("render"))
            if rmeta is not None: merged["render"] = rmeta
        arts = [d["pptx"]]
        r = merged.get("render") or {}
        if r.get("pdf"): arts.append(r["pdf"])
        for p in (r.get("pngs") or [])[:40]: arts.append(p)
        for k in ("audit", "verification"):
            f = (merged.get(k) or {}).get("file")
            if f: arts.append(f)
        old = [a for a in (merged.get("artifacts") or []) if isinstance(a, str)]
        merged["artifacts"] = _uniq([d["pptx"]] + old + arts)
        rmeta = merged.get("render") or {}
        if rmeta.get("status") != "ok":
            lim = [x for x in (merged.get("limits") or []) if isinstance(x, str)]
            if rmeta.get("status") == "no_renderer":
                msg = "render: no_renderer — PDF/PNG previews unavailable (deck still delivered)"
            else:
                msg = "render: %s (%s)" % (rmeta.get("status") or "missing", rmeta.get("renderer") or "no renderer")
            if msg not in lim: lim.append(msg)
            merged["limits"] = lim
        level, reason = decide_status(merged)
        merged["status"] = pick_status(level, contract)
        merged["status_reason"] = reason
        merged["status_level"] = level
        if level != "complete":
            lim = [x for x in (merged.get("limits") or []) if isinstance(x, str)]
            if reason not in lim: lim.append(reason)
            merged["limits"] = lim
        write_json(target, merged)
        result["embedded_result"] = os.path.abspath(target)
        result["status"] = merged["status"]
        result["status_reason"] = reason
    return result


# --------------------------------------------------------------------------- #
# audit (whole-deck template conformance: triples + four-state gates)
# --------------------------------------------------------------------------- #
def normalize_text(s):
    """Collapse every whitespace run to one space (for verbatim checks)."""
    return re.sub(r"\s+", " ", s or "").strip()

def numbers_in(text, min_digits=2):
    """Numeric tokens worth tracing back to a quote (>=2 digits or a percentage)."""
    out = []
    for m in NUMBER_RE.finditer(text or ""):
        tok = m.group(0)
        digits = re.sub(r"\D", "", tok)
        if len(digits) >= min_digits or tok.endswith("%"): out.append(tok)
    return out

def load_source_text(path):
    """Read a text/JSON source file, a directory of them, or a .pptx into one corpus."""
    if not path or not os.path.exists(path): return None
    if path.lower().endswith(".pptx"):
        try:
            pkg = Package.load(path)
            chunks = []
            for _el, part in presentation_slides(pkg):
                if part not in pkg.parts: continue
                for sp in xml_root(pkg, part).iter(q("p:sp")):
                    t = part_text(sp)
                    if t: chunks.append(t)
                nt = notes_of_slide(pkg, part)
                if nt: chunks.append(nt)
            return "\n".join(chunks)
        except Exception:
            return None
    if os.path.isdir(path):
        chunks = []
        for name in sorted(os.listdir(path)):
            p = os.path.join(path, name)
            if os.path.isfile(p) and os.path.splitext(name)[1].lower() in (".txt", ".md", ".json", ".csv", ".tex"):
                try:
                    with open(p, "r", encoding="utf-8", errors="replace") as f: chunks.append(f.read())
                except Exception:
                    pass
        return "\n".join(chunks)
    # a binary source (PDF/DOCX/...) is *unreadable* here, not an empty corpus:
    # convert it to text first, otherwise every quote would look fabricated
    if os.path.splitext(path)[1].lower() in (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".zip",
                                             ".png", ".jpg", ".jpeg", ".gif", ".pptx.bak"):
        return None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return None

def collect_shapes(pkg, part, lay):
    """Shapes + pictures + root of one slide, in document order."""
    root = xml_root(pkg, part)
    tree = root.find("p:cSld/p:spTree", NS)
    shapes, pics = [], []
    for node in (list(tree) if tree is not None else []):
        if node.tag not in (q("p:sp"), q("p:pic"), q("p:graphicFrame"), q("p:grpSp")): continue
        rec = shape_record(pkg, lay, node, len(shapes))
        if rec["kind"] == "picture":
            pr = picture_record(pkg, part, node, len(shapes))
            rec.update({"aspect": pr["aspect"], "native_px": pr["native_px"],
                        "native_aspect": pr["native_aspect"], "deviation": pr["deviation"],
                        "distorted": pr["distorted"], "media_part": pr["media_part"]})
            pics.append(pr)
        shapes.append(rec)
    return shapes, pics, root

def _gate_from_path(path, given_key):
    """Four-state gate for an optional input path."""
    if path is None or path is True: return "skipped_not_provided"
    if not os.path.isfile(path): return "not_found"
    return "enforced"

def audit_page(pkg, i, part, lay, scale, tpl_parts, tpl_gate, plan_page, source_ctx, max_slides):
    """All per-page triples for one slide."""
    chk = []
    n = i + 1
    prefix = "slide%02d." % n
    shapes, pics, root = collect_shapes(pkg, part, lay)
    text_shapes = [s for s in shapes if (s.get("text") or "").strip()]
    body_shapes = [s for s in text_shapes if s["kind"] not in ("footer", "slide_number", "date")]
    # captions may be their own shape or the last paragraph of a body placeholder
    caps, cap_idx = [], set()
    for s in body_shapes:
        for pj, p in enumerate(s.get("paragraphs") or []):
            ptxt = (p.get("text") or "").strip()
            m = CAPTION_RE.match(ptxt)
            if not m: continue
            size = max([r.get("size") or 0 for r in (p.get("runs") or [])] or [0]) or s.get("pt")
            caps.append({"label": m.group(1), "num": int(m.group(2)), "shape": s["name"],
                         "pt": size, "text": ptxt[:80]})
            cap_idx.add((s["index"], pj))
    # 1. layout inheritance -------------------------------------------------- #
    lay_name = lay["name"] if lay else None
    if lay is None:
        chk.append(_item(prefix + "layout_inheritance", "slide -> existing layout", {"layout_part": None}, False, "not_found",
                         "slide has no resolvable slideLayout relationship"))
    else:
        keys = {(p["type"], p["idx"]) for p in lay["placeholders"]}
        types = {p["type"] for p in lay["placeholders"]}
        unmatched = []
        for sp in root.iter(q("p:sp")):
            key = shape_ph(sp)
            if not key: continue
            if key not in keys and not (key[0] in SPECIAL_TYPES and key[0] in types):
                unmatched.append("%s/%s" % key)
        in_tpl = (lay["part"] in tpl_parts) if tpl_gate == "enforced" else None
        gate = tpl_gate
        match = None if gate != "enforced" else (in_tpl and not unmatched)
        chk.append(_item(prefix + "layout_inheritance",
                         "layout part exists in template and every ph (type,idx) matches it",
                         {"layout": lay_name, "layout_part": lay["part"], "in_template": in_tpl,
                          "placeholders": len(keys), "unmatched": unmatched},
                         match, gate, unmatched or None))
    # 2. no explicit xfrm on placeholders ------------------------------------ #
    xfrm = [s["name"] for s in shapes if s.get("placeholder") and s.get("explicit_xfrm")]
    chk.append(_item(prefix + "no_xfrm_override", "placeholder <p:spPr> has no <a:xfrm> (geometry inherited)",
                     {"placeholders": sum(1 for s in shapes if s.get("placeholder")), "explicit_xfrm": xfrm},
                     not xfrm, "enforced"))
    # 3. font ladder --------------------------------------------------------- #
    roles = {"title": [], "subtitle": [], "body": [], "caption": []}
    for s in text_shapes:
        if s["kind"] in ("title", "subtitle"):
            if s.get("pt"): roles[s["kind"]].append(s["pt"])
        elif s["kind"] == "caption":
            if s.get("pt"): roles["caption"].append(s["pt"])
        elif s["kind"] not in ("footer", "slide_number", "date") and s.get("pt"):
            roles["body"].append(s["pt"])
    for c in caps:
        if c.get("pt"): roles["caption"].append(c["pt"])
    floors = {"title": scale["title"], "body": scale["body"], "caption": scale["caption"], "subtitle": scale["subtitle"]}
    violations = []
    for role, vals in roles.items():
        if vals and min(vals) < floors[role] - 0.01:
            violations.append("%s %.1f < floor %.1f" % (role, min(vals), floors[role]))
    if roles["title"] and roles["body"] and min(roles["title"]) < max(roles["body"]) - 0.01:
        violations.append("title %.1f < body %.1f" % (min(roles["title"]), max(roles["body"])))
    if roles["body"] and roles["caption"] and max(roles["body"]) < max(roles["caption"]) - 0.01:
        violations.append("body %.1f < caption %.1f" % (max(roles["body"]), max(roles["caption"])))
    if roles["title"] and roles["caption"] and not roles["body"] and min(roles["title"]) < max(roles["caption"]) - 0.01:
        violations.append("title %.1f < caption %.1f" % (min(roles["title"]), max(roles["caption"])))
    any_role = any(roles.values())
    chk.append(_item(prefix + "font_ladder",
                     "title >= body >= caption and all >= template floor (title %.0f / body %.0f / caption %.0f / sub %.0f)"
                     % (floors["title"], floors["body"], floors["caption"], floors["subtitle"]),
                     {"title_pt": roles["title"], "subtitle_pt": roles["subtitle"], "body_pt": roles["body"],
                      "caption_pt": roles["caption"], "floor_pt": floors, "violations": violations},
                     (not violations) if any_role else None,
                     "enforced" if any_role else "skipped_not_provided", violations or None))
    # 4. text overflow budget ------------------------------------------------ #
    fits = []
    for s in text_shapes:
        if s["kind"] in ("footer", "slide_number", "date"): continue
        g, pt = s.get("geometry"), s.get("pt")
        if not g or not pt: continue
        est = estimate_fit([p["text"] for p in (s.get("paragraphs") or [])], pt, g["w_in"], g["h_in"])
        est.update({"name": s["name"], "slot": s["kind"]})
        fits.append(est)
    overflow = [f for f in fits if f.get("overflow")]
    worst = max(fits, key=lambda f: f.get("ratio") or 0) if fits else None
    chk.append(_item(prefix + "text_fit", "chars x size budget fits the inherited box (no overflow, no silent shrink)",
                     {"boxes": len(fits), "worst": ({"name": worst["name"], "slot": worst["slot"], "pt": worst["pt"],
                                                     "lines": worst["lines"], "need_in": worst["need_in"],
                                                     "box_in": worst["box_in"], "ratio": worst["ratio"]} if worst else None),
                      "overflow": [{"name": f["name"], "slot": f["slot"], "ratio": f["ratio"]} for f in overflow]},
                     (not overflow) if fits else None,
                     "enforced" if fits else "skipped_not_provided"))
    # 5. picture aspect ------------------------------------------------------ #
    if not pics:
        chk.append(_item(prefix + "image_aspect", "display aspect within 2% of native pixel aspect", {"pictures": 0},
                         None, "skipped_not_provided", "no picture on this slide"))
    else:
        known = [p for p in pics if p.get("deviation") is not None]
        maxdev = max((p["deviation"] for p in known), default=None)
        chk.append(_item(prefix + "image_aspect", "|display_aspect / native_aspect - 1| <= 0.02",
                         {"pictures": len(pics), "native_known": len(known), "max_deviation": maxdev,
                          "worst": (max(known, key=lambda p: p["deviation"])["name"] if known else None)},
                         (maxdev <= 0.02) if known else None,
                         "enforced" if known else "skipped_not_provided",
                         None if known else "native pixel size unavailable for an image"))
    # 6. footer placeholder -------------------------------------------------- #
    lay_ftr = any(p["type"] == "ftr" for p in ((lay or {}).get("placeholders") or []))
    ftr = next((s for s in shapes if (s.get("placeholder") or {}).get("type") == "ftr"), None)
    ftr_text = (ftr.get("text") or "").strip() if ftr else ""
    chk.append(_item(prefix + "footer", "layout footer placeholder is carried on the slide with text",
                     {"layout_has_ftr": lay_ftr, "on_slide": ftr is not None, "text": ftr_text},
                     (bool(ftr_text) if lay_ftr else None),
                     "enforced" if lay_ftr else "not_found",
                     None if lay_ftr else "template layout has no footer placeholder"))
    # 7. slide number placeholder -------------------------------------------- #
    lay_sn = any(p["type"] == "sldNum" for p in ((lay or {}).get("placeholders") or []))
    sn = next((s for s in shapes if (s.get("placeholder") or {}).get("type") == "sldNum"), None)
    fields = (sn.get("fields") or []) if sn else []
    sn_ok = bool(sn) and ("slidenum" in fields or (sn.get("text") or "").strip() == str(n))
    chk.append(_item(prefix + "slide_number", "layout slide-number placeholder carries a live slidenum field",
                     {"layout_has_sldNum": lay_sn, "on_slide": sn is not None, "fields": fields,
                      "text": (sn.get("text") or "") if sn else ""},
                     (sn_ok if lay_sn else None), "enforced" if lay_sn else "not_found",
                     None if lay_sn else "template layout has no slide-number placeholder"))
    # 8. caption / figure number --------------------------------------------- #
    if not caps:
        chk.append(_item(prefix + "caption_ref", "figure/table caption number is referenced by the body text",
                         {"captions": []}, None, "skipped_not_provided", "no caption on this slide"))
    else:
        rest = "\n".join(p.get("text") or "" for s in body_shapes
                         for pj, p in enumerate(s.get("paragraphs") or []) if (s["index"], pj) not in cap_idx)
        refs = [int(x[1]) for x in FIGURE_REF_RE.findall(rest)]
        missing = [c["num"] for c in caps if c["num"] not in refs]
        chk.append(_item(prefix + "caption_ref", "every caption number appears in the body text",
                         {"captions": caps, "body_refs": refs, "unreferenced": missing},
                         not missing, "enforced"))
    # 9. notes --------------------------------------------------------------- #
    notes = notes_of_slide(pkg, part)
    chk.append(_item(prefix + "notes", "notes slide exists and is not empty", {"chars": len(notes.strip())},
                     bool(notes.strip()), "enforced"))
    # 10. notes must not repeat the slide text ------------------------------- #
    if not notes.strip():
        chk.append(_item(prefix + "notes_not_repeat", "notes are spoken language, not a copy of the body",
                         {"chars": 0}, None, "skipped_not_provided"))
    else:
        body_paras = [p["text"] for s in body_shapes for p in (s.get("paragraphs") or [])]
        nb = normalize_text(notes)
        repeats = [p for p in body_paras if len(normalize_text(p)) >= 10 and normalize_text(p) in nb]
        chk.append(_item(prefix + "notes_not_repeat", "no body paragraph (>=10 chars) appears verbatim in notes",
                         {"repeated": repeats, "notes_chars": len(nb)},
                         not repeats and nb != normalize_text("".join(body_paras)),
                         "enforced", repeats or None))
    # 11. evidence trace (only with a source corpus) ------------------------- #
    if source_ctx is None:
        chk.append(_item(prefix + "evidence_trace", "quotes verbatim in source; page numbers backed by quotes",
                         None, None, "skipped_not_provided", "no --source corpus"))
    else:
        corpus = source_ctx["normalized"]
        quotes = [q.get("quote") for q in ((plan_page or {}).get("evidence") or []) if isinstance(q, dict)]
        verbatim = [q for q in quotes if q and normalize_text(q) in corpus]
        page_text = "\n".join(s["text"] for s in body_shapes)
        nums = numbers_in(page_text)
        backed = [t for t in nums if any(t in (q or "") for q in quotes)]
        unbacked = [t for t in nums if t not in backed]
        miss_q = [q for q in quotes if q not in verbatim]
        if not quotes:
            chk.append(_item(prefix + "evidence_trace", "quotes verbatim in source; numbers backed by quotes",
                             {"quotes": 0, "numbers": nums}, None, "skipped_not_provided", "plan page has no evidence"))
        else:
            chk.append(_item(prefix + "evidence_trace",
                             "every quote verbatim in source; every page number appears in a quote",
                             {"quotes": len(quotes), "verbatim": len(verbatim), "numbers": nums,
                              "backed": backed, "unbacked": unbacked, "missing_quotes": miss_q[:5]},
                             (not miss_q and not unbacked), "enforced",
                             (miss_q[:3] or unbacked[:5]) or None))
    # 12. plan layout -------------------------------------------------------- #
    if plan_page is None:
        chk.append(_item(prefix + "plan_layout", "deck layout equals the plan layout", None, None, "skipped_not_provided"))
    else:
        want = plan_page.get("layout")
        got_name = lay_name
        ok = False
        if isinstance(want, int) and not isinstance(want, bool):
            ok = lay is not None and lay["index"] == want
        elif isinstance(want, str):
            ok = (got_name or "").casefold() == want.casefold()
        chk.append(_item(prefix + "plan_layout", "deck layout equals the plan layout",
                         {"planned": want, "applied": got_name}, ok, "enforced",
                         None if ok else "layout differs from plan"))
    return chk

def _migration_triple(pkg, start_path, plan, plan_pages):
    """Every starting-deck slide is either migrated (title kept) or listed in tradeoffs."""
    if not start_path or not os.path.isfile(start_path):
        return _item("deck.migration_coverage", "every starting-deck slide is migrated or listed in tradeoffs",
                     None, None, "not_found" if start_path else "skipped_not_provided")
    if not isinstance(plan, dict) or not plan_pages:
        return _item("deck.migration_coverage", "every starting-deck slide is migrated or listed in tradeoffs",
                     None, None, "skipped_not_provided", "no plan")
    try:
        spkg = Package.load(start_path)
        starts = []
        for i, (el, part) in enumerate(presentation_slides(spkg)):
            title = ""
            for sp in xml_root(spkg, part).iter(q("p:sp")):
                key = shape_ph(sp)
                if key and key[0] in TITLE_SLOT:
                    title = part_text(sp)
                    break
            starts.append({"index": i, "title": title})
    except Exception as e:
        return _item("deck.migration_coverage", "starting deck readable", str(e), None, "unreadable")
    declared, targets, traded = set(), {}, {}
    for pi, page in enumerate(plan_pages):
        mf = page.get("migrated_from") if isinstance(page, dict) else None
        if isinstance(mf, int): mf = [mf]
        for x in (mf or []):
            if isinstance(x, int) and 0 <= x < len(starts):
                declared.add(x)
                targets.setdefault(x, []).append(pi)
    for t in (plan.get("tradeoffs") or []):
        if not isinstance(t, dict): continue
        for m in re.finditer(r"(?:slide|页)\s*#?\s*(\d+)", str(t.get("source") or ""), re.I):
            k = int(m.group(1)) - 1
            if 0 <= k < len(starts): traded[k] = t
    missing = [i + 1 for i in range(len(starts)) if i not in declared and i not in traded]
    lost = []
    for i, tgt in targets.items():
        title = normalize_text(starts[i]["title"])
        if len(title) < 2: continue
        pool = []
        for pi in tgt:
            page = plan_pages[pi] or {}
            pool += [str(page.get("title") or ""), str(page.get("subtitle") or ""),
                     "\n".join(as_paragraphs(page.get("body"))),
                     "\n".join(as_paragraphs(page.get("body2"))),
                     "\n".join(str(q.get("quote") or "") for q in (page.get("evidence") or []) if isinstance(q, dict))]
        if title not in normalize_text("\n".join(pool)):
            lost.append({"start_slide": i + 1, "title": starts[i]["title"]})
    return _item("deck.migration_coverage",
                 "every starting-deck slide is migrated (title kept verbatim) or listed in tradeoffs",
                 {"start_slides": len(starts), "declared": len(declared), "traded": len(traded),
                  "missing": missing, "title_lost": lost},
                 not missing and not lost, "enforced", (missing or lost) or None)

def _figure_ref_triple(pages_dump):
    """Deck-wide figure/table numbering: every reference has a caption."""
    caps, refs = [], []
    for pg in pages_dump:
        caps_here = {(c["label"], c["num"]) for c in pg.get("captions", [])}
        for c in pg.get("captions", []):
            caps.append({"slide": pg["index"] + 1, "label": c["label"], "num": c["num"]})
        for s in pg.get("body_text", []):
            for label, num in FIGURE_REF_RE.findall(s):
                refs.append({"slide": pg["index"] + 1, "label": label, "num": int(num)})
    if not caps and not refs:
        return _item("deck.figure_refs", "every 图/表 reference has a caption", {"captions": 0, "refs": 0},
                     None, "skipped_not_provided")
    have = {(c["label"], c["num"]) for c in caps}
    nums = {c["num"] for c in caps}
    unmatched = [r for r in refs if (r["label"], r["num"]) not in have and r["num"] not in nums]
    return _item("deck.figure_refs", "every 图/表 reference points at an existing caption",
                 {"captions": len(caps), "refs": len(refs), "unmatched": unmatched[:10]},
                 not unmatched, "enforced", unmatched[:10] or None)

def _render_meta(path):
    """Compact render record from render.json (or None)."""
    if path and os.path.isfile(path):
        try:
            r = read_json(path)
            return {"status": r.get("status"), "renderer": r.get("renderer"), "pages": r.get("pages"),
                    "pdf": r.get("pdf"), "pngs": r.get("pngs") or [],
                    "png_count": r.get("png_count") or len(r.get("pngs") or []),
                    "attempts": r.get("attempts"), "source": os.path.abspath(path)}
        except Exception:
            return {"status": "unreadable", "source": os.path.abspath(path)}
    return None

def cmd_audit(args):
    """Whole-deck conformance audit: {item, template_value, applied, match} + four-state gates."""
    cmd = "audit"
    deck_path = args.get("pptx")
    tpl_path = args.get("template")
    plan_path = args.get("plan")
    empty = {"items": 0, "enforced": 0, "matched": 0, "failed": 0, "skipped": 0, "not_found": 0, "unreadable": 0}
    if not deck_path or not os.path.isfile(deck_path):
        r = {"ok": False, "command": cmd, "version": VERSION, "verdict": "fail", "pptx": deck_path,
             "checks": [_item("deck.file", "readable .pptx", deck_path, False, "not_found")],
             "pages": [], "summary": dict(empty, items=1, not_found=1),
             "gates": {"deck": "not_found"}, "limits": ["deck not found: %s" % deck_path]}
        if args.get("json"): write_json(args["json"], r)
        return r
    try:
        pkg = Package.load(deck_path)
    except Exception as e:
        r = {"ok": False, "command": cmd, "version": VERSION, "verdict": "fail", "pptx": os.path.abspath(deck_path),
             "checks": [_item("deck.file", "readable .pptx", str(e), False, "unreadable")],
             "pages": [], "summary": dict(empty, items=1, unreadable=1),
             "gates": {"deck": "unreadable"}, "limits": ["deck unreadable: %s" % e]}
        if args.get("json"): write_json(args["json"], r)
        return r
    # ---- optional inputs --------------------------------------------------- #
    plan, plan_gate = None, _gate_from_path(plan_path, "plan")
    if plan_gate == "enforced":
        try:
            plan = read_json(plan_path)
            if not isinstance(plan, dict) or not isinstance(plan.get("slides", plan.get("pages")), list):
                plan, plan_gate = None, "unreadable"
        except Exception:
            plan, plan_gate = None, "unreadable"
    plan_pages = (plan.get("slides", plan.get("pages")) or []) if isinstance(plan, dict) else []
    tpl_pkg, tpl_lays, tpl_parts, tpl_gate = None, [], set(), _gate_from_path(tpl_path, "template")
    if tpl_gate == "enforced":
        try:
            tpl_pkg = Package.load(tpl_path)
            tpl_lays = layout_records(tpl_pkg)
            tpl_parts = {l["part"] for l in tpl_lays}
        except Exception:
            tpl_pkg, tpl_gate = None, "unreadable"
    start_path = args.get("start-deck")
    start_gate = _gate_from_path(start_path, "start_deck")
    source_path = args.get("source")
    source_ctx, source_gate = None, _gate_from_path(source_path, "source")
    if source_gate == "enforced":
        txt = load_source_text(source_path)
        source_ctx = {"normalized": normalize_text(txt), "path": os.path.abspath(source_path)} if txt is not None else None
        if source_ctx is None: source_gate = "unreadable"
    max_slides = args.get("max-slides")
    if max_slides is None and isinstance(plan, dict):
        max_slides = plan.get("max_slides") or (plan.get("constraints") or {}).get("max_slides")
    if isinstance(max_slides, str) and max_slides.strip().isdigit(): max_slides = int(max_slides)
    if isinstance(max_slides, str): max_slides = None
    render = _render_meta(args.get("render"))
    # ---- deck-level checks -------------------------------------------------- #
    lays = layout_records(pkg)
    lay_by_part = {l["part"]: l for l in lays}
    slides = presentation_slides(pkg)
    checks = [_item("deck.file", "valid OPC zip", "zipfile ok, %d parts" % len(pkg.parts), True, "enforced")]
    if tpl_gate == "enforced":
        pat = r"ppt/(slideMasters/slideMaster|slideLayouts/slideLayout|theme/theme)\d+\.xml$"
        before = {n: sha256(tpl_pkg.parts[n]) for n in tpl_pkg.parts if re.match(pat, n)}
        changed, removed, added = [], [], []
        for n in sorted(before):
            if n not in pkg.parts: removed.append(n)
            elif sha256(pkg.parts[n]) != before[n]: changed.append(n)
        for n in sorted(pkg.parts):
            if re.match(pat, n) and n not in before: added.append(n)
        checks.append(_item("deck.template_parts", "%d master/layout/theme parts byte-identical to template" % len(before),
                            {"parts": len(before), "changed": changed, "removed": removed, "added": added},
                            not changed and not removed, "enforced", (changed or removed) or None))
    else:
        checks.append(_item("deck.template_parts", "master/layout/theme parts byte-identical to template",
                            None, None, tpl_gate))
    n_slides = len(slides)
    if max_slides:
        checks.append(_item("deck.slide_count", "total slides <= max_slides",
                            {"max_slides": max_slides, "slides": n_slides}, n_slides <= int(max_slides), "enforced"))
    else:
        checks.append(_item("deck.slide_count", "total slides <= max_slides", {"slides": n_slides},
                            None, "skipped_not_provided", "pass --max-slides or set plan.max_slides"))
    if plan_gate == "enforced":
        checks.append(_item("deck.plan_pages", "deck slide count == plan page count",
                            {"plan": len(plan_pages), "deck": n_slides}, len(plan_pages) == n_slides,
                            "enforced", None if len(plan_pages) == n_slides else "plan/deck page count differ"))
    else:
        checks.append(_item("deck.plan_pages", "deck slide count == plan page count", None, None, plan_gate))
    # ---- per page ------------------------------------------------------------ #
    pages, page_dumps = [], []
    for i, (el, part) in enumerate(slides):
        lay_part = layout_of_slide(pkg, part)
        lay = lay_by_part.get(lay_part)
        scale = template_scale(pkg, lay) if lay else dict(DEFAULT_SCALE)
        pp = plan_pages[i] if (plan_gate == "enforced" and i < len(plan_pages)) else None
        try:
            chks = audit_page(pkg, i, part, lay, scale, tpl_parts, tpl_gate, pp, source_ctx, max_slides)
        except Exception as e:
            chks = [_item("slide%02d.internal" % (i + 1), "page audited", str(e), None, "unreadable")]
        shapes, pics, _root = collect_shapes(pkg, part, lay) if part in pkg.parts else ([], [], None)
        body_shapes = [s for s in shapes if (s.get("text") or "").strip() and s["kind"] not in ("footer", "slide_number", "date")]
        caps = []
        for s in body_shapes:
            for p in (s.get("paragraphs") or []):
                m = CAPTION_RE.match((p.get("text") or "").strip())
                if m: caps.append({"label": m.group(1), "num": int(m.group(2))})
        pages.append({"index": i, "layout": lay["name"] if lay else None,
                      "title": next((s["text"] for s in body_shapes if s["kind"] == "title"), ""),
                      "checks": chks})
        page_dumps.append({"index": i, "captions": caps,
                           "body_text": [s["text"] for s in body_shapes]})
    # ---- deck-wide semantic checks ------------------------------------------ #
    checks.append(_migration_triple(pkg, start_path, plan, plan_pages))
    checks.append(_figure_ref_triple(page_dumps))
    no_notes = [p["index"] + 1 for p in pages
                if not any(c["item"].endswith(".notes") and c["match"] for c in p["checks"])]
    checks.append(_item("deck.notes_coverage", "every slide has non-empty notes",
                        {"slides": n_slides, "without_notes": no_notes}, not no_notes, "enforced", no_notes or None))
    # ---- summary ------------------------------------------------------------ #
    allc = checks + [c for p in pages for c in p["checks"]]
    summary = {"items": len(allc),
               "enforced": sum(1 for c in allc if c["gate"] == "enforced"),
               "matched": sum(1 for c in allc if c["gate"] == "enforced" and c["match"] is True),
               "failed": sum(1 for c in allc if c["gate"] == "enforced" and c["match"] is False),
               "skipped": sum(1 for c in allc if c["gate"] == "skipped_not_provided"),
               "not_found": sum(1 for c in allc if c["gate"] == "not_found"),
               "unreadable": sum(1 for c in allc if c["gate"] == "unreadable")}
    if summary["unreadable"] or summary["failed"]:
        verdict = "fail"
    elif tpl_gate != "enforced" or summary["enforced"] == 0:
        verdict = "unknown"
    elif any(g in ("not_found", "unreadable") for g in (start_gate, plan_gate, source_gate)):
        verdict = "unknown"
    else:
        verdict = "pass"
    failures = [c for c in allc if c["gate"] == "enforced" and c["match"] is False]
    limits = []
    for c in failures[:20]:
        limits.append("%s: %s" % (c["item"], normalize_text(json.dumps(c.get("applied"), ensure_ascii=False))[:180]))
    for c in allc:
        if c["gate"] in ("not_found", "unreadable") and len(limits) < 30:
            limits.append("%s: gate=%s (%s)" % (c["item"], c["gate"], c.get("detail") or c.get("template_value")))
    gates = {"contract": _gate_from_path(args.get("case"), "case"), "template": tpl_gate,
             "plan": plan_gate, "start_deck": start_gate, "source": source_gate,
             "render": ("enforced" if render else ("not_found" if args.get("render") else "skipped_not_provided")),
             "audit": "enforced"}
    for k in ("contract", "template", "plan", "start_deck", "source", "render"):
        st = gates.get(k)
        if st in ("not_found", "unreadable"):
            msg = "%s input: gate=%s" % (k, st)
            if msg not in limits: limits.append(msg)
    result = {"ok": verdict == "pass", "degraded": verdict != "pass", "command": cmd, "version": VERSION,
              "pptx": os.path.abspath(deck_path), "template": os.path.abspath(tpl_path) if tpl_path else None,
              "plan": os.path.abspath(plan_path) if plan_path else None,
              "max_slides": max_slides, "slide_count": n_slides,
              "checks": checks, "pages": pages, "summary": summary, "verdict": verdict,
              "gates": gates, "limits": limits, "render": render,
              "template_preservation": next((c["applied"] for c in checks if c["item"] == "deck.template_parts"), None)}
    # ---- embed into result.json --------------------------------------------- #
    if args.get("embed-result"):
        target = args["embed-result"]
        merged = {}
        if os.path.isfile(target):
            try:
                m = read_json(target)
                merged = m if isinstance(m, dict) else {"previous": m}
            except Exception:
                merged = {}
        merged["template_rule_map"] = [{"slide": p["index"] + 1, "layout": p["layout"], "items": p["checks"]}
                                       for p in pages]
        merged["consistency_check"] = {"verdict": verdict, "summary": summary, "pages": n_slides,
                                       "all_pages_audited": len(pages) == n_slides, "max_slides": max_slides,
                                       "template_preserved": (result["template_preservation"] or {}).get("changed") == []
                                       if result["template_preservation"] else None,
                                       "gates": gates,
                                       "audit_file": os.path.abspath(args["json"]) if args.get("json") else None}
        merged["audit"] = {"verdict": verdict, "summary": summary, "limits": limits,
                           "file": os.path.abspath(args["json"]) if args.get("json") else None}
        if plan_gate == "enforced":
            merged["slides"] = slide_records(plan_pages, pkg, lay_by_part)
            merged["evidence_map"] = evidence_records(plan_pages, source_ctx)
        if render is not None:
            merged["render"] = render
        elif not isinstance(merged.get("render"), dict):
            merged["render"] = {}
        if (merged.get("render") or {}).get("status"):
            gates["render"] = "enforced"
        merged.setdefault("gates", {}).update(gates)
        old_limits = [x for x in (merged.get("limits") or []) if isinstance(x, str)]
        merged["limits"] = old_limits + [x for x in limits if x not in old_limits]
        if verdict == "fail":
            merged["status"] = "partial"
            merged["status_reason"] = "audit: %d enforced failures, %d not_found" % (summary["failed"], summary["not_found"])
        write_json(target, merged)
        result["embedded_result"] = os.path.abspath(target)
    if args.get("json"): write_json(args["json"], result)
    return result

def slide_records(plan_pages, pkg, lay_by_part):
    """Plan pages merged with what the deck actually contains (for result.slides)."""
    slides = presentation_slides(pkg)
    out = []
    for i, page in enumerate(plan_pages or []):
        page = page if isinstance(page, dict) else {}
        actual_title, actual_notes, actual_layout, text_chars, pics = "", "", None, 0, 0
        if i < len(slides):
            part = slides[i][1]
            if part in pkg.parts:
                lay = lay_by_part.get(layout_of_slide(pkg, part))
                actual_layout = lay["name"] if lay else None
                actual_notes = notes_of_slide(pkg, part)
                try:
                    shapes, plist, _ = collect_shapes(pkg, part, lay)
                    actual_title = next((s["text"] for s in shapes if s["kind"] == "title"), "")
                    text_chars = sum(len(s.get("text") or "") for s in shapes)
                    pics = len(plist)
                except Exception:
                    pass
        body = page.get("body")
        rec = {"index": i + 1, "layout": actual_layout or page.get("layout"), "layout_planned": page.get("layout"),
               "title": actual_title or page.get("title"), "claim": page.get("claim"),
               "subtitle": page.get("subtitle"), "body": body, "body2": page.get("body2"),
               "caption": page.get("caption"), "notes": actual_notes or page.get("notes"),
               "notes_chars": len(actual_notes or page.get("notes") or ""), "text_chars": text_chars,
               "pictures": pics, "evidence": page.get("evidence") or [],
               "figures": page.get("figures") or [], "migrated_from": page.get("migrated_from") or [],
               "tradeoffs": page.get("tradeoffs") or []}
        out.append(rec)
    return out

def evidence_records(plan_pages, source_ctx):
    """Flatten per-page evidence into one map, with verbatim status when a source exists."""
    out = []
    corpus = source_ctx["normalized"] if source_ctx else None
    for i, page in enumerate(plan_pages or []):
        page = page if isinstance(page, dict) else {}
        evs = page.get("evidence") or []
        if not evs and page.get("claim"):
            out.append({"slide": i + 1, "claim": page.get("claim"), "quote": None, "source_loc": None,
                        "verbatim": None, "checked_against": None})
        for ev in evs:
            if not isinstance(ev, dict): continue
            quote = ev.get("quote") or ""
            out.append({"slide": i + 1, "claim": page.get("claim"), "quote": quote,
                        "source_loc": ev.get("source_loc") or ev.get("loc") or ev.get("source"),
                        "verbatim": (normalize_text(quote) in corpus) if corpus is not None and quote else None,
                        "numbers": numbers_in(quote),
                        "checked_against": source_ctx["path"] if source_ctx else None})
    return out

def contract_keys(contract):
    """Field names of an output_contract (JSON-Schema or flat field map)."""
    if isinstance(contract, list): return [str(x) for x in contract]
    if not isinstance(contract, dict): return []
    props = contract.get("properties")
    if isinstance(props, dict): return list(props.keys())
    req = contract.get("required")
    if isinstance(req, list): return [str(x) for x in req]
    skip = {"type", "$schema", "additionalProperties", "description", "title", "required", "properties"}
    return [k for k in contract.keys() if k not in skip]

def status_enum(contract):
    """status enum from an output_contract, if it declares one."""
    if not isinstance(contract, dict): return []
    st = None
    props = contract.get("properties")
    if isinstance(props, dict) and isinstance(props.get("status"), dict): st = props["status"]
    if st is None and isinstance(contract.get("status"), dict): st = contract["status"]
    if isinstance(st, dict) and isinstance(st.get("enum"), list): return st["enum"]
    return []

def _walk_strings(obj, prefix=""):
    """[(path, string)] for every string leaf of a JSON value."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items(): out.extend(_walk_strings(v, "%s.%s" % (prefix, k) if prefix else str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj): out.extend(_walk_strings(v, "%s[%d]" % (prefix, i)))
    elif isinstance(obj, str):
        out.append((prefix, obj))
    return out

def _path_tokens(s):
    """Path-like tokens inside a value (a bare path, or a path embedded in prose)."""
    s = (s or "").strip().strip('"\'')
    if re.match(r"https?://", s, re.I):
        return []
    if s and not s.lower().startswith(("http://", "https://")) \
            and re.fullmatch(r"[^\s]+?\.(pptx|pdf|md|txt|docx|csv|tex)", s, re.I) and len(s) <= 260:
        return [s]
    out = []
    for tok in re.split(r"[\s，。；：、！？（）【】《》“”‘’,;:!?()\[\]<>\"']+", s):
        tok = tok.strip().strip('"\'')
        if not tok or len(tok) > 260 or tok.lower().startswith(("http://", "https://", "//", "www.")):
            continue
        if re.search(r"\.(pptx|pdf|md|txt|docx|csv|tex)$", tok, re.I):
            out.append(tok)
    return out

def cmd_case(args):
    """Normalise a case.json of unknown shape: template, start deck, materials, constraints, contract."""
    path = args.get("case")
    if not path or not os.path.isfile(path): return fail("case", "case_not_found", path)
    try:
        case = read_json(path)
    except Exception as e:
        return fail("case", "case_invalid_json", str(e), file=path)
    base = os.path.dirname(os.path.abspath(path))
    strings = _walk_strings(case)
    def abspath(p):
        """Keep POSIX-absolute runtime paths (/input/...) verbatim; resolve relative ones."""
        if p.startswith("/"): return p
        return os.path.normpath(p if os.path.isabs(p) else os.path.join(base, p))
    tpl, start, materials = None, None, []
    seen_mat, cands = set(), []
    for prefix, s in strings:
        low = prefix.lower()
        for tok in _path_tokens(s):
            p = abspath(tok)
            tl = tok.lower()
            if tl.endswith(".pptx"):
                tpl_by_key = any(k in low for k in ("template", "master", "layout"))
                start_by_key = any(k in low for k in ("start", "source_deck", "baseline", "input_deck", "previous", "deck_in"))
                tpl_by_tok = ("template" in tl or "master" in tl or "模板" in tok)
                start_by_tok = ("start" in tl or "old" in tl or "起始" in tok or "旧" in tok)
                role = None
                if tpl_by_key or (tpl_by_tok and not start_by_tok):
                    role = "template"
                elif start_by_key or start_by_tok:
                    role = "start"
                cands.append((role, p, bool(tpl_by_key or start_by_key)))
            elif tl.endswith((".pdf", ".md", ".txt", ".docx", ".csv", ".tex")):
                if "contract" in low or "output" in low: continue
                if p not in seen_mat:
                    seen_mat.add(p)
                    materials.append({"path": p, "exists": os.path.isfile(p), "declared_as": prefix})
    def _choose(role):
        """Prefer an existing file, then an explicitly-keyed field, then any match."""
        pool = [c for c in cands if c[0] == role]
        pool.sort(key=lambda c: (os.path.isfile(c[1]), c[2]), reverse=True)
        return pool[0][1] if pool else None
    tpl, start = _choose("template"), _choose("start")
    rest = [p for r, p, k in cands if r is None and p not in (tpl, start)]
    if tpl is None and rest: tpl = rest.pop(0)
    if start is None and rest: start = rest.pop(0)
    cons = case.get("constraints") if isinstance(case.get("constraints"), dict) else {}
    def pick(*names):
        for n in names:
            for src in (case, cons):
                if isinstance(src, dict) and src.get(n) not in (None, "", []):
                    return src.get(n)
        return None
    task = case.get("task") or case.get("description") or case.get("prompt") or ""
    inferred = {}
    if not pick("max_slides", "slide_count", "num_slides", "pages"):
        m = re.search(r"(\d{1,2})\s*(?:页|slides?|pages?)", str(task), re.I)
        if m: inferred["max_slides"] = int(m.group(1))
    if not pick("minutes", "duration_minutes", "time_minutes"):
        m = re.search(r"(\d{1,3})\s*(?:分钟|minutes?|min\b)", str(task), re.I)
        if m: inferred["minutes"] = int(m.group(1))
    contract = case.get("output_contract") or case.get("outputContract") or {}
    result = {"ok": True, "command": "case", "version": VERSION, "file": os.path.abspath(path),
              "case_id": case.get("case_id") or case.get("id") or os.path.splitext(os.path.basename(path))[0],
              "task": task, "template": tpl, "template_exists": bool(tpl and os.path.isfile(tpl)),
              "start_deck": start, "start_deck_exists": bool(start and os.path.isfile(start)),
              "materials": materials,
              "constraints": {"audience": pick("audience", "target_audience"),
                              "minutes": pick("minutes", "duration_minutes", "time_minutes"),
                              "max_slides": pick("max_slides", "slide_count", "num_slides", "pages"),
                              "language": pick("language", "lang")},
              "inferred": inferred, "output_contract": contract, "contract_keys": contract_keys(contract),
              "status_enum": status_enum(contract), "case_keys": list(case.keys()) if isinstance(case, dict) else []}
    if args.get("json"): write_json(args["json"], result)
    return result

RESULT_BLOCK = {"schema_version": "1.0", "status": "in_progress", "deliverable": {}, "slides": [],
                "evidence_map": [], "template_rule_map": [], "consistency_check": {}, "verification": {},
                "render": {}, "gates": {}, "limits": [], "uncertainty": [], "change_log": [],
                "sources": [], "artifacts": []}

def cmd_skeleton(args):
    """Write the result.json skeleton (all contract keys present, null until evidence arrives)."""
    case = cmd_case({"case": args.get("case")})
    if not case.get("ok"): return case
    out = args.get("out") or args.get("o")
    if not out: return fail("skeleton", "output_required", "pass --out result.json")
    merged = dict(RESULT_BLOCK)
    sources = [p for p in (case.get("template"), case.get("start_deck")) if p]
    sources += [m["path"] for m in (case.get("materials") or [])]
    merged.update({"case_id": case["case_id"], "task": case.get("task"),
                   "output_contract": case.get("output_contract"),
                   "contract_keys": case.get("contract_keys") or [],
                   "contract_unresolved": [],
                   "sources": sources,
                   "template": case.get("template"), "start_deck": case.get("start_deck"),
                   "constraints": case.get("constraints")})
    for k in (case.get("contract_keys") or []): merged.setdefault(k, None)
    write_json(out, merged)
    return {"ok": True, "command": "skeleton", "out": os.path.abspath(out), "case": os.path.abspath(args["case"]),
            "case_id": case["case_id"], "contract_keys": case.get("contract_keys") or [],
            "status": "in_progress", "template": case.get("template"), "start_deck": case.get("start_deck")}

def _dig(obj, dotted):
    """Value at a dotted path ('deliverable.pptx'), or None."""
    cur = obj
    for k in (dotted or "").split("."):
        if isinstance(cur, dict) and k in cur: cur = cur[k]
        else: return None
    return cur

ALIAS_FILL = {"deck": "deliverable.pptx", "deck_path": "deliverable.pptx", "pptx": "deliverable.pptx",
              "pptx_path": "deliverable.pptx", "editable_pptx": "deliverable.pptx", "presentation": "deliverable.pptx",
              "slide_count": "deliverable.slides", "page_count": "deliverable.slides", "slides_count": "deliverable.slides",
              "num_slides": "deliverable.slides", "pdf": "render.pdf", "pdf_path": "render.pdf",
              "preview": "render", "previews": "render", "template": "deliverable.template",
              "template_path": "deliverable.template", "template_fit": "consistency_check",
              "consistency_check": "consistency_check", "summary": "consistency_check.summary",
              "verification": "verification", "render": "render", "slides": "slides", "evidence": "evidence_map",
              "evidence_map": "evidence_map", "template_rule_map": "template_rule_map"}

def _blank(v):
    """A contract value counts as unfilled only when truly absent (empty lists are valid)."""
    return v is None or v == "" or v == {}

def contract_fill(merged, contract):
    """Fill contract keys from canonical blocks (only when empty); report the rest."""
    keys = contract_keys(contract)
    for k in keys:
        if not _blank(merged.get(k)): continue
        val = _dig(merged, ALIAS_FILL.get(str(k).lower(), ""))
        if not _blank(val): merged[k] = val
    merged["contract_keys"] = keys
    merged["contract_unresolved"] = [k for k in keys if k not in merged or _blank(merged.get(k))]
    return merged

def _uniq(seq):
    """Order-preserving de-duplication of strings."""
    seen, out = set(), []
    for x in seq:
        if isinstance(x, str) and x and x not in seen:
            seen.add(x)
            out.append(x)
    return out

def decide_status(m):
    """Status decided by evidence: complete / partial / failed (never optimistic)."""
    d = m.get("deliverable") or {}
    if not d.get("pptx"): return "failed", "no deck was produced"
    reasons = []
    v = (m.get("verification") or {}).get("verdict")
    cc = m.get("consistency_check") or {}
    sm = cc.get("summary") or {}
    g = m.get("gates") or {}
    if v != "pass": reasons.append("verification=%s" % (v or "missing"))
    if not cc: reasons.append("audit=missing")
    if sm.get("failed"): reasons.append("audit_failed=%s" % sm["failed"])
    if sm.get("unreadable"): reasons.append("audit_unreadable=%s" % sm["unreadable"])
    # a missing/unreadable *input* is a real limit; a template that simply has no
    # footer placeholder is recorded as not_found inside the audit, not as a failure
    for k in ("template", "start_deck", "plan", "source", "contract"):
        st = g.get(k)
        if st in ("not_found", "unreadable"): reasons.append("%s_gate=%s" % (k, st))
    unr = m.get("contract_unresolved") or []
    if unr: reasons.append("contract_unresolved=%s" % ",".join([str(x) for x in unr[:4]]))
    if reasons: return "partial", "; ".join(reasons)
    return "complete", "verification pass; audit %s/%s enforced items matched; %s slides; render=%s" % (
        sm.get("matched"), sm.get("enforced"), d.get("slides"), (m.get("render") or {}).get("status") or "skipped")

def pick_status(level, contract):
    """Map complete/partial/failed onto the contract's own status enum when it has one."""
    enum = status_enum(contract)
    pref = {"complete": ["complete", "success", "succeeded", "passed", "pass", "ok", "done"],
            "partial": ["partial", "incomplete", "degraded", "limited"],
            "failed": ["failed", "failure", "error"]}.get(level, [level])
    if enum:
        low = {str(e).lower(): e for e in enum}
        for p in pref:
            if p in low: return low[p]
        if level in enum: return level
        return enum[0]
    return level

def build_deliverable(pkg, path, tpl_path, render):
    """Deck facts for result.deliverable (pages, layouts, notes, pictures, sha256)."""
    slides = presentation_slides(pkg)
    try:
        sz = xml_root(pkg, "ppt/presentation.xml").find("p:sldSz", NS)
    except Exception:
        sz = None
    pics = 0
    for _el, part in slides:
        if part in pkg.parts:
            try: pics += len(list(xml_root(pkg, part).iter(q("p:pic"))))
            except Exception: pass
    preserved = None
    if tpl_path and os.path.isfile(tpl_path):
        try:
            tpkg = Package.load(tpl_path)
            pat = r"ppt/(slideMasters/slideMaster|slideLayouts/slideLayout|theme/theme)\d+\.xml$"
            preserved = all(sha256(pkg.parts[n]) == sha256(tpkg.parts[n]) for n in tpkg.parts if re.match(pat, n))
        except Exception:
            preserved = None
    with open(path, "rb") as f: digest = sha256(f.read())
    return {"pptx": os.path.abspath(path), "bytes": os.path.getsize(path), "sha256": digest,
            "slides": len(slides), "masters": len(masters(pkg)),
            "layouts": [l["name"] for l in layout_records(pkg)],
            "notes_slides": sum(1 for n in pkg.parts if re.match(r"^ppt/notesSlides/notesSlide\d+\.xml$", n)),
            "pictures": pics, "template": os.path.abspath(tpl_path) if tpl_path and os.path.isfile(tpl_path) else None,
            "template_preserved": preserved,
            "slide_size": ({"cx": int(sz.get("cx")), "cy": int(sz.get("cy")), "width_in": inches(int(sz.get("cx"))),
                            "height_in": inches(int(sz.get("cy")))} if sz is not None else None)}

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
HANDLERS = {"case": cmd_case, "skeleton": cmd_skeleton, "inspect": cmd_inspect, "dump": cmd_dump,
            "build": cmd_build, "edit": cmd_edit, "render": cmd_render, "audit": cmd_audit,
            "verify": cmd_verify}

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