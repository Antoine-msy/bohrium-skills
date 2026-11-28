#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""export.py — write the graph to readable, reusable formats.

Outputs:
  graph.graphml      standard GraphML (nodes + directed edges with type/predicate)
  graph.mermaid.md   Mermaid flowchart for inline rendering
  graph_summary.json node/edge counts, type distribution, alignment audit
"""
import argparse
import json
import os
import sys


def graphml(graph):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
             '<key id="type" for="node" attr.name="type" attr.type="string"/>',
             '<key id="canonical" for="node" attr.name="canonical" attr.type="string"/>',
             '<key id="predicate" for="edge" attr.name="predicate" attr.type="string"/>',
             '<graph id="G" edgedefault="directed">']
    for n in graph["nodes"]:
        lab = (n.get("canonical", "") or n["id"]).replace("&", "&amp;").replace("<", "&lt;")
        typ = (n.get("type", "") or "").replace("&", "&amp;")
        lines.append('  <node id="%s"><data key="canonical">%s</data>'
                     '<data key="type">%s</data></node>' % (n["id"], lab, typ))
    for e in graph["edges"]:
        pred = (e.get("predicate", "") or "").replace("&", "&amp;")
        lines.append('  <edge source="%s" target="%s"><data key="predicate">%s</data></edge>'
                     % (e["subject"], e["object"], pred))
    lines.append('</graph></graphml>')
    return "\n".join(lines) + "\n"


def mermaid(graph):
    lines = ["```mermaid", "flowchart LR"]
    node_key = {n["id"]: n for n in graph["nodes"]}
    for n in graph["nodes"]:
        lab = (n.get("canonical", "") or n["id"]).replace('"', "'")
        lines.append('  %s["%s<br/>%s"]' % (n["id"], lab, n.get("type", "")))
    for e in graph["edges"]:
        subj = e["subject"]; obj = e["object"]
        if subj in node_key and obj in node_key:
            lines.append('  %s -->|%s| %s' % (subj, e.get("predicate", ""), obj))
    lines.append("```")
    return "\n".join(lines) + "\n"


def summary(graph):
    from collections import Counter
    types = Counter(n.get("type", "other") for n in graph["nodes"])
    preds = Counter(e.get("predicate", "?") for e in graph["edges"])
    strengths = Counter(e.get("evidence_strength", "?") for e in graph["edges"])
    return {
        "node_count": len(graph["nodes"]),
        "edge_count": len(graph["edges"]),
        "alignment_count": len(graph.get("alignments", [])),
        "query_count": len(graph.get("queries", [])),
        "node_type_distribution": dict(types),
        "predicate_distribution": dict(preds),
        "evidence_strength_distribution": dict(strengths),
        "alignments": graph.get("alignments", []),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--graph", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    graph = json.load(open(args.graph, encoding="utf-8"))
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "graph.graphml"), "w", encoding="utf-8") as f:
        f.write(graphml(graph))
    with open(os.path.join(args.out, "graph.mermaid.md"), "w", encoding="utf-8") as f:
        f.write(mermaid(graph))
    with open(os.path.join(args.out, "graph_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary(graph), f, ensure_ascii=False, indent=1)
    print("[export] graph.graphml + graph.mermaid.md + graph_summary.json ->", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
