#!/usr/bin/env python3
"""Inspect a PowerPoint template or starting deck and record its contract.

Usage:
  python3 template_inspect.py <file.pptx> --out <report.json>
      [--theme-dir <dir>]   # also copies ppt/theme/theme1.xml for later compare

The report captures everything the adaptor and verifier need to stay inside the
template contract: slide size, slide masters (count + names), every layout with
its placeholder slots (idx/type/name/geometry) plus footer/page-number presence,
the theme part hash, default fonts seen in the master, and - for a starting deck
- every existing slide (title, notes length, picture count with the picture's
TRUE pixel aspect ratio and its placed box geometry, so stretched/distorted
pictures can be detected and re-fitted) as the migration baseline.

Never modifies the input file. Exit code is ALWAYS 0; failures are written
into the report (ok=false + error) so the harness is never broken.
"""
import argparse
import hashlib
import json
import os
import sys
import zipfile

Presentation = Emu = None


def _import_pptx():
    global Presentation, Emu
    from pptx import Presentation as _P
    from pptx.util import Emu as _E
    Presentation, Emu = _P, _E

EMU_PER_IN = 914400.0
FOOTER_TYPES = {"FOOTER", "SLIDE_NUMBER", "DATETIME"}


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


def picture_info(shape):
    """True pixel size and placed box of a picture; aspect check material."""
    try:
        img = shape.image
        wpx, hpx = img.size
        aspect = round(wpx / float(hpx), 4) if hpx else None
    except Exception:
        wpx = hpx = aspect = None
    box_aspect = None
    if shape.width and shape.height:
        try:
            box_aspect = round(shape.width / float(shape.height), 4)
        except Exception:
            pass
    return {
        "name": getattr(shape, "name", ""),
        "w_px": wpx, "h_px": hpx, "true_aspect": aspect,
        "box_w_in": in2(shape.width), "box_h_in": in2(shape.height),
        "box_aspect": box_aspect,
        "distorted": bool(aspect and box_aspect and abs(aspect - box_aspect) / aspect > 0.02),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pptx")
    ap.add_argument("--out", required=True)
    ap.add_argument("--theme-dir", default="")
    a = ap.parse_args()

    def fail_and_exit0(err):
        report = {"file": a.pptx, "ok": False, "error": err, "exit_code": 0,
                  "note": "inspection failed; dependent steps must record "
                  "gate=not_found/unreadable instead of pretending to have "
                  "probed the template"}
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(json.dumps({"ok": False, "error": err}, ensure_ascii=False))
        return 0

    if not os.path.exists(a.pptx):
        return fail_and_exit0("not found: %s" % a.pptx)
    try:
        _import_pptx()
    except Exception as e:
        return fail_and_exit0("python-pptx unavailable: %s: %s"
                              % (type(e).__name__, e))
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
        footer_idx = []
        for ph in layout.placeholders:
            pf = ph.placeholder_format
            ph_type = str(pf.type)
            if ph_type.split(" ")[0] in FOOTER_TYPES or pf.idx in (2, 3):
                footer_idx.append(pf.idx)
            entry["placeholders"].append({
                "idx": pf.idx, "type": ph_type, "name": ph.name,
                "x_in": in2(ph.left), "y_in": in2(ph.top),
                "w_in": in2(ph.width), "h_in": in2(ph.height),
            })
        entry["has_footer_ph"] = bool(footer_idx)
        entry["footer_ph_idx"] = sorted(set(footer_idx))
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
    # starting-deck slide baseline (for migration mode)
    for si, slide in enumerate(prs.slides, start=1):
        title = ""
        notes_len = 0
        texts = []
        try:
            if slide.shapes.title is not None:
                title = slide.shapes.title.text.strip()
        except Exception:
            pass
        for shape in slide.shapes:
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
        pictures = []
        for s in slide.shapes:
            try:
                if s.shape_type == 13:  # PICTURE
                    pictures.append(picture_info(s))
            except Exception:
                pass
        report["slides"].append({
            "index": si, "title": title, "notes_len": notes_len,
            "pictures": pictures, "texts": texts,
            "non_text_shapes": non_text,
            "layout": slide.slide_layout.name,
        })
    # theme part: hash + optional copy for later comparison
    try:
        with zipfile.ZipFile(a.pptx) as z:
            names = [n for n in z.namelist() if n.endswith("theme1.xml") and "theme/" in n]
            if names:
                blob = z.read(names[0])
                report["theme"] = {"part": names[0], "sha256": hashlib.sha256(blob).hexdigest(),
                                   "bytes": len(blob)}
                if a.theme_dir:
                    os.makedirs(a.theme_dir, exist_ok=True)
                    with open(os.path.join(a.theme_dir, "theme1.xml"), "wb") as f:
                        f.write(blob)
                    report["theme"]["copied_to"] = os.path.join(a.theme_dir, "theme1.xml")
    except Exception as e:
        report["theme"] = {"error": str(e)}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("inspect ok: %s layouts=%d masters=%d slides=%d theme=%s"
          % (a.pptx, len(report["layouts"]), report["n_masters"], len(report["slides"]),
             report.get("theme", {}).get("sha256", "?")[:10]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
