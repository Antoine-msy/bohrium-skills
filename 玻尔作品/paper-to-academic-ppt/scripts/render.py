#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render.py — render a .pptx to PDF/PNG previews via LibreOffice headless.

Uses the platform's office-renderer (`soffice`) plus `pdftoppm` for PNG
thumbnails. If LibreOffice is absent the script exits 2 and reports the
missing tool rather than fabricating a preview.

Usage:
  python render.py --pptx deck.pptx --out out/render [--dpi 110]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys


def find(candidates):
    for name in candidates:
        p = shutil.which(name)
        if p:
            return p
    return None


def render(pptx, out_dir, dpi=110):
    os.makedirs(out_dir, exist_ok=True)
    soffice = find(["soffice", "libreoffice", "soffice.exe", "libreoffice.exe"])
    pdftoppm = find(["pdftoppm", "pdftoppm.exe"])
    if not soffice:
        return {"ok": False, "error": "office-renderer (soffice) not available"}
    base = os.path.splitext(os.path.basename(pptx))[0]
    # convert to PDF in out_dir
    cmd = [soffice, "--headless", "--norestore", "--convert-to", "pdf",
           "--outdir", out_dir, os.path.abspath(pptx)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    pdf = os.path.join(out_dir, base + ".pdf")
    if r.returncode != 0 or not os.path.exists(pdf):
        return {"ok": False, "error": "soffice conversion failed",
                "stderr": r.stderr.strip()[:400]}
    result = {"ok": True, "pdf": pdf, "pngs": []}
    if pdftoppm:
        pr = subprocess.run([pdftoppm, "-r", str(dpi), "-png", pdf,
                             os.path.join(out_dir, base)],
                            capture_output=True, text=True, timeout=300)
        if pr.returncode == 0:
            pngs = sorted(f for f in os.listdir(out_dir) if f.endswith(".png"))
            result["pngs"] = [os.path.join(out_dir, f) for f in pngs]
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dpi", type=int, default=110)
    args = ap.parse_args()
    res = render(args.pptx, args.out, args.dpi)
    json.dump(res, open(os.path.join(args.out, "render_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
