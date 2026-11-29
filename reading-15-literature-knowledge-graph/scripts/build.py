#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build.py — 装配图谱文件与结构化结果。

用法：python3 scripts/build.py --work /app/work --out /app/output

产出：
  graph.json     nodes[]/edges[]（带 evidence）
  graph.md       可视化（mermaid flowchart + 节点/关系表格）
  queries.md     ≥3 条真实查询及其结果与证据
  result.json    结构化结果（镜像 output_contract）
  GITHUB_URL.txt 透传
"""

import argparse
import datetime
import json
import os
import shutil
import sys

VERSION = "1.0.0"


def say(m=""):
    sys.stdout.write(str(m) + "\n")


def read_jsonl(p):
    rows = []
    if os.path.isfile(p):
        with open(p, "r", encoding="utf-8-sig") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except Exception:  # noqa: BLE001
                        pass
    return rows


def field_value(obj, path):
    cur = obj
    for seg in path.split("."):
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        else:
            return None
    return cur


def mermaid(entities, relations):
    lines = ["```mermaid", "flowchart LR"]
    nid = {}
    for e in entities:
        label = (e.get("label") or e["id"])[:24].replace('"', "'")
        node = '  %s["%s (%s·%s)"]' % (e["id"], label, e.get("type"), e.get("paper"))
        lines.append(node)
        nid[e["id"]] = e
    for r in relations:
        lines.append("  %s -->|%s| %s" % (r["source"], r["type"], r["target"]))
    lines.append("```")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work" if os.path.isdir("/app") else "./work")
    ap.add_argument("--out", default="/app/output" if os.path.isdir("/app") else "./output")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    papers = json.load(open(os.path.join(args.work, "papers.json"), encoding="utf-8"))
    entities = read_jsonl(os.path.join(args.work, "entities.jsonl"))
    relations = read_jsonl(os.path.join(args.work, "relations.jsonl"))
    alignment = read_jsonl(os.path.join(args.work, "alignment.jsonl"))
    queries = read_jsonl(os.path.join(args.work, "queries.jsonl"))
    report = json.load(open(os.path.join(args.work, "validate_report.json"), encoding="utf-8")) if os.path.isfile(os.path.join(args.work, "validate_report.json")) else {}

    graph = {"schema": "litkg/graph/v1", "papers": papers["papers"],
             "nodes": entities, "edges": relations, "alignment": alignment}
    with open(os.path.join(args.out, "graph.json"), "w", encoding="utf-8") as fh:
        json.dump(graph, fh, ensure_ascii=False, indent=1)

    md = ["# 文献知识图谱", "", "## 概览", "",
          "- 实体 %d · 关系 %d · 对齐决策 %d · 查询 %d" % (len(entities), len(relations), len(alignment), len(queries)),
          "", "## 图（mermaid）", "", mermaid(entities, relations), "",
          "## 节点", "", "| id | 类型 | 论文 | 标签 | 别名 |", "|---|---|---|---|---|"]
    for e in entities:
        md.append("| %s | %s | %s | %s | %s |" % (e.get("id"), e.get("type"), e.get("paper"),
                                                  e.get("label"), ", ".join(e.get("aliases") or [])))
    md += ["", "## 关系", "", "| id | source | target | 类型 | 条件 |", "|---|---|---|---|---|"]
    for r in relations:
        md.append("| %s | %s | %s | %s | %s |" % (r.get("id"), r.get("source"), r.get("target"),
                                                  r.get("type"), r.get("condition")))
    md += ["", "## 对齐与冲突", ""]
    for a in alignment:
        md.append("- %s ↔ %s：**%s**（%s）%s" % (a.get("a"), a.get("b"), a.get("decision"),
                                                 a.get("reason"), ("证据：" + a.get("evidence")) if a.get("evidence") else ""))
    with open(os.path.join(args.out, "graph.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")

    qm = ["# 图谱查询（实际执行）", ""]
    for i, q in enumerate(queries, 1):
        qm.append("## 查询 %d：%s" % (i, q.get("question")))
        qm.append("")
        qm.append("**答案**：%s" % q.get("answer"))
        qm.append("")
        qm.append("**涉及节点**：%s　**涉及关系**：%s" % (", ".join(q.get("nodes") or []), ", ".join(q.get("edges") or [])))
        for ev in q.get("evidence") or []:
            qm.append("- `%s`：%s" % (ev.get("paragraph_id"), ev.get("quote")))
        qm.append("")
    with open(os.path.join(args.out, "queries.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(qm).strip() + "\n")

    for cand in (os.path.join(args.work, "GITHUB_URL.txt"), os.path.join("/input", "GITHUB_URL.txt")):
        if os.path.isfile(cand):
            shutil.copyfile(cand, os.path.join(args.out, "GITHUB_URL.txt"))
            break

    case = {}
    cp = os.path.join("/input", "case.json")
    if os.path.isfile(cp):
        try:
            case = json.load(open(cp, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    contract = case.get("output_contract") or {}
    result = {
        "schema": "litkg/result/v1",
        "case_id": case.get("case_id", ""),
        "status": "partial",
        "summary": "实体 %d、关系 %d、对齐决策 %d、查询 %d；证据均回指 JATS 段落 ID。" % (len(entities), len(relations), len(alignment), len(queries)),
        "deliverables": {"graph": "graph.json", "graph_md": "graph.md", "queries": "queries.md"},
        "counts": {"entities": len(entities), "relations": len(relations), "alignment": len(alignment), "queries": len(queries)},
        "checks": {"errors": report.get("errors"), "warnings": report.get("warnings"), "passed": report.get("ok")},
        "sources": [{"path": "corpus-manifest.json", "kind": "manifest"},
                    {"path": "primary-material.json", "kind": "paper"},
                    {"path": "secondary-material.json", "kind": "paper"}],
        "uncertainty": [],
        "limits": ["实体与关系由模型抽取，脚本只校验证据回指与结构；语义准确性需人工复核。",
                   "跨篇合并仅在显式共享标识（同一 DOI/数据集/登记号）时成立，否则保持 distinct。"],
        "assumptions": ["source_id 取 primary/secondary；位置用组织方 JATS 段落 ID，非 PDF 页码。"],
        "output_contract": contract,
        "runtime": {"skill": "literature-knowledge-graph", "skill_version": VERSION,
                    "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")},
    }
    for f in (contract.get("required_fields") or []):
        if isinstance(f, str) and field_value(result, f) is None:
            result[f] = case.get(f)
    if report.get("ok") and entities and relations and len(queries) >= 3:
        result["status"] = "success"
    elif entities:
        result["status"] = "partial"
    else:
        result["status"] = "failed"
    with open(os.path.join(args.out, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)

    say(json.dumps({"out": os.path.abspath(args.out), "status": result["status"],
                    "entities": len(entities), "relations": len(relations), "queries": len(queries),
                    "files": sorted(os.listdir(args.out))}, ensure_ascii=False, indent=2))
    return 0 if result["status"] != "failed" else 1


if __name__ == "__main__":
    sys.exit(main())
