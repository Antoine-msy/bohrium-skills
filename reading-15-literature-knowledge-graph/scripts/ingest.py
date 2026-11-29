#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ingest.py — 读入两篇论文语料，生成统一的 papers.json（供抽取/校验/建图使用）。

输入（/input 目录）：
  corpus-manifest.json   两篇论文的 DOI/作者/来源哈希/许可证
  material.json          两篇正文段落的汇总索引
  primary-material.json  第一篇论文正文（根 DOI/title/authors 属于它）
  secondary-material.json 第二篇论文正文（独立 DOI，不得套用第一篇元数据）

输出：
  work/papers.json  {papers:[{paper:"primary"|"secondary", meta:{...}, paragraphs:[{id,text}]}]}

关键约束：
  * source_id 只取 primary/secondary；paragraph_id 是组织方 JATS 段落 ID，不是 PDF 页码。
  * 根 DOI/title/authors 只属于 primary；secondary 有自己的元数据，绝不复用 primary 的。
"""

import argparse
import json
import os
import re
import sys


def say(m=""):
    sys.stdout.write(str(m) + "\n")


def read_json(p):
    with open(p, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def paragraphs_of(material, key):
    """从 material 里抽出正文段落：容忍多种形态。"""
    out = []
    body = material.get(key, material)
    if isinstance(body, dict):
        for k in ("paragraphs", "sections", "content"):
            if isinstance(body.get(k), list):
                body = body[k]
                break
    if isinstance(body, str):
        return [{"id": "p0", "text": body}]
    if isinstance(body, list):
        for item in body:
            if isinstance(item, str):
                out.append({"id": "p%d" % len(out), "text": item})
            elif isinstance(item, dict):
                pid = item.get("id") or item.get("paragraph_id") or item.get("para_id") or ("p%d" % len(out))
                text = item.get("text") or item.get("content") or item.get("body") or ""
                if isinstance(text, str) and text.strip():
                    out.append({"id": str(pid), "text": text})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input" if os.path.isdir("/app") else "./input")
    ap.add_argument("--work", default="/app/work" if os.path.isdir("/app") else "./work")
    args = ap.parse_args()

    ip, wp = args.input, args.work
    os.makedirs(wp, exist_ok=True)

    manifest = read_json(os.path.join(ip, "corpus-manifest.json")) if os.path.isfile(os.path.join(ip, "corpus-manifest.json")) else {}
    primary = read_json(os.path.join(ip, "primary-material.json")) if os.path.isfile(os.path.join(ip, "primary-material.json")) else {}
    secondary = read_json(os.path.join(ip, "secondary-material.json")) if os.path.isfile(os.path.join(ip, "secondary-material.json")) else {}
    material = read_json(os.path.join(ip, "material.json")) if os.path.isfile(os.path.join(ip, "material.json")) else {}

    def meta_for(key):
        m = {}
        if isinstance(manifest, dict):
            for k in ("papers", "documents", "corpus", "items"):
                if isinstance(manifest.get(k), list):
                    for it in manifest[k]:
                        if isinstance(it, dict) and it.get("id") == key:
                            m = it
                    if not m and len(manifest[k]) >= (1 if key == "primary" else 2):
                        idx = 0 if key == "primary" else 1
                        if isinstance(manifest[k][idx], dict):
                            m = manifest[k][idx]
        if key == "primary" and isinstance(manifest, dict) and not m:
            for f in ("doi", "title", "authors", "license", "source_hash"):
                if manifest.get(f) is not None:
                    m.setdefault(f, manifest[f])
        if not m and key == "secondary":
            m = {"note": "secondary 元数据未在 manifest 中单独列出；以 secondary-material.json 自身的 meta 为准"}
        return m

    papers = [
        {"paper": "primary", "meta": meta_for("primary"),
         "paragraphs": paragraphs_of(primary, "primary")},
        {"paper": "secondary", "meta": meta_for("secondary"),
         "paragraphs": paragraphs_of(secondary, "secondary")},
    ]
    # 兜底：primary/secondary 取不到就用 material 里的分段
    if not papers[0]["paragraphs"] and isinstance(material, dict):
        papers[0]["paragraphs"] = paragraphs_of(material, "primary")
        papers[1]["paragraphs"] = paragraphs_of(material, "secondary")

    data = {"schema": "litkg/papers/v1", "papers": papers,
            "material_index": material if isinstance(material, dict) else {}}
    with open(os.path.join(wp, "papers.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)

    say(json.dumps({"papers": [{"paper": p["paper"], "meta_keys": list(p["meta"].keys()),
                                "paragraphs": len(p["paragraphs"])} for p in papers],
                    "next": "写 work/entities.jsonl、work/relations.jsonl、work/alignment.jsonl、work/queries.jsonl，再跑 validate.py"},
                    ensure_ascii=False, indent=2))
    return 0 if any(p["paragraphs"] for p in papers) else 3


if __name__ == "__main__":
    sys.exit(main())
