#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reproduce.py — 评测入口：把 /input 下的 PDF 解析成结构化结果。

用法：
  python3 src/reproduce.py --input /input --out execution/results
输出：
  <out>/document.json、<out>/document.md、<out>/tables/*.md
  stdout 即本次运行日志（评测会收进 execution/run.log）
"""

import argparse
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import parse_pdf  # noqa: E402


def log(msg):
    print("[%s] %s" % (datetime.datetime.now().strftime("%H:%M:%S"), msg), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--out", default=os.path.join(ROOT, "execution", "results"))
    ap.add_argument("--max-pages", type=int, default=200)
    args = ap.parse_args()

    log("start input=%s out=%s" % (args.input, args.out))
    src = args.input
    if os.path.isdir(src):
        pdfs = [os.path.join(src, f) for f in os.listdir(src) if f.lower().endswith(".pdf")]
        if not pdfs:
            log("no PDF found in %s" % src)
            return 3
        src = sorted(pdfs)[0]
    log("source=%s" % src)

    os.makedirs(os.path.join(args.out, "tables"), exist_ok=True)
    doc = parse_pdf.parse(src, args.max_pages)
    with open(os.path.join(args.out, "document.json"), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, "document.md"), "w", encoding="utf-8") as fh:
        fh.write(parse_pdf.to_markdown(doc))
    for t in doc["tables"]:
        with open(os.path.join(args.out, "tables", "%s.md" % t["id"]), "w", encoding="utf-8") as fh:
            fh.write(t["markdown"] + "\n")

    blocks = sum(len(p["blocks"]) for p in doc["pages"])
    log("method=%s pages=%d blocks=%d tables=%d sections=%d" %
        (doc["method"], len(doc["pages"]), blocks, len(doc["tables"]), len(doc["sections"])))
    for w in doc["warnings"]:
        log("warning: %s" % w)
    log("done -> %s" % os.path.join(args.out, "document.json"))
    if not doc["pages"]:
        log("no text layer: this PDF likely needs OCR")
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
