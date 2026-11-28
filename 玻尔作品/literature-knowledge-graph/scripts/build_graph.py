#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_graph.py — validate an agent-written kg_plan.json against the block
index and materialize the graph, evidence map and alignment audit.

Inputs:
  --blocks  blocks.jsonl from parse_materials.py
  --plan    kg_plan.json (agent-authored nodes/edges/alignments/queries)
  --out     output directory

Outputs:
  graph.json        validated nodes + edges + alignments (with resolved mention text)
  evidence_map.json {nodes:{id:mentions}, edges:{id:evidence}, alignments:{id:evidence}}
  plan_report.json  validation errors/warnings count

Hard rules (exit 2 on failure):
  - node/edge ids unique; edge endpoints exist; predicate/type in vocabulary;
  - every node mention and edge evidence has source_id + paragraph_id + quote;
  - quote must appear verbatim (whitespace-normalized) in the cited paragraph;
  - source_id must be a real source, paragraph_id must be a real paragraph.
"""
import argparse
import json
import os
import re
import sys

ENTITY_TYPES = {"researcher", "material", "method", "task", "metric", "conclusion", "other"}
RELATION_TYPES = {"uses", "compares", "outperforms", "supports", "contradicts", "measures"}
EVIDENCE_STRENGTH = {"direct", "inferred", "unsupported"}


def norm(s):
    return re.sub(r"\s+", " ", str(s)).strip().lower()


def load_blocks(path):
    blocks = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            b = json.loads(line)
            blocks[(str(b["source_id"]), str(b["paragraph_id"]))] = b["text"]
    return blocks


def check_quote(blocks, source_id, para_id, quote):
    key = (str(source_id), str(para_id))
    if key not in blocks:
        return False, "no such (source_id, paragraph_id): %r" % (key,)
    text = blocks[key]
    q = norm(quote)
    if not q:
        return False, "empty quote"
    if q in norm(text):
        return True, ""
    # fall back: drop the trailing period in the quote (very common cut)
    if q.endswith(".") and q[:-1] in norm(text):
        return True, ""
    return False, "quote not found verbatim in paragraph"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    blocks = load_blocks(args.blocks)
    plan = json.load(open(args.plan, encoding="utf-8"))
    os.makedirs(args.out, exist_ok=True)

    errors, warnings = [], []
    nodes = plan.get("nodes", [])
    edges = plan.get("edges", [])
    alignments = plan.get("alignments", [])
    queries = plan.get("queries", [])

    node_ids, edge_ids = {}, {}
    seen_sids = sorted({k[0] for k in blocks})

    # ---- nodes ----
    for n in nodes:
        nid = n.get("id")
        if not nid:
            errors.append("node missing id")
            continue
        if nid in node_ids:
            errors.append("duplicate node id %s" % nid)
        node_ids[nid] = n
        if n.get("type") not in ENTITY_TYPES:
            errors.append("node %s: type %r not in %s" % (nid, n.get("type"), sorted(ENTITY_TYPES)))
        if not n.get("canonical"):
            errors.append("node %s: missing canonical name" % nid)
        for m in n.get("mentions", []):
            if not all(k in m for k in ("source_id", "paragraph_id", "quote")):
                errors.append("node %s: mention missing source_id/paragraph_id/quote" % nid)
                continue
            ok, why = check_quote(blocks, m["source_id"], m["paragraph_id"], m.get("quote", ""))
            if not ok:
                errors.append("node %s mention @%s/%s: %s" %
                              (nid, m["source_id"], m["paragraph_id"], why))

    # ---- edges ----
    for e in edges:
        eid = e.get("id")
        if not eid:
            errors.append("edge missing id")
            continue
        if eid in edge_ids:
            errors.append("duplicate edge id %s" % eid)
        edge_ids[eid] = e
        if e.get("subject") not in node_ids:
            errors.append("edge %s: subject %r not a node" % (eid, e.get("subject")))
        if e.get("object") not in node_ids:
            errors.append("edge %s: object %r not a node" % (eid, e.get("object")))
        if e.get("predicate") not in RELATION_TYPES:
            errors.append("edge %s: predicate %r not in %s" %
                          (eid, e.get("predicate"), sorted(RELATION_TYPES)))
        if e.get("evidence_strength") not in EVIDENCE_STRENGTH:
            errors.append("edge %s: evidence_strength %r invalid" % (eid, e.get("evidence_strength")))
        for ev in e.get("evidence", []):
            if not all(k in ev for k in ("source_id", "paragraph_id", "quote")):
                errors.append("edge %s: evidence missing source_id/paragraph_id/quote" % eid)
                continue
            ok, why = check_quote(blocks, ev["source_id"], ev["paragraph_id"], ev.get("quote", ""))
            if not ok:
                errors.append("edge %s evidence @%s/%s: %s" %
                              (eid, ev["source_id"], ev["paragraph_id"], why))

    # ---- alignments ----
    for a in alignments:
        aid = a.get("id", "?")
        if a.get("kind") not in ("merge", "no_merge"):
            errors.append("alignment %s: kind %r invalid" % (aid, a.get("kind")))
        for nid in a.get("node_ids", []):
            if nid not in node_ids:
                errors.append("alignment %s: node %r unknown" % (aid, nid))
        if not a.get("rationale"):
            warnings.append("alignment %s: no rationale" % aid)

    # ---- queries ----
    if len(queries) < 3:
        errors.append("at least 3 queries required, got %d" % len(queries))
    for q in queries:
        if not q.get("id") or not q.get("question"):
            errors.append("query missing id/question")

    # ---- cross-paper sanity ----
    def sources_of(nid):
        n = node_ids.get(nid, {})
        return {str(m.get("source_id")) for m in n.get("mentions", []) if m.get("source_id")}

    for a in alignments:
        if a.get("kind") == "merge":
            srcs = set()
            for nid in a.get("node_ids", []):
                srcs |= sources_of(nid)
            if len(srcs) < 2:
                warnings.append("merge %s is within a single paper (not cross-paper)" % a.get("id", "?"))

    report = {"errors": errors, "warnings": warnings,
              "nodes": len(nodes), "edges": len(edges),
              "alignments": len(alignments), "queries": len(queries),
              "sources": seen_sids}
    if errors:
        with open(os.path.join(args.out, "plan_report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
        print("[build_graph] FAILED: %d errors, %d warnings" % (len(errors), len(warnings)),
              file=sys.stderr)
        for e in errors[:30]:
            print("  -", e, file=sys.stderr)
        return 2

    # ---- apply merge alignments: consolidate nodes, remap edges ----
    canonical_map = {}
    resolved_alignments = []
    for a in alignments:
        if a.get("kind") == "merge":
            ids = [str(x) for x in a.get("node_ids", [])]
            if ids:
                canon = ids[0]
                for other in ids[1:]:
                    canonical_map[other] = canon
                resolved_alignments.append(dict(a, merged_into=canon))
        else:
            resolved_alignments.append(a)

    merged_nodes = {}
    for n in nodes:
        nid = canonical_map.get(str(n["id"]), str(n["id"]))
        if nid in merged_nodes:
            base = merged_nodes[nid]
            base["mentions"] = (base.get("mentions", []) or []) + (n.get("mentions", []) or [])
            aliases = list(base.get("aliases", []) or [])
            for x in (n.get("aliases", []) or []):
                if x not in aliases:
                    aliases.append(x)
            if n.get("canonical") and n["canonical"] != base.get("canonical") \
                    and n["canonical"] not in aliases:
                aliases.append(n["canonical"])
            base["aliases"] = aliases
            base["_merged_from"] = (base.get("_merged_from", []) or []) + [n["id"]]
        else:
            merged_nodes[nid] = dict(n)
            merged_nodes[nid]["id"] = nid

    for e in edges:
        e["subject"] = canonical_map.get(str(e.get("subject")), str(e.get("subject")))
        e["object"] = canonical_map.get(str(e.get("object")), str(e.get("object")))

    nodes = [merged_nodes[k] for k in sorted(merged_nodes)]
    alignments = resolved_alignments

    graph = {"meta": plan.get("meta", {}), "nodes": nodes, "edges": edges,
             "alignments": alignments, "queries": queries}
    with open(os.path.join(args.out, "graph.json"), "w", encoding="utf-8") as f:
        json.dump(graph, f, ensure_ascii=False, indent=1)

    evidence_map = {
        "nodes": {n["id"]: n.get("mentions", []) for n in nodes},
        "edges": {e["id"]: e.get("evidence", []) for e in edges},
        "alignments": {a.get("id", "a%d" % i): a for i, a in enumerate(alignments)},
    }
    with open(os.path.join(args.out, "evidence_map.json"), "w", encoding="utf-8") as f:
        json.dump(evidence_map, f, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, "plan_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("[build_graph] OK: %d nodes, %d edges, %d alignments, %d queries" %
          (len(nodes), len(edges), len(alignments), len(queries)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
