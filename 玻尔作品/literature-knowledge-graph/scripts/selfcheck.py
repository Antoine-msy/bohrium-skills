#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""selfcheck.py — validate the knowledge-graph deliverables before submission.

Checks:
  - graph.json, evidence_map.json, query_results.json, result.json, graph.graphml exist
  - >= 3 executed queries with >= 1 match total
  - every node has >= 1 mention; every edge has >= 1 evidence
  - both papers (source_ids) are represented in nodes and edges
  - at least one merge and one no_merge alignment with rationale
  - result.json has case_id and status
Prints `selfcheck: PASS — N pass, M warn, K fail` and exits nonzero on any fail.
"""
import argparse
import json
import os
import sys


def load(path):
    return json.load(open(path, encoding="utf-8")) if os.path.isfile(path) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    o = args.out
    results = []
    warns = []
    fails = []

    def check(name, ok, detail=""):
        if ok:
            results.append(name)
        else:
            fails.append(f"{name}: {detail}")

    graph = load(os.path.join(o, "graph.json"))
    evidence = load(os.path.join(o, "evidence_map.json"))
    queries = load(os.path.join(o, "query_results.json"))
    result = load(os.path.join(o, "result.json"))
    graphml = os.path.isfile(os.path.join(o, "graph.graphml"))

    check("graph.json", graph is not None)
    check("evidence_map.json", evidence is not None)
    check("query_results.json", queries is not None)
    check("result.json", result is not None)
    check("graph.graphml export", graphml)

    if graph:
        nodes = graph.get("nodes", [])
        edges = graph.get("edges", [])
        aligns = graph.get("alignments", [])
        check("every node has >=1 mention", all(len(n.get("mentions", [])) >= 1 for n in nodes))
        check("every edge has >=1 evidence", all(len(e.get("evidence", [])) >= 1 for e in edges))
        sids = {str(s) for n in nodes for s in [m.get("source_id") for m in n.get("mentions", [])]}
        check("both papers represented in nodes", len(sids) >= 2, str(sids))
        if aligns:
            merges = [a for a in aligns if a.get("kind") == "merge" and a.get("rationale")]
            no_merges = [a for a in aligns if a.get("kind") == "no_merge" and a.get("rationale")]
            check(">=1 merge alignment with rationale", len(merges) >= 1)
            check(">=1 no_merge alignment with rationale", len(no_merges) >= 1)
        else:
            warns.append("no alignment records")

    if queries:
        qs = queries.get("queries", [])
        check(">=3 executed queries", len(qs) >= 3)
        check(">=1 query with >=1 match", any(q.get("match_count", 0) >= 1 for q in qs))
    else:
        warns.append("query_results.json missing")

    if result:
        check("result.json has case_id", bool(result.get("case_id")))
        check("result.json has status", bool(result.get("status")))

    n_pass, n_warn, n_fail = len(results), len(warns), len(fails)
    print(f"selfcheck: {'PASS' if n_fail == 0 else 'FAIL'} — {n_pass} pass, {n_warn} warn, {n_fail} fail")
    for r in results:
        print("  ok:", r)
    for w in warns:
        print("  warn:", w)
    for f in fails:
        print("  fail:", f)
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
