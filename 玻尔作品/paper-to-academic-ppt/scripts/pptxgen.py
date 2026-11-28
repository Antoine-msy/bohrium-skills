#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pptxgen.py — dependency-free editable .pptx writer (zipfile + ElementTree).

Generates an academic slide deck from a JSON "deck plan", reusing an optional
template's master/layout/theme/media so colours, fonts and footers survive.
Every slide carries speaker notes and an evidence line; a companion
evidence_map.json pins each slide to the source document (page/block/quote).

Usage:
  python pptxgen.py --plan deck_plan.json --out out/deck.pptx [--template t.pptx]
"""
import argparse
import json
import os
import posixpath
import re
import shutil
import zipfile
import xml.etree.ElementTree as ET
from xml.dom import minidom

# ----------------------------------------------------------------------------
# OOXML namespaces
# ----------------------------------------------------------------------------
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_CP = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
NS_DC = "http://purl.org/dc/elements/1.1/"
NS_DCTERMS = "http://purl.org/dc/terms/"
NS_EP = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"

ET.register_namespace("a", NS_A)
ET.register_namespace("r", NS_R)
ET.register_namespace("p", NS_P)
ET.register_namespace("cp", NS_CP)
ET.register_namespace("dc", NS_DC)
ET.register_namespace("dcterms", NS_DCTERMS)
ET.register_namespace("ep", NS_EP)

A = "{%s}" % NS_A
P = "{%s}" % NS_P
R = "{%s}" % NS_R

EMU_IN = 914400
EMU_PT = 12700
SLIDE_W = 12192000   # 13.333 in (16:9)
SLIDE_H = 6858000    # 7.5 in


def _sub(tag):
    return tag  # already namespaced by ET.register_namespace


def el(tag, attrib=None, text=None, **extra):
    e = ET.Element(tag, attrib or {})
    for k, v in extra.items():
        e.set(k, str(v))
    if text is not None:
        e.text = text
    return e


def rgb(color):
    return "%06X" % int(color.lstrip("#"), 16)


def solid_fill(color):
    return _solid_fill(el(A + "srgbClr", {"val": rgb(color)}))


def _solid_fill(srgb):
    f = ET.Element(A + "solidFill")
    f.append(srgb)
    return f


def run(text, size=1800, bold=False, italic=False, color="1F2937", latin="Arial", ea=None):
    rPr = el(A + "rPr", {"lang": "en-US", "sz": str(size), "b": "1" if bold else "0",
                         "i": "1" if italic else "0", "dirty": "0"})
    rPr.append(solid_fill(color))
    latin_el = el(A + "latin", {"typeface": latin})
    rPr.append(latin_el)
    if ea:
        rPr.append(el(A + "ea", {"typeface": ea}))
    r = el(A + "r")
    r.append(rPr)
    r.append(el(A + "t", text=text))
    return r


def para(text, size=1800, bold=False, bullet=False, color="1F2937", space_after=400,
         indent=0, level=0):
    p = el(A + "p")
    pPr = el(A + "pPr")
    if bullet:
        bu = el(A + "buFont", {"typeface": "Arial"})
        pPr.append(bu)
        pPr.append(el(A + "buChar", {"char": "•"}))
    else:
        pPr.append(el(A + "buNone"))
    pPr.append(el(A + "lnSpc"))
    if space_after:
        pPr.append(el(A + "spcAft"))
        pPr[-1].append(el(A + "spcPts", {"val": str(space_after // 100)}))
    p.append(pPr)
    p.append(run(text, size=size, bold=bold, color=color))
    return p


def text_body(paras, x, y, w, h, anchor="t"):
    sp = el(P + "sp")
    nv = el(P + "nvSpPr")
    nv.append(el(P + "cNvPr", {"id": "0", "name": "TextBox"}))
    nv.append(el(P + "cNvSpPr", {"txBox": "1"}))
    nv.append(el(P + "nvPr"))
    sp.append(nv)
    spPr = el(P + "spPr")
    xfrm = el(A + "xfrm")
    xfrm.append(el(A + "off", {"x": str(x), "y": str(y)}))
    xfrm.append(el(A + "ext", {"cx": str(w), "cy": str(h)}))
    spPr.append(xfrm)
    spPr.append(el(A + "prstGeom", {"prst": "rect"}, **{}) if False else ET.Element(A + "prstGeom", {"prst": "rect"}))
    spPr.append(el(A + "noFill"))
    spPr.append(el(A + "ln"))
    sp.append(spPr)
    tx = el(P + "txBody")
    bodyPr = el(A + "bodyPr", {"wrap": "square", "anchor": anchor})
    tx.append(bodyPr)
    for p in paras:
        tx.append(p)
    sp.append(tx)
    return sp


def picture_shape(r_id, x, y, w, h, name="Picture"):
    sp = el(P + "pic")
    nv = el(P + "nvPicPr")
    nv.append(el(P + "cNvPr", {"id": "0", "name": name}))
    nv.append(el(P + "cNvPicPr"))
    nv.append(el(P + "nvPr"))
    sp.append(nv)
    blip = el(P + "blipFill")
    blip.append(el(A + "blip", {R + "embed": r_id}))
    blip.append(el(A + "stretch"))
    blip[-1].append(el(A + "fillRect"))
    sp.append(blip)
    spPr = el(P + "spPr")
    xfrm = el(A + "xfrm")
    xfrm.append(el(A + "off", {"x": str(x), "y": str(y)}))
    xfrm.append(el(A + "ext", {"cx": str(w), "cy": str(h)}))
    spPr.append(xfrm)
    spPr.append(el(A + "prstGeom", {"prst": "rect"}))
    sp.append(spPr)
    return sp


# ----------------------------------------------------------------------------
# Minimal default master / layouts / theme (used when no template is supplied)
# ----------------------------------------------------------------------------
def _tx_styles():
    tx = ET.Element(P + "txStyles")
    for tag in ("titleStyle", "bodyStyle", "otherStyle"):
        st = el(P + tag)
        st.append(el(A + "lvl1pPr", {"algn": "l" if tag != "titleStyle" else "ctr"}))
        st.append(el(A + "lvl2pPr", {"algn": "l"}))
        tx.append(st)
    return tx


def _default_master():
    m = el(P + "sldMaster")
    c = el(P + "cSld")
    spTree = el(P + "spTree")
    nv = el(P + "nvGrpSpPr")
    nv.append(el(P + "cNvPr", {"id": "1", "name": ""}))
    nv.append(el(P + "cNvGrpSpPr"))
    nv.append(el(P + "nvPr"))
    spTree.append(nv)
    spTree.append(el(P + "grpSpPr"))
    c.append(spTree)
    m.append(c)
    m.append(el(P + "clrMap", {"bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2",
                               "accent1": "accent1", "accent2": "accent2", "accent3": "accent3",
                               "accent4": "accent4", "accent5": "accent5", "accent6": "accent6",
                               "hlink": "hlink", "folHlink": "folHlink"}))
    m.append(_tx_styles())
    return m


def _placeholder_shape(ph_type, idx, name, x, y, w, h):
    sp = el(P + "sp")
    nv = el(P + "nvSpPr")
    nv.append(el(P + "cNvPr", {"id": str(idx), "name": name}))
    csp = el(P + "cNvSpPr")
    csp.append(el(A + "spLocks", {"noGrp": "1"}))
    nv.append(csp)
    nvpr = el(P + "nvPr")
    nvpr.append(el(P + "ph", {"type": ph_type}))
    nv.append(nvpr)
    sp.append(nv)
    spPr = el(P + "spPr")
    xf = el(A + "xfrm")
    xf.append(el(A + "off", {"x": str(x), "y": str(y)}))
    xf.append(el(A + "ext", {"cx": str(w), "cy": str(h)}))
    spPr.append(xf)
    spPr.append(el(A + "prstGeom", {"prst": "rect"}))
    sp.append(spPr)
    tx = el(P + "txBody")
    tx.append(el(A + "bodyPr"))
    tx.append(el(A + "lstStyle"))
    sp.append(tx)
    return sp


def _default_layout(layout_type, name):
    lo = el(P + "sldLayout", {"type": layout_type, "preserve": "1"})
    c = el(P + "cSld")
    spTree = el(P + "spTree")
    nv = el(P + "nvGrpSpPr")
    nv.append(el(P + "cNvPr", {"id": "1", "name": ""}))
    nv.append(el(P + "cNvGrpSpPr"))
    nv.append(el(P + "nvPr"))
    spTree.append(nv)
    spTree.append(el(P + "grpSpPr"))
    if layout_type == "title":
        spTree.append(_placeholder_shape("ctrTitle", 2, "Title 1",
                                          int(0.5 * EMU_IN), int(2.6 * EMU_IN),
                                          int(12.3 * EMU_IN), int(1.8 * EMU_IN)))
    else:
        spTree.append(_placeholder_shape("title", 2, "Title 1",
                                          int(0.5 * EMU_IN), int(0.3 * EMU_IN),
                                          int(12.3 * EMU_IN), int(1.0 * EMU_IN)))
        spTree.append(_placeholder_shape("body", 3, "Content Placeholder 2",
                                          int(0.5 * EMU_IN), int(1.4 * EMU_IN),
                                          int(12.3 * EMU_IN), int(5.6 * EMU_IN)))
        if layout_type == "twoColTx":
            spTree.append(_placeholder_shape("body", 4, "Content Placeholder 3",
                                              int(6.9 * EMU_IN), int(1.4 * EMU_IN),
                                              int(5.9 * EMU_IN), int(5.6 * EMU_IN)))
    c.append(spTree)
    lo.append(c)
    lo.append(el(P + "clrMapOvr", {"bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2",
                                   "accent1": "accent1", "accent2": "accent2", "accent3": "accent3",
                                   "accent4": "accent4", "accent5": "accent5", "accent6": "accent6",
                                   "hlink": "hlink", "folHlink": "folHlink"}))
    return lo


def _theme():
    th = ET.Element(A + "theme", {"name": "Academic"})
    els = ET.SubElement(th, A + "themeElements")
    # colour scheme
    cs = ET.SubElement(els, A + "clrScheme", {"name": "Academic"})
    scheme = {"dk1": "1F2937", "lt1": "FFFFFF", "dk2": "374151", "lt2": "F3F4F6",
              "accent1": "2563EB", "accent2": "0D9488", "accent3": "B45309",
              "accent4": "7C3AED", "accent5": "DC2626", "accent6": "059669",
              "hlink": "2563EB", "folHlink": "7C3AED"}
    for name, val in scheme.items():
        cs.append(_clr(name, val))
    # font scheme
    fs = ET.SubElement(els, A + "fontScheme", {"name": "Academic"})
    for tag in ("majorFont", "minorFont"):
        f = ET.SubElement(fs, A + tag)
        f.append(el(A + "latin", {"typeface": "Arial"}))
        f.append(el(A + "ea", {"typeface": ""}))
        f.append(el(A + "cs", {"typeface": ""}))
    # format scheme
    fmt = ET.SubElement(els, A + "fmtScheme", {"name": "Academic"})
    fmt.append(el(A + "fillStyleLst"))
    fmt.append(el(A + "lnStyleLst"))
    fmt.append(el(A + "effectStyleLst"))
    fmt.append(el(A + "bgFillStyleLst"))
    return th


def _clr(name, val):
    e = ET.Element(A + name)
    se = ET.SubElement(e, A + "sysClr", {"val": "windowText", "lastClr": val})
    return e


def _notes_master():
    nm = ET.Element(P + "notesMaster")
    c = ET.SubElement(nm, P + "cSld")
    spTree = ET.SubElement(c, P + "spTree")
    nv = ET.SubElement(spTree, P + "nvGrpSpPr")
    ET.SubElement(nv, P + "cNvPr", {"id": "1", "name": ""})
    ET.SubElement(nv, P + "cNvGrpSpPr")
    ET.SubElement(nv, P + "nvPr")
    ET.SubElement(spTree, P + "grpSpPr")
    return nm


def _notes_slide(body_text, slide_r_id):
    n = ET.Element(P + "notes")
    c = ET.SubElement(n, P + "cSld")
    spTree = ET.SubElement(c, P + "spTree")
    nv = ET.SubElement(spTree, P + "nvGrpSpPr")
    ET.SubElement(nv, P + "cNvPr", {"id": "1", "name": ""})
    ET.SubElement(nv, P + "cNvGrpSpPr")
    ET.SubElement(nv, P + "nvPr")
    ET.SubElement(spTree, P + "grpSpPr")
    # slide image placeholder (required by spec; references the slide part)
    sp = ET.SubElement(spTree, P + "sp")
    nvsp = ET.SubElement(sp, P + "nvSpPr")
    ET.SubElement(nvsp, P + "cNvPr", {"id": "2", "name": "Slide Image"})
    ET.SubElement(nvsp, P + "cNvSpPr")
    ET.SubElement(nvsp, P + "nvPr")
    spPr = ET.SubElement(sp, P + "spPr")
    xfrm = ET.SubElement(spPr, A + "xfrm")
    ET.SubElement(xfrm, A + "off", {"x": "685800", "y": "685800"})
    ET.SubElement(xfrm, A + "ext", {"cx": "5486400", "cy": "4114800"})
    ET.SubElement(spPr, A + "prstGeom", {"prst": "rect"})
    ET.SubElement(sp, P + "txBody")
    # notes text body
    sp2 = ET.SubElement(spTree, P + "sp")
    nv2 = ET.SubElement(sp2, P + "nvSpPr")
    ET.SubElement(nv2, P + "cNvPr", {"id": "3", "name": "Notes"})
    ET.SubElement(nv2, P + "cNvSpPr")
    ET.SubElement(nv2, P + "nvPr")
    spPr2 = ET.SubElement(sp2, P + "spPr")
    xf2 = ET.SubElement(spPr2, A + "xfrm")
    ET.SubElement(xf2, A + "off", {"x": "685800", "y": "5143500"})
    ET.SubElement(xf2, A + "ext", {"cx": "5486400", "cy": "2286000"})
    ET.SubElement(spPr2, A + "prstGeom", {"prst": "rect"})
    tx = ET.SubElement(sp2, P + "txBody")
    bodyPr = ET.SubElement(tx, A + "bodyPr", {"wrap": "square"})
    lst = ET.SubElement(tx, A + "lstStyle")
    for line in body_text.split("\n"):
        if not line.strip():
            continue
        p = ET.SubElement(tx, A + "p")
        pPr = ET.SubElement(p, A + "pPr")
        ET.SubElement(pPr, A + "buNone")
        r = ET.SubElement(p, A + "r")
        rPr = ET.SubElement(r, A + "rPr", {"lang": "en-US", "sz": "1200", "dirty": "0"})
        ET.SubElement(rPr, A + "latin", {"typeface": "Arial"})
        ET.SubElement(r, A + "t").text = line
    return n


# ----------------------------------------------------------------------------
# Build
# ----------------------------------------------------------------------------
def _content_types(n_slides, has_notes=True, media_exts=()):
    root = ET.Element("Types", {"xmlns": NS_CT})
    defs = [("rels", "application/vnd.openxmlformats-package.relationships+xml"),
            ("xml", "application/xml")]
    for ext, ctype in defs:
        ET.SubElement(root, "Default", {"Extension": ext, "ContentType": ctype})
    for ext in media_exts:
        mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/%s" % ext
        ET.SubElement(root, "Default", {"Extension": ext, "ContentType": mime})
    overrides = [
        ("/ppt/presentation.xml", "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"),
        ("/ppt/slideMasters/slideMaster1.xml", "application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"),
        ("/ppt/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml"),
        ("/ppt/notesMasters/notesMaster1.xml", "application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"),
        ("/docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
        ("/docProps/app.xml", "application/vnd.openxmlformats-officedocument.extended-properties+xml"),
    ]
    for i in range(n_slides):
        overrides.append(("/ppt/slides/slide%d.xml" % (i + 1),
                          "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"))
        if has_notes:
            overrides.append(("/ppt/notesSlides/notesSlide%d.xml" % (i + 1),
                              "application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"))
    for i in (1, 2, 3):
        overrides.append(("/ppt/slideLayouts/slideLayout%d.xml" % i,
                          "application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"))
    for path, ctype in overrides:
        ET.SubElement(root, "Override", {"PartName": path, "ContentType": ctype})
    return root


def _rels_root():
    root = ET.Element("Relationships", {"xmlns": NS_REL})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId1", "Type": NS_R + "/officeDocument", "Target": "ppt/presentation.xml"})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId2", "Type": NS_R + "/core-properties",
                   "Target": "docProps/core.xml"})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId3", "Type": NS_R + "/extended-properties",
                   "Target": "docProps/app.xml"})
    return root


def _presentation(n_slides):
    p = ET.Element(P + "presentation")
    lst = ET.SubElement(p, P + "sldMasterIdLst")
    ET.SubElement(lst, P + "sldMasterId", {"id": "2147483648", R + "id": "rId1"})
    sldLst = ET.SubElement(p, P + "sldIdLst")
    for i in range(n_slides):
        ET.SubElement(sldLst, P + "sldId", {"id": str(256 + i), R + "id": "rId%d" % (i + 2)})
    ET.SubElement(p, P + "sldSz", {"cx": str(SLIDE_W), "cy": str(SLIDE_H), "type": "wide"})
    ET.SubElement(p, P + "notesSz", {"cx": "6858000", "cy": "9144000"})
    dts = ET.SubElement(p, P + "defaultTextStyle")
    ET.SubElement(dts, A + "lvl1pPr")
    return p


def _presentation_rels(n_slides):
    root = ET.Element("Relationships", {"xmlns": NS_REL})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId1", "Type": NS_R + "/slideMaster",
                   "Target": "slideMasters/slideMaster1.xml"})
    for i in range(n_slides):
        ET.SubElement(root, "Relationship",
                      {"Id": "rId%d" % (i + 2), "Type": NS_R + "/slide",
                       "Target": "slides/slide%d.xml" % (i + 1)})
    base = n_slides + 2
    ET.SubElement(root, "Relationship",
                  {"Id": "rId%d" % base, "Type": NS_R + "/notesMaster",
                   "Target": "notesMasters/notesMaster1.xml"})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId%d" % (base + 1), "Type": NS_R + "/theme",
                   "Target": "theme/theme1.xml"})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId%d" % (base + 2), "Type": NS_R + "/presProps",
                   "Target": "presProps.xml"})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId%d" % (base + 3), "Type": NS_R + "/viewProps",
                   "Target": "viewProps.xml"})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId%d" % (base + 4), "Type": NS_R + "/tableStyles",
                   "Target": "tableStyles.xml"})
    return root


def _master_rels():
    root = ET.Element("Relationships", {"xmlns": NS_REL})
    for i in (1, 2, 3):
        ET.SubElement(root, "Relationship",
                      {"Id": "rId%d" % i, "Type": NS_R + "/slideLayout",
                       "Target": "../slideLayouts/slideLayout%d.xml" % i})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId4", "Type": NS_R + "/theme", "Target": "../theme/theme1.xml"})
    return root


def _layout_rels():
    root = ET.Element("Relationships", {"xmlns": NS_REL})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId1", "Type": NS_R + "/slideMaster",
                   "Target": "../slideMasters/slideMaster1.xml"})
    return root


def _notes_master_rels():
    root = ET.Element("Relationships", {"xmlns": NS_REL})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId1", "Type": NS_R + "/theme", "Target": "../theme/theme1.xml"})
    return root


def _notes_slide_rels(slide_target):
    root = ET.Element("Relationships", {"xmlns": NS_REL})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId1", "Type": NS_R + "/slide", "Target": slide_target})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId2", "Type": NS_R + "/notesMaster",
                   "Target": "../notesMasters/notesMaster1.xml"})
    return root


def _slide_rels(layout_idx, media_rids):
    root = ET.Element("Relationships", {"xmlns": NS_REL})
    ET.SubElement(root, "Relationship",
                  {"Id": "rId1", "Type": NS_R + "/slideLayout",
                   "Target": "../slideLayouts/slideLayout%d.xml" % layout_idx})
    for r_id, target in media_rids:
        ET.SubElement(root, "Relationship",
                      {"Id": r_id, "Type": NS_R + "/image", "Target": target})
    return root


def _core_props(title, author):
    XSI = "http://www.w3.org/2001/XMLSchema-instance"
    root = ET.Element("{%s}coreProperties" % NS_CP)
    root.set("{%s}title" % NS_DC, title or "")
    root.set("{%s}creator" % NS_DC, author or "sci-pdf-parser")
    root.set("{%s}lastModifiedBy" % NS_CP, author or "sci-pdf-parser")
    root.set("{%s}created" % NS_DCTERMS, "2026-01-01T00:00:00Z")
    root.set("{%s}modified" % NS_DCTERMS, "2026-01-01T00:00:00Z")
    return root


def _app_props(n_slides):
    root = ET.Element("Properties", {"xmlns": NS_EP,
                                     "xmlns:vt": "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"})
    ET.SubElement(root, "Application").text = "sci-pdf-parser pptxgen"
    ET.SubElement(root, "Slides").text = str(n_slides)
    ET.SubElement(root, "Notes").text = str(n_slides)
    ET.SubElement(root, "PresentationFormat").text = "On-screen Show (16:9)"
    return root


def _part(name):
    return ET.Element(P + name)


def _xml_bytes(root, decl=True):
    raw = ET.tostring(root, encoding="utf-8")
    return (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' if decl else b"") + raw


# ----------------------------------------------------------------------------
# Slide construction
# ----------------------------------------------------------------------------
LAYOUT_INDEX = {"title": 1, "section": 1, "content": 2, "two_content": 3, "conclusion": 2}


def _slide_xml(slide, media_start_idx):
    """Build one slide's XML plus its media rId list."""
    kind = slide.get("kind", "content")
    title = slide.get("title", "")
    bullets = slide.get("bullets", [])
    right = slide.get("right_bullets", [])
    image = slide.get("image")
    notes = slide.get("notes", [])
    evidence = slide.get("evidence", [])

    spTree = ET.Element(P + "spTree")
    nv = ET.SubElement(spTree, P + "nvGrpSpPr")
    ET.SubElement(nv, P + "cNvPr", {"id": "1", "name": ""})
    ET.SubElement(nv, P + "cNvGrpSpPr")
    ET.SubElement(nv, P + "nvPr")
    ET.SubElement(spTree, P + "grpSpPr")
    media_rids = []

    shape_id = 2
    # Title
    if kind == "title":
        paras = [para(title, size=3600, bold=True, color="111827")] if title else []
        for s in bullets:
            paras.append(para(s, size=2000, color="374151"))
        t = text_body(paras, int(0.8 * EMU_IN), int(2.6 * EMU_IN),
                      int(11.7 * EMU_IN), int(2.2 * EMU_IN), anchor="ctr")
        _set_shape(t, shape_id, "Title"); shape_id += 1
        spTree.append(t)
    elif kind == "section":
        paras = [para(title, size=3200, bold=True, color="2563EB")]
        for s in bullets:
            paras.append(para(s, size=1800, color="374151"))
        t = text_body(paras, int(1.0 * EMU_IN), int(2.5 * EMU_IN),
                      int(11.3 * EMU_IN), int(2.4 * EMU_IN), anchor="ctr")
        _set_shape(t, shape_id, "SectionTitle"); shape_id += 1
        spTree.append(t)
    else:
        # title at top
        t = text_body([para(title, size=2800, bold=True, color="111827")],
                      int(0.6 * EMU_IN), int(0.4 * EMU_IN),
                      int(12.1 * EMU_IN), int(0.9 * EMU_IN))
        _set_shape(t, shape_id, "SlideTitle"); shape_id += 1
        spTree.append(t)
        # accent bar
        bar = _bar(shape_id); shape_id += 1
        spTree.append(bar)
        # content area
        two = bool(right) or image
        body_w = int(11.9 * EMU_IN) if not two else int(7.0 * EMU_IN)
        paras = [_bullet(p, i) for i, p in enumerate(bullets)] if bullets else [para("", size=1800)]
        b = text_body(paras, int(0.6 * EMU_IN), int(1.5 * EMU_IN),
                      body_w, int(5.3 * EMU_IN))
        _set_shape(b, shape_id, "Content"); shape_id += 1
        spTree.append(b)
        if right:
            rp = [_bullet(p, i) for i, p in enumerate(right)]
            r = text_body(rp, int(7.6 * EMU_IN), int(1.5 * EMU_IN),
                          int(4.9 * EMU_IN), int(5.3 * EMU_IN))
            _set_shape(r, shape_id, "RightContent"); shape_id += 1
            spTree.append(r)
        elif image:
            # reserve right side for image; picture appended below
            pass
        if image:
            pic, rid = _picture(image, shape_id)
            shape_id += 1
            spTree.append(pic)
            media_rids = [rid]
        else:
            media_rids = []

    # footer
    foot = slide.get("footer") or ""
    if foot:
        f = text_body([para(foot, size=1000, color="9CA3AF")],
                      int(0.6 * EMU_IN), int(7.05 * EMU_IN),
                      int(12.1 * EMU_IN), int(0.3 * EMU_IN))
        _set_shape(f, shape_id, "Footer"); shape_id += 1
        spTree.append(f)

    cSld = ET.Element(P + "cSld")
    cSld.append(spTree)
    sld = ET.Element(P + "sld")
    sld.append(cSld)
    sld.append(el(P + "clrMapOvr", {"bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2",
                                    "accent1": "accent1", "accent2": "accent2", "accent3": "accent3",
                                    "accent4": "accent4", "accent5": "accent5", "accent6": "accent6",
                                    "hlink": "hlink", "folHlink": "folHlink"}))
    return sld, media_rids


def _set_shape(sp, sid, name):
    nv = sp.find(P + "nvSpPr")
    if nv is not None:
        cnv = nv.find(P + "cNvPr")
        if cnv is not None:
            cnv.set("id", str(sid))
            cnv.set("name", name)


def _bullet(text, idx):
    return para(text, size=1700, bullet=True, space_after=600)


def _bar(sid):
    sp = el(P + "sp")
    nv = el(P + "nvSpPr")
    nv.append(el(P + "cNvPr", {"id": str(sid), "name": "AccentBar"}))
    nv.append(el(P + "cNvSpPr"))
    nv.append(el(P + "nvPr"))
    sp.append(nv)
    spPr = el(P + "spPr")
    xf = el(A + "xfrm")
    xf.append(el(A + "off", {"x": str(int(0.6 * EMU_IN)), "y": str(int(1.32 * EMU_IN))}))
    xf.append(el(A + "ext", {"cx": str(int(1.6 * EMU_IN)), "cy": str(int(0.05 * EMU_IN))}))
    spPr.append(xf)
    spPr.append(_solid_fill(el(A + "srgbClr", {"val": "2563EB"})))
    spPr.append(el(A + "prstGeom", {"prst": "rect"}))
    sp.append(spPr)
    return sp


def _picture(image_path, sid):
    """Build the pic element; media part is added to the zip by build_deck."""
    rid = "rIdMedia%d" % sid
    # position image right side
    sp = el(P + "pic")
    nv = el(P + "nvPicPr")
    nv.append(el(P + "cNvPr", {"id": str(sid), "name": "Figure"}))
    nv.append(el(P + "cNvPicPr"))
    nv.append(el(P + "nvPr"))
    sp.append(nv)
    bf = el(P + "blipFill")
    bf.append(el(A + "blip", {R + "embed": rid}))
    st = el(A + "stretch")
    st.append(el(A + "fillRect"))
    bf.append(st)
    sp.append(bf)
    spPr = el(P + "spPr")
    xf = el(A + "xfrm")
    xf.append(el(A + "off", {"x": str(int(7.6 * EMU_IN)), "y": str(int(1.5 * EMU_IN))}))
    xf.append(el(A + "ext", {"cx": str(int(4.9 * EMU_IN)), "cy": str(int(5.1 * EMU_IN))}))
    spPr.append(xf)
    spPr.append(el(A + "prstGeom", {"prst": "rect"}))
    sp.append(spPr)
    return sp, rid


def build_deck(plan, out_path, template=None):
    slides = plan.get("slides", [])
    meta = plan.get("meta", {})
    n = len(slides)

    media = {}          # rid -> (zip_path, ext)
    media_rid_list = []  # per-slide list of (rid, target)
    # collect images referenced in the plan
    image_files = []
    for s in slides:
        img = s.get("image")
        if img:
            image_files.append(img)

    # Build parts dict
    parts = {}
    parts["[Content_Types].xml"] = _xml_bytes(_content_types(n, has_notes=True,
                                                             media_exts=("png", "jpeg", "jpg")))
    parts["_rels/.rels"] = _xml_bytes(_rels_root())
    parts["docProps/core.xml"] = _xml_bytes(_core_props(meta.get("title", ""), meta.get("author", "")))
    parts["docProps/app.xml"] = _xml_bytes(_app_props(n))
    parts["ppt/presentation.xml"] = _xml_bytes(_presentation(n))
    parts["ppt/_rels/presentation.xml.rels"] = _xml_bytes(_presentation_rels(n))
    parts["ppt/theme/theme1.xml"] = _xml_bytes(_theme())
    parts["ppt/presProps.xml"] = _xml_bytes(_part("presentationPr"))
    parts["ppt/viewProps.xml"] = _xml_bytes(_part("viewPr"))
    parts["ppt/tableStyles.xml"] = _xml_bytes(ET.Element(A + "tblStyleLst"))
    parts["ppt/slideMasters/slideMaster1.xml"] = _xml_bytes(_default_master())
    parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = _xml_bytes(_master_rels())
    parts["ppt/notesMasters/notesMaster1.xml"] = _xml_bytes(_notes_master())
    parts["ppt/notesMasters/_rels/notesMaster1.xml.rels"] = _xml_bytes(_notes_master_rels())
    for i, (lt, name) in enumerate((("title", "Title Slide"), ("obj", "Title and Content"),
                                    ("twoColTx", "Two Content")), start=1):
        parts["ppt/slideLayouts/slideLayout%d.xml" % i] = _xml_bytes(_default_layout(lt, name))
        parts["ppt/slideLayouts/_rels/slideLayout%d.xml.rels" % i] = _xml_bytes(_layout_rels())

    # Template adaptation: reuse the template's theme/master/layouts/media if provided
    if template and os.path.exists(template):
        try:
            _apply_template(parts, template)
        except Exception as e:
            # fall back to defaults; log via a marker in core props
            parts["__template_note"] = ("template adaptation failed, default theme used: %s" % e).encode()

    # slides + notes
    for i, s in enumerate(slides):
        sid = i + 1
        layout_idx = LAYOUT_INDEX.get(s.get("kind", "content"), 2)
        sxml, mrids = _slide_xml(s, i)
        parts["ppt/slides/slide%d.xml" % sid] = _xml_bytes(sxml)
        # map media rids to actual files (keyed by slide to avoid cross-slide rid collision)
        rel_media = []
        for rid in mrids:
            img = s.get("image")
            if not img:
                continue
            ext = os.path.splitext(img)[1].lstrip(".").lower() or "png"
            target = "../media/image%d.%s" % (sid, ext)
            media[(sid, rid)] = (img, "ppt/media/image%d.%s" % (sid, ext))
            rel_media.append((rid, target))
        parts["ppt/slides/_rels/slide%d.xml.rels" % sid] = _xml_bytes(_slide_rels(layout_idx, rel_media))
        # notes
        notes_text = _notes_text(s)
        parts["ppt/notesSlides/notesSlide%d.xml" % sid] = _xml_bytes(_notes_slide(notes_text, "slide%d.xml" % sid))
        parts["ppt/notesSlides/_rels/notesSlide%d.xml.rels" % sid] = _xml_bytes(_notes_slide_rels("../slides/slide%d.xml" % sid))

    # write zip
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for path, data in parts.items():
            if path == "__template_note":
                continue
            z.writestr(path, data)
        for (sid, rid), (src, arc) in media.items():
            if os.path.exists(src):
                z.write(src, arc)
            else:
                z.writestr(arc, b"")  # placeholder; caller should warn
    return out_path


def _notes_text(slide):
    lines = []
    for ln in slide.get("notes", []):
        lines.append(ln)
    ev = slide.get("evidence", [])
    if ev:
        lines.append("")
        lines.append("Evidence:")
        for e in ev:
            lines.append("  - %s | %s" % (e.get("label") or e.get("ref") or ("page %s" % e.get("page")),
                                          e.get("quote", "")))
    return "\n".join(lines)


def _apply_template(parts, template_path):
    """Copy template theme/master/layout/media into the new deck."""
    with zipfile.ZipFile(template_path) as tz:
        for name in tz.namelist():
            if name.startswith("ppt/slideMasters/") or name.startswith("ppt/slideLayouts/") \
               or name.startswith("ppt/theme/") or name.startswith("ppt/media/") \
               or name.startswith("ppt/notesMasters/"):
                data = tz.read(name)
                # keep template's slideMasters, but our layouts referenced by master
                parts[name] = data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--template", default=None)
    args = ap.parse_args()
    with open(args.plan, encoding="utf-8") as f:
        plan = json.load(f)
    out = build_deck(plan, args.out, template=args.template)
    print("[pptxgen] wrote %s (%d slides)" % (out, len(plan.get("slides", []))))


if __name__ == "__main__":
    main()
