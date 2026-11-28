#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""extract_media.py — crop figure/table regions from a paper PDF as PNGs.

Uses the structured parse (top-origin word-bbox blocks) to locate each
figure/table caption, then crops the gap above (figures) or below (tables) the
caption at the chosen DPI via pdftoppm. Every crop is heuristic and is recorded
with its source page, bbox, caption text and a confidence note in media_map.json.

Coordinate convention: block bboxes are top-origin (y0 = distance from page top,
in points), matching pdf_parse.py output.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

CAP_RE = re.compile(r"^(fig(?:ure)?\.?\s*\d+|table\.?\s*\d+|scheme\.?\s*\d+|"
                    r"图\s*\d+|表\s*\d+|方案\s*\d+)", re.I)
NON_MEDIA = ("caption", "headers_footers", "title")


def find_pdftoppm():
    return shutil.which("pdftoppm") or shutil.which("pdftoppm.exe")


def block_above(structure, page, col, cap_top):
    """Closest non-caption block whose bottom lies above the caption top."""
    cands = [b for b in structure["blocks"]
             if b["page"] == page and b.get("column") == col
             and b["bbox"][3] < cap_top and b["kind"] not in NON_MEDIA]
    if not cands:
        return None
    return max(cands, key=lambda b: b["bbox"][3])  # largest y1 = closest above


def block_below(structure, page, col, cap_bottom):
    """Closest non-caption block whose top lies below the caption bottom."""
    cands = [b for b in structure["blocks"]
             if b["page"] == page and b.get("column") == col
             and b["bbox"][1] > cap_bottom and b["kind"] not in NON_MEDIA]
    if not cands:
        return None
    return min(cands, key=lambda b: b["bbox"][1])  # smallest y0 = closest below


def table_extent(structure, page, col, cap_bottom):
    """Bottom of the contiguous run of rows just below a table caption."""
    cands = [b for b in structure["blocks"]
             if b["page"] == page and b.get("column") == col
             and b["bbox"][1] > cap_bottom and b["kind"] not in NON_MEDIA]
    cands.sort(key=lambda b: b["bbox"][1])
    prev_bottom = cap_bottom
    extent = None
    for b in cands:
        if b["bbox"][1] - prev_bottom > 32:
            break
        extent = max(extent or 0, b["bbox"][3])
        prev_bottom = max(prev_bottom, b["bbox"][3])
    return extent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--structured", required=True)
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--max-media", type=int, default=12)
    args = ap.parse_args()

    pdftoppm = find_pdftoppm()
    if not pdftoppm:
        print("[extract_media] pdftoppm not found; skipping media extraction", file=sys.stderr)
        os.makedirs(args.out, exist_ok=True)
        json.dump([], open(os.path.join(args.out, "media_map.json"), "w", encoding="utf-8"))
        return 2

    structure = json.load(open(args.structured, encoding="utf-8"))
    page_w, page_h = structure["document"]["page_size_pt"]
    scale = args.dpi / 72.0
    os.makedirs(args.out, exist_ok=True)

    media_map = []
    count = 0
    for b in structure["blocks"]:
        if b["kind"] != "caption":
            continue
        m = CAP_RE.match(b["text"].strip())
        if not m:
            continue
        if count >= args.max_media:
            break
        label = m.group(1).lower()
        is_table = label.startswith("tab") or label.startswith("表")
        x0, y0, x1, y1 = b["bbox"]           # top-origin: y0=top, y1=bottom
        col = b.get("column") or "full"
        page = b["page"]

        if is_table:
            top_pt = y1
            extent = table_extent(structure, page, col, y1)
            bot_pt = (extent if extent else y1 + (x1 - x0) * 0.55) + 2
        else:
            above = block_above(structure, page, col, y0)
            top_pt = (above["bbox"][3] if above else y0 - (x1 - x0) * 0.75) - 2
            bot_pt = y0
        top_pt = max(4.0, top_pt)
        bot_pt = min(page_h - 4.0, bot_pt)
        if bot_pt - top_pt < 24:
            continue
        h_pt = bot_pt - top_pt
        w_pt = (x1 - x0) * 1.4 if not is_table else (x1 - x0) * 1.15
        left_pt = max(6, x0 - (w_pt - (x1 - x0)) / 2)
        right_pt = min(page_w - 6, left_pt + w_pt)
        w_pt = right_pt - left_pt

        left_px = int(left_pt * scale)
        top_px = int(top_pt * scale)
        w_px = int(w_pt * scale)
        h_px = int(h_pt * scale)
        w_px = min(w_px, int(page_w * scale) - left_px)
        h_px = min(h_px, int(page_h * scale) - top_px)
        if w_px < 24 or h_px < 24:
            continue

        count += 1
        prefix = os.path.join(args.out, "media_%02d" % count)
        cmd = [pdftoppm, "-f", str(page), "-l", str(page), "-r", str(args.dpi),
               "-png", "-singlefile",
               "-x", str(left_px), "-y", str(top_px), "-W", str(w_px), "-H", str(h_px),
               args.pdf, prefix]
        r = subprocess.run(cmd, capture_output=True, text=True)
        png_path = prefix + ".png"
        if r.returncode != 0 or not os.path.exists(png_path):
            print("[extract_media] crop failed: %s (%s)" % (label, r.stderr.strip()[:120]))
            continue
        media_map.append({
            "index": count, "kind": "table" if is_table else "figure",
            "label": b["text"].strip(), "page": page,
            "bbox_pt": b["bbox"], "crop_pt": [round(left_pt, 1), round(top_pt, 1),
                                               round(right_pt, 1), round(bot_pt, 1)],
            "file": png_path, "confidence": "heuristic_crop",
        })
    json.dump(media_map, open(os.path.join(args.out, "media_map.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("[extract_media] %d media crops -> %s" % (len(media_map), args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
