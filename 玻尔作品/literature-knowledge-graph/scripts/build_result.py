#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_result.py — assemble /app/output/result.json.

Fills the case's output_contract fields best-effort by key-name hints, then
attaches the graph, queries, evidence map and honest status/uncertainty/changelog.
Fields the agent did not produce are listed in not_answered rather than guessed.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys


def load_json(path):
    if path and os.path.isfile(path):
        return json.load(open(path, encoding="utf-8"))
    return None


def hint_match(key):
    k = key.lower()
    table = [
        ("graph", ["graph", "图谱", "knowledge_graph", "kg"]),
        ("nodes", ["node", "节点", "entity", "实体"]),
        ("edges", ["edge", "边", "relation", "关系", "triple", "三元组"]),
        ("queries", ["quer", "查询", "question", "问题"]),
        ("evidence", ["evidence", "证据", "source", "来源", "溯源"]),
        ("alignment", ["align", "对齐", "合并", "merge", "归一"]),
        ("summary", ["summary", "摘要", "概览", "统计"]),
    ]
    for out_key, keys in table:
        if any(x in k for x in keys):
            return out_key
    return None


def build_payload(graph, queries, evidence, summary, corpus):
    return {
        "graph": graph,
        "nodes": graph.get("nodes", []) if graph else [],
        "edges": graph.get("edges", []) if graph else [],
        "alignments": graph.get("alignments", []) if graph else [],
        "alignment": graph.get("alignments", []) if graph else [],
        "queries": queries,
        "evidence": evidence,
        "summary": summary,
        "corpus": corpus,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--task", default="/input/task.md")
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--graph", required=True)
    ap.add_argument("--queries", required=True)
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--summary", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    case = load_json(args.case) or {}
    corpus = load_json(args.corpus) or {}
    graph = load_json(args.graph)
    queries = load_json(args.queries)
    evidence = load_json(args.evidence)
    summary = load_json(args.summary)

    payload = build_payload(graph, queries, evidence, summary, corpus)
    contract = case.get("output_contract", case.get("outputContract", {}))
    if isinstance(contract, dict):
        result = {"case_id": case.get("case_id", case.get("id"))}
        for key in contract.keys():
            hit = hint_match(key)
            result[key] = payload.get(hit) if hit else None
    else:
        result = {"case_id": case.get("case_id", case.get("id"))}

    # honest top-level status
    not_answered = [k for k, v in (result.items() if isinstance(result, dict) else [])
                    if v is None]
    errors = graph.get("meta", {}).get("errors", []) if graph else []
    if errors:
        status = "partial"
    elif not_answered:
        status = "partial"
    else:
        status = "success"

    result.setdefault("status", status)
    result["sources"] = corpus.get("sources", []) if corpus else []
    result["uncertainty"] = []
    if not_answered:
        result["uncertainty"].append({"kind": "not_answered",
                                      "fields": not_answered,
                                      "note": "output_contract fields not produced by this run"})
    result["changelog"] = [{
        "at": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
        "note": "knowledge-graph pipeline: parse -> plan -> build_graph -> query -> export",
    }]

    os.makedirs(args.out, exist_ok=True)
    out_path = os.path.join(args.out, "result.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print("[build_result] status=%s not_answered=%s -> %s" %
          (status, not_answered, out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
