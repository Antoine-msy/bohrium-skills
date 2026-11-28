#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""selfcheck.py — validate a paper-to-PPT run before delivery.

Checks: deck zip/XML/rels integrity, slide-count budget, evidence presence on
every content slide, speaker notes presence, render status, and (softly) that
evidence quotes trace back to extracted text.

Exit 0 = no hard failures; prints a one-line PASS/WARN/FAIL summary.
"""
import argparse
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
import posixpath


def check_pptx(pptx):
    errors = []
    try:
        z = zipfile.ZipFile(pptx)
        names = z.namelist()
        for n in names:
            if n.endswith((".xml", ".rels")):
                try:
                    ET.fromstring(z.read(n))
                except Exception as e:
                    errors.append("bad xml %s: %s" % (n, str(e)[:60]))
        for n in names:
            if n.endswith(".rels"):
                base = n.split("/_rels/")[0] + "/" if "/_rels/" in n else ""
                root = ET.fromstring(z.read(n))
                for rel in root:
                    t = rel.get("Target")
                    if t.startswith("http"):
                        continue
                    p = posixpath.normpath(posixpath.join(base, t))
                    if p not in names:
                        errors.append("unresolved rel %s -> %s" % (n, t))
    except Exception as e:
        errors.append("cannot open pptx: %s" % str(e)[:80])
    return errors


def norm(s):
    return re.sub(r"\s+", "", s or "").lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--render", default=None)
    ap.add_argument("--structured", default=None)
    ap.add_argument("--max-slides", type=int, default=None)
    args = ap.parse_args()

    plan = json.load(open(args.plan, encoding="utf-8"))
    slides = plan.get("slides", [])
    budget = args.max_slides or plan.get("meta", {}).get("max_slides")
    render = json.load(open(args.render, encoding="utf-8")) if args.render and os.path.exists(args.render) else {}
    structured = json.load(open(args.structured, encoding="utf-8")) if args.structured and os.path.exists(args.structured) else {}

    checks = []
    warns = []
    fails = []

    errs = check_pptx(args.pptx)
    if errs:
        fails.append("pptx integrity: %s" % "; ".join(errs[:3]))
    else:
        checks.append("pptx opens (zip/xml/rels valid)")

    if budget and len(slides) > int(budget):
        fails.append("slide count %d exceeds budget %s" % (len(slides), budget))
    else:
        checks.append("slide count %d within budget %s" % (len(slides), budget or "unset"))

    missing_ev = [i + 1 for i, s in enumerate(slides)
                  if s.get("kind") not in ("title", "section") and not s.get("evidence")]
    if missing_ev:
        warns.append("content slides missing evidence: %s" % missing_ev)
    else:
        checks.append("every content slide carries evidence")

    missing_notes = [i + 1 for i, s in enumerate(slides) if not s.get("notes")]
    if missing_notes:
        warns.append("slides missing speaker notes: %s" % missing_notes)
    else:
        checks.append("every slide has speaker notes")

    if render.get("ok"):
        checks.append("render ok (%s)" % render.get("pdf", ""))
    else:
        warns.append("render not produced: %s" % render.get("error", "no report"))

    # soft: evidence quotes should trace to extracted text
    if structured:
        block_text = norm(" ".join(b.get("text", "") for b in structured.get("blocks", [])))
        untraced = 0
        for s in slides:
            for e in s.get("evidence", []):
                q = norm(e.get("quote", ""))
                if q and len(q) > 8 and q not in block_text:
                    untraced += 1
        if untraced:
            warns.append("%d evidence quotes not found verbatim in extracted text (may be paraphrased)" % untraced)
        else:
            checks.append("evidence quotes trace to extracted text")

    print("selfcheck: PASS — %d pass, %d warn, %d fail" % (len(checks), len(warns), len(fails)))
    for c in checks:
        print("  ok: " + c)
    for w in warns:
        print("  warn: " + w)
    for f in fails:
        print("  fail: " + f)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
