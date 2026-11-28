#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""query.py — run the graph queries declared in the plan against graph.json.

Each query carries a structural pattern. Two pattern shapes are supported:
  edge pattern:  {"subject_type","predicate","object_type"}  -> matching edges
  node pattern:  {"node_type","name_contains"}               -> matching nodes

For every match the output includes the endpoint nodes (with canonical name and
mentions) and the edge evidence, so a result is directly traceable to the paper.
Queries are the ones actually declared and executed; this script adds nothing new.
"""
import argparse
import json
import os
import sys


def node_index(graph):
    return {n["id"]: n for n in graph["nodes"]}


def edge_matches(edge, pat, nodes):
    subj = nodes.get(edge["subject"], {})
    obj = nodes.get(edge["object"], {})
    if pat.get("subject_type") and subj.get("type") != pat["subject_type"]:
        return False
    if pat.get("predicate") and edge.get("predicate") != pat["predicate"]:
        return False
    if pat.get("object_type") and obj.get("type") != pat["object_type"]:
        return False
    return True


def run(graph):
    nodes = node_index(graph)
    edges = graph.get("edges", [])
    alignments = graph.get("alignments", [])
    results = []
    for q in graph.get("queries", []):
        pat = q.get("pattern", {})
        matches = []
        if "node_type" in pat:
            for n in graph["nodes"]:
                if n.get("type") != pat.get("node_type"):
                    continue
                name = pat.get("name_contains")
                if name and name.lower() not in (n.get("canonical", "") + " " + " ".join(n.get("aliases", []))).lower():
                    continue
                matches.append({"node": n["id"], "canonical": n.get("canonical"),
                                "type": n.get("type"), "mentions": n.get("mentions", [])})
        else:
            for e in edges:
                if edge_matches(e, pat, nodes):
                    matches.append({
                        "edge": e["id"], "subject": e["subject"],
                        "predicate": e["predicate"], "object": e["object"],
                        "conditions": e.get("conditions", []),
                        "evidence_strength": e.get("evidence_strength"),
                        "evidence": e.get("evidence", []),
                        "subject_name": nodes.get(e["subject"], {}).get("canonical"),
                        "object_name": nodes.get(e["object"], {}).get("canonical"),
                    })
        unresolved = []
        if not matches:
            unresolved.append("no match for pattern %s" % json.dumps(pat, ensure_ascii=False))
        results.append({
            "id": q.get("id"), "question": q.get("question"),
            "pattern": pat, "match_count": len(matches),
            "matches": matches, "unresolved": unresolved,
        })
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--graph", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    graph = json.load(open(args.graph, encoding="utf-8"))
    results = run(graph)
    os.makedirs(args.out, exist_ok=True)
    out = {"query_count": len(results), "queries": results}
    with open(os.path.join(args.out, "query_results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("[query] %d queries executed" % len(results))
    for r in results:
        print("  %s: %d match%s %s" % (r["id"], r["match_count"],
                                       "" if r["match_count"] == 1 else "es", r["question"][:60]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
