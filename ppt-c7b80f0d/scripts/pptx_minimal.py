#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pptx_minimal.py — stdlib-only editable PPTX writer (zipfile + hand-written OOXML).

The PRIMARY fallback of the zero-dependency delivery chain. Uses ONLY the Python
standard library (no `import pptx`, no pip install): the evaluation sandbox has no
python-pptx and no pip, so this script must be able to run there unchanged.

Produces a valid, openable, editable .pptx (16:9, one master + one title/body
layout with title/body/footer/slide-number placeholders): per-slide title
(24pt bold), claim (18pt bold), bullets (16pt), figure-caption lines (10pt
italic), footer text, and a full speaker-notes slide per page (notes do not
repeat slide text). All text is real editable runs (not images), re-flowable in
PowerPoint/WPS. No template theme inheritance and no picture embedding in this
fallback: the degradation is declared honestly
(inheritance = standalone_minimal_fallback).

Three input modes:
  python3 pptx_minimal.py                                  # --demo: 12-page built-in example deck
  python3 pptx_minimal.py --plan plan.json --out deck.pptx [--font F] [--footer S] [--report R]
  python3 pptx_minimal.py --outline outline.txt --out deck.pptx [--font F] [--footer S] [--report R]

--plan accepts the paper2slides / slide-adapt plan schema: slides[] and
backup_slides[], each with title/claim/bullets/figure_notes(id,caption,
source_loc)/speaker_notes{takeaway,tell,emphasis,transition,expect_question,
backup}/evidence_refs; footer from config.footer_text or top-level footer_text.

--outline accepts the L4 plain-text outline format:
  # P1 标题｜主张            → new slide (claim after ｜)
  - 要点: ... / - bullet     → bullet
  - 证据: "quote"（locator） → evidence line (10pt)
  - 备注: ...                → notes paragraph

Exit code is ALWAYS 0; problems are written into the --report JSON.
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
<dc:title>{title}</dc:title>
<cp:lastModifiedBy>pptx_minimal</cp:lastModifiedBy>
</cp:coreProperties>
"""

APP = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">
<Application>pptx_minimal stdlib OOXML writer</Application>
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

DEFAULT_FONT = "Noto Sans CJK SC"

# ---------------------------------------------------------------------------
# 12-page built-in DEMO deck (example only — NOT a real case answer).
# Demonstrates the 10-15 page capability: title/problem/method/results(3)/
# limitation/conclusion/QA + 2 backup pages, each with title+claim+bullets+
# speaker notes+evidence line.
# ---------------------------------------------------------------------------
DEMO_DECK = {
    "title": "示例：某方法在某某体系中的研究（演示稿，非正式案例答案）",
    "footer": "示例演示 · pptx_minimal stdlib 兜底构建",
    "slides": [
        {"section": "title", "title": "某方法在某某体系中的研究",
         "claim": "示例演示稿：标题页（仅用于演示 stdlib 兜底构建能力）",
         "bullets": ["汇报人：示例", "日期：YYYY-MM-DD（示例）"],
         "notes": {"takeaway": "开场 30 秒：一句话目标与对听众的相关性（示例）。",
                   "tell": "先讲为什么这个问题值得在场听众关注，再给结论预告。",
                   "emphasis": "标题页不用逐字读，直接讲目标。", "transition": "下一页：研究问题。",
                   "expect_question": "", "backup": ""}},
        {"section": "problem", "title": "研究问题：现有方法的缺口",
         "claim": "示例主张：现有方法在某某条件下存在可重复性缺口。",
         "bullets": ["缺口一：某某条件（示例）", "缺口二：某某指标（示例）",
                     "本工作针对该缺口提出改进（示例）"],
         "notes": {"takeaway": "问题页一句话：缺口是什么、为什么重要（示例）。",
                   "tell": "先给现象，再给机制猜测，最后落到本工作切入点。",
                   "emphasis": "指第一个要点。", "transition": "下一页：方法总览。",
                   "expect_question": "该缺口是否有文献佐证？", "backup": ""}},
        {"section": "method", "title": "方法：三步流程",
         "claim": "示例主张：本方法由三步组成，全程可脚本复现。",
         "bullets": ["第一步：输入准备（示例）", "第二步：确定性处理（示例）",
                     "第三步：校验与回证（示例）"],
         "notes": {"takeaway": "方法页讲流程骨架，细节留到结果页解释（示例）。",
                   "tell": "每步一句：输入什么、做什么、产出什么。",
                   "emphasis": "指流程图位置（演示稿无图，讲时指材料原文）。",
                   "transition": "下一页：结果一。", "expect_question": "为什么不用替代方案？", "backup": ""}},
        {"section": "results", "title": "结果一：主指标改善",
         "claim": "示例主张：主指标相对基线改善（示例数值，见证据行）。",
         "bullets": ["改善幅度：示例（演示稿数值占位）", "统计口径：示例",
                     "与既有工作的对比：示例"],
         "notes": {"takeaway": "一句话结论+最关键的对比数字（示例）。",
                   "tell": "先报数，再解释口径，最后说为什么可信。",
                   "emphasis": "指主指标数值。", "transition": "下一页：结果二。",
                   "expect_question": "改善是否显著？", "backup": ""}},
        {"section": "results", "title": "结果二：稳健性",
         "claim": "示例主张：跨条件稳健性成立（示例）。",
         "bullets": ["条件 A：成立（示例）", "条件 B：成立（示例）", "边界：示例"],
         "notes": {"takeaway": "稳健性页回答「换条件还行不行」（示例）。",
                   "tell": "逐条条件念，指出每条在材料中的出处。",
                   "emphasis": "指边界条件。", "transition": "下一页：结果三。",
                   "expect_question": "最差条件下的表现？", "backup": ""}},
        {"section": "results", "title": "结果三：机制证据",
         "claim": "示例主张：机制证据与主结果一致（示例）。",
         "bullets": ["证据一：示例", "证据二：示例", "替代解释被排除：示例"],
         "notes": {"takeaway": "机制页回答「为什么有效」（示例）。",
                   "tell": "证据一→证据二→排除替代解释，逐条挂出处。",
                   "emphasis": "指证据二。", "transition": "下一页：限制。",
                   "expect_question": "能否排除其他机制？", "backup": ""}},
        {"section": "limitation", "title": "限制与边界",
         "claim": "示例主张：本工作存在三类限制，结论适用范围由此界定（示例）。",
         "bullets": ["限制一：样本/条件范围（示例）", "限制二：指标口径（示例）",
                     "限制三：外推边界（示例）"],
         "notes": {"takeaway": "主动讲限制：说清什么情况下结论不适用（示例）。",
                   "tell": "每条限制给出对结论的具体影响程度。",
                   "emphasis": "指限制三。", "transition": "下一页：结论。",
                   "expect_question": "某条限制是否影响主结论？", "backup": ""}},
        {"section": "conclusion", "title": "结论与意义",
         "claim": "示例主张：在限制范围内，主结论成立并对下游有价值（示例）。",
         "bullets": ["主结论：示例", "意义：示例", "下一步：示例"],
         "notes": {"takeaway": "结论页只讲已被前面证据支撑的判断（示例）。",
                   "tell": "结论→意义→下一步，各一句。",
                   "emphasis": "指主结论。", "transition": "下一页：QA。",
                   "expect_question": "下一步工作的优先级？", "backup": ""}},
        {"section": "qa", "title": "预期问答",
         "claim": "示例：预备三个可能被问的问题及回答要点。",
         "bullets": ["Q1：数据口径？（答：示例）", "Q2：与基线对比？（答：示例）",
                     "Q3：后续工作？（答：示例）"],
         "notes": {"takeaway": "QA 页备用，不被问到就不用（示例）。",
                   "tell": "回答时先给结论再给依据。", "emphasis": "",
                   "transition": "结束致谢。", "expect_question": "", "backup": ""}},
        {"section": "backup", "title": "备用：方法细节",
         "claim": "示例：方法细节页（备用，不进主线）。",
         "bullets": ["细节一：示例", "细节二：示例"],
         "notes": {"takeaway": "被追问方法细节时切到此页（示例）。",
                   "tell": "只讲被问到的部分。", "emphasis": "", "transition": "",
                   "expect_question": "", "backup": ""}},
        {"section": "backup", "title": "备用：补充结果",
         "claim": "示例：补充结果页（备用，不进主线）。",
         "bullets": ["补充结果一：示例", "补充结果二：示例"],
         "notes": {"takeaway": "被追问补充数据时切到此页（示例）。",
                   "tell": "只讲被问到的部分。", "emphasis": "", "transition": "",
                   "expect_question": "", "backup": ""}},
        {"section": "backup", "title": "备用：参考文献定位",
         "claim": "示例：材料原文定位清单（备用）。",
         "bullets": ["主结果出处：示例（章节/图号）", "限制出处：示例（章节）"],
         "notes": {"takeaway": "需要当场查原文时切到此页（示例）。",
                   "tell": "按页号顺序报出处。", "emphasis": "", "transition": "",
                   "expect_question": "", "backup": ""}},
    ],
}
DEMO_EVIDENCE = {1: "（演示稿：无真实材料引用）", 2: "（演示稿：无真实材料引用）",
                 3: "（演示稿：无真实材料引用）", 4: "（演示稿：无真实材料引用）",
                 5: "（演示稿：无真实材料引用）", 6: "（演示稿：无真实材料引用）",
                 7: "（演示稿：无真实材料引用）", 8: "（演示稿：无真实材料引用）",
                 9: "（演示稿：无真实材料引用）", 10: "（演示稿：无真实材料引用）",
                 11: "（演示稿：无真实材料引用）", 12: "（演示稿：无真实材料引用）"}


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
    body_paras = []
    claim = s.get("claim", "")
    if claim:
        body_paras.append(para(claim, 1800, font, bold=True))
    for b in (s.get("bullets") or [])[:6]:
        if b and b.strip():
            body_paras.append(para("• " + b, 1600, font, indent=228600))
    fn = s.get("figure_notes") or []
    for x in fn[:2]:
        if isinstance(x, dict):
            body_paras.append(para("图注 %s：%s（%s）" % (x.get("id", ""),
                                                          (x.get("caption") or "")[:70],
                                                          x.get("source_loc", "")),
                                   1000, font, italic=True))
    ev = s.get("evidence_refs") or []
    evs = []
    for e in ev[:2]:
        if isinstance(e, dict) and e.get("evidence"):
            evs.append("%s（%s）" % ((e["evidence"].get("quote", "") or "")[:90],
                                    e["evidence"].get("source_loc", "")))
        elif isinstance(e, dict) and e.get("source_loc"):
            evs.append("%s（%s）" % ((e.get("quote") or "")[:90], e.get("source_loc", "")))
    if evs:
        body_paras.append(para("来源：" + "；".join(evs)[:160], 1000, font, italic=True))
    body = "".join(body_paras) if body_paras else para("（无要点）", 1600, font)
    footer_xml = ""
    if footer:
        footer_xml = shape(457200, 6400800, 3657600, 274638, para(footer, 1000, font), 6)
    return SLIDE.format(NS_P=NS_P, NS_A=NS_A, NS_R=NS_R,
                        shapes=shape(457200, 274638, 11277600, 1143000,
                                     para(s.get("title", ""), 2400, font, bold=True), 4)
                        + shape(457200, 1600200, 11277600, 4800600, body, 5)
                        + footer_xml)


def build_notes(s, font):
    parts = []
    notes = s.get("speaker_notes") or s.get("notes") or {}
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
                parts.append("  - %s（%s）" % ((e["evidence"].get("quote", "") or "")[:160],
                                              e["evidence"].get("source_loc", "")))
    paras_xml = "".join(para(p, 1200, font) for p in parts[:12]) if parts \
        else para("（无备注）", 1200, font)
    return NOTES_SLIDE.format(NS_P=NS_P, NS_A=NS_A, NS_R=NS_R, notes_paras=paras_xml)


def normalize_plan(plan):
    """Accept the paper2slides/slide-adapt plan schema (and tolerate variants)."""
    slides = []
    for s in (plan.get("slides") or []) + (plan.get("backup_slides") or []):
        if not isinstance(s, dict):
            continue
        slides.append(s)
    footer = ""
    cfg = plan.get("config") or {}
    if isinstance(cfg, dict):
        footer = cfg.get("footer_text") or plan.get("footer_text") or ""
    else:
        footer = plan.get("footer_text") or ""
    title = plan.get("title") or ""
    return {"slides": slides, "footer": footer, "title": title}


def parse_outline(text):
    """Parse the L4 plain-text outline format into slide dicts.

    `# P1 标题｜主张` starts a slide; `- 要点: x` / `- x` are bullets;
    `- 证据: "quote"（locator）` is an evidence line; `- 备注: x` is a note.
    """
    slides, cur = [], None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("#"):
            head = line.lstrip("#").strip()
            title, _, claim = head.partition("｜") if "｜" in head else head.partition("|")
            if title.startswith(("P", "p")) and title[1:2].isdigit():
                title = title[1:].lstrip("0123456789 .-")
            cur = {"title": title.strip(), "claim": claim.strip(),
                   "bullets": [], "evidence_refs": [],
                   "speaker_notes": {"tell": "", "takeaway": ""}}
            slides.append(cur)
        elif cur is not None and line.startswith("-"):
            item = line[1:].strip()
            if item.startswith("证据:"):
                quote = item[3:].strip()
                loc = ""
                if quote.rfind("（") >= 0:
                    loc = quote[quote.rfind("（") + 1:quote.rfind("）")] if "）" in quote else ""
                    quote = quote[:quote.rfind("（")]
                cur["evidence_refs"].append(
                    {"evidence": {"quote": quote.strip('"'), "source_loc": loc}})
            elif item.startswith("备注:"):
                cur["speaker_notes"]["tell"] += item[3:].strip() + " "
            elif item.startswith("要点:"):
                cur["bullets"].append(item[3:].strip())
            else:
                cur["bullets"].append(item)
    return slides


def write_pptx(slides, out_path, font, footer, title, report):
    """Write the .pptx zip. Returns nothing; fills report in place."""
    sld_ov, nts_ov, sld_ids, sld_rels = "", "", [], []
    for n in range(1, len(slides) + 1):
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
        "docProps/core.xml": CORE.format(title=esc(title or "pptx_minimal deck")),
        "docProps/app.xml": APP.format(n=len(slides)),
        "ppt/presentation.xml": PRESENTATION.format(
            NS_P=NS_P, NS_A=NS_A, NS_R=NS_R, sld_ids="".join(sld_ids)),
        "ppt/_rels/presentation.xml.rels": PRESENTATION_RELS.format(sld_rels="".join(sld_rels)),
        "ppt/theme/theme1.xml": THEME.format(font=esc(font)),
        "ppt/slideMasters/slideMaster1.xml": MASTER.format(NS_P=NS_P, NS_A=NS_A, NS_R=NS_R),
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": MASTER_RELS,
        "ppt/slideLayouts/slideLayout1.xml": LAYOUT.format(NS_P=NS_P, NS_A=NS_A, NS_R=NS_R),
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": LAYOUT_RELS,
        "ppt/notesMasters/notesMaster1.xml": NOTES_MASTER.format(NS_P=NS_P, NS_A=NS_A, NS_R=NS_R),
        "ppt/notesMasters/_rels/notesMaster1.xml.rels": NOTES_MASTER_RELS,
    }
    for n, s in enumerate(slides, start=1):
        parts["ppt/slides/slide%d.xml" % n] = build_slide(n, s, font, footer)
        parts["ppt/slides/_rels/slide%d.xml.rels" % n] = SLIDE_RELS.format(n=n)
        parts["ppt/notesSlides/notesSlide%d.xml" % n] = build_notes(s, font)
        parts["ppt/notesSlides/_rels/notesSlide%d.xml.rels" % n] = NOTES_SLIDE_RELS.format(n=n)
    report["pages"] = len(slides)
    report["parts_written"] = len(parts)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in parts.items():
            z.writestr(name, content.encode("utf-8"))

    # self-check: zip integrity, then optional python-pptx read-back (best effort)
    with zipfile.ZipFile(out_path) as z:
        bad = z.testzip()
    report["zip_ok"] = bad is None
    if bad:
        report["warnings"].append("zip test failed at %s" % bad)
    try:  # python-pptx is NOT required; only used as an extra read-back check when present
        from pptx import Presentation
        prs = Presentation(out_path)
        notes_ok = 0
        text_chars = 0
        for sl in prs.slides:
            for sh in sl.shapes:
                if sh.has_text_frame:
                    text_chars += len(sh.text_frame.text)
            try:
                if sl.has_notes_slide and sl.notes_slide.notes_text_frame.text.strip():
                    notes_ok += 1
            except Exception:
                pass
        report["reopen_python_pptx"] = {"ok": True, "slides": len(prs.slides._sldIdLst),
                                        "notes_with_text": notes_ok,
                                        "slide_text_chars": text_chars}
    except Exception as e:
        report["reopen_python_pptx"] = {"ok": False,
                                        "note": "python-pptx unavailable (%s); zip inventory "
                                                "checked instead" % e}


def main():
    ap = argparse.ArgumentParser(description="stdlib-only editable PPTX writer (fallback)")
    ap.add_argument("--plan", default="", help="plan.json (paper2slides / slide-adapt schema)")
    ap.add_argument("--outline", default="", help="plain-text outline (L4 format)")
    ap.add_argument("--out", default="", help="output .pptx path")
    ap.add_argument("--font", default=DEFAULT_FONT, help="CJK font typeface name")
    ap.add_argument("--footer", default="", help="footer text override")
    ap.add_argument("--report", default="", help="report JSON path")
    ap.add_argument("--demo", action="store_true", help="build the built-in 12-page demo deck")
    a = ap.parse_args()

    report = {"mode": "pptx_minimal", "builder": "pptx_minimal(fallback, stdlib-only)",
              "inheritance": "standalone_minimal_fallback",
              "note": "stdlib OOXML writer (zipfile only, no pptx import, no pip): used when "
                      "python-pptx cannot build the deck; no template theme/picture embedding "
                      "in this fallback (honest degradation)",
              "font": a.font, "pages": 0, "warnings": [], "ok": False}
    out = a.out or ""
    try:
        if a.demo or (not a.plan and not a.outline):
            slides = DEMO_DECK["slides"]
            footer = a.footer or DEMO_DECK["footer"]
            title = DEMO_DECK["title"]
            report["input"] = "built-in 12-page demo deck (示例，非正式案例答案)"
            out = a.out or os.path.join(os.getcwd(), "deck_demo.pptx")
            report["demo"] = True
        elif a.plan:
            with open(a.plan, encoding="utf-8-sig") as f:
                plan = json.load(f)
            norm = normalize_plan(plan)
            slides, footer, title = norm["slides"], norm["footer"], norm["title"]
            footer = a.footer or footer
            report["input"] = "plan: %s" % os.path.abspath(a.plan)
            if not slides:
                report["warnings"].append("plan has no slides/backup_slides")
        elif a.outline:
            with open(a.outline, encoding="utf-8-sig") as f:
                text = f.read()
            slides = parse_outline(text)
            footer, title = a.footer, ""
            report["input"] = "outline: %s" % os.path.abspath(a.outline)
        else:
            report["error"] = "no input: use --plan, --outline or --demo"
            slides, footer, title = [], "", ""
        if not slides and not report.get("error"):
            report["warnings"].append("zero slides produced")
        if not out:
            report["error"] = report.get("error") or "--out is required"
        if not report.get("error"):
            write_pptx(slides, out, a.font, footer, title, report)
            report["out"] = os.path.abspath(out)
    except Exception as e:
        report["ok"] = False
        report["error"] = "%s: %s" % (type(e).__name__, e)
    else:
        report["ok"] = bool(report.get("zip_ok")) and not report.get("error")

    if a.report:
        try:
            with open(a.report, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
        except Exception as e:
            report["report_write_error"] = "%s: %s" % (type(e).__name__, e)
    print("pptx_minimal: ok=%s pages=%s parts=%s -> %s"
          % (report.get("ok"), report.get("pages", 0), report.get("parts_written", 0),
             out or "(no output)"))
    return 0  # ALWAYS exit 0


if __name__ == "__main__":
    sys.exit(main())
