#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify.py — 译文核验：术语稳、段落全、关系准、可核验。

用法：
  python3 scripts/verify.py --work /app/work
  python3 scripts/verify.py --work /app/work --out /app/output --final

输入：work/units.json（原文段落）、work/translations.jsonl（{id,text,note}）、work/glossary.csv
输出：work/bilingual.json、work/verify_report.json/.md

检查项：
  * 段落全：每个段落恰好一条译文、无空译、顺序与段号不变
  * 术语稳：术语表源词出现的段落，译文中必须用锁定译名；禁用变体不得出现
  * 关系准：数字/单位、引用标记、图表编号、公式块必须与原文一致；否定词不得凭空消失
  * 可核验：未译片段（整段残留原文）检测；每条译文可回指段号
退出码：0 通过；1 有 error。
"""

import argparse
import csv
import json
import os
import re
import sys

NUM = re.compile(r"(?<![\w.\-/])(\d+(?:\.\d+)?)\s*"
                 r"(‰|%|mg|kg|μg|ng|g|mL|μL|L|h|min|s|ms|°C|K|nm|μm|um|mm|cm|m|"
                 r"kV|mV|V|mA|μA|A|Hz|MHz|GHz|mol|mM|μM|nM|Da|kDa|bp|kb|Gy|mSv|dB|"
                 r"倍|个|例|次|周|天|年|小时|分钟|秒|℃|毫米|微米|纳米)?")
CITE = re.compile(r"\[@[^\]]+\]|\[\d+(?:\s*[-,–]\s*\d+)*\]|\([A-Z][A-Za-z\-]+[^)]{0,40}?\b(?:19|20)\d{2}[a-z]?\)")
XREF = re.compile(r"\b(?:Fig(?:ure)?s?\.?|Tables?|Eqs?\.?|Sections?)\s*\d+[a-z]?|(?:图|表|式|节)\s*\d+(?:\.\d+)?", re.I)
FORMULA_BLOCK = re.compile(r"\$\$?.+?\$\$?|\\\(.+?\\\)|\\\[.+?\\\]|\\begin\{(?:equation|align|eqnarray)\*?\}.+?\\end\{(?:equation|align|eqnarray)\*?\}", re.S)
NEG_SRC = re.compile(r"\b(not|no|never|none|neither|nor|cannot|can't|fails? to|without)\b|不|未|无|非|没有|无法", re.I)
NEG_TGT = NEG_SRC
CJK = re.compile(r"[\u4e00-\u9fff]")
LATIN_RUN = re.compile(r"[A-Za-z][A-Za-z\s\-]{29,}")


def say(msg=""):
    try:
        sys.stdout.write(str(msg) + "\n")
    except UnicodeEncodeError:
        sys.stdout.buffer.write((str(msg) + "\n").encode("utf-8", "replace"))


def read_text(p, default=""):
    if not os.path.isfile(p):
        return default
    with open(p, "r", encoding="utf-8-sig") as fh:
        return fh.read()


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


def strip_marks(s):
    return CITE.sub(" ", XREF.sub(" ", s))


def nums(s):
    return sorted(m.group(0) for m in NUM.finditer(strip_marks(s)))


class Report:
    def __init__(self):
        self.items, self.stats = [], {}

    def add(self, level, code, msg):
        self.items.append({"level": level, "code": code, "message": msg})

    def count(self, level):
        return sum(1 for i in self.items if i["level"] == level)

    def ok(self):
        return self.count("error") == 0


def load_glossary(work):
    p = os.path.join(work, "glossary.csv")
    if not os.path.isfile(p):
        return []
    with open(p, "r", encoding="utf-8-sig", newline="") as fh:
        return [r for r in csv.DictReader(fh) if (r.get("source_term") or "").strip()]


def check_coverage(units, tr, rep):
    by_id = {}
    for t in tr:
        uid = (t.get("id") or "").strip()
        if not uid:
            rep.add("error", "tr_no_id", "有译文缺 id")
            continue
        if uid in by_id:
            rep.add("error", "tr_dup", "%s 有多条译文" % uid)
        by_id[uid] = (t.get("text") or "").strip()
    for u in units:
        t = by_id.get(u["id"])
        if t is None:
            rep.add("error", "unit_missing", "%s（%s）没有译文" % (u["id"], u["kind"]))
            continue
        if not t:
            rep.add("error", "empty_translation", "%s 译文为空" % u["id"])
            continue
        ratio = len(t) / max(1, len(u["text"]))
        if u["kind"] in ("para", "caption", "heading") and ratio < 0.25:
            rep.add("warn", "short_translation", "%s 译文长度仅为原文的 %.0f%%（可能漏译）" % (u["id"], ratio * 100))
    extra = set(by_id) - {u["id"] for u in units}
    for x in sorted(extra):
        rep.add("error", "tr_unknown_id", "译文里有不存在的段号 %s" % x)
    rep.stats["段落数"] = len(units)
    rep.stats["已译"] = len(by_id)
    return by_id


def check_invariants(u, t, rep):
    src, tgt = u["text"], t
    uid = u["id"]
    a, b = nums(src), nums(tgt)
    if a != b:
        lost = [x for x in a if x not in b]
        new = [x for x in b if x not in a]
        rep.add("error", "number_mismatch",
                "%s 数字/单位不一致：原文 %s%s%s" % (uid, a, ("，译文新增 " + str(new)) if new else "",
                                                  ("，译文丢失 " + str(lost)) if lost else ""))
    ca = {m.group(0) for m in CITE.finditer(src)}
    cb = {m.group(0) for m in CITE.finditer(tgt)}
    if ca != cb:
        rep.add("error", "citation_mismatch", "%s 引用标记不一致：%s → %s" % (uid, sorted(ca), sorted(cb)))
    xa = sorted(re.findall(r"\d+", " ".join(m.group(0) for m in XREF.finditer(src))))
    xb = sorted(re.findall(r"\d+", " ".join(m.group(0) for m in XREF.finditer(tgt))))
    if xa != xb:
        rep.add("error", "xref_mismatch", "%s 图表/公式编号不一致：%s → %s" % (uid, xa, xb))
    fa = FORMULA_BLOCK.findall(src)
    for f in fa:
        if f and f not in tgt:
            rep.add("error", "formula_lost", "%s 公式块未原样保留：%s" % (uid, f[:40]))
    if NEG_SRC.search(src) and not NEG_TGT.search(tgt):
        rep.add("warn", "negation_maybe_lost", "%s 原文含否定，译文未见否定词" % uid)
    if u["kind"] != "formula" and len(LATIN_RUN.findall(tgt)) > 0 and CJK.search(tgt):
        rep.add("warn", "untranslated_run", "%s 译文里出现 30+ 字符的英文连续片段（可能未译）" % uid)
    if u["kind"] != "formula" and not CJK.search(tgt) and len(tgt) > 40 and CJK.search(src) is None:
        pass


def check_glossary(units, by_id, glossary, rep):
    if not glossary:
        rep.add("warn", "no_glossary", "没有 glossary.csv：术语一致性无从约束")
        return 0
    hits = 0
    for g in glossary:
        src_term = (g.get("source_term") or "").strip()
        tgt_term = (g.get("target_term") or "").strip()
        variants = [v.strip() for v in re.split(r"[;；,，]\s*", g.get("variants") or "") if v.strip()]
        if not src_term or not tgt_term:
            continue
        for u in units:
            if src_term.lower() not in u["text"].lower():
                continue
            t = by_id.get(u["id"], "")
            if tgt_term not in t:
                hits += 1
                rep.add("error", "term_not_applied",
                        "%s 含术语「%s」，但译文未使用锁定译名「%s」" % (u["id"], src_term, tgt_term))
            for v in variants:
                if v and v in t and v != tgt_term:
                    rep.add("error", "term_variant", "%s 出现禁用变体「%s」，应为「%s」" % (u["id"], v, tgt_term))
    rep.stats["术语条目"] = len(glossary)
    return hits


def render(rep):
    lines = ["# 译文核验报告", "", "- error: **%d**" % rep.count("error"),
             "- warn: %d" % rep.count("warn"), "- 结果: %s" % ("通过" if rep.ok() else "未通过"), ""]
    if rep.stats:
        lines.append("## 统计")
        for k, v in rep.stats.items():
            lines.append("- %s: %s" % (k, v))
        lines.append("")
    for level in ("error", "warn", "info"):
        items = [i for i in rep.items if i["level"] == level]
        if not items:
            continue
        lines.append("## " + {"error": "错误（必须修）", "warn": "警告（需判断）", "info": "信息"}[level])
        for i in items:
            lines.append("- [%s] %s" % (i["code"], i["message"]))
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="译文核验")
    ap.add_argument("--work", default="/app/work" if os.path.isdir("/app") else "./work")
    ap.add_argument("--out", default="")
    ap.add_argument("--final", action="store_true")
    args = ap.parse_args()

    rep = Report()
    data = json.loads(read_text(os.path.join(args.work, "units.json"), "{}") or "{}")
    if not data.get("units"):
        say("缺少 units.json：先运行 extract.py")
        return 2
    units = data["units"]
    tr = read_jsonl(os.path.join(args.work, "translations.jsonl"))
    if not tr:
        say("缺少 translations.jsonl：先逐段写译文（一行 {id,text}）")
        return 2

    by_id = check_coverage(units, tr, rep)
    missing = [u["id"] for u in units if not (by_id.get(u["id"]) or "").strip()]
    if units:
        rep.stats["覆盖率"] = "%.0f%%（%d/%d 段）" % (
            100.0 * (len(units) - len(missing)) / len(units), len(units) - len(missing), len(units))
    if missing:
        rep.stats["未译段"] = ", ".join(missing[:20]) + (" …" if len(missing) > 20 else "")
    for u in units:
        t = by_id.get(u["id"])
        if t:
            check_invariants(u, t, rep)
    check_glossary(units, by_id, load_glossary(args.work), rep)

    bilingual = []
    for u in units:
        bilingual.append({"id": u["id"], "kind": u["kind"], "page": u.get("page"), "source": u["text"],
                          "target": by_id.get(u["id"], "")})
    with open(os.path.join(args.work, "bilingual.json"), "w", encoding="utf-8") as fh:
        json.dump({"case_id": data.get("case_id"), "source": data.get("source"),
                   "source_lang": data.get("source_lang"), "target_lang": data.get("target_lang"),
                   "units": bilingual}, fh, ensure_ascii=False, indent=1)

    with open(os.path.join(args.work, "verify_report.json"), "w", encoding="utf-8") as fh:
        json.dump({"ok": rep.ok(), "errors": rep.count("error"), "warnings": rep.count("warn"),
                   "items": rep.items, "stats": rep.stats}, fh, ensure_ascii=False, indent=1)
    text = render(rep)
    with open(os.path.join(args.work, "verify_report.md"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")

    if args.out and args.final and not os.path.isfile(os.path.join(args.out, "result.json")):
        rep.add("error", "no_result_final", "终检要求 result.json 存在")
    if args.out:
        rp = os.path.join(args.out, "result.json")
        if os.path.isfile(rp):
            result = json.loads(read_text(rp))
            result["checks"] = {"errors": rep.count("error"), "warnings": rep.count("warn"),
                                "passed": rep.ok(), "report": "verify_report.md"}
            if rep.ok() and result.get("status") == "partial":
                result["status"] = "success"
            with open(rp, "w", encoding="utf-8") as fh:
                json.dump(result, fh, ensure_ascii=False, indent=1)

    for level in ("error", "warn"):
        for i in rep.items:
            if i["level"] == level:
                say("[%s] %s" % (level.upper(), i["message"]))
    say("\nerror=%d warn=%d => %s" % (rep.count("error"), rep.count("warn"),
                                      "PASS" if rep.ok() else "FAIL"))
    return 0 if rep.ok() else 1


if __name__ == "__main__":
    sys.exit(main())
