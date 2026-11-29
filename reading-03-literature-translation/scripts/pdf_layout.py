#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pdf_layout.py — 把 PDF 还原成「按阅读顺序的段落」。

工具链参考 anthropics/skills 的 pdf 技能推荐：pdfplumber 取版面文本、pdftotext -layout 保栏距，
pypdf 兜底；三者都不可用时用内置内容流解析（按坐标重建行）。

与直接 extract_text 的区别：双栏论文按栏缝还原左右顺序，行合并成段落，
输出 [(page, text)]，供翻译阶段按段对齐。
"""

import re
import subprocess

GAP = re.compile(r"\s{6,}")


def _run(cmd, timeout=180):
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout
    except Exception:  # noqa: BLE001
        return 1, b""


def _pages_pdftotext(path):
    rc, out = _run(["pdftotext", "-layout", "-enc", "UTF-8", path, "-"])
    if rc != 0 or not out.strip():
        return []
    text = out.decode("utf-8", "replace")
    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return pages


def _pages_pdfplumber(path):
    import pdfplumber
    out = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            try:
                out.append(page.extract_text(layout=True) or "")
            except Exception:  # noqa: BLE001
                out.append(page.extract_text() or "")
    return out


def _pages_pypdf(path):
    from pypdf import PdfReader
    return [(p.extract_text() or "") for p in PdfReader(path).pages]


def _pages_stdlib(path):
    """按坐标重建行；只对未加密、非 CID 字体的 PDF 有效。"""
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
        nums, chunks, x, y = [], [], 0.0, 0.0
        for tm in token.finditer(stream):
            t = tm.group(0)
            if t[:1] in b"0123456789+-.":
                try:
                    nums.append(float(t))
                except ValueError:
                    pass
                nums = nums[-6:]
                continue
            if t == b"BT":
                x = y = 0.0
            elif t in (b"Td", b"TD") and len(nums) >= 2:
                x += nums[-2]
                y += nums[-1]
            elif t == b"Tm" and len(nums) >= 6:
                x, y = nums[-2], nums[-1]
            elif t == b"T*":
                y -= 12
            elif t.startswith(b"("):
                s = re.sub(rb"\\([()\\])", rb"\1", t[1:-1])
                txt = s.decode("latin-1", "replace")
                if txt.strip():
                    chunks.append((y, x, txt))
                    x += 5.0 * len(txt)
        if not chunks:
            continue
        rows = {}
        for yy, xx, txt in chunks:
            rows.setdefault(round(yy / 2.0) * 2, []).append((xx, txt))
        lines = []
        for key in sorted(rows, reverse=True):
            line, cursor = "", 0.0
            for xx, txt in sorted(rows[key]):
                if cursor:
                    line += " " * max(0, min(int(round((xx - cursor) / 5.0)), 60))
                line += txt
                cursor = xx + 5.0 * len(txt)
            lines.append(line)
        pages.append("\n".join(lines))
    return pages


def read_pages(path):
    for name, fn in (("pdftotext", _pages_pdftotext), ("pdfplumber", _pages_pdfplumber),
                     ("pypdf", _pages_pypdf), ("stdlib", _pages_stdlib)):
        try:
            pages = fn(path)
            if pages and sum(len(p.strip()) for p in pages) > 40:
                return pages, name
        except Exception:  # noqa: BLE001
            continue
    return [], "none"


def detect_gutter(lines):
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


def order_lines(lines):
    """通栏顶部 → 左栏 → 右栏 → 通栏其余。"""
    gutter = detect_gutter(lines)
    if not gutter:
        return [ln.strip() for ln in lines if ln.strip()]
    left, right, full = [], [], []
    for idx, ln in enumerate(lines):
        if not ln.strip():
            continue
        lp, rp = ln[:gutter].strip(), (ln[gutter:].strip() if len(ln) > gutter else "")
        if lp and rp:
            if len(ln[:gutter].rstrip()) >= gutter - 2:
                full.append((idx, ln.strip()))
            else:
                left.append((idx, lp))
                right.append((idx, rp))
        elif lp:
            left.append((idx, lp))
        elif rp:
            right.append((idx, rp))
    top = [x for x in full if x[0] < (left[0][0] if left else 10 ** 9) and x[0] < (right[0][0] if right else 10 ** 9)]
    rest = [x for x in full if x not in top]
    out = [t for _, t in top] + [t for _, t in left] + [t for _, t in right] + [t for _, t in rest]
    return out


SENT_END = re.compile(r"[。！？!?]$|\.$")
NEW_SENT = re.compile(r"^[A-Z0-9\u4e00-\u9fff（(“\"]")
HEAD_LIKE = re.compile(r"^(\d+(\.\d+)*\s+\S|Fig(?:ure)?\.?\s*\d|Table\s*\d|图\s*\d|表\s*\d|Abstract|References|参考文献)", re.I)


def lines_to_paragraphs(lines):
    """行合并成段：只有「上一行以句末标点结尾」且「下一行像新句子/新标题」时才断段。"""
    paras, buf = [], []
    for ln in lines:
        ln = ln.strip()
        if not ln:
            if buf:
                paras.append(" ".join(buf))
                buf = []
            continue
        if HEAD_LIKE.match(ln):
            if buf:
                paras.append(" ".join(buf))
                buf = []
            paras.append(ln)
            continue
        if buf and SENT_END.search(buf[-1]) and NEW_SENT.match(ln):
            paras.append(" ".join(buf))
            buf = [ln]
        else:
            buf.append(ln)
    if buf:
        paras.append(" ".join(buf))
    return [p for p in paras if p.strip()]


def extract_paragraphs(path):
    pages, method = read_pages(path)
    out = []
    for i, page in enumerate(pages, start=1):
        lines = page.splitlines()
        ordered = order_lines(lines)
        for para in lines_to_paragraphs(ordered):
            out.append((i, para))
    return out, method
