#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_result.py — assemble /app/output/result.json for a paper-to-PPT case.

Fills every output_contract field declared by /input/case.json with the best
matching generated artifact, records honest status/sources/uncertainty/
changelog, and lists anything the pipeline could not determine in not_answered.

Usage:
  python build_result.py --case /input/case.json --task /input/task.md \
      --plan /app/work/deck_plan.json --pptx /app/output/deck.pptx \
      --render /app/output/render/render_report.json \
      --media /app/work/media/media_map.json \
      --structured /app/work/parse/structured/<case>.json \
      --out /app/output/result.json
"""
import argparse
import datetime as dt
import json
import os


def load(path):
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def rel(path, base):
    try:
        return os.path.relpath(path, base).replace("\\", "/")
    except ValueError:
        return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--task", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--media", default=None)
    ap.add_argument("--structured", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--outdir", default=None, help="directory for relative paths")
    args = ap.parse_args()

    case = load(args.case) or {}
    task_text = open(args.task, encoding="utf-8").read() if os.path.exists(args.task) else ""
    plan = load(args.plan) or {"slides": []}
    render = load(args.render) or {}
    media_map = load(args.media) or []
    structured = load(args.structured) or {}

    outdir = args.outdir or os.path.dirname(os.path.abspath(args.out))

    slides = plan.get("slides", [])
    evidence_mapping = []
    for i, s in enumerate(slides):
        evidence_mapping.append({
            "slide_index": i + 1,
            "title": s.get("title", ""),
            "kind": s.get("kind", "content"),
            "evidence": s.get("evidence", []),
        })
    speaker_notes = {i + 1: s.get("notes", []) for i, s in enumerate(slides)}

    results = {
        "presentation_pptx": rel(args.pptx, outdir),
        "presentation_pdf": render.get("pdf") and rel(render["pdf"], outdir),
        "preview_pngs": [rel(p, outdir) for p in render.get("pngs", [])],
        "slide_count": len(slides),
        "deck_plan": plan,
        "evidence_mapping": evidence_mapping,
        "speaker_notes": speaker_notes,
        "media": media_map,
        "render": render,
        "structured_source": rel(args.structured, outdir) if args.structured else None,
    }

    # best-effort mapping of the platform's output_contract fields
    contract = case.get("output_contract", {})
    mapping = {}
    for key in contract.keys():
        kl = key.lower()
        if "ppt" in kl or "presentation" in kl or "演示" in key or "deck" in kl:
            mapping[key] = results["presentation_pptx"]
        elif "render" in kl or "preview" in kl or "渲染" in key or "导出" in key:
            mapping[key] = results["presentation_pdf"]
        elif "evidence" in kl or "证据" in key or "mapping" in kl or "source" in kl:
            mapping[key] = evidence_mapping
        elif "note" in kl or "讲稿" in key or "备注" in key or "script" in kl:
            mapping[key] = speaker_notes
        elif "slide" in kl or "页" in key or "structure" in kl:
            mapping[key] = [{"index": i + 1, "title": s.get("title"),
                             "kind": s.get("kind")} for i, s in enumerate(slides)]
        elif "mainline" in kl or "主线" in key or "outline" in kl:
            mapping[key] = plan.get("mainline", plan.get("meta", {}))
        else:
            mapping[key] = None

    not_answered = [k for k, v in mapping.items() if v is None]
    uncertainty = []
    for m in media_map:
        if m.get("confidence", "") != "exact":
            uncertainty.append({"item": m.get("label"), "note": "media region is a heuristic crop",
                                "page": m.get("page"), "bbox": m.get("bbox_pt")})
    if not render.get("ok"):
        uncertainty.append({"item": "rendered preview", "note": render.get("error", "not produced")})
    for s in slides:
        if not s.get("evidence"):
            uncertainty.append({"item": s.get("title", ""), "note": "slide lacks page-level evidence"})

    result = {
        "case_id": case.get("case_id") or case.get("id"),
        "status": "partial" if (not_answered or uncertainty) else "complete",
        "results": results,
        "output_contract": mapping,
        "not_answered": [{"field": k, "reason": "pipeline could not determine this field automatically"}
                         for k in not_answered],
        "evidence": evidence_mapping,
        "uncertainty": uncertainty,
        "changelog": [{"time": dt.datetime.now(dt.timezone.utc).isoformat(),
                       "change": "assembled result.json from deck plan, pptx, render and media artifacts"}],
        "produced_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print("[build_result] wrote %s (slides=%d, not_answered=%d)" %
          (args.out, len(slides), len(not_answered)))


if __name__ == "__main__":
    main()
