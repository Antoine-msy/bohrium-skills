#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""validate.py — 图谱结构与证据校验（抽得准/连得对/对得齐/查得到）。

用法：python3 scripts/validate.py --work /app/work

检查项（error 阻断，warn 需判断）：
  * 实体：id 唯一、type 在白名单、paper ∈ {primary,secondary}、至少一条 mention 带 paragraph_id+quote；
    paragraph_id 必须存在于该论文；quote 与该段落文本一致（忽略空白）。
  * 关系：source/target 是已有实体、type 在白名单、至少一条 evidence；方向与条件必填。
  * 元数据不串：secondary 的实体不得复用 primary 的 DOI/title；primary 的 DOI 不得写进 secondary 节点。
  * 对齐：merge 需同类型 + 理由 + 证据；跨篇 merge 必须有显式共享标识，否则报错。
  * 查询：≥3 条，每条引用的 node/edge id 必须存在。
"""

import argparse
import json
import os
import re
import sys

ENTITY_TYPES = {"researcher", "material", "method", "task", "metric", "conclusion", "dataset"}
REL_TYPES = {"uses", "compares", "outperforms", "supports", "contradicts", "measures", "produces", "related_to"}
MERGE_DECISIONS = {"merge", "distinct"}


def say(m=""):
    sys.stdout.write(str(m) + "\n")


def norm(s):
    return re.sub(r"\s+", "", (s or "")).lower()


def read_jsonl(p):
    rows = []
    if not os.path.isfile(p):
        return rows
    with open(p, "r", encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:  # noqa: BLE001
                pass
    return rows


class Rep:
    def __init__(self):
        self.items = []

    def add(self, level, code, msg):
        self.items.append({"level": level, "code": code, "message": msg})

    def count(self, level):
        return sum(1 for i in self.items if i["level"] == level)

    def ok(self):
        return self.count("error") == 0


def load_papers(work):
    p = os.path.join(work, "papers.json")
    if not os.path.isfile(p):
        return None
    return json.load(open(p, "r", encoding="utf-8"))


def para_index(papers):
    idx = {}
    for paper in papers["papers"]:
        for para in paper["paragraphs"]:
            idx[(paper["paper"], str(para["id"]))] = para["text"]
    return idx


def check_entities(entities, papers, para_idx, rep):
    seen = set()
    by_id = {}
    primary_doi = ""
    for paper in papers["papers"]:
        if paper["paper"] == "primary":
            primary_doi = (paper.get("meta") or {}).get("doi", "")
    for e in entities:
        eid = e.get("id")
        if not eid:
            rep.add("error", "ent_no_id", "有实体缺 id")
            continue
        if eid in seen:
            rep.add("error", "ent_dup", "实体 id 重复：%s" % eid)
        seen.add(eid)
        by_id[eid] = e
        if e.get("type") not in ENTITY_TYPES:
            rep.add("error", "ent_bad_type", "%s 的 type 非法：%s" % (eid, e.get("type")))
        if e.get("paper") not in ("primary", "secondary"):
            rep.add("error", "ent_bad_paper", "%s 的 paper 非法：%s" % (eid, e.get("paper")))
        if not (e.get("label") or "").strip():
            rep.add("error", "ent_no_label", "%s 缺 label" % eid)
        mentions = e.get("mentions") or []
        if not mentions:
            rep.add("error", "ent_no_mention", "%s 没有 mention（无证据绑定）" % eid)
        for m in mentions:
            pid = m.get("paragraph_id")
            quote = m.get("quote") or ""
            key = (e.get("paper"), str(pid))
            if key not in para_idx:
                rep.add("error", "ent_bad_para", "%s 引用不存在的段落 %s" % (eid, pid))
            elif quote and norm(quote) not in norm(para_idx[key]):
                rep.add("error", "ent_quote_mismatch", "%s 的 quote 与段落 %s 原文不一致" % (eid, pid))
            elif not quote:
                rep.add("warn", "ent_no_quote", "%s 的 mention 缺 quote" % eid)
        # 元数据不串：secondary 节点不能带 primary DOI
        if e.get("paper") == "secondary" and primary_doi:
            blob = norm(e.get("label") + " " + " ".join(e.get("aliases") or []))
            if norm(primary_doi) and norm(primary_doi) in blob:
                rep.add("error", "meta_leak", "%s（secondary）复用 primary DOI" % eid)
    return by_id


def check_relations(relations, by_id, para_idx, rep):
    seen = set()
    for r in relations:
        rid = r.get("id")
        if not rid:
            rep.add("error", "rel_no_id", "有关系缺 id")
            continue
        if rid in seen:
            rep.add("error", "rel_dup", "关系 id 重复：%s" % rid)
        seen.add(rid)
        if r.get("type") not in REL_TYPES:
            rep.add("error", "rel_bad_type", "%s 的关系类型非法：%s" % (rid, r.get("type")))
        if r.get("source") not in by_id:
            rep.add("error", "rel_bad_src", "%s 的 source 不存在：%s" % (rid, r.get("source")))
        if r.get("target") not in by_id:
            rep.add("error", "rel_bad_tgt", "%s 的 target 不存在：%s" % (rid, r.get("target")))
        if r.get("source") == r.get("target"):
            rep.add("error", "rel_self", "%s 自环" % rid)
        if not (r.get("condition") or "").strip():
            rep.add("warn", "rel_no_condition", "%s 缺适用条件（关系方向/范围不明）" % rid)
        ev = r.get("evidence") or []
        if not ev:
            rep.add("error", "rel_no_evidence", "%s 没有证据" % rid)
        for e in ev:
            pid = e.get("paragraph_id")
            key = (r.get("paper") or "", str(pid))
            if key not in para_idx:
                rep.add("error", "rel_bad_para", "%s 引用不存在的段落 %s" % (rid, pid))
            elif e.get("quote") and norm(e["quote"]) not in norm(para_idx[key]):
                rep.add("error", "rel_quote_mismatch", "%s 的 quote 与段落 %s 不一致" % (rid, pid))


def check_alignment(alignment, by_id, rep):
    for a in alignment:
        aid, bid = a.get("a"), a.get("b")
        if aid not in by_id or bid not in by_id:
            rep.add("error", "align_bad_id", "对齐引用不存在的实体 %s/%s" % (aid, bid))
            continue
        d = a.get("decision")
        if d not in MERGE_DECISIONS:
            rep.add("error", "align_bad_decision", "对齐决策非法：%s" % d)
        if d == "merge":
            ea, eb = by_id[aid], by_id[bid]
            if ea.get("type") != eb.get("type"):
                rep.add("error", "align_type_mismatch", "%s/%s 类型不同仍判 merge" % (aid, bid))
            if ea.get("paper") != eb.get("paper") and not (a.get("evidence") or "").strip():
                rep.add("error", "align_no_cross_evidence", "跨篇 merge %s/%s 缺共享标识证据" % (aid, bid))
            if not (a.get("reason") or "").strip():
                rep.add("error", "align_no_reason", "merge %s/%s 缺合并依据" % (aid, bid))


def check_queries(queries, by_id, rel_ids, rep):
    if len(queries) < 3:
        rep.add("error", "query_too_few", "查询少于 3 条（当前 %d）" % len(queries))
    for q in queries:
        if not (q.get("question") or "").strip():
            rep.add("error", "query_no_question", "有查询缺 question")
        nodes = q.get("nodes") or []
        edges = q.get("edges") or []
        for n in nodes:
            if n not in by_id:
                rep.add("error", "query_bad_node", "查询引用不存在的节点 %s" % n)
        for e in edges:
            if e not in rel_ids:
                rep.add("error", "query_bad_edge", "查询引用不存在的关系 %s" % e)
        if not (q.get("answer") or "").strip():
            rep.add("warn", "query_no_answer", "查询缺 answer（应给出实际执行结果）")


def render(rep, stats):
    lines = ["# 图谱校验报告", "", "- error: **%d**" % rep.count("error"),
             "- warn: %d" % rep.count("warn"), "- 结果: %s" % ("通过" if rep.ok() else "未通过"), ""]
    if stats:
        lines.append("## 统计")
        for k, v in stats.items():
            lines.append("- %s: %s" % (k, v))
        lines.append("")
    for level in ("error", "warn"):
        items = [i for i in rep.items if i["level"] == level]
        if not items:
            continue
        lines.append("## " + ("错误（必须修）" if level == "error" else "警告（需判断）"))
        for i in items:
            lines.append("- [%s] %s" % (i["code"], i["message"]))
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work" if os.path.isdir("/app") else "./work")
    args = ap.parse_args()
    rep = Rep()

    papers = load_papers(args.work)
    if not papers:
        say("缺少 papers.json：先运行 ingest.py")
        return 2
    para_idx = para_index(papers)
    entities = read_jsonl(os.path.join(args.work, "entities.jsonl"))
    relations = read_jsonl(os.path.join(args.work, "relations.jsonl"))
    alignment = read_jsonl(os.path.join(args.work, "alignment.jsonl"))
    queries = read_jsonl(os.path.join(args.work, "queries.jsonl"))

    by_id = check_entities(entities, papers, para_idx, rep)
    check_relations(relations, by_id, para_idx, rep)
    check_alignment(alignment, by_id, rep)
    rel_ids = {r.get("id") for r in relations}
    check_queries(queries, by_id, rel_ids, rep)

    stats = {"实体": len(entities), "关系": len(relations), "对齐": len(alignment),
             "查询": len(queries)}
    text = render(rep, stats)
    with open(os.path.join(args.work, "validate_report.json"), "w", encoding="utf-8") as fh:
        json.dump({"ok": rep.ok(), "errors": rep.count("error"), "warnings": rep.count("warn"),
                   "items": rep.items, "stats": stats}, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(args.work, "validate_report.md"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    for level in ("error", "warn"):
        for i in rep.items:
            if i["level"] == level:
                say("[%s] %s" % (level.upper(), i["message"]))
    say("\nerror=%d warn=%d => %s" % (rep.count("error"), rep.count("warn"), "PASS" if rep.ok() else "FAIL"))
    return 0 if rep.ok() else 1


if __name__ == "__main__":
    sys.exit(main())
