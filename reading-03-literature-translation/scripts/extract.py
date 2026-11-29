#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""extract.py — 把原文切成段落单元（P1..Pn），并抽术语候选。

用法：
  python3 scripts/extract.py --input /input --work /app/work --scaffold
  python3 scripts/extract.py --work /app/work --show P12

产出：
  work/units.json   {case_id, source_lang, target_lang, units:[{id,kind,text,lang}], doc}
  work/units.txt    便于逐段翻译的纯文本（一行一段：P1<TAB>原文）
  work/glossary.csv 术语表骨架（术语候选，待填译名）

分段规则：空行分段；标题、图表题注、公式块、参考文献各自成类；段号顺序固定，
后续所有译文都按段号对齐，保证"段落全、不错位"。
仅用标准库；PDF 走 pdftotext → pypdf → PyMuPDF → 标准库兜底。
"""

import argparse
import json
import os
import re
import subprocess
import sys

TEXT_EXT = {".md", ".markdown", ".txt", ".tex"}
CAPTION = re.compile(r"^\s*(图|表|Figure|Fig\.?|Table|Scheme)\s*\d+", re.I)
HEADING = re.compile(r"^\s*(#{1,6}\s+\S|\d+(\.\d+)*\s+[A-Z\u4e00-\u9fff])")
FORMULA = re.compile(r"(\$[^$]+\$|\\\(.+?\\\)|\\begin\{(equation|align|eqnarray)\})")


def say(msg=""):
    try:
        sys.stdout.write(str(msg) + "\n")
    except UnicodeEncodeError:
        sys.stdout.buffer.write((str(msg) + "\n").encode("utf-8", "replace"))


def read_text(p, default=""):
    if not os.path.isfile(p):
        return default
    with open(p, "r", encoding="utf-8-sig") as fh:
        return fh.read()


def pdf_text(path):
    for cmd in (["pdftotext", "-layout", "-enc", "UTF-8", path, "-"],):
        try:
            out = subprocess.run(cmd, capture_output=True, timeout=180)
            if out.returncode == 0:
                t = out.stdout.decode("utf-8", "replace")
                if len(t.strip()) > 40:
                    return t.replace("\f", "\n\n")
        except Exception:  # noqa: BLE001
            pass
    try:
        from pypdf import PdfReader
        return "\n\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
    except Exception:  # noqa: BLE001
        return ""


def lang_of(text):
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if cjk > max(20, latin * 0.3):
        return "zh"
    return "en"


def classify(text):
    t = (text or "").strip()
    if re.match(r"^\s*(?:\d{1,4}\s*$|\d{1,4}\s+Page\s+\d+|Page\s+\d+\s*(?:of|/)\s*\d+|第\s*\d+\s*页)", t, re.I):
        return "footer"
    if re.match(r"^(#|\d+(\.\d+)*\s+\S|Abstract|Introduction|Methods?|Results?|Discussion|Conclusions?|References|摘要|引言|方法|结果|讨论|结论|参考文献)", t, re.I):
        return "heading"
    if CAPTION.match(t):
        return "caption"
    if re.match(r"^\s*(\[\d+\]|\d+\.)\s+\S", t) and len(t) < 400:
        return "reference"
    if re.match(r"^\s*(\$|\\begin\{(equation|align))", t):
        return "formula"
    return "para"


def split_units(text):
    units = []
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    for b in blocks:
        lines = [l for l in b.splitlines() if l.strip()]
        if not lines:
            continue
        kind = "para"
        if all(HEADING.match(l) for l in lines) and len(lines) == 1:
            kind = "heading"
        elif CAPTION.match(lines[0]):
            kind = "caption"
        elif all(l.strip().startswith(("$", "\\(", "\\begin")) for l in lines):
            kind = "formula"
        elif re.match(r"^\s*(\[\d+\]|\d+\.)\s+\S", lines[0]) and len(lines) == 1:
            kind = "reference"
        units.append({"id": "P%d" % (len(units) + 1), "kind": kind, "text": b,
                      "lang": lang_of(b)})
    return units


def glossary_candidates(units):
    text = "\n".join(u["text"] for u in units)
    cands = {}
    for m in re.finditer(r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})", text):
        t = m.group(1)
        cands[t] = cands.get(t, 0) + 1
    for m in re.finditer(r"([A-Z]{2,6})\s*\(([A-Za-z][A-Za-z\s\-]{2,40})\)", text):
        cands[m.group(1)] = cands.get(m.group(1), 0) + 1
    out = [{"term": k, "count": v} for k, v in sorted(cands.items(), key=lambda x: -x[1]) if v >= 2]
    return out[:40]


def main():
    ap = argparse.ArgumentParser(description="切分原文并抽术语候选")
    ap.add_argument("--input", default="")
    ap.add_argument("--work", default="/app/work" if os.path.isdir("/app") else "./work")
    ap.add_argument("--scaffold", action="store_true")
    ap.add_argument("--show", default="")
    args = ap.parse_args()

    work = args.work
    os.makedirs(work, exist_ok=True)
    upath = os.path.join(work, "units.json")

    if args.show:
        d = json.loads(read_text(upath, "{}") or "{}")
        for u in d.get("units", []):
            if u["id"] == args.show:
                say(json.dumps(u, ensure_ascii=False, indent=1))
                return 0
        say("找不到 %s" % args.show)
        return 1

    input_dir = args.input
    if not input_dir:
        for cand in ("/input", "./input", "."):
            if os.path.isdir(cand):
                input_dir = cand
                break
    case = {}
    cp = os.path.join(input_dir, "case.json")
    if os.path.isfile(cp):
        try:
            case = json.loads(read_text(cp))
        except Exception:  # noqa: BLE001
            pass
    case_id = ""
    for k in ("case_id", "caseId", "id"):
        if isinstance(case.get(k), (str, int)) and str(case.get(k)).strip():
            case_id = str(case[k])
            break

    cands = []
    for dp, dn, fn in os.walk(input_dir):
        for name in fn:
            p = os.path.join(dp, name)
            ext = os.path.splitext(name)[1].lower()
            if ext in TEXT_EXT and name.lower() != "task.md":
                cands.append((os.path.getsize(p), p, "text"))
            elif ext == ".pdf":
                cands.append((os.path.getsize(p), p, "pdf"))
    if not cands:
        say("没有找到可翻译的原文（.md/.txt/.tex/.pdf）")
        return 3
    _, src, kind = sorted(cands)[-1]
    method = "text"
    if kind == "pdf":
        import pdf_layout
        paras, method = pdf_layout.extract_paragraphs(src)
        text = "\n\n".join(t for _, t in paras)
        units = []
        for i, (pg, t) in enumerate(paras, start=1):
            k = classify(t)
            if k == "footer":
                continue
            units.append({"id": "P%d" % (len(units) + 1), "kind": k, "text": t, "lang": "en", "page": pg})
    else:
        text = read_text(src)
        units = split_units(text)
    if not text.strip():
        say("原文解析为空：可能是扫描件或字体编码问题，请先 OCR")
        return 3
    src_lang = lang_of(text)
    tgt_lang = "zh" if src_lang == "en" else "en"
    for u in units:
        u["lang"] = src_lang

    data = {
        "schema": "paper-translator/units/v1",
        "case_id": case_id,
        "case": case,
        "source": os.path.relpath(src, input_dir).replace(os.sep, "/"),
        "method": method,
        "source_lang": src_lang,
        "target_lang": tgt_lang,
        "units": units,
        "glossary_candidates": glossary_candidates(units),
    }
    with open(upath, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(work, "units.txt"), "w", encoding="utf-8") as fh:
        for u in units:
            fh.write("%s\t%s\n" % (u["id"], u["text"].replace("\n", " ")))

    if args.scaffold:
        gp = os.path.join(work, "glossary.csv")
        if not os.path.exists(gp):
            with open(gp, "w", encoding="utf-8") as fh:
                fh.write("term_id,source_term,target_term,variants,note\n")
                for i, c in enumerate(data["glossary_candidates"][:15], start=1):
                    fh.write("T%d,%s,,,\n" % (i, c["term"]))
        for name, body in (("manual_confirm.md", "# 需人工确认\n\n- \n"),
                           ("translations.jsonl", "")):
            p = os.path.join(work, name)
            if not os.path.exists(p):
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(body)

    say(json.dumps({
        "units_json": upath, "case_id": case_id,
        "source": data["source"], "source_lang": src_lang, "target_lang": tgt_lang,
        "units": len(units),
        "kinds": {k: sum(1 for u in units if u["kind"] == k) for k in
                  ("heading", "para", "caption", "formula", "reference")},
        "glossary_candidates": len(data["glossary_candidates"]),
        "next": "把译文写进 work/translations.jsonl（一行 {id,text}），再运行 verify.py",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
