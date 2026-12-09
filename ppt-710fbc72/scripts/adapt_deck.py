#!/usr/bin/env python3
"""Adapt a deck onto a real master/layout template (the core of slide-adapt).

Usage:
  python3 adapt_deck.py --plan <plan.json> --template <target.pptx>
      --out <deck.pptx> [--start-deck <s.pptx>] [--images <dir>]
      [--font <name|auto>] [--report <adapt_report.json>]

The output file is opened FROM THE TEMPLATE, so every slide truly inherits the
template's masters, layouts, theme colors and fonts - the template file itself
is never modified and no master/layout is created. The deck is built page by
page:

  * each plan slide picks the best-fitting EXISTING template layout (title /
    content / picture / two-content), chosen from the placeholder analysis;
  * text goes into the layout's real placeholders (title idx 0, body idx 1);
  * a fixed, explainable font ladder is used - title 24pt, body 16pt, caption
    10pt, hard minima 18/14/10pt; text that cannot fit at the ladder sizes is
    truncated with "…" and RECORDED, never silently shrunk;
  * figures are placed aspect-ratio-preserving: contain (letterbox fit) by
    default, center-cover crop only when the plan explicitly says crop; the
    scale/crop factors are recorded per figure (distorted/stretched pictures
    from a starting deck are re-fitted with the image's TRUE pixel aspect);
  * starting-deck pictures are exported to --images as deckfig-<slide>-<n>.*
    so plan figure_refs can migrate them into the new template;
  * CJK runs get latin + east-asian typefaces (font pairing) so the deck
    survives a machine/font switch;
  * footer text is written into the layout's real footer placeholder when the
    plan config provides it; slide-number placeholders are left to the layout;
  * speaker notes are composed from the plan (讲法, not a copy of the slide).

The report (--report) carries a per-page adaptation record: source slide (when
migrated), chosen layout, placeholders used, font sizes, figure adaptation
(container vs true aspect, mode, scale, crop) and every truncation - the
per-page deviation record that lets someone else re-run and compare page by
page.
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys


def _import_pptx():
    from pptx import Presentation
    from pptx.util import Emu, Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE, PP_PLACEHOLDER
    from pptx.enum.text import MSO_AUTO_SIZE
    from pptx.oxml.ns import qn
    return (Presentation, Emu, Inches, Pt, RGBColor, MSO_SHAPE, PP_PLACEHOLDER,
            MSO_AUTO_SIZE, qn)


Presentation = Emu = Inches = Pt = RGBColor = MSO_SHAPE = PP_PLACEHOLDER = \
    MSO_AUTO_SIZE = qn = None

CJK_RE = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]")
EMU_IN = 914400.0
FONT_CANDIDATES = ["Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC",
                   "SimHei", "WenQuanYi Zen Hei", "Arial Unicode MS"]
DEFAULT_FONT = "Microsoft YaHei" if sys.platform == "win32" else "Noto Sans CJK SC"
TITLE_LAYOUT_NAMES = ("title slide", "标题幻灯片", "cover", "封面")
CONTENT_LAYOUT_NAMES = ("title and content", "标题和内容", "title only", "仅标题",
                        "content with caption", "内容与标题", "content", "内容",
                        "text", "文本")
PIC_LAYOUT_NAMES = ("picture with caption", "图片与标题", "two content", "内容与标题",
                    "picture", "图片")
SECTION_LAYOUT_NAMES = ("section header", "节标题", "section", "节")
# font ladder (hard minima; smaller is never used, overflow is recorded instead)
LADDER = {"title": (24, 18), "body": (16, 14), "caption": (10, 10),
          "claim": (18, 14)}


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def has_cjk(s):
    return bool(CJK_RE.search(s or ""))


def set_font(run, name):
    f = run.font
    f.name = name
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = rPr.makeelement(qn("a:ea"), {})
        rPr.append(ea)
    ea.set("typeface", name)
    cs = rPr.find(qn("a:cs"))
    if cs is None:
        cs = rPr.makeelement(qn("a:cs"), {})
        rPr.append(cs)
    cs.set("typeface", name)


def detect_font():
    try:
        if sys.platform == "win32":
            fonts_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
            for name in FONT_CANDIDATES:
                for cand in (name + ".ttf", name + ".ttc", name.replace(" ", "") + ".ttf",
                             "msyh.ttc", "simhei.ttf"):
                    if os.path.exists(os.path.join(fonts_dir, cand)):
                        return name
        else:
            r = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True)
            families = r.stdout if r.returncode == 0 else ""
            for name in FONT_CANDIDATES:
                if name.lower() in families.lower():
                    return name
    except Exception:
        pass
    return DEFAULT_FONT


# ---- pure-python image dimension readers (no PIL dependency) ----

def png_size(path):
    try:
        with open(path, "rb") as f:
            data = f.read(33)
        if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
            return None
        w, h = struct.unpack(">II", data[16:24])
        return (w, h) if w and h else None
    except Exception:
        return None


def jpeg_size(path):
    try:
        with open(path, "rb") as f:
            data = f.read(2)
            while data and len(data) >= 2:
                if data[0] != 0xFF:
                    data = f.read(1)
                    continue
                marker = data[1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    data = f.read(2)
                    continue
                seg = f.read(2)
                if len(seg) < 2:
                    return None
                ln = struct.unpack(">H", seg)[0]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                    blob = f.read(5)
                    if len(blob) < 5:
                        return None
                    h, w = struct.unpack(">HH", blob[1:5])
                    return (w, h) if w and h else None
                f.read(max(0, ln - 2))
                data = f.read(2)
    except Exception:
        return None


def image_size(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".png":
        return png_size(path)
    if ext in (".jpg", ".jpeg"):
        return jpeg_size(path)
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None


# ---- layout analysis ----

def find_ph(slide, idx=None, types=None):
    for ph in slide.placeholders:
        if idx is not None and ph.placeholder_format.idx == idx:
            return ph
    for ph in slide.placeholders:
        if types is None or ph.placeholder_format.type in types:
            return ph
    return None


def layout_has_ph(layout, idx=None, types=None):
    for ph in layout.placeholders:
        if idx is not None and ph.placeholder_format.idx == idx:
            return True
        if types is not None and ph.placeholder_format.type in types:
            return True
    return False


def layout_kind(layout):
    name = (layout.name or "").lower()
    if any(t in name for t in TITLE_LAYOUT_NAMES):
        return "title"
    if any(t in name for t in SECTION_LAYOUT_NAMES):
        return "section"
    if any(t in name for t in PIC_LAYOUT_NAMES) and layout_has_ph(layout, types=[PP_PLACEHOLDER.PICTURE]):
        return "picture"
    if layout_has_ph(layout, types=[PP_PLACEHOLDER.PICTURE]):
        return "picture"
    if any(t in name for t in CONTENT_LAYOUT_NAMES):
        return "content"
    if layout_has_ph(layout, idx=1):
        return "content"
    return "other"


def pick_layout(prs, section, want_pictures):
    layouts = list(prs.slide_layouts)
    kinds = [(i, layout_kind(l)) for i, l in enumerate(layouts)]
    if section == "title":
        for i, k in kinds:
            if k == "title":
                return layouts[i]
    if want_pictures:
        for i, k in kinds:
            if k == "picture":
                return layouts[i]
    for i, k in kinds:
        if k == "content":
            return layouts[i]
    # fallback: first layout with a title placeholder
    for i, l in enumerate(layouts):
        if layout_has_ph(l, idx=0):
            return l
    return layouts[0]


def inherit_footer_placeholders(slide, layout):
    """Clone the layout's FOOTER / SLIDE_NUMBER / DATETIME placeholders onto
    the slide (python-pptx's add_slide only clones title/body). The cloned
    <p:sp> keeps the layout's idx/type/geometry/styles, so footer and page
    numbers truly follow the template on every page. Returns copied type list.
    """
    from copy import deepcopy
    copied = []
    spTree = slide.shapes._spTree
    try:
        ids = [sh.shape_id for sh in slide.shapes]
        next_id = (max(ids) + 1) if ids else 2
    except Exception:
        next_id = 2
    for ph in layout.placeholders:
        t = str(ph.placeholder_format.type)
        if t.split(" ")[0] not in ("FOOTER", "SLIDE_NUMBER", "DATETIME"):
            continue
        sp = getattr(ph, "_element", None)
        if sp is None:
            continue
        try:
            clone = deepcopy(sp)
            nvPr = clone.find(qn("p:nvSpPr"))
            if nvPr is not None:
                cNvPr = nvPr.find(qn("p:cNvPr"))
                if cNvPr is not None:
                    cNvPr.set("id", str(next_id))
                    next_id += 1
            spTree.append(clone)
            copied.append(t.split(" ")[0])
        except Exception:
            pass
    return copied


def set_footer(slide, text, font=None):
    """Write footer text into the layout's real FOOTER placeholder (type-based;
    never writes into SLIDE_NUMBER/DATETIME placeholders)."""
    for ph in slide.placeholders:
        t = str(ph.placeholder_format.type)
        if t.split(" ")[0] == "FOOTER":
            try:
                if ph.has_text_frame:
                    ph.text_frame.text = text
                    if font:
                        for p in ph.text_frame.paragraphs:
                            for r in p.runs:
                                set_font(r, font)
                    return True
            except Exception:
                pass
    return False


# ---- text budgeting ----

def clear_tf(tf):
    tf.clear()


def fit_budget(text_len, w_in, h_in, pt):
    cpl = max(8, int(w_in * 96 / (0.52 * max(1, pt))))
    nlines = max(2, int(h_in * 96 / (1.32 * max(1, pt))))
    return cpl * nlines, cpl


def add_para(tf, text, size, font, bold=False, italic=False, color=None, level=0):
    if len(tf.paragraphs) == 1 and not tf.paragraphs[0].runs and not tf.paragraphs[0].text:
        p = tf.paragraphs[0]
    else:
        p = tf.add_paragraph()
    p.level = level
    r = p.add_run()
    r.text = text
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.italic = italic
    if color is not None:
        r.font.color.rgb = color
    set_font(r, font)
    return p


def compose_notes(s):
    n = s.get("speaker_notes") or {}
    parts = []
    for k, label in (("takeaway", "一句话结论"), ("strength", "证据强度"),
                     ("tell", "讲法"), ("emphasis", "指哪里"), ("transition", "过渡"),
                     ("expect_question", "可能追问"), ("backup", "备用证据")):
        v = n.get(k)
        if v:
            parts.append("%s：%s" % (label, v))
    evs = s.get("evidence_refs") or []
    if evs:
        parts.append("页面证据（来自材料原文）：")
        for e in evs[:4]:
            if isinstance(e, dict) and e.get("evidence"):
                q = e["evidence"].get("quote", "")
                loc = e["evidence"].get("source_loc", "")
                if q:
                    parts.append("  - %s（%s）" % (q[:160], loc))
    return "\n".join(parts)


def set_notes(slide, notes_text):
    try:
        slide.notes_slide.notes_text_frame.text = notes_text
    except Exception:
        pass


def fill_title(ph, s, font, page_rec):
    tf = ph.text_frame
    tf.word_wrap = True
    try:
        tf.auto_size = MSO_AUTO_SIZE.NONE
    except Exception:
        pass
    w_in = ph.width / EMU_IN
    h_in = ph.height / EMU_IN
    title = s.get("title", "") or ""
    size = LADDER["title"][0]
    cap = fit_budget(len(title), w_in, h_in, size)[0]
    overflow = None
    if title and len(title) > cap:
        overflow = {"box": "title", "orig_len": len(title), "kept_chars": cap,
                    "at_pt": size}
        title = title[:max(12, cap - 2)] + "…"
    clear_tf(tf)
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = title
    r.font.bold = True
    r.font.size = Pt(size)
    set_font(r, font)
    page_rec["title_pt"] = size
    return overflow


def fill_body(ph, s, font, page_rec):
    tf = ph.text_frame
    tf.word_wrap = True
    try:
        tf.auto_size = MSO_AUTO_SIZE.NONE
    except Exception:
        pass
    w_in = ph.width / EMU_IN
    h_in = ph.height / EMU_IN
    claim = s.get("claim", "")
    bullets = list(s.get("bullets") or [])[:5]
    fig_notes = s.get("figure_notes") or []
    src_line = "来源：%s" % "；".join(
        "%s（%s）" % (fn.get("id"), fn.get("source_loc", "?")) for fn in fig_notes) if fig_notes else ""

    csize = LADDER["claim"][0]
    bsize = LADDER["body"][0]
    overflows = []
    cap_claim = fit_budget(len(claim), w_in, h_in, csize)[0]
    if claim and len(claim) > cap_claim:
        overflows.append({"box": "body", "what": "claim", "kept_chars": cap_claim,
                          "orig_len": len(claim), "at_pt": csize})
        claim = claim[:max(20, cap_claim - 2)] + "…"
    total = len(claim) + sum(len(b) + 2 for b in bullets) + len(src_line)
    capacity = fit_budget(total, w_in, h_in, bsize)[0]
    while bullets and total > capacity:
        last = bullets[-1]
        cut_to = max(20, len(last) - (total - capacity) - 2)
        bullets[-1] = last[:cut_to] + "…"
        overflows.append({"box": "body", "what": "bullet", "truncated_to": cut_to,
                          "orig_len": len(last), "at_pt": bsize})
        total = len(claim) + sum(len(b) + 2 for b in bullets) + len(src_line)
        if overflows[-1]["truncated_to"] <= 22:
            bullets.pop()
            break
    if bullets and total > capacity:
        dropped = bullets.pop()
        overflows.append({"box": "body", "what": "bullet_dropped",
                          "orig_len": len(dropped), "at_pt": bsize})

    clear_tf(tf)
    if claim:
        add_para(tf, claim, csize, font, bold=True)
    for b in bullets:
        if b.strip():
            add_para(tf, "• " + b, bsize, font)
    for fn in fig_notes:
        line = "图注 %s：%s" % (fn.get("id"), (fn.get("caption") or "")[:80])
        add_para(tf, line, LADDER["caption"][0], font, italic=True,
                 color=RGBColor(0x59, 0x59, 0x59))
    if src_line:
        add_para(tf, src_line, LADDER["caption"][0], font, italic=True,
                 color=RGBColor(0x80, 0x80, 0x80))
    page_rec["body_pt"] = bsize
    page_rec["claim_pt"] = csize if claim else None
    page_rec["caption_pt"] = LADDER["caption"][0] if fig_notes else None
    return overflows


# ---- figure placement: aspect preserved, no distortion ----

def fit_rect(container, img_w, img_h, mode):
    """Return (x, y, w, h) inside the container for aspect-preserving placement.

    mode contain: scale image to fit inside the box (letterbox), centered.
    mode cover:   scale to fill the box, then center-crop the overflow; the
                  crop is expressed as srcRect fractions so the VISIBLE image
                  is undistorted.
    """
    cx, cy, cw, ch = (float(v) for v in container)
    ar_img = img_w / float(img_h)
    ar_box = cw / float(ch) if ch else ar_img
    if mode == "cover":
        if ar_img > ar_box:      # image wider than box -> crop left/right
            disp_w = ch * ar_img
            crop_l = (disp_w - cw) / (2 * disp_w)
            return (cx, cy, cw, ch), (crop_l, 0.0, crop_l, 0.0)
        else:                    # image taller than box -> crop top/bottom
            disp_h = cw / ar_img
            crop_t = (disp_h - ch) / (2 * disp_h)
            return (cx, cy, cw, ch), (0.0, crop_t, 0.0, crop_t)
    # contain
    if ar_img >= ar_box:
        w = cw
        h = cw / ar_img
    else:
        h = ch
        w = ch * ar_img
    x = cx + (cw - w) / 2
    y = cy + (ch - h) / 2
    return (x, y, w, h), (0.0, 0.0, 0.0, 0.0)


def find_images(images_dir, fig_refs):
    if not images_dir or not os.path.isdir(images_dir):
        return {}
    manifest = os.path.join(images_dir, "figures", "figure_manifest.json")
    m = {}
    if os.path.exists(manifest):
        try:
            m = load_json(manifest)
        except Exception:
            m = {}
    found = {}
    for fid in fig_refs:
        cand = m.get(fid)
        if cand:
            p = cand if os.path.isabs(cand) else os.path.join(images_dir, cand)
            if os.path.exists(p):
                found[fid] = p
                continue
        for ext in (".png", ".jpg", ".jpeg"):
            for p in (os.path.join(images_dir, fid + ext),
                      os.path.join(images_dir, "figures", fid + ext)):
                if os.path.exists(p):
                    found[fid] = p
                    break
            else:
                continue
            break
    return found


def insert_figure(slide, path, container, mode, page_rec, report, font):
    """Place an image with aspect preserved.

    A PICTURE placeholder is used only when its box aspect matches the image's
    TRUE pixel aspect (within 2%); otherwise the image is placed inside the
    placeholder area with fit_rect (contain letterbox / center-cover crop), so
    the picture is never stretched or distorted - the tradeoff is recorded.
    """
    ph = find_ph(slide, types=[PP_PLACEHOLDER.PICTURE])
    size = image_size(path)
    if ph is not None and size:
        ar_img = size[0] / float(size[1])
        ar_ph = (ph.width / float(ph.height)) if ph.height else None
        if ar_ph and abs(ar_img - ar_ph) / ar_img <= 0.02:
            try:
                container = (ph.left, ph.top, ph.width, ph.height)
                ph.insert_picture(path)
                geo = (ph.left, ph.top, ph.width, ph.height)
                rec = {"file": os.path.basename(path), "mode": mode,
                       "container_w_in": round(container[2] / EMU_IN, 2),
                       "container_h_in": round(container[3] / EMU_IN, 2),
                       "image_w_px": size[0], "image_h_px": size[1],
                       "image_aspect": round(ar_img, 4),
                       "placed_w_in": round(geo[2] / EMU_IN, 2),
                       "placed_h_in": round(geo[3] / EMU_IN, 2),
                       "used_placeholder": True, "crop": [0.0, 0.0, 0.0, 0.0]}
                page_rec["figures"].append(rec)
                return geo
            except Exception:
                ph = None
        else:
            # placeholder box would distort the image: keep the area, fit inside
            container = (ph.left, ph.top, ph.width, ph.height)
            ph = None
    rec = {"file": os.path.basename(path), "mode": mode,
           "container_w_in": round(container[2] / EMU_IN, 2),
           "container_h_in": round(container[3] / EMU_IN, 2),
           "image_w_px": size[0] if size else None,
           "image_h_px": size[1] if size else None,
           "image_aspect": round(size[0] / float(size[1]), 4) if size else None}
    if size:
        (x, y, w, h), crop = fit_rect(container, size[0], size[1], mode)
        try:
            pic = slide.shapes.add_picture(path, int(x), int(y), int(w), int(h))
            if crop != (0.0, 0.0, 0.0, 0.0):
                try:
                    pic.crop_left = crop[0]
                    pic.crop_right = crop[2]
                    pic.crop_top = crop[1]
                    pic.crop_bottom = crop[3]
                except Exception:
                    report.setdefault("warnings", []).append(
                        "crop not applied (python-pptx version): %s" % path)
            rec["placed_w_in"] = round(w / EMU_IN, 2)
            rec["placed_h_in"] = round(h / EMU_IN, 2)
            rec["used_placeholder"] = False
            rec["crop"] = list(crop)
            geo = (x, y, w, h)
        except Exception as e:
            report.setdefault("warnings", []).append("picture %s failed: %s" % (path, e))
    else:
        report.setdefault("warnings", []).append(
            "picture %s: unknown image size, placed at container box" % path)
        try:
            pic = slide.shapes.add_picture(path, int(container[0]), int(container[1]),
                                           int(container[2]), int(container[3]))
            rec["used_placeholder"] = False
            rec["crop"] = [0.0, 0.0, 0.0, 0.0]
            geo = container
        except Exception as e:
            report.setdefault("warnings", []).append("picture %s failed: %s" % (path, e))
    page_rec["figures"].append(rec)
    return geo


def figure_placeholder_box(slide, x, y, w, h, text, font, report):
    try:
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, int(x), int(y), int(w), int(h))
        shape.fill.background()
        ln = shape.line
        try:
            ln.color.rgb = RGBColor(0x99, 0x99, 0x99)
            ln.dash_style = 6
        except Exception:
            pass
        tf = shape.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.05)
        tf.margin_top = Inches(0.02)
        p = tf.paragraphs[0]
        r = p.add_run()
        r.text = text
        r.font.size = Pt(11)
        r.font.italic = True
        r.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
        set_font(r, font)
    except Exception as e:
        report.setdefault("warnings", []).append("placeholder box failed: %s" % e)


def add_caption(slide, left, top, width, text, font, report):
    try:
        box = slide.shapes.add_textbox(int(left), int(top), int(width), Inches(0.4))
        tf = box.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.02)
        tf.margin_top = Inches(0.02)
        p = tf.paragraphs[0]
        r = p.add_run()
        r.text = text
        r.font.size = Pt(10)
        r.font.italic = True
        r.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
        set_font(r, font)
    except Exception as e:
        report.setdefault("warnings", []).append("caption box failed: %s" % e)


# ---- starting-deck picture export (migration source) ----

def export_deck_pictures(start_deck, images_dir, report):
    """Export every picture of the starting deck so plan figure_refs can
    migrate them (ids: deckfig-<slide>-<n>)."""
    if not start_deck or not os.path.exists(start_deck):
        return {}
    manifest = {}
    try:
        prs = Presentation(start_deck)
        for si, slide in enumerate(prs.slides, start=1):
            n = 0
            for shape in slide.shapes:
                try:
                    if shape.shape_type != 13:
                        continue
                    img = shape.image
                    ext = img.ext or "png"
                    fid = "deckfig-%d-%d" % (si, n)
                    path = os.path.join(images_dir, fid + "." + ext)
                    with open(path, "wb") as f:
                        f.write(img.blob)
                    manifest[fid] = {
                        "file": os.path.basename(path), "source_slide": si,
                        "w_px": img.size[0], "h_px": img.size[1],
                    }
                    report.setdefault("deck_pictures", []).append(manifest[fid])
                    n += 1
                except Exception:
                    continue
    except Exception as e:
        report.setdefault("warnings", []).append("start deck pictures: %s" % e)
    return manifest


# ---- page writer ----

def apply_slide(slide, s, font, images_dir, report, page_rec, footer_text):
    title_ph = find_ph(slide, 0)
    if title_ph is not None and title_ph.has_text_frame:
        ov = fill_title(title_ph, s, font, page_rec)
        if ov:
            report.setdefault("overflows", []).append(
                {"page": page_rec["page"], "slide_title": s.get("title", ""), **ov})
        page_rec["placeholder_title"] = True
    else:
        page_rec["placeholder_title"] = False
    body_ph = find_ph(slide, 1)
    if body_ph is None:
        body_ph = find_ph(slide, types=[PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT])
    if body_ph is not None and body_ph.has_text_frame:
        ovs = fill_body(body_ph, s, font, page_rec)
        for ov in ovs:
            report.setdefault("overflows", []).append(
                {"page": page_rec["page"], "slide_title": s.get("title", ""), **ov})
        page_rec["placeholder_body"] = True
    else:
        page_rec["placeholder_body"] = False
    # figures
    fig_refs = s.get("figure_refs") or []
    fig_cfg = s.get("figure_placement") or {}
    images = find_images(images_dir, fig_refs)
    pics = []
    placed_missing = []
    body_ph_box = None
    if body_ph is not None:
        body_ph_box = (body_ph.left, body_ph.top, body_ph.width, body_ph.height)
    for i, fid in enumerate(fig_refs):
        fn = next((x for x in (s.get("figure_notes") or []) if x.get("id") == fid), None)
        cap = (fn.get("caption") or "") if fn else ""
        loc = (fn.get("source_loc") or "") if fn else ""
        kind = (fn.get("kind") or "unknown") if fn else "unknown"
        path = images.get(fid)
        if path:
            if body_ph_box:
                cont = (body_ph_box[0], body_ph_box[1],
                        body_ph_box[2], body_ph_box[3] * 0.45)
            else:
                cont = (Inches(0.5 + i * 6.4), Inches(4.6), Inches(6.0), Inches(2.4))
            mode = fig_cfg.get(fid, {}).get("mode", "contain")
            if mode not in ("contain", "cover"):
                mode = "contain"
            geo = insert_figure(slide, path, cont, mode, page_rec, report, font)
            if geo:
                pics.append(fid)
                label = "%s（%s）" % (fid, loc) if loc else fid
                if kind == "schematic":
                    label = label + "【示意图，非实验数据】"
                add_caption(slide, geo[0], geo[1] + geo[3], geo[2],
                            "图注 %s：%s" % (label, cap[:70]), font, report)
        else:
            note = "【%s】无可用图片文件——讲时指材料原文" % fid
            if cap:
                note += "（%s）" % cap[:40]
            figure_placeholder_box(slide, Inches(0.5 + i * 6.4), Inches(4.6),
                                   Inches(6.0), Inches(2.0), note, font, report)
            placed_missing.append(fid)
    if footer_text:
        page_rec["footer_written"] = set_footer(slide, footer_text, font)
    set_notes(slide, compose_notes(s))
    return pics, placed_missing


def main():
    global Presentation, Emu, Inches, Pt, RGBColor, MSO_SHAPE, PP_PLACEHOLDER, \
        MSO_AUTO_SIZE, qn
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--template", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--start-deck")
    ap.add_argument("--images", default="")
    ap.add_argument("--font", default="auto")
    ap.add_argument("--footer-text", default="")
    ap.add_argument("--report", default="")
    a = ap.parse_args()

    report = {"mode": "template_adapt", "font": None, "template": a.template,
              "start_deck": a.start_deck, "pages": [], "overflows": [],
              "warnings": [], "layouts_used": [], "exit_code": 0,
              "note": "script always exits 0; failures are written here and "
              "bubble into result.json status"}

    def fail_and_exit0(error, degrade_to):
        report["ok"] = False
        report["error"] = error
        report["degrade_to"] = degrade_to
        if a.report:
            with open(a.report, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
        print(json.dumps({"ok": False, "error": error, "degrade_to": degrade_to},
                         ensure_ascii=False))
        return 0

    try:
        (Presentation, Emu, Inches, Pt, RGBColor, MSO_SHAPE, PP_PLACEHOLDER,
         MSO_AUTO_SIZE, qn) = _import_pptx()
    except Exception as e:
        # zero-dependency delivery chain rung 2: stdlib pptx_minimal.py, then
        # HTML/plain text; the report tells the agent exactly what to run next
        return fail_and_exit0(
            "python-pptx unavailable: %s: %s" % (type(e).__name__, e),
            "run: python3 pptx_minimal.py --plan <plan.json> --out <deck.pptx> "
            "--report minimal_report.json (pure stdlib, no pptx import; the eval "
            "sandbox has NO pip - do NOT pip install); if that fails hand-write "
            "an HTML deck. result.json must be delivered in every case.")

    plan = load_json(a.plan)
    font = detect_font() if a.font == "auto" else a.font
    images_dir = a.images or os.path.join(os.path.dirname(os.path.abspath(a.out)), "figures")
    os.makedirs(images_dir, exist_ok=True)
    report["font"] = font

    if not os.path.exists(a.template):
        return fail_and_exit0(
            "template not found: %s" % a.template,
            "use academic default layout (pptx_minimal.py) and record "
            "inheritance=standalone_minimal_fallback honestly")

    deck_manifest = export_deck_pictures(a.start_deck, images_dir, report)

    try:
        prs = Presentation(a.template)   # output IS the template: real inheritance
        footer_text = a.footer_text or (plan.get("config") or {}).get("footer_text", "") \
            or plan.get("footer_text", "")

        slides = plan.get("slides") or []
        for idx, s in enumerate(slides, start=1):
            want_pics = bool(s.get("figure_refs"))
            layout = pick_layout(prs, s.get("section"), want_pics)
            slide = prs.slides.add_slide(layout)
            footers = inherit_footer_placeholders(slide, layout)
            page_rec = {"page": idx, "section": s.get("section"), "title": s.get("title", ""),
                        "layout": layout.name, "figures": [],
                        "footer_placeholders_inherited": footers}
            pics, placed = apply_slide(slide, s, font, images_dir, report, page_rec, footer_text)
            page_rec["pictures"] = pics
            page_rec["figure_placeholders"] = placed
            report["pages"].append(page_rec)
            report["layouts_used"].append(layout.name)
        for idx, s in enumerate(plan.get("backup_slides") or [], start=len(slides) + 1):
            layout = pick_layout(prs, "backup", False)
            slide = prs.slides.add_slide(layout)
            footers = inherit_footer_placeholders(slide, layout)
            page_rec = {"page": idx, "section": "backup", "title": s.get("title", ""),
                        "layout": layout.name, "figures": [],
                        "footer_placeholders_inherited": footers}
            pics, placed = apply_slide(slide, s, font, images_dir, report, page_rec, footer_text)
            page_rec["pictures"] = pics
            page_rec["figure_placeholders"] = placed
            report["pages"].append(page_rec)
            report["layouts_used"].append(layout.name)
    except Exception as e:
        return fail_and_exit0(
            "build failed at page %d: %s: %s" % (len(report["pages"]) + 1,
                                                 type(e).__name__, e),
            "run pptx_minimal.py fallback or hand-write HTML; result.json "
            "must still be delivered")

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    try:
        prs.save(a.out)
    except Exception as e:
        return fail_and_exit0(
            "save failed: %s: %s" % (type(e).__name__, e),
            "run pptx_minimal.py fallback; result.json must still be delivered")
    report["ok"] = True
    report["saved_slides"] = len(report["pages"])
    report["layouts_used"] = sorted(set(report["layouts_used"]))
    report["deck_pictures_migrated"] = list(deck_manifest.keys())
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({"ok": True, "saved": a.out, "mode": "template_adapt",
                      "slides": report["saved_slides"], "font": font,
                      "layouts": report["layouts_used"],
                      "pictures": sum(len(p["pictures"]) for p in report["pages"]),
                      "overflows": len(report["overflows"]),
                      "deck_pictures_migrated": len(deck_manifest),
                      "warnings": len(report["warnings"])},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
