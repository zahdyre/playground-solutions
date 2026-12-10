#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_blank.py - build a minimal, legal 16:9 .pptx from nothing but the stdlib.

Why this exists
---------------
Some target environments have no python-pptx and no pip.  When a case ships no
template (or the template is unreadable) the Skill must still be able to emit an
editable deck.  This module writes an OPC package whose slide master, three
layouts, theme (with an East-Asian typeface), footer and slide-number
placeholders are all real, so deck.py can then fill pages by placeholder
inheritance exactly as it does with an organiser template.

Output package (1 master / 3 layouts / theme / footer + page number):
    [Content_Types].xml
    _rels/.rels
    docProps/core.xml, docProps/app.xml
    ppt/presentation.xml + _rels
    ppt/presProps.xml, ppt/viewProps.xml, ppt/tableStyles.xml
    ppt/theme/theme1.xml
    ppt/slideMasters/slideMaster1.xml + _rels
    ppt/slideLayouts/slideLayout1..3.xml + _rels

Usage:
    python3 make_blank.py --out blank.pptx [--json report.json] [--title "..."]
All failures are reported as JSON with ok=false; the process always exits 0.
"""
import json
import os
import sys
import zipfile

VERSION = "1.0.0"
XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
RT = R_NS + "/"
EMU_W, EMU_H = 12192000, 6858000
FONT_EA = "微软雅黑"
FONT_LATIN_MAJOR = "Segoe UI Semibold"
FONT_LATIN_MINOR = "Segoe UI"

SPTREE = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
          '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
          '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')


def esc(s):
    """XML-escape text for attributes and text nodes."""
    s = "" if s is None else str(s)
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


def ph_shape(sid, name, ph_attrs, xfrm, body_pr="", text=""):
    """One placeholder shape; xfrm may be '' to inherit geometry from the master."""
    geom = ""
    if xfrm:
        x, y, cx, cy = xfrm
        geom = ('<a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>' % (x, y, cx, cy))
    para = ('<a:p><a:r><a:rPr lang="zh-CN" altLang="en-US"/><a:t>%s</a:t></a:r>'
            '<a:endParaRPr lang="zh-CN"/></a:p>' % esc(text)) if text else \
           '<a:p><a:endParaRPr lang="zh-CN"/></a:p>'
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr><a:spLocks noGrp="1"/>'
            '</p:cNvSpPr><p:nvPr><p:ph %s/></p:nvPr></p:nvSpPr><p:spPr>%s</p:spPr>'
            '<p:txBody><a:bodyPr%s/><a:lstStyle/>%s</p:txBody></p:sp>'
            % (sid, esc(name), ph_attrs, geom, body_pr, para))


def field_shape(sid, name, ph_attrs, xfrm, fld_type, sample):
    """A date / slide-number placeholder driven by a live field."""
    x, y, cx, cy = xfrm
    guid = "{C1FF6DA9-008F-8B48-92A6-B652298478BF}" if fld_type == "slidenum" \
        else "{5BCAD085-E8A6-8845-BD4E-CB4CCA059FC4}"
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr><a:spLocks noGrp="1"/>'
            '</p:cNvSpPr><p:nvPr><p:ph %s/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm>'
            '<a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect">'
            '<a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p>'
            '<a:fld id="%s" type="%s"><a:rPr lang="zh-CN"/><a:t>%s</a:t></a:fld>'
            '<a:endParaRPr lang="zh-CN"/></a:p></p:txBody></p:sp>'
            % (sid, esc(name), ph_attrs, x, y, cx, cy, guid, fld_type, esc(sample)))


def master_xml():
    """1 master: title, body, date, footer and slide-number placeholders."""
    title = ph_shape(2, "Title Placeholder 1", 'type="title"',
                     (609600, 274638, 10972800, 1143000),
                     ' vert="horz" anchor="ctr" lIns="91440" tIns="45720" rIns="91440" bIns="45720" rtlCol="0"',
                     "单击此处编辑母版标题样式")
    body = ph_shape(3, "Text Placeholder 2", 'type="body" idx="1"',
                    (609600, 1600200, 10972800, 4525963),
                    ' vert="horz" lIns="91440" tIns="45720" rIns="91440" bIns="45720" rtlCol="0"',
                    "单击此处编辑母版文本样式")
    dt = field_shape(4, "Date Placeholder 3", 'type="dt" sz="half" idx="2"',
                     (609600, 6356350, 2844800, 365125), "datetimeFigureOut", "2026/1/1")
    ftr = ph_shape(5, "Footer Placeholder 4", 'type="ftr" sz="quarter" idx="3"',
                   (4165600, 6356350, 3860800, 365125))
    sn = field_shape(6, "Slide Number Placeholder 5", 'type="sldNum" sz="quarter" idx="4"',
                     (8737600, 6356350, 2844800, 365125), "slidenum", "‹#›")
    return (XML_DECL +
            '<p:sldMaster xmlns:a="%s" xmlns:r="%s" xmlns:p="%s"><p:cSld><p:bg>'
            '<p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg><p:spTree>%s%s%s%s%s%s'
            '</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" '
            'accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" '
            'accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/>'
            '<p:sldLayoutId id="2147483650" r:id="rId2"/>'
            '<p:sldLayoutId id="2147483651" r:id="rId3"/></p:sldLayoutIdLst>'
            '<p:txStyles><p:titleStyle><a:lvl1pPr algn="l" defTabSz="914400" rtl="0" '
            'eaLnBrk="1" latinLnBrk="0" hangingPunct="1"><a:defRPr sz="4000" kern="1200">'
            '<a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mj-lt"/>'
            '<a:ea typeface="+mj-ea"/><a:cs typeface="+mj-cs"/></a:defRPr></a:lvl1pPr>'
            '</p:titleStyle><p:bodyStyle><a:lvl1pPr marL="342900" indent="-342900" algn="l" '
            'defTabSz="914400" rtl="0" eaLnBrk="1" latinLnBrk="0" hangingPunct="1">'
            '<a:spcBef><a:spcPct val="20000"/></a:spcBef><a:buFont typeface="Arial"/>'
            '<a:buChar char="•"/><a:defRPr sz="2800" kern="1200"><a:solidFill>'
            '<a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/>'
            '<a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl1pPr>'
            '</p:bodyStyle><p:otherStyle><a:defPPr><a:defRPr lang="zh-CN"/></a:defPPr>'
            '<a:lvl1pPr marL="0" algn="l" defTabSz="914400" rtl="0" eaLnBrk="1" '
            'latinLnBrk="0" hangingPunct="1"><a:defRPr sz="1800" kern="1200"><a:solidFill>'
            '<a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/>'
            '<a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl1pPr>'
            '</p:otherStyle></p:txStyles></p:sldMaster>'
            % (A_NS, R_NS, P_NS, SPTREE, title, body, dt, ftr, sn))


def layout_xml(name, lay_type, shapes):
    """A layout with a named cSld and a list of placeholder shapes."""
    return (XML_DECL +
            '<p:sldLayout xmlns:a="%s" xmlns:r="%s" xmlns:p="%s" type="%s" preserve="1">'
            '<p:cSld name="%s"><p:spTree>%s%s</p:spTree></p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'
            % (A_NS, R_NS, P_NS, lay_type, esc(name), SPTREE, shapes))


def layout_title():
    return layout_xml("Title Slide", "title", "".join([
        ph_shape(2, "Title 1", 'type="ctrTitle"', (914400, 2130425, 10363200, 1470025),
                 ' anchor="ctr"', "单击此处编辑母版标题样式"),
        ph_shape(3, "Subtitle 2", 'type="subTitle" idx="1"', (1828800, 3886200, 8534400, 1752600),
                 ' anchor="ctr"', "单击此处编辑母版副标题样式"),
        ph_shape(4, "Date Placeholder 3", 'type="dt" sz="half" idx="10"', (609600, 6356350, 2844800, 365125)),
        ph_shape(5, "Footer Placeholder 4", 'type="ftr" sz="quarter" idx="11"', (4165600, 6356350, 3860800, 365125)),
        field_shape(6, "Slide Number Placeholder 5", 'type="sldNum" sz="quarter" idx="12"',
                    (8737600, 6356350, 2844800, 365125), "slidenum", "‹#›"),
    ]))


def layout_content():
    return layout_xml("Title and Content", "obj", "".join([
        ph_shape(2, "Title 1", 'type="title"', None, "", "单击此处编辑母版标题样式"),
        ph_shape(3, "Content Placeholder 2", 'type="obj" idx="1"', None, "", "单击此处编辑母版文本样式"),
        ph_shape(4, "Date Placeholder 3", 'type="dt" sz="half" idx="10"', (609600, 6356350, 2844800, 365125)),
        ph_shape(5, "Footer Placeholder 4", 'type="ftr" sz="quarter" idx="11"', (4165600, 6356350, 3860800, 365125)),
        field_shape(6, "Slide Number Placeholder 5", 'type="sldNum" sz="quarter" idx="12"',
                    (8737600, 6356350, 2844800, 365125), "slidenum", "‹#›"),
    ]))


def layout_two():
    return layout_xml("Two Content", "twoObj", "".join([
        ph_shape(2, "Title 1", 'type="title"', None, "", "单击此处编辑母版标题样式"),
        ph_shape(3, "Left Content Placeholder 2", 'type="obj" idx="1"', (609600, 1600200, 5384800, 4525963),
                 "", "单击此处编辑母版文本样式"),
        ph_shape(4, "Right Content Placeholder 3", 'type="obj" idx="2"', (6197600, 1600200, 5384800, 4525963),
                 "", "单击此处编辑母版文本样式"),
        ph_shape(5, "Date Placeholder 4", 'type="dt" sz="half" idx="10"', (609600, 6356350, 2844800, 365125)),
        ph_shape(6, "Footer Placeholder 5", 'type="ftr" sz="quarter" idx="11"', (4165600, 6356350, 3860800, 365125)),
        field_shape(7, "Slide Number Placeholder 6", 'type="sldNum" sz="quarter" idx="12"',
                    (8737600, 6356350, 2844800, 365125), "slidenum", "‹#›"),
    ]))


def theme_xml():
    """Theme: explicit ea typeface so CJK resolves even on a bare Linux box."""
    accents = ["1F3864", "2E74B5", "5B9BD5", "A9D18E", "FFC000", "C00000"]
    clr = ('<a:clrScheme name="PaperDeck"><a:dk1><a:srgbClr val="000000"/></a:dk1>'
           '<a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="1F3864"/></a:dk2>'
           '<a:lt2><a:srgbClr val="E7E6E6"/></a:lt2>'
           + "".join('<a:accent%d><a:srgbClr val="%s"/></a:accent%d>' % (i + 1, c, i + 1)
                     for i, c in enumerate(accents)) +
           '<a:hlink><a:srgbClr val="0563C1"/></a:hlink>'
           '<a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme>')
    fonts = ('<a:fontScheme name="PaperDeck"><a:majorFont><a:latin typeface="%s"/>'
             '<a:ea typeface="%s"/><a:cs typeface=""/><a:font script="Hans" typeface="%s"/>'
             '<a:font script="Hant" typeface="%s"/></a:majorFont><a:minorFont>'
             '<a:latin typeface="%s"/><a:ea typeface="%s"/><a:cs typeface=""/>'
             '<a:font script="Hans" typeface="%s"/><a:font script="Hant" typeface="%s"/>'
             '</a:minorFont></a:fontScheme>'
             % (FONT_LATIN_MAJOR, FONT_EA, FONT_EA, FONT_EA, FONT_LATIN_MINOR, FONT_EA, FONT_EA, FONT_EA))
    solid = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    def ln(width):
        return ('<a:ln w="%d" cap="flat" cmpd="sng" algn="ctr">%s<a:prstDash val="solid"/>'
                '<a:miter lim="800000"/></a:ln>' % (width, solid))
    fmt = ('<a:fmtScheme name="PaperDeck"><a:fillStyleLst>%s%s%s</a:fillStyleLst>'
           '<a:lnStyleLst>%s%s%s</a:lnStyleLst><a:effectStyleLst>'
           '<a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/>'
           '</a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
           '<a:bgFillStyleLst>%s%s%s</a:bgFillStyleLst></a:fmtScheme>'
           % (solid, solid, solid, ln(6350), ln(12700), ln(19050), solid, solid, solid))
    return (XML_DECL + '<a:theme xmlns:a="%s" name="PaperDeck"><a:themeElements>%s%s%s'
            '</a:themeElements><a:objectDefaults/><a:extraClrSchemeLst/></a:theme>'
            % (A_NS, clr, fonts, fmt))


def presentation_xml():
    return (XML_DECL +
            '<p:presentation xmlns:a="%s" xmlns:r="%s" xmlns:p="%s" saveSubsetFonts="1">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            '<p:sldIdLst/><p:sldSz cx="%d" cy="%d" type="screen16x9"/>'
            '<p:notesSz cx="6858000" cy="9144000"/><p:defaultTextStyle>'
            '<a:lvl1pPr marL="0" algn="l" defTabSz="914400" rtl="0" eaLnBrk="1" latinLnBrk="0" '
            'hangingPunct="1"><a:defRPr sz="1800" kern="1200"><a:solidFill>'
            '<a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/>'
            '<a:ea typeface="+mn-ea"/><a:cs typeface="+mn-cs"/></a:defRPr></a:lvl1pPr>'
            '</p:defaultTextStyle></p:presentation>'
            % (A_NS, R_NS, P_NS, EMU_W, EMU_H))


def rels(rows):
    body = "".join('<Relationship Id="%s" Type="%s" Target="%s"/>' % (i, t, esc(g))
                   for i, t, g in rows)
    return (XML_DECL + '<Relationships xmlns="%s">%s</Relationships>' % (PKG_REL_NS, body))


def content_types():
    overrides = [
        ("/ppt/presentation.xml", "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"),
        ("/ppt/slideMasters/slideMaster1.xml", "application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"),
        ("/ppt/slideLayouts/slideLayout1.xml", "application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"),
        ("/ppt/slideLayouts/slideLayout2.xml", "application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"),
        ("/ppt/slideLayouts/slideLayout3.xml", "application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"),
        ("/ppt/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml"),
        ("/ppt/presProps.xml", "application/vnd.openxmlformats-officedocument.presentationml.presProps+xml"),
        ("/ppt/viewProps.xml", "application/vnd.openxmlformats-officedocument.presentationml.viewProps+xml"),
        ("/ppt/tableStyles.xml", "application/vnd.openxmlformats-officedocument.presentationml.tableStyles+xml"),
        ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
        ("/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml"),
    ]
    defaults = [("rels", "application/vnd.openxmlformats-package.relationships+xml"),
                ("xml", "application/xml"), ("png", "image/png"), ("jpeg", "image/jpeg")]
    return (XML_DECL + '<Types xmlns="%s">%s%s</Types>'
            % (CT_NS,
               "".join('<Default Extension="%s" ContentType="%s"/>' % d for d in defaults),
               "".join('<Override PartName="%s" ContentType="%s"/>' % o for o in overrides)))


def core_xml(title):
    return (XML_DECL +
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title>%s</dc:title><dc:creator>paper-to-deck</dc:creator>'
            '<cp:lastModifiedBy>paper-to-deck</cp:lastModifiedBy><cp:revision>1</cp:revision>'
            '<dcterms:created xsi:type="dcterms:W3CDTF">2026-01-01T00:00:00Z</dcterms:created>'
            '<dcterms:modified xsi:type="dcterms:W3CDTF">2026-01-01T00:00:00Z</dcterms:modified>'
            '</cp:coreProperties>' % esc(title))


def app_xml(title):
    return (XML_DECL +
            '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
            'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            '<Application>paper-to-deck (stdlib)</Application><PresentationFormat>Widescreen</PresentationFormat>'
            '<Slides>0</Slides><Notes>0</Notes><HiddenSlides>0</HiddenSlides><MMClips>0</MMClips>'
            '<ScaleCrop>false</ScaleCrop><Company></Company><LinksUpToDate>false</LinksUpToDate>'
            '<SharedDoc>false</SharedDoc><HyperlinksChanged>false</HyperlinksChanged>'
            '<AppVersion>16.0000</AppVersion><TitlesOfParts><vt:vector size="%d" baseType="lpstr">'
            '<vt:lpstr>%s</vt:lpstr></vt:vector></TitlesOfParts></Properties>'
            % (1, esc(title)))


def build_parts(title):
    """Return an ordered list of (part_name, bytes) for the blank package."""
    pres_props = XML_DECL + '<p:presentationPr xmlns:a="%s" xmlns:r="%s" xmlns:p="%s"/>' % (A_NS, R_NS, P_NS)
    view_props = (XML_DECL + '<p:viewPr xmlns:a="%s" xmlns:r="%s" xmlns:p="%s">'
                  '<p:normalViewPr><p:restoredLeft sz="15620"/><p:restoredTop sz="94660"/></p:normalViewPr>'
                  '<p:slideViewPr><p:cSldViewPr><p:cViewPr varScale="1"><p:scale><a:sx n="100" d="100"/>'
                  '<a:sy n="100" d="100"/></p:scale><p:origin x="0" y="0"/></p:cViewPr><p:guideLst/>'
                  '</p:cSldViewPr></p:slideViewPr><p:notesTextViewPr><p:cViewPr><p:scale><a:sx n="100" d="100"/>'
                  '<a:sy n="100" d="100"/></p:scale><p:origin x="0" y="0"/></p:cViewPr></p:notesTextViewPr>'
                  '<p:gridSpacing cx="72008" cy="72008"/></p:viewPr>' % (A_NS, R_NS, P_NS))
    table_styles = (XML_DECL + '<a:tblStyleLst xmlns:a="%s" def="{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"/>' % A_NS)
    parts = [
        ("[Content_Types].xml", content_types().encode("utf-8")),
        ("_rels/.rels", rels([
            ("rId1", RT + "officeDocument", "ppt/presentation.xml"),
            ("rId2", "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties",
             "docProps/core.xml"),
            ("rId3", RT + "extended-properties", "docProps/app.xml"),
        ]).encode("utf-8")),
        ("docProps/core.xml", core_xml(title).encode("utf-8")),
        ("docProps/app.xml", app_xml(title).encode("utf-8")),
        ("ppt/presentation.xml", presentation_xml().encode("utf-8")),
        ("ppt/_rels/presentation.xml.rels", rels([
            ("rId1", RT + "slideMaster", "slideMasters/slideMaster1.xml"),
            ("rId2", RT + "theme", "theme/theme1.xml"),
            ("rId3", RT + "presProps", "presProps.xml"),
            ("rId4", RT + "viewProps", "viewProps.xml"),
            ("rId5", RT + "tableStyles", "tableStyles.xml"),
        ]).encode("utf-8")),
        ("ppt/presProps.xml", pres_props.encode("utf-8")),
        ("ppt/viewProps.xml", view_props.encode("utf-8")),
        ("ppt/tableStyles.xml", table_styles.encode("utf-8")),
        ("ppt/theme/theme1.xml", theme_xml().encode("utf-8")),
        ("ppt/slideMasters/slideMaster1.xml", master_xml().encode("utf-8")),
        ("ppt/slideMasters/_rels/slideMaster1.xml.rels", rels([
            ("rId1", RT + "slideLayout", "../slideLayouts/slideLayout1.xml"),
            ("rId2", RT + "slideLayout", "../slideLayouts/slideLayout2.xml"),
            ("rId3", RT + "slideLayout", "../slideLayouts/slideLayout3.xml"),
            ("rId4", RT + "theme", "../theme/theme1.xml"),
        ]).encode("utf-8")),
    ]
    for i, xml in enumerate((layout_title(), layout_content(), layout_two()), 1):
        parts.append(("ppt/slideLayouts/slideLayout%d.xml" % i, xml.encode("utf-8")))
        parts.append(("ppt/slideLayouts/_rels/slideLayout%d.xml.rels" % i,
                      rels([("rId1", RT + "slideMaster", "../slideMasters/slideMaster1.xml")]).encode("utf-8")))
    return parts


def write_pptx(path, parts):
    """Write the parts as a deterministic OPC zip."""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts:
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)


def make_blank(out, title="学术汇报模板"):
    """Generate the blank deck; returns a small report dict (never raises for IO)."""
    parts = build_parts(title)
    write_pptx(out, parts)
    return {"ok": True, "command": "make_blank", "version": VERSION, "out": os.path.abspath(out),
            "parts": len(parts), "slides": 0, "masters": 1, "layouts": ["Title Slide", "Title and Content", "Two Content"],
            "slide_size": {"cx": EMU_W, "cy": EMU_H, "width_in": round(EMU_W / 914400.0, 4),
                           "height_in": round(EMU_H / 914400.0, 4), "ratio": round(EMU_W / float(EMU_H), 4)},
            "theme": {"major_ea": FONT_EA, "minor_ea": FONT_EA},
            "footer_placeholder": True, "slide_number_placeholder": True}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    args, i = {}, 0
    while i < len(argv):
        a = argv[i]
        if a in ("--out", "-o") and i + 1 < len(argv): args["out"] = argv[i + 1]; i += 2
        elif a == "--json" and i + 1 < len(argv): args["json"] = argv[i + 1]; i += 2
        elif a == "--title" and i + 1 < len(argv): args["title"] = argv[i + 1]; i += 2
        elif a in ("--help", "-h"): args["help"] = True; i += 1
        else: i += 1
    if args.get("help"):
        print("make_blank.py --out blank.pptx [--json report.json] [--title text]")
        return 0
    if not args.get("out"):
        print(json.dumps({"ok": False, "command": "make_blank", "error": "out_required"}, ensure_ascii=False))
        return 0
    try:
        report = make_blank(args["out"], args.get("title") or "学术汇报模板")
    except Exception as e:  # never break the caller's chain
        report = {"ok": False, "command": "make_blank", "error": type(e).__name__, "message": str(e),
                  "out": os.path.abspath(args["out"])}
    if args.get("json"):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(args["json"])) or ".", exist_ok=True)
            with open(args["json"], "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
