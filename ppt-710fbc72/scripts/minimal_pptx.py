#!/usr/bin/env python3
"""minimal_pptx.py — stdlib-only editable PPTX writer (zero-dependency fallback).

Used ONLY when python-pptx cannot build the deck (import/pip failure). Builds a
valid editable .pptx with zipfile + hand-written OOXML: 16:9 presentation, one
title+body layout, one master, per-slide title (24pt bold), claim (18pt bold),
bullets (16pt), footer text and speaker notes - all text editable and
re-flowable in PowerPoint/WPS. No theme inheritance from a template file, no
pictures: the degradation is declared honestly (inheritance =
standalone_minimal_fallback; figures = "讲时指材料原文" placeholders).

Usage:
  python3 minimal_pptx.py --plan plan.json --out deck.pptx \
      [--font "Noto Sans CJK SC"] [--report minimal_report.json]

Exit code is ALWAYS 0; problems are written into --report.
"""
import argparse
import json
import os
import sys
import zipfile

NS_P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
NS_A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
NS_R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Default Extension="png" ContentType="image/png"/>
<Default Extension="jpeg" ContentType="image/jpeg"/>
<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>
<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>
<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>
<Override PartName="/ppt/notesMasters/notesMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
{sld_ov}{nts_ov}</Types>
"""

ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>
"""

PRESENTATION = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation {NS_P} {NS_A} {NS_R}>
<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>
<p:notesMasterIdLst><p:notesMasterId r:id="rId9"/></p:notesMasterIdLst>
<p:sldIdLst>{sld_ids}</p:sldIdLst>
<p:sldSz cx="12192000" cy="6858000"/>
<p:notesSz cx="6858000" cy="9144000"/>
<p:defaultTextStyle>
<a:defPPr><a:defRPr lang="zh-CN"/></a:defPPr>
<a:lvl1pPr marL="0" indent="0"><a:defRPr sz="1600"/></a:lvl1pPr>
<a:lvl2pPr marL="457200" indent="0"><a:defRPr sz="1600"/></a:lvl2pPr>
</p:defaultTextStyle>
</p:presentation>
"""

PRESENTATION_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>
<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster" Target="notesMasters/notesMaster1.xml"/>
<Relationship Id="rId10" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>
{sld_rels}
</Relationships>
"""

THEME = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="minimal">
<a:themeElements>
<a:clrScheme name="minimal">
<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>
<a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>
<a:dk2><a:srgbClr val="1F3864"/></a:dk2>
<a:lt2><a:srgbClr val="EEECE1"/></a:lt2>
<a:accent1><a:srgbClr val="2E5B9A"/></a:accent1>
<a:accent2><a:srgbClr val="C0504D"/></a:accent2>
<a:accent3><a:srgbClr val="9BBB59"/></a:accent3>
<a:accent4><a:srgbClr val="8064A2"/></a:accent4>
<a:accent5><a:srgbClr val="4BACC6"/></a:accent5>
<a:accent6><a:srgbClr val="F79646"/></a:accent6>
<a:hlink><a:srgbClr val="0000FF"/></a:hlink>
<a:folHlink><a:srgbClr val="800080"/></a:folHlink>
</a:clrScheme>
<a:fontScheme name="minimal">
<a:majorFont><a:latin typeface="Arial"/><a:ea typeface="{font}"/></a:majorFont>
<a:minorFont><a:latin typeface="Arial"/><a:ea typeface="{font}"/></a:minorFont>
</a:fontScheme>
<a:fmtScheme name="minimal"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>
<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>
<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>
<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>
</a:themeElements>
</a:theme>
"""

MASTER = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster {NS_P} {NS_A} {NS_R}>
<p:cSld><p:spTree>
<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
</p:spTree></p:cSld>
<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>
<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>
</p:sldMaster>
"""

MASTER_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>
</Relationships>
"""

LAYOUT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout {NS_P} {NS_A} {NS_R} type="title" preserve="1">
<p:cSld name="Title and Content"><p:spTree>
<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
<p:sp><p:nvSpPr><p:cNvPr id="2" name="Title 1"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
<p:spPr><a:xfrm><a:off x="457200" y="274638"/><a:ext cx="11277600" cy="1143000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>
<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="zh-CN" sz="2400" b="1"/><a:t></a:t></a:r><a:endParaRPr lang="zh-CN" sz="2400" b="1"/></a:p></p:txBody></p:sp>
<p:sp><p:nvSpPr><p:cNvPr id="3" name="Content Placeholder 2"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph idx="1"/></p:nvPr></p:nvSpPr>
<p:spPr><a:xfrm><a:off x="457200" y="1600200"/><a:ext cx="11277600" cy="4800600"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>
<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="zh-CN" sz="1600"/><a:t></a:t></a:r><a:endParaRPr lang="zh-CN" sz="1600"/></a:p></p:txBody></p:sp>
<p:sp><p:nvSpPr><p:cNvPr id="4" name="Footer Placeholder 3"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="ftr" sz="quarter" idx="2"/></p:nvPr></p:nvSpPr>
<p:spPr><a:xfrm><a:off x="457200" y="6400800"/><a:ext cx="3657600" cy="274638"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>
<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="zh-CN" sz="1000"/><a:t></a:t></a:r><a:endParaRPr lang="zh-CN" sz="1000"/></a:p></p:txBody></p:sp>
<p:sp><p:nvSpPr><p:cNvPr id="5" name="Slide Number Placeholder 4"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldNum" sz="quarter" idx="3"/></p:nvPr></p:nvSpPr>
<p:spPr><a:xfrm><a:off x="11176000" y="6400800"/><a:ext cx="731520" cy="274638"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>
<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="zh-CN" sz="1000"/><a:t></a:t></a:r><a:endParaRPr lang="zh-CN" sz="1000"/></a:p></p:txBody></p:sp>
</p:spTree></p:cSld>
<p:clrMapOvr><a:overrideClrMapping bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/></p:clrMapOvr>
</p:sldLayout>
"""

LAYOUT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>
</Relationships>
"""

NOTES_MASTER = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:notesMaster {NS_P} {NS_A} {NS_R}>
<p:cSld><p:spTree>
<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
<p:sp><p:nvSpPr><p:cNvPr id="2" name="Body Placeholder 1"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>
<p:spPr><a:xfrm><a:off x="457200" y="457200"/><a:ext cx="5943600" cy="8229600"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>
<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="zh-CN" sz="1200"/><a:t></a:t></a:r><a:endParaRPr lang="zh-CN" sz="1200"/></a:p></p:txBody></p:sp>
</p:spTree></p:cSld>
<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>
</p:notesMaster>
"""

NOTES_MASTER_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>
</Relationships>
"""

CORE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title>minimal_pptx fallback deck</dc:title>
<cp:lastModifiedBy>slide-adapt</cp:lastModifiedBy>
</cp:coreProperties>
"""

APP = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">
<Application>slide-adapt minimal_pptx</Application>
<Slides>{n}</Slides><NotesSlides>{n}</NotesSlides>
</Properties>
"""

SLIDE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld {NS_P} {NS_A} {NS_R}>
<p:cSld><p:spTree>
<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
{shapes}
</p:spTree></p:cSld>
<p:clrMapOvr><a:overrideClrMapping bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/></p:clrMapOvr>
</p:sld>
"""

SLIDE_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" Target="../notesSlides/notesSlide{n}.xml"/>
</Relationships>
"""

NOTES_SLIDE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:notes {NS_P} {NS_A} {NS_R}>
<p:cSld><p:spTree>
<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes Placeholder 1"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>
<p:spPr><a:xfrm><a:off x="457200" y="457200"/><a:ext cx="5943600" cy="8229600"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>
<p:txBody><a:bodyPr/><a:lstStyle/>{notes_paras}</p:txBody></p:sp>
</p:spTree></p:cSld>
<p:clrMapOvr><a:overrideClrMapping bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/></p:clrMapOvr>
</p:notes>
"""

NOTES_SLIDE_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster" Target="../notesMasters/notesMaster1.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="../slides/slide{n}.xml"/>
</Relationships>
"""


def esc(t):
    return (t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rpr(size, font, bold=False, italic=False):
    return ('<a:rPr lang="zh-CN" sz="%d" b="%d" i="%d">'
            '<a:latin typeface="%s"/><a:ea typeface="%s"/></a:rPr>'
            % (size, 1 if bold else 0, 1 if italic else 0, esc(font), esc(font)))


def para(text, size, font, bold=False, italic=False, indent=0, space="120%"):
    return ('<a:p marL="%d" indent="0"><a:pPr><a:lnSpc><a:spcPct val="%s"/></a:lnSpc>'
            '</a:pPr><a:r>%s<a:t>%s</a:t></a:r><a:endParaRPr lang="zh-CN"/>'
            '</a:p>' % (indent, space, rpr(size, font, bold, italic), esc(text)))


def shape(x, y, w, h, paras_xml, shape_id):
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="TextBox %d"/><p:cNvSpPr/>'
            '<p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="%d" y="%d"/>'
            '<a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/>'
            '</a:prstGeom></p:spPr><p:txBody><a:bodyPr wrap="square"><a:normAutofit/></a:bodyPr>'
            '<a:lstStyle/>%s</p:txBody></p:sp>' % (shape_id, shape_id, x, y, w, h, paras_xml))


def build_slide(n, s, font, footer):
    paras = [para(s.get("title", ""), 2400, font, bold=True)]
    claim = s.get("claim", "")
    if claim:
        paras.append(para(claim, 1800, font, bold=True, indent=0))
    for b in (s.get("bullets") or [])[:6]:
        if b.strip():
            paras.append(para("• " + b, 1600, font, indent=228600))
    fn = s.get("figure_notes") or []
    if fn:
        for x in fn[:2]:
            cap = (x.get("caption") or "")[:70]
            paras.append(para("图注 %s：%s（%s）" % (x.get("id"), cap,
                                                    x.get("source_loc", "")),
                              1000, font, italic=True))
    src = "；".join("%s（%s）" % (e.get("id"), e.get("source_loc", "")) for e in fn) if fn else ""
    if src:
        paras.append(para("来源：" + src[:120], 1000, font, italic=True))
    body = "".join(paras)
    footer_xml = ""
    if footer:
        footer_xml = shape(457200, 6400800, 3657600, 274638,
                           para(footer, 1000, font), 6)
    return SLIDE.format(NS_P=NS_P, NS_A=NS_A, NS_R=NS_R,
                        shapes=shape(457200, 274638, 11277600, 1143000,
                                     para(s.get("title", ""), 2400, font, bold=True), 4)
                        + shape(457200, 1600200, 11277600, 4800600, body, 5)
                        + footer_xml)


def build_notes(n, s, font):
    parts = []
    notes = s.get("speaker_notes") or {}
    for k, label in (("takeaway", "一句话结论"), ("tell", "讲法"), ("emphasis", "指哪里"),
                     ("transition", "过渡"), ("expect_question", "可能追问")):
        v = notes.get(k)
        if v:
            parts.append("%s：%s" % (label, v))
    evs = s.get("evidence_refs") or []
    if evs:
        parts.append("页面证据（来自材料原文）：")
        for e in evs[:4]:
            if isinstance(e, dict) and e.get("evidence"):
                parts.append("  - %s（%s）" % (e["evidence"].get("quote", "")[:160],
                                              e["evidence"].get("source_loc", "")))
    paras_xml = "".join(para(p, 1200, font) for p in parts[:12]) if parts \
        else para("（无备注）", 1200, font)
    return NOTES_SLIDE.format(NS_P=NS_P, NS_A=NS_A, NS_R=NS_R,
                              notes_paras=paras_xml)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--font", default="Noto Sans CJK SC")
    ap.add_argument("--report", default="")
    a = ap.parse_args()

    report = {"mode": "minimal_pptx_fallback", "inheritance": "standalone_minimal_fallback",
              "note": "python-pptx unavailable: stdlib OOXML writer used; no template "
                      "theme/picture embedding in this fallback (honest degradation)",
              "font": a.font, "pages": 0, "warnings": []}
    try:
        plan = json.load(open(a.plan, encoding="utf-8"))
        slides = (plan.get("slides") or []) + (plan.get("backup_slides") or [])
        footer = (plan.get("config") or {}).get("footer_text") or plan.get("footer_text", "")

        sld_ov, nts_ov, sld_ids, sld_rels = "", "", [], []
        for n, s in enumerate(slides, start=1):
            sld_ov += ('<Override PartName="/ppt/slides/slide%d.xml" ContentType="application/'
                       'vnd.openxmlformats-officedocument.presentationml.slide+xml"/>' % n)
            nts_ov += ('<Override PartName="/ppt/notesSlides/notesSlide%d.xml" ContentType='
                       '"application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>' % n)
            sld_ids.append('<p:sldId id="%d" r:id="rId%d"/>' % (255 + n, 100 + n))
            sld_rels.append('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/'
                            'officeDocument/2006/relationships/slide" Target="slides/slide%d.xml"/>'
                            % (100 + n, n))

        parts = {
            "[Content_Types].xml": CONTENT_TYPES.format(sld_ov=sld_ov, nts_ov=nts_ov),
            "_rels/.rels": ROOT_RELS,
            "docProps/core.xml": CORE,
            "docProps/app.xml": APP.format(n=len(slides)),
            "ppt/presentation.xml": PRESENTATION.format(
                NS_P=NS_P, NS_A=NS_A, NS_R=NS_R,
                sld_ids="".join(sld_ids)),
            "ppt/_rels/presentation.xml.rels": PRESENTATION_RELS.format(
                sld_rels="".join(sld_rels)),
            "ppt/theme/theme1.xml": THEME.format(font=esc(a.font)),
            "ppt/slideMasters/slideMaster1.xml": MASTER.format(NS_P=NS_P, NS_A=NS_A, NS_R=NS_R),
            "ppt/slideMasters/_rels/slideMaster1.xml.rels": MASTER_RELS,
            "ppt/slideLayouts/slideLayout1.xml": LAYOUT.format(NS_P=NS_P, NS_A=NS_A, NS_R=NS_R),
            "ppt/slideLayouts/_rels/slideLayout1.xml.rels": LAYOUT_RELS,
            "ppt/notesMasters/notesMaster1.xml": NOTES_MASTER.format(NS_P=NS_P, NS_A=NS_A, NS_R=NS_R),
            "ppt/notesMasters/_rels/notesMaster1.xml.rels": NOTES_MASTER_RELS,
        }
        for n, s in enumerate(slides, start=1):
            parts["ppt/slides/slide%d.xml" % n] = build_slide(n, s, a.font, footer)
            parts["ppt/slides/_rels/slide%d.xml.rels" % n] = SLIDE_RELS.format(n=n)
            parts["ppt/notesSlides/notesSlide%d.xml" % n] = build_notes(n, s, a.font)
            parts["ppt/notesSlides/_rels/notesSlide%d.xml.rels" % n] = NOTES_SLIDE_RELS.format(n=n)
        report["pages"] = len(slides)

        os.makedirs(os.path.dirname(os.path.abspath(a.out)) or ".", exist_ok=True)
        with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED) as z:
            for name, content in parts.items():
                z.writestr(name, content.encode("utf-8"))

        # self-check: reopen and validate part inventory + reopen with python-pptx if present
        report["parts_written"] = len(parts)
        with zipfile.ZipFile(a.out) as z:
            bad = z.testzip()
        report["zip_ok"] = bad is None
        if bad:
            report["warnings"].append("zip test failed at %s" % bad)
        try:
            from pptx import Presentation
            prs = Presentation(a.out)
            report["reopen_python_pptx"] = {"ok": True, "slides": len(prs.slides._sldIdLst)}
        except Exception as e:
            report["reopen_python_pptx"] = {"ok": False,
                                            "note": "python-pptx unavailable (%s)" % e}
    except Exception as e:
        report["ok"] = False
        report["error"] = "%s: %s" % (type(e).__name__, e)
    else:
        report["ok"] = report["zip_ok"]

    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    print("minimal_pptx: ok=%s pages=%d parts=%d -> %s"
          % (report.get("ok"), report.get("pages", 0), report.get("parts_written", 0), a.out))
    return 0  # ALWAYS exit 0


if __name__ == "__main__":
    sys.exit(main())
