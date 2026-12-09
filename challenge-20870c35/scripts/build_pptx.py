#!/usr/bin/env python3
"""Build an editable PPTX deck from a deck plan (plan_deck.py output).

Usage:
  python3 build_pptx.py --plan <plan.json> --out <deck.pptx>
      [--template <t.pptx>] [--start-deck <s.pptx>] [--images <dir>] [--font <name>]

Modes:
  --template   : open the template and add slides using its layouts/masters
                 (template file is NOT modified; output written to --out).
  --start-deck : open an existing deck and adapt it to the plan (edit mode):
                 title, bullets and notes of existing slides are rewritten in
                 place; slides are added/deleted to match the plan length.
  (neither)    : build from python-pptx's default template.

Every slide gets: title, claim (first, bold) + bullets, figure images when
available under --images (named <figid>.png / <figid>.jpg) or a figure
placeholder, and speaker notes composed from the plan. CJK-capable font is
applied to latin+east-asian typefaces via a:latin/a:ea.
"""
import argparse
import json
import os
import sys

try:
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    from pptx.oxml.ns import qn
except ImportError:
    sys.stderr.write("python-pptx not installed; run: python3 -m pip install python-pptx\n")
    sys.exit(2)

TITLE_LAYOUT_NAMES = ("Title Slide", "标题幻灯片", "Title")
CONTENT_LAYOUT_NAMES = ("Title and Content", "标题和内容", "Two Content", "内容与标题",
                        "Title Only", "仅标题", "Section Header", "节标题", "1_Title and Content")
DEFAULT_FONT = "Microsoft YaHei" if sys.platform == "win32" else "Noto Sans CJK SC"
FONT_FALLBACK = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC",
                 "WenQuanYi Zen Hei", "Arial Unicode MS"]


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def set_font(run, name):
    f = run.font
    f.name = name
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn('a:ea'))
    if ea is None:
        ea = rPr.makeelement(qn('a:ea'), {})
        rPr.append(ea)
    ea.set('typeface', name)


def find_placeholder(slide, idx, types=None):
    for ph in slide.placeholders:
        if ph.placeholder_format.idx == idx:
            return ph
    for ph in slide.placeholders:
        if types is None or ph.placeholder_format.type in types:
            return ph
    return None


def pick_layout(prs, is_title):
    names = TITLE_LAYOUT_NAMES if is_title else CONTENT_LAYOUT_NAMES
    for name in names:
        for layout in prs.slide_layouts:
            if layout.name and name.lower() in layout.name.lower():
                return layout
    return prs.slide_layouts[0]


def first_text_frame(slide):
    for shape in slide.shapes:
        if shape.has_text_frame:
            return shape.text_frame
    return None


def clear_tf(tf):
    tf.clear()


def fill_body(tf, claim, bullets, figure_notes, font):
    paras = []
    if claim:
        p = tf.paragraphs[0]
        p.text = ""
        r = p.add_run()
        r.text = claim
        r.font.bold = True
        r.font.size = Pt(20)
        set_font(r, font)
        paras.append(claim)
    for i, b in enumerate(bullets[:5]):
        p = tf.add_paragraph() if (i > 0 or claim) else tf.paragraphs[0]
        r = p.add_run() if not p.runs else p.runs[0]
        if not p.runs or p.runs[0].text:
            p = tf.add_paragraph()
            r = p.add_run()
        r.text = "• " + b
        r.font.size = Pt(16)
        set_font(r, font)
    for g in figure_notes[:3]:
        p = tf.add_paragraph()
        r = p.add_run()
        r.text = g
        r.font.size = Pt(12)
        r.font.italic = True
        set_font(r, font)


def set_notes(slide, notes_text):
    try:
        slide.notes_slide.notes_text_frame.text = notes_text
    except Exception:
        pass


def compose_notes(s):
    n = s.get("speaker_notes") or {}
    parts = []
    for k, label in (("takeaway", "一句话结论"), ("strength", "证据强度"),
                     ("tell", "讲法（30 秒口语）"), ("expect_question", "可能追问")):
        v = n.get(k)
        if v:
            parts.append("%s：%s" % (label, v))
    ss = n.get("speak_seconds")
    if ss:
        parts.append("时间演练：本页预计讲 %s 秒" % ss)
    return "\n".join(parts)


def add_slide_from_layout(prs, layout):
    return prs.slides.add_slide(layout)


def find_images(images_dir, fig_refs):
    found = []
    for fid in fig_refs:
        for ext in (".png", ".jpg", ".jpeg"):
            p = os.path.join(images_dir, fid + ext)
            if os.path.exists(p):
                found.append(p)
                break
    return found


def insert_pictures(slide, paths):
    if not paths:
        return
    # place pictures side by side in the lower half of the slide
    left, top, width, height = Inches(0.6), Inches(4.6), Inches(4.2), Inches(2.6)
    n = len(paths)
    w = width / max(1, n)
    for i, p in enumerate(paths):
        try:
            slide.shapes.add_picture(p, int(left + w * i), int(top), int(w * 0.92), int(height))
        except Exception as e:
            print("WARN picture", p, e, file=sys.stderr)


def apply_slide(slide, s, font, images_dir):
    """Write plan slide content into an existing slide (or add content boxes)."""
    title_ph = find_placeholder(slide, 0)
    body_ph = find_placeholder(slide, 1)
    if title_ph is not None and title_ph.has_text_frame:
        tf = title_ph.text_frame
        clear_tf(tf)
        p = tf.paragraphs[0]
        r = p.add_run()
        r.text = s.get("title", "")
        r.font.bold = True
        r.font.size = Pt(28)
        set_font(r, font)
    elif title_ph is None:
        slide.shapes.title.text = s.get("title", "")

    fig_paths = find_images(images_dir, s.get("figure_refs") or [])
    fig_note = []
    for fid in (s.get("figure_refs") or []):
        if not any(os.path.basename(x).split(".")[0] == fid for x in fig_paths):
            fig_note.append("【图引用】%s —— 无图片文件，讲时指材料原文" % fid)
    if body_ph is not None and body_ph.has_text_frame:
        fill_body(body_ph.text_frame, s.get("claim", ""), s.get("bullets") or [], fig_note, font)
    else:
        tf = first_text_frame(slide)
        if tf is not None:
            fill_body(tf, s.get("claim", ""), s.get("bullets") or [], fig_note, font)
    insert_pictures(slide, fig_paths)
    set_notes(slide, compose_notes(s))


def delete_slides_after(prs, keep):
    """Remove slides beyond index keep-1 (0-based count)."""
    xml_slides = prs.slides._sldIdLst
    slides = list(xml_slides)
    for sld in slides[keep:]:
        rId = sld.get(qn('r:id'))
        prs.part.drop_rel(rId)
        xml_slides.remove(sld)


def build_from_template(prs, plan, font, images_dir):
    for s in plan["slides"]:
        is_title = s["section"] == "title"
        layout = pick_layout(prs, is_title)
        slide = prs.slides.add_slide(layout)
        apply_slide(slide, s, font, images_dir)
    for s in (plan.get("backup_slides") or []):
        layout = pick_layout(prs, False)
        slide = prs.slides.add_slide(layout)
        apply_slide(slide, s, font, images_dir)


def build_edit_existing(prs, plan, font, images_dir):
    all_slides = plan["slides"] + (plan.get("backup_slides") or [])
    existing = list(prs.slides)
    n_need = len(all_slides)
    if len(existing) > n_need:
        delete_slides_after(prs, n_need)
    existing = list(prs.slides)
    for i, s in enumerate(all_slides):
        if i < len(existing):
            slide = existing[i]
        else:
            layout = pick_layout(prs, s["section"] == "title")
            slide = prs.slides.add_slide(layout)
        apply_slide(slide, s, font, images_dir)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--template")
    ap.add_argument("--start-deck")
    ap.add_argument("--images", default="")
    ap.add_argument("--font", default="")
    a = ap.parse_args()
    plan = load_json(a.plan)
    font = a.font or DEFAULT_FONT
    images_dir = a.images or os.path.join(os.path.dirname(a.out), "figures")

    if a.template:
        if not os.path.exists(a.template):
            print("ERROR: template not found: %s" % a.template, file=sys.stderr)
            return 1
        prs = Presentation(a.template)
        mode = "template"
    elif a.start_deck:
        if not os.path.exists(a.start_deck):
            print("ERROR: start deck not found: %s" % a.start_deck, file=sys.stderr)
            return 1
        prs = Presentation(a.start_deck)
        mode = "edit"
    else:
        prs = Presentation()
        mode = "blank"

    if mode == "edit":
        build_edit_existing(prs, plan, font, images_dir)
    else:
        build_from_template(prs, plan, font, images_dir)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    prs.save(a.out)
    print("saved:", a.out, "mode=%s slides=%d layouts=%d masters=%d font=%s"
          % (mode, len(list(prs.slides)), len(prs.slide_layouts), len(prs.slide_masters), font))
    return 0


if __name__ == "__main__":
    sys.exit(main())
