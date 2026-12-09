#!/usr/bin/env python3
"""Build an editable PPTX deck from a plan JSON (model-written plan).

Usage:
  python3 build_pptx.py --plan <plan.json> --out <deck.pptx>
      [--template <t.pptx> | --start-deck <s.pptx>]
      [--images <dir>] [--font <name|auto>] [--report <build_report.json>]
      [--version vN] [--versions-dir <dir>]

Modes (this skill covers generation AND editing — pick by what the case gives):
  --template   : GENERATION on an actual master/layout-based editable template:
                 open the template and add slides using ONLY its existing
                 layouts/masters. The template file itself is never modified
                 and no master/layout is created; theme, footers and colors
                 are inherited from the template.
  --start-deck : EDITING: open an existing starting deck and adapt it in
                 place: slides listed in the plan are rewritten (title/body/
                 notes), non-text shapes (pictures, logos, decorations) are
                 kept, slides are added/deleted to match the plan length.
                 Layouts/masters are untouched. Every edited slide records a
                 before/after diff in the report; untouched slides are listed.
  (neither)     : blank 16:9 deck built from the python-pptx default.

Versioning: every build saves a numbered snapshot deck_vN.pptx under
--versions-dir (default <out-dir>/versions) plus a version entry in the
report, so any earlier version can be restored by copying the snapshot back.
A --version label is recorded in the report for the change log.

Per-slide content: title, claim (first, bold), <=5 bullets, per-figure
caption line + source loc, figure images when available under --images
(named <figid>.png/.jpg or via figures/figure_manifest.json mapping figid ->
crop file), otherwise an honest "point to the source" placeholder box, and
speaker notes composed from the plan (never a copy of the slide text).

Overflow guard: text is budgeted against placeholder geometry (chars per
line x lines at the used font size); overflowing bullets are truncated with
"…" and every truncation is recorded in the build report. Min font sizes:
title 20pt, body 14pt - if a box cannot hold the content even at that size,
the overflow is reported instead of shrinking further.

CJK: --font auto picks the first available of Microsoft YaHei / Noto Sans
CJK SC / Source Han Sans SC / SimHei / WenQuanYi Zen Hei / Arial Unicode MS
(fc-list on POSIX, C:\\Windows\\Fonts on Windows); latin + east-asian
typefaces are both set so the deck survives a machine switch.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

try:
    from pptx import Presentation
    from pptx.util import Emu, Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE, PP_PLACEHOLDER
    from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
    from pptx.oxml.ns import qn
except ImportError:
    sys.stderr.write("python-pptx not installed; run: python3 -m pip install python-pptx\n")
    sys.exit(2)

CJK_RE = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]")
EMU_IN = 914400.0
FONT_CANDIDATES = ["Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC",
                   "SimHei", "WenQuanYi Zen Hei", "Arial Unicode MS"]
DEFAULT_FONT = "Microsoft YaHei" if sys.platform == "win32" else "Noto Sans CJK SC"
TITLE_LAYOUT_NAMES = ("title slide", "标题幻灯片")
CONTENT_LAYOUT_NAMES = ("title and content", "标题和内容", "two content", "内容与标题",
                        "title only", "仅标题", "content with caption", "内容与标题")
PIC_LAYOUT_NAMES = ("picture with caption", "图片与标题", "two content", "内容与标题",
                    "title and content", "标题和内容")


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


def find_ph(slide, idx=None, types=None):
    for ph in slide.placeholders:
        if idx is not None and ph.placeholder_format.idx == idx:
            return ph
    for ph in slide.placeholders:
        if types is None or ph.placeholder_format.type in types:
            return ph
    return None


def layout_has_picture(layout):
    for ph in layout.placeholders:
        if ph.placeholder_format.type == PP_PLACEHOLDER.PICTURE:
            return True
    return False


def layout_kind(layout):
    name = (layout.name or "").lower()
    if any(t in name for t in TITLE_LAYOUT_NAMES):
        return "title"
    if any(t in name for t in PIC_LAYOUT_NAMES) and layout_has_picture(layout):
        return "picture"
    if any(t in name for t in CONTENT_LAYOUT_NAMES):
        return "content"
    if layout_has_picture(layout):
        return "picture"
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
    # fallback: first layout that has a title placeholder
    for i, l in enumerate(layouts):
        if any(ph.placeholder_format.idx == 0 for ph in l.placeholders):
            return l
    return layouts[0]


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


def find_images(images_dir, fig_refs):
    """Map figure ids to image files: <id>.png/.jpg or figure_manifest.json."""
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
            p = os.path.join(images_dir, fid + ext)
            if os.path.exists(p):
                found[fid] = p
                break
            p = os.path.join(images_dir, "figures", fid + ext)
            if os.path.exists(p):
                found[fid] = p
                break
    return found


def insert_figure(slide, path, pos, report, font):
    """Insert an image, preferring a PICTURE placeholder, else fixed geometry."""
    ph = find_ph(slide, types=[PP_PLACEHOLDER.PICTURE])
    if ph is not None:
        try:
            ph.insert_picture(path)
            return ph.left, ph.top, ph.width, ph.height
        except Exception:
            pass
    try:
        pic = slide.shapes.add_picture(path, int(pos[0]), int(pos[1]), int(pos[2]), int(pos[3]))
        return pic.left, pic.top, pic.width, pic.height
    except Exception as e:
        report.setdefault("warnings", []).append("picture %s failed: %s" % (path, e))
        return None


def figure_placeholder_box(slide, x, y, w, h, text, font, report):
    from pptx.dml.line import LineFormat
    try:
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, int(x), int(y), int(w), int(h))
        shape.fill.background()
        ln = shape.line
        try:
            ln.color.rgb = RGBColor(0x99, 0x99, 0x99)
            ln.dash_style = 6  # dash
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
        box = slide.shapes.add_textbox(int(left), int(top), int(width), Inches(0.55))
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


def fill_body(ph, s, font, report):
    """Fill a body placeholder with claim + bullets + source lines, guarded by
    the box geometry. Returns overflow records."""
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

    # budget at the intended sizes
    cap_claim = fit_budget(len(claim), w_in, h_in, 20)[0]
    cap_bullet = fit_budget(len(bullets) and sum(len(b) for b in bullets), w_in, h_in, 16)[0]
    overflows = []
    if claim and len(claim) > cap_claim:
        overflows.append({"box": "body", "what": "claim", "kept_chars": cap_claim,
                          "orig_len": len(claim)})
        claim = claim[:max(20, cap_claim - 2)] + "…"
    total = len(claim) + sum(len(b) + 2 for b in bullets) + len(src_line)
    capacity = fit_budget(total, w_in, h_in, 16)[0]
    while bullets and total > capacity:
        last = bullets[-1]
        cut_to = max(20, len(last) - (total - capacity) - 2)
        bullets[-1] = last[:cut_to] + "…"
        overflows.append({"box": "body", "what": "bullet", "truncated_to": cut_to,
                          "orig_len": len(last)})
        total = len(claim) + sum(len(b) + 2 for b in bullets) + len(src_line)
        if overflows[-1]["truncated_to"] <= 22:
            bullets.pop()
            break
    if bullets and total > capacity:
        # drop the weakest (last) bullet and log it
        dropped = bullets.pop()
        overflows.append({"box": "body", "what": "bullet_dropped", "orig_len": len(dropped)})

    clear_tf(tf)
    if claim:
        add_para(tf, claim, 20, font, bold=True)
    for b in bullets:
        if b.strip():
            add_para(tf, "• " + b, 16, font)
    for fn in fig_notes:
        line = "图注 %s：%s" % (fn.get("id"), (fn.get("caption") or "")[:80])
        add_para(tf, line, 11, font, italic=True, color=RGBColor(0x59, 0x59, 0x59))
    if src_line:
        add_para(tf, src_line, 10, font, italic=True, color=RGBColor(0x80, 0x80, 0x80))
    return overflows


def fill_title(ph, s, font, report):
    tf = ph.text_frame
    tf.word_wrap = True
    try:
        tf.auto_size = MSO_AUTO_SIZE.NONE
    except Exception:
        pass
    w_in = ph.width / EMU_IN
    h_in = ph.height / EMU_IN
    title = s.get("title", "") or ""
    cap = fit_budget(len(title), w_in, h_in, 28)[0]
    overflow = None
    if title and len(title) > cap:
        overflow = {"box": "title", "orig_len": len(title), "kept_chars": cap}
        title = title[:max(12, cap - 2)] + "…"
    clear_tf(tf)
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = title
    r.font.bold = True
    try:
        r.font.size = Pt(28)
    except Exception:
        pass
    set_font(r, font)
    return overflow


def apply_slide(slide, s, font, images_dir, report, mode):
    """Write one plan slide into an existing slide object."""
    title_ph = find_ph(slide, 0)
    if title_ph is not None and title_ph.has_text_frame:
        ov = fill_title(title_ph, s, font, report)
        if ov:
            report.setdefault("overflows", []).append(
                {"slide_title": s.get("title", ""), "index": None, **ov})
    body_ph = find_ph(slide, 1)
    if body_ph is None:
        body_ph = find_ph(slide, types=[PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT])
    if body_ph is not None and body_ph.has_text_frame:
        ovs = fill_body(body_ph, s, font, report)
        for ov in ovs:
            report.setdefault("overflows", []).append(
                {"slide_title": s.get("title", ""), "index": None, **ov})
    # figures
    fig_refs = s.get("figure_refs") or []
    images = find_images(images_dir, fig_refs)
    pics = []
    placed = []
    for i, fid in enumerate(fig_refs):
        fn = next((x for x in (s.get("figure_notes") or []) if x.get("id") == fid), None)
        cap = (fn.get("caption") or "") if fn else ""
        loc = (fn.get("source_loc") or "") if fn else ""
        kind = (fn.get("kind") or "unknown") if fn else "unknown"
        path = images.get(fid)
        if path:
            pos = (Inches(0.5 + i * 6.4), Inches(4.5), Inches(6.0), Inches(2.6))
            geo = insert_figure(slide, path, pos, report, font)
            if geo:
                pics.append(fid)
                label = "%s（%s）" % (fid, loc) if loc else fid
                if kind == "schematic":
                    label = label + "【示意图，非实验数据】"
                add_caption(slide, geo[0], geo[1] + geo[3], geo[2], "图注 %s：%s" % (label, cap[:70]), font, report)
        else:
            note = "【%s】无可用图片文件——讲时指材料原文" % fid
            if cap:
                note += "（%s）" % cap[:40]
            figure_placeholder_box(slide, Inches(0.5 + i * 6.4), Inches(4.6),
                                   Inches(6.0), Inches(2.2), note, font, report)
            placed.append(fid)
    set_notes(slide, compose_notes(s))
    return pics, placed


def delete_slides_after(prs, keep):
    xml_slides = prs.slides._sldIdLst
    slides = list(xml_slides)
    for sld in slides[keep:]:
        rId = sld.get(qn('r:id'))
        prs.part.drop_rel(rId)
        xml_slides.remove(sld)


def build_template_mode(prs, plan, font, images_dir, report):
    for idx, s in enumerate(plan["slides"], start=1):
        want_pics = bool(s.get("figure_refs"))
        layout = pick_layout(prs, s["section"], want_pics)
        slide = prs.slides.add_slide(layout)
        pics, placed = apply_slide(slide, s, font, images_dir, report, "template")
        report["slides"].append({
            "index": idx, "section": s.get("section"), "role": s.get("role", ""),
            "title": s.get("title", ""),
            "layout": layout.name, "pictures": pics, "figure_placeholders": placed,
        })
    for idx, s in enumerate(plan.get("backup_slides") or [], start=len(plan["slides"]) + 1):
        layout = pick_layout(prs, "backup", False)
        slide = prs.slides.add_slide(layout)
        pics, placed = apply_slide(slide, s, font, images_dir, report, "template")
        report["slides"].append({
            "index": idx, "section": "backup", "role": s.get("role", ""),
            "title": s.get("title", ""),
            "layout": layout.name, "pictures": pics, "figure_placeholders": placed,
        })


def slide_text_snapshot(slide):
    """First 160 chars of title + body placeholder text, for per-slide diffs."""
    parts = []
    try:
        if slide.shapes.title is not None:
            parts.append("T:" + slide.shapes.title.text.strip())
    except Exception:
        pass
    for ph in slide.placeholders:
        if ph.placeholder_format.type in (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT):
            try:
                t = ph.text_frame.text.strip()
            except Exception:
                t = ""
            if t:
                parts.append("B:" + t)
            break
    return (" | ".join(parts))[:160]


def build_edit_mode(prs, plan, font, images_dir, report):
    all_slides = plan["slides"] + (plan.get("backup_slides") or [])
    existing = list(prs.slides)
    # record original state of slides that will be kept beyond the plan
    report["original_slide_titles"] = [s.shapes.title.text.strip() if s.shapes.title else ""
                                       for s in existing]
    # per-slide edit diff: before/after snapshot for every slide this build touches
    before = [slide_text_snapshot(s) for s in existing]
    if len(existing) > len(all_slides):
        delete_slides_after(prs, len(all_slides))
        report["deleted_slides"] = len(existing) - len(all_slides)
        report.setdefault("per_slide_diff", []).append({
            "action": "delete_tail", "count": len(existing) - len(all_slides),
            "deleted_titles": report["original_slide_titles"][len(all_slides):]})
        before = before[:len(all_slides)]
    existing = list(prs.slides)
    diffs = []
    untouched = []
    for i, s in enumerate(all_slides):
        if i < len(existing):
            slide = existing[i]
            report.setdefault("kept_layouts", []).append(slide.slide_layout.name)
        else:
            layout = pick_layout(prs, s["section"], bool(s.get("figure_refs")))
            slide = prs.slides.add_slide(layout)
            report.setdefault("kept_layouts", []).append(layout.name)
            diffs.append({"index": i + 1, "action": "add_slide",
                          "title_after": s.get("title", "")})
        pics, placed = apply_slide(slide, s, font, images_dir, report, "edit")
        after = slide_text_snapshot(slide)
        if i < len(before):
            if before[i] == after:
                untouched.append(i + 1)
            else:
                diffs.append({"index": i + 1, "action": "rewrite",
                              "title_before": report["original_slide_titles"][i]
                              if i < len(report["original_slide_titles"]) else "",
                              "title_after": s.get("title", ""),
                              "text_before": before[i], "text_after": after})
        report["slides"].append({
            "index": i + 1, "section": s.get("section"), "role": s.get("role", ""),
            "title": s.get("title", ""),
            "layout": slide.slide_layout.name, "pictures": pics,
            "figure_placeholders": placed,
        })
    report["per_slide_diff"] = diffs
    report["untouched_slides"] = untouched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--template")
    ap.add_argument("--start-deck")
    ap.add_argument("--images", default="")
    ap.add_argument("--font", default="auto")
    ap.add_argument("--report", default="")
    ap.add_argument("--version", default="")
    ap.add_argument("--versions-dir", default="")
    a = ap.parse_args()
    plan = load_json(a.plan)
    font = detect_font() if a.font == "auto" else a.font
    images_dir = a.images or os.path.join(os.path.dirname(os.path.abspath(a.out)), "figures")

    if a.template and a.start_deck:
        print(json.dumps({"ok": False, "error": "give either --template or --start-deck, not both"},
                         ensure_ascii=False), file=sys.stderr)
        return 0
    if a.template:
        if not os.path.exists(a.template):
            print(json.dumps({"ok": False, "error": "template not found: %s" % a.template},
                             ensure_ascii=False), file=sys.stderr)
            return 0
        prs = Presentation(a.template)
        mode = "template"
    elif a.start_deck:
        if not os.path.exists(a.start_deck):
            print(json.dumps({"ok": False, "error": "start deck not found: %s" % a.start_deck},
                             ensure_ascii=False), file=sys.stderr)
            return 0
        prs = Presentation(a.start_deck)
        mode = "edit"
    else:
        prs = Presentation()
        mode = "blank"

    report = {"mode": mode, "font": font, "slides": [], "overflows": [], "warnings": [],
              "template": a.template, "start_deck": a.start_deck, "version": a.version or ""}
    # source baseline: masters/layouts/non-text shapes/theme hash of the
    # template or start deck, recorded BEFORE any edit, so verify.py can
    # prove the template was only read and never altered.
    tpl_path = a.template or a.start_deck
    if tpl_path and os.path.exists(tpl_path):
        try:
            tprs = Presentation(tpl_path)
            theme_sha = None
            try:
                import zipfile as _zipfile
                with _zipfile.ZipFile(tpl_path) as z:
                    names = [n for n in z.namelist()
                             if n.endswith("theme1.xml") and "theme/" in n]
                    if names:
                        theme_sha = __import__("hashlib").sha256(z.read(names[0])).hexdigest()
            except Exception:
                pass
            report["source_baseline"] = {
                "file": tpl_path,
                "masters": len(tprs.slide_masters),
                "layouts": [l.name for l in tprs.slide_layouts],
                "theme_sha256": theme_sha,
                "slides": [{"layout": s.slide_layout.name,
                            "non_text_shapes": sum(1 for sh in s.shapes
                                if not sh.has_text_frame or
                                (sh.has_text_frame and not sh.text_frame.text.strip()
                                 and not sh.is_placeholder))} for s in tprs.slides],
            }
        except Exception as e:
            report.setdefault("warnings", []).append("source baseline read failed: %s" % e)
    if mode == "edit":
        build_edit_mode(prs, plan, font, images_dir, report)
    else:
        build_template_mode(prs, plan, font, images_dir, report)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    prs.save(a.out)
    report["saved_slides"] = len(list(prs.slides))
    report["layouts_used"] = sorted(set(s.get("layout", "") for s in report["slides"]))

    # versioning: numbered snapshot + entry, so an earlier version can be
    # restored by copying the snapshot back over deck.pptx.
    version = a.version or ""
    if a.versions_dir:
        vdir = a.versions_dir
    else:
        vdir = os.path.join(os.path.dirname(os.path.abspath(a.out)), "versions")
    if version:
        os.makedirs(vdir, exist_ok=True)
        snap = os.path.join(vdir, "deck_%s.pptx" % version)
        shutil.copyfile(a.out, snap)
        entry = os.path.join(vdir, "versions.json")
        entries = []
        if os.path.exists(entry):
            try:
                entries = load_json(entry)
            except Exception:
                entries = []
        entries.append({
            "version": version, "snapshot": os.path.basename(snap), "deck": a.out,
            "mode": mode, "slides": report["saved_slides"], "font": font,
            "summary": plan.get("build_note", "") or plan.get("change_summary", ""),
        })
        with open(entry, "w", encoding="utf-8") as f:
            json.dump(entries, f, ensure_ascii=False, indent=2)
        report["version_snapshot"] = snap
        report["version_entry"] = entry
        # FORMULA-83: versions.jsonl — one row per build/edit round with the
        # per-slide before/after diff INLINED, so result.json change_records
        # can embed the full version history (machine-readable rollback log).
        vlog = os.path.join(vdir, "versions.jsonl")
        row = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "version": version, "op": "build_%s" % mode, "mode": mode,
            "slides": report["saved_slides"], "font": font,
            "summary": plan.get("change_summary", "") or plan.get("build_note", "") or "",
            "per_slide_diff": report.get("per_slide_diff", []),
            "untouched_slides": report.get("untouched_slides", []),
            "deleted_slides": report.get("deleted_slides", 0),
            "overflows": len(report["overflows"]),
            "snapshot": os.path.basename(snap),
            "file_sha256_after": hashlib.sha256(open(a.out, "rb").read()).hexdigest(),
        }
        with open(vlog, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        report["versions_jsonl"] = vlog

    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({"saved": a.out, "mode": mode, "slides": report["saved_slides"],
                      "font": font, "pictures": sum(len(s["pictures"]) for s in report["slides"]),
                      "overflows": len(report["overflows"]), "warnings": len(report["warnings"]),
                      "version": version, "per_slide_diff": len(report.get("per_slide_diff", [])),
                      "untouched_slides": len(report.get("untouched_slides", []))},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        # FORMULA-83 element 6: never a non-zero exit — bubble into JSON so
        # the harness reads the failure from the report, not the exit code.
        print(json.dumps({"ok": False, "error": "%s: %s" % (type(e).__name__, e)},
                         ensure_ascii=False))
        sys.exit(0)
