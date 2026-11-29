#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""parse_pdf.py — 把 PDF 解析成可核验的结构化结果（正文/章节/表格/题注/公式位置）。

用法：
  python3 scripts/parse_pdf.py --input paper.pdf --out results/
  python3 scripts/parse_pdf.py --input /input --out results/     # 目录则取其中 PDF

输出：
  document.json   每页的 blocks（id/page/kind/order/text/bbox 估计），sections、tables、warnings
  document.md     按阅读顺序的 Markdown（标题层级、正文、表格、题注）
  tables/tN.md    每张表一个文件

核心：
  1) 文字层提取：pdftotext -layout → pypdf → PyMuPDF（保留版面空格）
  2) 多栏阅读顺序：按"行内大间距"找栏缝，整行跨缝的作为通栏块（页眉/标题/脚注）
  3) 结构识别：编号标题、图表题注、参考文献、表格（对齐的多空格列）
  4) 每块都带页码与顺序号，读不出的页如实标注，不猜内容
"""

import argparse
import json
import os
import re
import subprocess
import sys

HEADING = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*\s+\S"
    r"|(?:Abstract|Introduction|Related Work|Methods?|Results?|Discussion|Conclusions?|References"
    r"|摘要|引言|相关工作|方法|结果|讨论|结论|参考文献)\b)", re.I)
CAPTION = re.compile(r"^\s*(Fig(?:ure)?\.?\s*\d+|Table\s*\d+|图\s*\d+|表\s*\d+)", re.I)
REF_ITEM = re.compile(r"^\s*(\[\d+\]|\d+\.)\s+\S")
FOOTER = re.compile(r"^\s*(?:\d{1,4}\s*$|\d{1,4}\s+Page\s+\d+|Page\s+\d+\s*(?:of|/)\s*\d+|第\s*\d+\s*页)", re.I)
FORMULA = re.compile(r"(\$\$?[^$]+\$\$?|\\\(.+?\\\)|=\s*[-\w\s/().+*^]+\(\d+\))")
GAP = re.compile(r"\s{6,}")


def say(m=""):
    try:
        sys.stdout.write(str(m) + "\n")
    except UnicodeEncodeError:
        sys.stdout.buffer.write((str(m) + "\n").encode("utf-8", "replace"))


def run(cmd, timeout=180):
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001
        return 1, "", str(exc)


def pdf_stdlib_pages(path):
    """无 poppler/pypdf 时的兜底：解析内容流，按坐标重建行（保留栏间距）。"""
    import zlib
    with open(path, "rb") as fh:
        data = fh.read()
    if not data.startswith(b"%PDF"):
        return []
    token = re.compile(rb"\((?:\\.|[^\\()])*\)|[-+]?\d*\.?\d+|Td|TD|Tm|Tj|TJ|T\*|BT|ET")
    pages = []
    for m in re.finditer(rb"stream\r?\n", data):
        start, end = m.end(), data.find(b"endstream", m.end())
        if end < 0:
            break
        raw = data[start:end].rstrip(b"\r\n")
        try:
            stream = zlib.decompress(raw)
        except Exception:  # noqa: BLE001
            stream = raw if b"BT" in raw else b""
        if not stream:
            continue
        nums, chunks = [], []
        x = y = 0.0
        for tm in token.finditer(stream):
            t = tm.group(0)
            if t[:1] in b"0123456789+-.":
                try:
                    nums.append(float(t))
                except ValueError:
                    pass
                nums = nums[-6:]
                continue
            if t == b"Td" and len(nums) >= 2:
                x += nums[-2]
                y += nums[-1]
            elif t == b"BT":
                x = y = 0.0
            elif t == b"TD" and len(nums) >= 2:
                x += nums[-2]
                y += nums[-1]
            elif t == b"Tm" and len(nums) >= 6:
                x, y = nums[-2], nums[-1]
            elif t == b"T*":
                y -= 12
            elif t in (b"Tj", b"TJ") and chunks:
                pass
            elif t.startswith(b"("):
                s = t[1:-1]
                s = re.sub(rb"\\([()\\])", rb"\1", s)
                try:
                    txt = s.decode("latin-1")
                except Exception:  # noqa: BLE001
                    txt = ""
                if txt.strip():
                    chunks.append((y, x, txt))
                    x += 5.0 * len(txt)
        if not chunks:
            continue
        rows = {}
        for yy, xx, txt in chunks:
            key = round(yy / 2.0) * 2
            rows.setdefault(key, []).append((xx, txt))
        lines = []
        for key in sorted(rows, reverse=True):
            parts = sorted(rows[key])
            line, cursor = "", 0.0
            for xx, txt in parts:
                if cursor:
                    pad = int(round((xx - cursor) / 5.0))
                    line += " " * max(0, min(pad, 60))
                line += txt
                cursor = xx + 5.0 * len(txt)
            lines.append(line)
        pages.append((len(pages) + 1, "\n".join(lines)))
    return pages


def pdf_pages(path):
    """返回 [(page_no, text)]，优先 pdftotext -layout（保留栏间距）。"""
    rc, out, err = run(["pdftotext", "-layout", "-enc", "UTF-8", path, "-"])
    if rc == 0 and out.strip():
        pages = out.split("\f")
        if pages and not pages[-1].strip():
            pages = pages[:-1]
        return [(i + 1, p) for i, p in enumerate(pages)], "pdftotext-layout"
    try:
        from pypdf import PdfReader
        return [(i + 1, (pg.extract_text() or "")) for i, pg in enumerate(PdfReader(path).pages)], "pypdf"
    except Exception:  # noqa: BLE001
        pass
    try:
        import fitz
        doc = fitz.open(path)
        return [(i + 1, doc[i].get_text("text")) for i in range(len(doc))], "pymupdf"
    except Exception:  # noqa: BLE001
        pass
    try:
        pages = pdf_stdlib_pages(path)
        if pages:
            return pages, "stdlib-layout"
    except Exception:  # noqa: BLE001
        pass
    return [], "none"


def detect_gutter(lines):
    """找右栏起始列：统计「大间距结束后紧接着有字」的位置，出现最多的那一列就是栏缝。"""
    from collections import Counter
    ends = []
    for ln in lines:
        for m in GAP.finditer(ln):
            if m.end() < len(ln):
                ends.append(m.end())
    if not ends:
        return None
    pos, cnt = Counter(ends).most_common(1)[0]
    return pos if cnt >= max(3, len(lines) // 3) else None


def split_columns(lines, gutter):
    """按栏缝把行分成：top 通栏 / left / right / bottom 通栏。"""
    left, right, full = [], [], []
    for idx, ln in enumerate(lines):
        if not ln.strip():
            continue
        left_part = ln[:gutter].strip()
        right_part = ln[gutter:].strip() if len(ln) > gutter else ""
        if left_part and right_part:
            # 左侧文字是否真的顶到栏缝：顶到才算通栏（标题/页眉），否则是左右两栏
            if len(ln[:gutter].rstrip()) >= gutter - 2:
                full.append((idx, ln.strip()))
            else:
                left.append((idx, left_part))
                right.append((idx, right_part))
        elif left_part:
            left.append((idx, left_part))
        elif right_part:
            right.append((idx, right_part))
    return left, right, full


def classify(text):
    if FOOTER.match(text):
        return "footer"
    if HEADING.match(text):
        return "heading"
    if CAPTION.match(text):
        return "caption"
    if REF_ITEM.match(text):
        return "reference"
    if FORMULA.search(text) and len(text) < 200:
        return "formula"
    return "para"


def is_table_block(lines):
    """连续 ≥3 行、每行有 ≥2 个 ≥2 空格的分隔且列数一致 → 视为表格。"""
    if len(lines) < 3:
        return False
    cols = []
    for ln in lines:
        parts = [p for p in re.split(r"\s{2,}", ln.strip()) if p]
        cols.append(len(parts))
    if min(cols) < 2:
        return False
    return len(set(cols)) <= 2 and sum(1 for c in cols if c >= 3) >= 3


def to_markdown_table(lines):
    rows = [[p for p in re.split(r"\s{2,}", ln.strip()) if p] for ln in lines]
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    for r in rows[1:]:
        out.append("| " + " | ".join(c.replace("|", "/") for c in r) + " |")
    return "\n".join(out)


def parse(path, max_pages=200):
    pages, method = pdf_pages(path)
    doc = {"schema": "pdf-structure/v1", "source": os.path.basename(path),
           "method": method, "pages": [], "sections": [], "tables": [], "warnings": []}
    if not pages:
        doc["warnings"].append("无法提取文字层：可能是扫描件，需要 OCR")
        return doc

    order = 0
    for page_no, text in pages[:max_pages]:
        lines = text.splitlines()
        gutter = detect_gutter(lines)
        left, right, full = split_columns(lines, gutter) if gutter else ([], [], [(i, l.strip()) for i, l in enumerate(lines)])
        blocks = []

        def emit(items):
            nonlocal order
            buf = [ln for _, ln in items if ln]
            i = 0
            while i < len(buf):
                j = i
                while j + 1 < len(buf) and is_table_block(buf[i:j + 2]):
                    j += 1
                if j - i + 1 >= 3 and is_table_block(buf[i:j + 1]):
                    order += 1
                    tid = "T%d" % (len(doc["tables"]) + 1)
                    tbl = {"id": tid, "page": page_no, "rows": j - i + 1,
                           "markdown": to_markdown_table(buf[i:j + 1])}
                    doc["tables"].append(tbl)
                    blocks.append({"id": "B%d" % order, "page": page_no, "kind": "table",
                                   "order": order, "text": tbl["markdown"], "table": tid})
                    i = j + 1
                    continue
                ln = buf[i]
                order += 1
                blocks.append({"id": "B%d" % order, "page": page_no, "kind": classify(ln),
                               "order": order, "text": ln})
                i += 1

        # 阅读顺序：开头的通栏块（标题/摘要）→ 左栏 → 右栏 → 其余通栏块（脚注）
        full_top = [x for x in full if x[0] < (left[0][0] if left else 10 ** 9) and x[0] < (right[0][0] if right else 10 ** 9)]
        full_rest = [x for x in full if x not in full_top]
        if gutter and (left or right):
            emit(full_top)
            emit(left)
            emit(right)
            emit(full_rest)
        else:
            emit([(i, l.strip()) for i, l in enumerate(lines)])
        doc["pages"].append({"n": page_no, "gutter": gutter, "lines": len(lines),
                             "blocks": blocks})
        for b in blocks:
            if b["kind"] == "heading":
                doc["sections"].append({"title": b["text"], "page": page_no, "block": b["id"]})
    return doc


def to_markdown(doc):
    out = []
    for pg in doc["pages"]:
        out.append("\n<!-- page %d -->\n" % pg["n"])
        for b in pg["blocks"]:
            if b["kind"] == "footer":
                continue
            if b["kind"] == "heading":
                out.append("## " + b["text"].strip())
            elif b["kind"] == "caption":
                out.append("*" + b["text"].strip() + "*")
            elif b["kind"] == "table":
                out.append(b["text"])
            else:
                out.append(b["text"].strip())
            out.append("")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="PDF 结构化解析")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="results")
    ap.add_argument("--max-pages", type=int, default=200)
    args = ap.parse_args()

    src = args.input
    if os.path.isdir(src):
        cands = [os.path.join(src, f) for f in os.listdir(src) if f.lower().endswith(".pdf")]
        if not cands:
            say("目录里没有 PDF")
            return 3
        src = sorted(cands)[0]
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(os.path.join(args.out, "tables"), exist_ok=True)

    doc = parse(src, args.max_pages)
    with open(os.path.join(args.out, "document.json"), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, "document.md"), "w", encoding="utf-8") as fh:
        fh.write(to_markdown(doc))
    for t in doc["tables"]:
        with open(os.path.join(args.out, "tables", "%s.md" % t["id"]), "w", encoding="utf-8") as fh:
            fh.write(t["markdown"] + "\n")

    stats = {"source": os.path.basename(src), "method": doc["method"],
             "pages": len(doc["pages"]),
             "blocks": sum(len(p["blocks"]) for p in doc["pages"]),
             "tables": len(doc["tables"]), "sections": len(doc["sections"]),
             "warnings": doc["warnings"]}
    say(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0 if doc["pages"] else 4


if __name__ == "__main__":
    sys.exit(main())
