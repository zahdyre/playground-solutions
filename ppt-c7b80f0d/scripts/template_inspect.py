#!/usr/bin/env python3
"""Inspect a PowerPoint template or starting deck and record its contract.

Usage:
  python3 template_inspect.py <file.pptx> --out <report.json>
      [--theme-dir <dir>]   # also copies ppt/theme/theme1.xml for later compare

The report captures everything the builder and verifier need to stay inside the
template contract: slide size, slide masters (count + names), every layout with
its placeholder slots (idx/type/name/geometry), the theme part hash, theme
fontScheme (major/minor latin+ea typefaces) and clrScheme (accent1-6),
default fonts seen in the master, and - for a starting deck - every existing
slide (title, notes length, picture count) as the edit baseline.

Theme extraction is stdlib-only (zipfile+xml); when python-pptx is unavailable
the report still carries theme fonts/colors/hash with ok:false so the
degradation chain can be registered honestly. Exit code is always 0
(FORMULA-83: failures travel in the report, never crash the harness).

Never modifies the input file.
"""
import argparse
import hashlib
import json
import os
import sys
import zipfile
from xml.etree import ElementTree as ET

A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

try:
    from pptx import Presentation
    from pptx.util import Emu
    HAS_PPTX = True
except ImportError:
    HAS_PPTX = False

EMU_PER_IN = 914400.0


def in2(v):
    try:
        return round(Emu(v).inches, 2)
    except Exception:
        return None


def font_of_run(r):
    try:
        return r.font.name
    except Exception:
        return None


def theme_part_report(pptx_path, theme_dir=""):
    """stdlib-only: theme part hash + fontScheme (major/minor latin+ea) +
    clrScheme accent1-6. Works even without python-pptx."""
    rep = {"fonts": {}, "colors": {}, "part": None, "sha256": None}
    try:
        with zipfile.ZipFile(pptx_path) as z:
            names = [n for n in z.namelist() if n.endswith("theme1.xml") and "theme/" in n]
            if not names:
                rep["error"] = "no theme1.xml part"
                return rep
            blob = z.read(names[0])
            rep["part"] = names[0]
            rep["sha256"] = hashlib.sha256(blob).hexdigest()
            rep["bytes"] = len(blob)
            root = ET.fromstring(blob)
            fs = root.find(".//{%s}fontScheme" % A_NS)
            if fs is not None:
                for tag in ("majorFont", "minorFont"):
                    el = fs.find("{%s}%s" % (A_NS, tag))
                    if el is not None:
                        lat = el.find("{%s}latin" % A_NS)
                        ea = el.find("{%s}ea" % A_NS)
                        rep["fonts"][tag] = {
                            "latin": lat.get("typeface") if lat is not None else None,
                            "ea": ea.get("typeface") if ea is not None else None}
            cs = root.find(".//{%s}clrScheme" % A_NS)
            if cs is not None:
                for child in cs:
                    name = child.tag.split("}")[-1]
                    val = None
                    for sub in child:
                        if sub.tag.split("}")[-1] == "srgbClr":
                            val = sub.get("val")
                            break
                    rep["colors"][name] = val
            if theme_dir:
                os.makedirs(theme_dir, exist_ok=True)
                with open(os.path.join(theme_dir, "theme1.xml"), "wb") as f:
                    f.write(blob)
                rep["copied_to"] = os.path.join(theme_dir, "theme1.xml")
    except Exception as e:
        rep["error"] = str(e)
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pptx")
    ap.add_argument("--out", required=True)
    ap.add_argument("--theme-dir", default="")
    a = ap.parse_args()
    theme = theme_part_report(a.pptx, a.theme_dir)
    if not os.path.exists(a.pptx):
        report = {"file": a.pptx, "ok": False, "error": "not_found", "theme": theme}
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print("inspect failed: not found: %s" % a.pptx)
        return 0
    if not HAS_PPTX:
        report = {"file": a.pptx, "ok": False,
                  "error": "python-pptx unavailable",
                  "theme": theme,
                  "note": "主题字体/配色/哈希已用标准库提取；版式与占位符清单需要 python-pptx"}
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print("inspect degraded: python-pptx unavailable (theme fonts/colors captured)")
        return 0
    prs = Presentation(a.pptx)
    report = {
        "file": a.pptx,
        "slide_size": {"w_in": round(prs.slide_width / EMU_PER_IN, 2),
                       "h_in": round(prs.slide_height / EMU_PER_IN, 2)},
        "n_masters": len(prs.slide_masters),
        "masters": [{"name": m.name if hasattr(m, "name") else "master-%d" % i}
                    for i, m in enumerate(prs.slide_masters)],
        "layouts": [],
        "default_fonts_seen": [],
        "slides": [],
    }
    for li, layout in enumerate(prs.slide_layouts):
        entry = {"index": li, "name": layout.name, "placeholders": []}
        for ph in layout.placeholders:
            pf = ph.placeholder_format
            entry["placeholders"].append({
                "idx": pf.idx, "type": str(pf.type), "name": ph.name,
                "x_in": in2(ph.left), "y_in": in2(ph.top),
                "w_in": in2(ph.width), "h_in": in2(ph.height),
            })
        report["layouts"].append(entry)
    # default fonts: collect from master and layout runs (first 60)
    seen = []
    for part in [prs.slide_masters[0]] + list(prs.slide_layouts):
        try:
            for shape in part.shapes:
                if shape.has_text_frame:
                    for p in shape.text_frame.paragraphs[:4]:
                        for r in p.runs[:3]:
                            fn = font_of_run(r)
                            if fn and fn not in seen:
                                seen.append(fn)
        except Exception:
            pass
    report["default_fonts_seen"] = seen[:20]
    # starting-deck slide baseline (for edit mode)
    for si, slide in enumerate(prs.slides, start=1):
        title = ""
        notes_len = 0
        pics = 0
        texts = []
        try:
            if slide.shapes.title is not None:
                title = slide.shapes.title.text.strip()
        except Exception:
            pass
        for shape in slide.shapes:
            if shape.shape_type == 13:  # PICTURE
                pics += 1
            if shape.has_text_frame and shape.text_frame.text.strip():
                texts.append(shape.text_frame.text.strip()[:60])
        try:
            if slide.has_notes_slide:
                notes_len = len(slide.notes_slide.notes_text_frame.text.strip())
        except Exception:
            pass
        non_text = sum(1 for s in slide.shapes
                       if not s.has_text_frame or
                       (s.has_text_frame and not s.text_frame.text.strip()
                        and not s.is_placeholder))
        report["slides"].append({"index": si, "title": title, "notes_len": notes_len,
                                 "pictures": pics, "texts": texts,
                                 "non_text_shapes": non_text})
    # theme part: hash + fonts/colors (stdlib extraction, computed above)
    report["ok"] = True
    report["theme"] = theme
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("inspect ok: %s layouts=%d masters=%d slides=%d theme=%s fonts=%s"
          % (a.pptx, len(report["layouts"]), report["n_masters"], len(report["slides"]),
             report.get("theme", {}).get("sha256", "?")[:10],
             json.dumps(report.get("theme", {}).get("fonts", {}), ensure_ascii=False)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
