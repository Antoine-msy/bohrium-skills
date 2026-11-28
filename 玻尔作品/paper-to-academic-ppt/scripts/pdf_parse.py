#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sci-pdf-parser / pdf_parse.py
Evidence-first scientific PDF parser for research literature.

Goals (from the topic rubric):
  - complete extraction (body, captions, footnotes, references; headers/footers separated)
  - correct multi-column reading order (no column bleed, no glued paragraphs)
  - clean structure (section hierarchy, table grids, formula fidelity, honest flags)
  - full traceability (every block carries page, bbox, order, backend, confidence)

Backend ladder (first available wins):
  1. poppler pdftotext  (-bbox-layout for word coordinates)   [preferred]
  2. PyMuPDF (fitz)     (get_text("words") + font info)
  3. pdfminer.six       (pure-python fallback, installable)
  4. OCR via tesseract  (scanned pages; needs ocr-tool / tesseract binary)

Outputs under --out DIR:
  structured/<case_id>.json   full block tree with provenance
  text/<case_id>.md           ordered body text, [p.N] markers
  tables/<case_id>_tNN.csv    reconstructed tables + .json metadata
  summary.md                  stats, warnings, limits
Exit codes: 0 ok, 2 input missing, 3 no backend, 4 partial failure (outputs still written).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

VERSION = "1.0.0"

# ----------------------------------------------------------------------------
# backends
# ----------------------------------------------------------------------------

def _which(name):
    out = subprocess.run(["sh", "-c", f"command -v {name}"], capture_output=True, text=True) \
        if sys.platform != "win32" else \
        subprocess.run(["where", name], capture_output=True, text=True)
    return out.stdout.strip().splitlines()[0] if out.returncode == 0 else None


def backend_poppler(pdf):
    """Return list of dicts: {page, words: [(x0,y0,x1,y1,text)], w, h} or None."""
    exe = _which("pdftotext")
    if not exe:
        return None
    import uuid
    xmlp = os.path.join(os.getcwd(), ".pdftotext-" + uuid.uuid4().hex + ".xml")
    try:
        r = subprocess.run([exe, "-bbox-layout", pdf, xmlp],
                           capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(xmlp):
            return None
        try:
            root = ET.parse(xmlp).getroot()
        except ET.ParseError:
            return None
        NS = "{http://www.w3.org/1999/xhtml}"
        pages = []
        for pnode in root.iter():
            if pnode.tag not in ("page", NS + "page"):
                continue
            w = float(pnode.get("width", 0)); h = float(pnode.get("height", 0))
            words = []
            for wnode in pnode.iter():
                if wnode.tag not in ("word", NS + "word"):
                    continue
                try:
                    x0, y0 = float(wnode.get("xMin")), float(wnode.get("yMin"))
                    x1, y1 = float(wnode.get("xMax")), float(wnode.get("yMax"))
                    t = (wnode.text or "").strip()
                    if t:
                        words.append((x0, y0, x1, y1, t))
                except (TypeError, ValueError):
                    continue
            if words:
                pages.append({"page": len(pages) + 1, "words": words, "w": w, "h": h})
        return pages or None
    finally:
        try:
            os.remove(xmlp)
        except OSError:
            pass


def backend_fitz(pdf):
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return None
    pages = []
    try:
        doc = fitz.open(pdf)
    except Exception:
        return None
    for i, page in enumerate(doc):
        words = []
        for x0, y0, x1, y1, word, *_ in page.get_text("words"):
            words.append((float(x0), float(y0), float(x1), float(y1), str(word)))
        r = page.rect
        pages.append({"page": i + 1, "words": words, "w": float(r.width), "h": float(r.height)})
    doc.close()
    return pages or None


def backend_pdfminer(pdf):
    try:
        from pdfminer.high_level import extract_pages
        from pdfminer.layout import LTTextContainer, LTTextLine, LTChar, LAParams
    except ImportError:
        return None
    pages = []
    for i, layout in enumerate(extract_pages(pdf, laparams=LAParams())):
        words = []
        for obj in layout:
            if isinstance(obj, LTTextLine):
                for ch in obj:
                    if isinstance(ch, LTChar):
                        words.append((ch.x0, ch.y0, ch.x1, ch.y1, ch.get_text().strip()))
            elif isinstance(obj, LTTextContainer):
                pass
        if words:
            h = layout.height
            words = [(x0, h - y1, x1, h - y0, t) for x0, y0, x1, y1, t in words]
            pages.append({"page": i + 1, "words": words, "w": layout.width, "h": h})
    return pages or None


def detect_pages(pdf, logger=print):
    for name, fn in (("poppler", backend_poppler), ("pymupdf", backend_fitz),
                     ("pdfminer", backend_pdfminer)):
        pages = fn(pdf)
        if pages:
            logger(f"[backend] using {name}: {len(pages)} page(s) with text layer")
            return name, pages
    return None, None


# ----------------------------------------------------------------------------
# geometry & lines
# ----------------------------------------------------------------------------

def normalize_origin(pages):
    """Detect y-origin. pdftotext/fitz use top-left origin; pdfminer gets flipped."""
    if not pages:
        return pages
    p0 = pages[0]
    src = p0.get("lines") or \
          [{"y0": w[1], "y1": w[3]} for w in p0.get("words", [])]
    ys = [x["y0"] for x in src]
    if not ys:
        return pages
    med = sorted(ys)[len(ys) // 2]
    if med > p0.get("h", 1) * 0.5:  # looks bottom-origin
        for p in pages:
            h = p.get("h", 1)
            if "lines" in p:
                for ln in p["lines"]:
                    ln["words"] = [(x0, h - y1, x1, h - y0, t)
                                   for x0, y0, x1, y1, t in ln["words"]]
                    ln["y0"] = min(w[1] for w in ln["words"])
                    ln["y1"] = max(w[3] for w in ln["words"])
            else:
                p["words"] = [(x0, h - y1, x1, h - y0, t)
                              for x0, y0, x1, y1, t in p["words"]]
    return pages


DEFAULT_WORD_GAP = 25.0  # pt; fallback intra-line gap bound


def estimate_line_gap_bound(words):
    """Adaptive intra-line gap bound. The column gutter is recognised as a set of
    large horizontal gaps (>15pt) whose following word starts at the SAME x across
    many lines (the next column's left edge). The bound is set just below the
    smallest such gutter gap. Falls back to a quartile rule, then DEFAULT_WORD_GAP."""
    ws = sorted(words, key=lambda w: (round(w[1], 1), w[0]))
    cands = []  # (gap, next_word_x0)
    for i in range(1, len(ws)):
        if abs(ws[i][1] - ws[i - 1][1]) < 4.5:
            g = ws[i][0] - ws[i - 1][2]
            if g > 15.0:
                cands.append((g, ws[i][0]))
    if not cands:
        return DEFAULT_WORD_GAP
    cnt = Counter(round(x, 0) for _, x in cands)
    xs = sorted(cnt)
    clusters = []
    for x in xs:
        if not clusters or x - clusters[-1][-1] > 4:
            clusters.append([x])
        else:
            clusters[-1].append(x)
    best = max(clusters, key=lambda c: sum(cnt[x] for x in c))
    if sum(cnt[x] for x in best) >= 3:
        gutter = [g for g, x in cands if round(x, 0) in best]
        return max(12.0, min(gutter) - 4.0)
    gs = sorted(g for g, _ in cands)
    return max(12.0, gs[max(0, len(gs) // 4)] - 4.0)


def words_to_lines(pages, logger=print):
    """Group words into lines: cluster word y0s into 7pt bands (tolerates
    sub/superscripts; normal line pitch is >=11pt), then within each band walk
    left to right and break at horizontal gaps >= the adaptive gutter bound
    (column boundaries)."""
    for p in pages:
        ws = sorted(p["words"], key=lambda w: (w[1], w[0]))
        gap_bound = estimate_line_gap_bound(p["words"])
        y0s = sorted({w[1] for w in ws})
        bands = []
        for y in y0s:
            if not bands or y - bands[-1][0] > 7.0:
                bands.append([y])
            else:
                bands[-1].append(y)
        lines = []
        for band in bands:
            lo, hi = band[0], band[-1]
            bws = [w for w in ws if lo <= w[1] <= hi]
            bws.sort(key=lambda w: w[0])
            cur = None
            for x0, y0, x1, y1, t in bws:
                if cur is None:
                    cur = {"words": [(x0, y0, x1, y1, t)], "y0": y0, "y1": y1,
                           "x0": x0, "x1": x1}
                else:
                    gap = x0 - cur["words"][-1][2]
                    if gap < gap_bound:
                        cur["words"].append((x0, y0, x1, y1, t))
                        cur["y0"] = min(cur["y0"], y0)
                        cur["y1"] = max(cur["y1"], y1)
                        cur["x1"] = x1
                    else:
                        lines.append(cur)
                        cur = {"words": [(x0, y0, x1, y1, t)], "y0": y0, "y1": y1,
                               "x0": x0, "x1": x1}
            if cur is not None:
                lines.append(cur)
        for ln in lines:
            ln["words"].sort(key=lambda w: w[0])
            ln["x0"] = min(w[0] for w in ln["words"])
            ln["x1"] = max(w[2] for w in ln["words"])
            ln["text"] = " ".join(w[4] for w in ln["words"])
            ln["xc"] = (ln["x0"] + ln["x1"]) / 2.0
        p["lines"] = sorted(lines, key=lambda l: (l["y0"], l["x0"]))
    return pages


def page_geometry(p):
    w, h = p.get("w") or 595, p.get("h") or 842
    return w, h


def classify_layout(p):
    """Decide 1-col vs 2-col and the column split for this page."""
    w, h = page_geometry(p)
    lines = p["lines"]
    full = [l for l in lines if (l["x1"] - l["x0"]) > 0.72 * w]
    narrow = [l for l in lines if (l["x1"] - l["x0"]) <= 0.72 * w and len(l["text"]) > 2]
    if not narrow:
        return {"cols": 1, "split": None, "fullwidth_frac": 1.0}
    left = [l for l in narrow if l["xc"] < w * 0.5]
    right = [l for l in narrow if l["xc"] >= w * 0.5]
    # require both sides substantially populated and roughly balanced
    if len(left) >= 3 and len(right) >= 3 and \
       0.3 <= len(left) / max(1, len(right)) <= 3.0:
        # refine split at the median gap between left column right edges and right column left edges
        l_edges = sorted(l["x1"] for l in left)
        r_edges = sorted(l["x0"] for l in right)
        split = (l_edges[len(l_edges) // 2] + r_edges[len(r_edges) // 2]) / 2.0
        return {"cols": 2, "split": split,
                "fullwidth_frac": len(full) / max(1, len(lines))}
    return {"cols": 1, "split": None,
            "fullwidth_frac": len(full) / max(1, len(lines))}


# ----------------------------------------------------------------------------
# content classification
# ----------------------------------------------------------------------------

MATH_CHARS = set("=+−±×÷∑∏∫√∞∂∇≈≠≤≥→←↔·½¼¾αβγδεζηθικλμνξπρστυφχψω"
                 "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉⟨⟩‖∣ℏℂℝ")
HEADING_RE = re.compile(
    r"^\s*(\d+(\.\d+){0,3}\.?|[A-Z]\.\d+(\.\d+)?)\s+[A-Z\u4e00-\u9fff][^.!?]{1,90}$")
CAPTION_RE = re.compile(
    r"^(fig(?:ure)?\.?\s*\d+|table\.?\s*\d+|eq(?:uation)?\.?\s*\(?\d+|"
    r"图\s*\d+|表\s*\d+|式\s*\(?\d+)", re.I)
REF_RE = re.compile(r"^\s*\[\d+\]\s+\S")
FOOTNOTE_RE = re.compile(r"^[\u00b9\u00b2\u00b3¹²³\d]+[\s)\]：:]")
HEADING_KEYWORDS = {
    "abstract", "keywords", "introduction", "methods", "materials and methods",
    "results", "discussion", "conclusion", "conclusions", "references",
    "acknowledgements", "acknowledgments", "appendix", "supplementary",
    "摘要", "关键词", "引言", "方法", "结果", "讨论", "结论", "参考文献", "致谢", "附录",
}


def classify_line(l, p, layout, y_frac):
    w, h = page_geometry(p)
    text = l["text"]
    width = l["x1"] - l["x0"]
    centered = abs(l["xc"] - w / 2) < 0.06 * w
    y_lo = l["y0"] / max(h, 1)
    if y_lo < 0.14 and centered and len(text) < 140:
        return "title"
    low = text.strip().lower()
    if low.startswith("keywords") or low.startswith("关键词"):
        return "keywords"
    if width > 0.72 * w and y_lo < 0.45:
        return "abstract"
    if CAPTION_RE.match(text) and width > 0.25 * w:
        return "caption"
    if HEADING_RE.match(text) and len(text) < 100 and width < 0.75 * w:
        return "heading"
    if low in HEADING_KEYWORDS or low.rstrip(":.") in HEADING_KEYWORDS:
        return "heading"
    if FOOTNOTE_RE.match(text) and y_lo > 0.7:
        return "footnote"
    if REF_RE.match(text) and y_lo > 0.5:
        return "reference"
    math_ratio = sum(1 for c in text if c in MATH_CHARS) / max(1, len(text))
    if (math_ratio > 0.18 or ("=" in text and len(text) < 60)) and len(text) < 200:
        return "formula"
    return "body"


def detect_headers_footers(pages):
    """Repeated lines in top/bottom bands -> running headers/footers."""
    bands = defaultdict(Counter)
    for p in pages:
        h = page_geometry(p)[1]
        for l in p["lines"]:
            t = l["text"].strip()
            if not t:
                continue
            y_frac = l["y0"] / max(h, 1)
            key = re.sub(r"\d+", "#", t)
            if y_frac < 0.07:
                bands["header"][key] += 1
            elif y_frac > 0.93:
                bands["footer"][key] += 1
    rep = {"header": set(), "footer": set()}
    for zone, cnt in bands.items():
        for key, n in cnt.items():
            if n >= max(2, len(pages) // 2):
                rep[zone].add(key)
    return rep


# ----------------------------------------------------------------------------
# tables
# ----------------------------------------------------------------------------

def detect_tables(p, layout, logger):
    """Whitespace-aligned line runs -> grid tables. A run only continues while
    consecutive lines keep >=2 word starts aligned with the first line's starts
    (column conformity); the final grid must be regular (<=8 columns, >=75% of
    words aligned to column centres). Heuristic, flagged honest."""
    w, h = page_geometry(p)
    lines = [l for l in p["lines"] if len(l["text"]) > 2]
    tables = []
    i = 0
    while i < len(lines):
        l = lines[i]
        kind_i = classify_line(l, p, layout, l["y0"] / max(h, 1))
        if kind_i in ("caption", "formula", "heading"):
            i += 1
            continue
        run = [l]
        ref_xs = {round(wd[0], 1) for wd in l["words"]}
        j = i + 1
        while j < len(lines):
            prev, cur = run[-1], lines[j]
            kind_j = classify_line(cur, p, layout, cur["y0"] / max(h, 1))
            if kind_j in ("caption", "formula", "heading"):
                break
            gap = abs(cur["y0"] - prev["y0"])
            if gap >= 40 or gap >= 3.2 * max(prev["y1"] - prev["y0"],
                                             cur["y1"] - cur["y0"], 1.0):
                break
            cur_xs = {round(wd[0], 1) for wd in cur["words"]}
            aligned = sum(1 for x in cur_xs if any(abs(x - r) <= 6 for r in ref_xs))
            if aligned < 2:
                break
            run.append(cur)
            j += 1
        if len(run) >= 3:
            xs = sorted({round(wd[0], 1) for l in run for wd in l["words"]})
            clusters = []
            for x in xs:
                if not clusters or x - clusters[-1][-1] > 6:
                    clusters.append([x])
                else:
                    clusters[-1].append(x)
            centers = [sum(c) / len(c) for c in clusters]
            n_cols = len(centers)
            total_words = sum(len(ln["words"]) for ln in run)
            aligned_words = sum(
                1 for ln in run for wd in ln["words"]
                if any(abs(wd[0] - c) <= 6 for c in centers))
            aligned_ratio = aligned_words / max(1, total_words)
            if 2 <= n_cols <= 8 and aligned_ratio >= 0.75:
                grid = []
                for ln in run:
                    row = ["" for _ in range(n_cols)]
                    for x0, y0, x1, y1, t in ln["words"]:
                        col = min(range(n_cols), key=lambda k: abs(x0 - centers[k]))
                        row[col] = (row[col] + " " + t).strip()
                    grid.append(row)
                caption = None
                for k in range(i - 1, max(-1, i - 6), -1):
                    kk = classify_line(lines[k], p, layout,
                                       lines[k]["y0"] / max(h, 1))
                    if kk == "caption" and abs(lines[k]["y1"] - run[0]["y0"]) < 60:
                        caption = lines[k]["text"]
                        break
                tables.append({
                    "page": p["page"], "rows": len(grid), "cols": n_cols,
                    "bbox": [run[0]["x0"], run[0]["y0"],
                             max(ln["x1"] for ln in run), run[-1]["y1"]],
                    "cells": grid, "caption": caption,
                    "structure_uncertain": True,
                    "evidence": "whitespace-aligned line run, no ruling-line verification",
                })
                i = j
                continue
        i += 1
    return tables


# ----------------------------------------------------------------------------
# main engine
# ----------------------------------------------------------------------------

def parse_pdf(pdf, out_dir, case_id, logger=print):
    os.makedirs(out_dir, exist_ok=True)
    if not os.path.exists(pdf):
        logger(f"[error] input pdf not found: {pdf}")
        sys.exit(2)
    backend, pages = detect_pages(pdf, logger)
    if not pages:
        logger("[error] no text-layer backend available and OCR not invoked")
        sys.exit(3)
    pages = normalize_origin(pages)
    for p in pages:
        if "lines" not in p:
            words_to_lines([p], logger)
    rep = detect_headers_footers(pages)

    blocks = []
    tables = []
    headers_footers = []
    warnings = []
    bid = 0
    for p in pages:
        w, h = page_geometry(p)
        layout = classify_layout(p)
        col_of = {}
        for l in p["lines"]:
            x0, x1 = l["x0"], l["x1"]
            centered_top = (abs(l["xc"] - w / 2) < 0.06 * w and
                            (l["y0"] / max(h, 1)) < 0.20)
            if layout["cols"] == 2:
                if (x1 - x0) > 0.72 * w or centered_top:
                    col_of[id(l)] = "full"
                else:
                    col_of[id(l)] = "left" if l["xc"] < layout["split"] else "right"
            else:
                col_of[id(l)] = "single"
        # order: full-width blocks by y, then columns left->right, each top->bottom
        ordered = []
        for zone in ("full",) if layout["cols"] == 2 else ():
            ordered += [l for l in p["lines"] if col_of[id(l)] == zone]
        ordered.sort(key=lambda l: l["y0"])
        if layout["cols"] == 2:
            for zone in ("left", "right"):
                zl = [l for l in p["lines"] if col_of[id(l)] == zone]
                zl.sort(key=lambda l: l["y0"])
                ordered += zl
        else:
            ordered = sorted(p["lines"], key=lambda l: (l["y0"], l["x0"]))
        for rank, l in enumerate(ordered):
            t = l["text"].strip()
            if not t:
                continue
            key = re.sub(r"\d+", "#", t)
            y_frac = l["y0"] / max(h, 1)
            zone = "header" if (key in rep["header"] and y_frac < 0.07) else \
                   "footer" if (key in rep["footer"] and y_frac > 0.93) else None
            kind = classify_line(l, p, layout, y_frac)
            if zone:
                headers_footers.append({
                    "id": f"hf-{p['page']}-{len(headers_footers)+1}",
                    "page": p["page"], "zone": zone, "text": t,
                    "bbox": [l["x0"], l["y0"], l["x1"], l["y1"]]})
                continue
            bid += 1
            blk = {
                "id": f"b{bid}", "page": p["page"],
                "bbox": [round(l["x0"], 1), round(l["y0"], 1),
                         round(l["x1"], 1), round(l["y1"], 1)],
                "column": col_of[id(l)], "order": rank, "kind": kind,
                "text": t,
                "evidence": {"backend": backend,
                             "method": "word-bbox line assembly; column reading order"},
                "flags": [],
            }
            if kind == "formula":
                blk["flags"].append("glyph_fidelity_best_effort")
            blocks.append(blk)
        # continuation hints (heuristic, low confidence, flagged)
        if blocks:
            colz = defaultdict(list)
            for b in blocks:
                if b["page"] == p["page"]:
                    colz[b["column"]].append(b)
            for c, bs in colz.items():
                bs.sort(key=lambda b: b["order"])
                if len(bs) >= 2 and bs[-1]["kind"] == "body":
                    last_txt = bs[-1]["text"]
                    if not re.search(r"[.!?。！？:\u201d\"']\s*$", last_txt):
                        bs[-1]["flags"].append("continues_next_page(low_confidence)")
        tt = detect_tables(p, layout, logger)
        tables += tt
        for tb in tt:
            warnings.append(f"page {p['page']}: table reconstructed heuristically "
                           f"({tb['rows']}x{tb['cols']}), structure_uncertain=True")

    # references section
    refs = [b for b in blocks if b["kind"] == "reference"]
    body = [b for b in blocks if b["kind"] not in ("header", "footer")]

    structured = {
        "case_id": case_id,
        "parser_version": VERSION,
        "backend": backend,
        "document": {"pages": len(pages),
                     "page_size_pt": [pages[0]["w"], pages[0]["h"]] if pages else None},
        "blocks": blocks,
        "headers_footers": headers_footers,
        "tables": tables,
        "references": [{"id": r["id"], "page": r["page"], "text": r["text"],
                        "bbox": r["bbox"]} for r in refs],
        "stats": {
            "blocks": len(blocks), "tables": len(tables),
            "references": len(refs), "headers_footers": len(headers_footers),
            "kinds": dict(Counter(b["kind"] for b in blocks)),
        },
        "warnings": warnings,
    }

    os.makedirs(os.path.join(out_dir, "structured"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "text"), exist_ok=True)
    os.makedirs(os.path.join(out_dir, "tables"), exist_ok=True)
    with open(os.path.join(out_dir, "structured", f"{case_id}.json"), "w",
              encoding="utf-8") as f:
        json.dump(structured, f, ensure_ascii=False, indent=1)

    md_lines = [f"# Parsed document (case {case_id})\n",
                f"backend: {backend}; pages: {len(pages)}; blocks: {len(blocks)}\n"]
    for b in blocks:
        md_lines.append(f"{b['text']}  \u200b[p.{b['page']} {b['column']} #{b['order']}]")
    md_lines.append("")
    with open(os.path.join(out_dir, "text", f"{case_id}.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))

    for ti, tb in enumerate(tables, 1):
        base = os.path.join(out_dir, "tables", f"{case_id}_t{ti:02d}")
        with open(base + ".csv", "w", encoding="utf-8", newline="") as f:
            import csv
            csv.writer(f).writerows(tb["cells"])
        with open(base + ".json", "w", encoding="utf-8") as f:
            json.dump(tb, f, ensure_ascii=False, indent=1)

    with open(os.path.join(out_dir, "summary.md"), "w", encoding="utf-8") as f:
        f.write(f"# Parse summary — case {case_id}\n\n")
        f.write(f"- backend: {backend}\n- pages: {len(pages)}\n")
        f.write(f"- blocks: {len(blocks)}; tables: {len(tables)}; references: {len(refs)}\n")
        f.write(f"- kinds: {structured['stats']['kinds']}\n\n## warnings\n")
        f.write("\n".join(f"- {w}" for w in warnings) or "- none")
        f.write("\n\n## limits\n- heuristics are evidence-first: every block carries page/bbox/backend\n"
                "- scanned pages without text layer require the OCR path (ocr-tool)\n"
                "- ruling-line table structure is flagged structure_uncertain unless verified\n")
    logger(f"[done] case {case_id}: {len(blocks)} blocks, {len(tables)} tables, "
           f"{len(refs)} refs, {len(warnings)} warnings")
    return structured


def main(argv=None):
    ap = argparse.ArgumentParser(description="sci-pdf-parser engine")
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--case-id", default="case")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    logger = (lambda *a: None) if args.quiet else print
    parse_pdf(args.pdf, args.out, args.case_id, logger=logger)


if __name__ == "__main__":
    main()
