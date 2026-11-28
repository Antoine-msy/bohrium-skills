#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""parse_materials.py — normalize the JATS-derived corpus into a block index.

Inputs (paths may be supplied explicitly; defaults follow the platform layout):
  /input/corpus-manifest.json   per-source metadata (DOI, authors, hash, license)
  /input/material.json          aggregate paragraph index across both papers
  /input/primary-material.json  paper #1 paragraphs
  /input/secondary-material.json  paper #2 paragraphs

Outputs:
  <out>/blocks.jsonl   one JSON object per paragraph:
      {"source_id","paragraph_id","section","text"}
  <out>/corpus.json    {"sources":[{source_id,doi,title,authors,license,source_hash}],
                        "paragraph_count": N, "root_source": "primary"}

The parser is tolerant of common key variants (id/pid/paragraph_id, body/text,
source_id/paper/source). It never infers paper #2 metadata from paper #1's root
fields. Exit codes: 0 ok, 2 missing required file, 3 unreadable/empty.
"""
import argparse
import json
import os
import sys

KEY_META = {
    "source_id": ["source_id", "sourceId", "paper_id", "paperId", "id", "source"],
    "doi": ["doi", "DOI"],
    "title": ["title", "article_title", "article-title"],
    "authors": ["authors", "author"],
    "license": ["license", "licence"],
    "source_hash": ["source_hash", "sourceHash", "hash", "sha256"],
}
KEY_PARA = {
    "paragraph_id": ["paragraph_id", "paragraphId", "pid", "id", "para_id"],
    "section": ["section", "section_title", "section-title", "type"],
    "text": ["text", "body", "content", "paragraph", "p"],
}


def first(obj, keys):
    for k in keys:
        if k in obj and obj[k] not in (None, ""):
            return obj[k]
    return None


def pick_source_id(obj, fallback=None):
    v = first(obj, KEY_META["source_id"])
    if v is None:
        return fallback
    return str(v)


def parse_source_file(path, fallback_id):
    data = json.load(open(path, encoding="utf-8"))
    if isinstance(data, list):
        data = data[0] if data else {}
    source = {
        "source_id": pick_source_id(data, fallback_id),
        "doi": first(data, KEY_META["doi"]),
        "title": first(data, KEY_META["title"]),
        "authors": first(data, KEY_META["authors"]),
        "license": first(data, KEY_META["license"]),
        "source_hash": first(data, KEY_META["source_hash"]),
    }
    paragraphs = None
    for key in ("paragraphs", "body", "blocks", "sections", "content"):
        v = data.get(key)
        if isinstance(v, list):
            paragraphs = v
            break
    if paragraphs is None:
        # single-document object may itself be one block list under "text"
        if "text" in data or "paragraph_id" in data:
            paragraphs = [data]
    return source, paragraphs


def extract_paragraph(obj, source_id):
    pid = first(obj, KEY_PARA["paragraph_id"])
    text = first(obj, KEY_PARA["text"])
    if pid is None or text is None:
        return None
    section = first(obj, KEY_PARA["section"])
    return {
        "source_id": str(source_id),
        "paragraph_id": str(pid),
        "section": (str(section) if section else "body"),
        "text": str(text).strip(),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", default="/input")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    manifest_path = os.path.join(args.input_dir, "corpus-manifest.json")
    material_path = os.path.join(args.input_dir, "material.json")
    primary_path = os.path.join(args.input_dir, "primary-material.json")
    secondary_path = os.path.join(args.input_dir, "secondary-material.json")

    os.makedirs(args.out, exist_ok=True)
    sources = []
    blocks = []

    # 1) metadata from manifest (or from the per-paper files)
    if os.path.isfile(manifest_path):
        manifest = json.load(open(manifest_path, encoding="utf-8"))
        src_list = manifest.get("sources") or manifest.get("papers") or []
        for s in src_list:
            if isinstance(s, dict):
                sources.append({
                    "source_id": pick_source_id(s),
                    "doi": first(s, KEY_META["doi"]),
                    "title": first(s, KEY_META["title"]),
                    "authors": first(s, KEY_META["authors"]),
                    "license": first(s, KEY_META["license"]),
                    "source_hash": first(s, KEY_META["source_hash"]),
                })

    # 2) paragraphs: prefer material.json aggregate index
    paragraph_container = None
    if os.path.isfile(material_path):
        mat = json.load(open(material_path, encoding="utf-8"))
        paragraph_container = mat.get("paragraphs") or mat.get("body") or mat.get("blocks")
        if not sources and mat.get("sources"):
            for sid in mat["sources"]:
                if not any(s["source_id"] == str(sid) for s in sources):
                    sources.append({"source_id": str(sid), "doi": None, "title": None,
                                    "authors": None, "license": None, "source_hash": None})

    # 3) fall back to per-paper files if material.json absent
    per_paper = []
    if paragraph_container is None:
        for path, fid in ((primary_path, "primary"), (secondary_path, "secondary")):
            if os.path.isfile(path):
                src, paras = parse_source_file(path, fid)
                if src and not any(s["source_id"] == src["source_id"] for s in sources):
                    sources.append(src)
                if paras:
                    per_paper.append((src or {"source_id": fid}, paras))

    if paragraph_container is not None:
        for obj in paragraph_container:
            sid = first(obj, KEY_META["source_id"])
            if sid is None:
                print("[parse_materials] paragraph missing source_id: %r" % (list(obj)[:4]),
                      file=sys.stderr)
                continue
            b = extract_paragraph(obj, sid)
            if b:
                blocks.append(b)
    else:
        for src, paras in per_paper:
            for obj in paras:
                b = extract_paragraph(obj, src.get("source_id"))
                if b:
                    blocks.append(b)

    if not blocks:
        print("[parse_materials] no paragraphs extracted from %s" % args.input_dir, file=sys.stderr)
        return 3

    # normalize: source_id must be "primary"/"secondary" when recognizable
    sid_map = {}
    for i, s in enumerate(sources, 1):
        sid_map[s["source_id"]] = s["source_id"]
    used_sids = sorted({b["source_id"] for b in blocks})
    root_source = used_sids[0] if used_sids else "primary"

    corpus = {
        "sources": sources,
        "paragraph_count": len(blocks),
        "root_source": root_source,
        "source_ids": used_sids,
    }
    with open(os.path.join(args.out, "corpus.json"), "w", encoding="utf-8") as f:
        json.dump(corpus, f, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, "blocks.jsonl"), "w", encoding="utf-8") as f:
        for b in blocks:
            f.write(json.dumps(b, ensure_ascii=False) + "\n")
    print("[parse_materials] %d blocks from %s -> %s" % (len(blocks), used_sids, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
