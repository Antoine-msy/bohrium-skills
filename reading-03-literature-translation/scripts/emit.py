#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""emit.py — 装配双语对照、译稿、术语表与结构化结果。

用法：
  python3 scripts/emit.py --work /app/work --out /app/output

产出：
  bilingual.md        段落级双语对照（P1..Pn，可按段回看原文）
  translation.md      仅译文（标题/正文/题注保留层级）
  glossary.md         术语表
  issues.md           核验问题与需人工确认项
  result.json         结构化结果（镜像 output_contract）
  GITHUB_URL.txt      若 work/ 或输入目录里有，则原样复制
"""

import argparse
import csv
import datetime
import json
import os
import re
import shutil
import sys

VERSION = "1.2.0"
HINTS = [("bilingual", "bilingual.md"), ("对照", "bilingual.md"), ("translation", "translation.md"),
         ("译文", "translation.md"), ("gloss", "glossary.md"), ("术语", "glossary.md"),
         ("issue", "issues.md"), ("问题", "issues.md")]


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


def bullets(t):
    return [m.group(1).strip() for m in
            (re.match(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$", l) for l in t.splitlines()) if m]


def field_value(obj, path):
    cur = obj
    for seg in str(path).split("."):
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        else:
            return None
    return cur


def satisfy_contract(result, contract, case, out_dir, uncertain):
    if not isinstance(contract, dict):
        return []
    mirrored = []
    for f in contract.get("required_fields") or []:
        if not isinstance(f, str) or field_value(result, f) not in (None, "", [], {}):
            continue
        if f in case:
            result[f] = case[f]
            continue
        if f in result:
            continue
        result[f] = None
        uncertain.append("output_contract 要求字段 `%s`，本次没有对应产物，已置 null。" % f)
    for req in contract.get("required_files") or []:
        if not isinstance(req, str) or os.path.exists(os.path.join(out_dir, req)):
            continue
        base = os.path.basename(req).lower()
        for hint, cand in HINTS:
            if hint in base and os.path.isfile(os.path.join(out_dir, cand)):
                shutil.copyfile(os.path.join(out_dir, cand), os.path.join(out_dir, req))
                mirrored.append({"required": req, "copied_from": cand})
                break
    if mirrored:
        result["contract_mirrors"] = mirrored
    return mirrored


def main():
    ap = argparse.ArgumentParser(description="装配翻译交付物")
    ap.add_argument("--work", default="/app/work" if os.path.isdir("/app") else "./work")
    ap.add_argument("--out", default="/app/output" if os.path.isdir("/app") else "./output")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    bi = json.loads(read_text(os.path.join(args.work, "bilingual.json"), "{}") or "{}")
    units_data = json.loads(read_text(os.path.join(args.work, "units.json"), "{}") or "{}")
    if not bi.get("units"):
        say("缺少 bilingual.json：先运行 verify.py")
        return 2
    case = units_data.get("case") or {}
    case_id = bi.get("case_id") or ""
    units = bi["units"]
    tgt_lang = bi.get("target_lang") or "zh"

    # 1) 双语对照
    bl = ["# 双语对照（段落级）", "",
          "> 段号 P1..Pn 与原文一一对应；可据段号回到原文核对。", ""]
    for u in units:
        label = {"heading": "标题", "caption": "题注", "formula": "公式", "reference": "文献"}.get(u["kind"], "正文")
        pg = ("，原文 p.%s" % u["page"]) if u.get("page") else ""
        bl.append("### %s ｜ %s%s" % (u["id"], label, pg))
        bl.append("")
        bl.append("**原文**：%s" % u["source"].replace("\n", " ").strip())
        bl.append("")
        bl.append("**译文**：%s" % (u["target"] or "（未译）").replace("\n", " ").strip())
        bl.append("")
    with open(os.path.join(args.out, "bilingual.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(bl))

    # 2) 纯译文
    tl = []
    for u in units:
        t = (u["target"] or "").strip()
        if not t:
            continue
        if u["kind"] == "heading":
            tl += ["## " + t.lstrip("#").strip(), ""]
        elif u["kind"] == "formula":
            tl += [u["source"].strip(), ""]
        else:
            tl += [t, ""]
    with open(os.path.join(args.out, "translation.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(tl).strip() + "\n")

    # 3) 术语表
    gp = os.path.join(args.work, "glossary.csv")
    if os.path.isfile(gp):
        with open(gp, "r", encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        gl = ["# 术语表", "", "| 编号 | 原文术语 | 锁定译名 | 禁用变体 | 备注 |", "|---|---|---|---|---|"]
        for r in rows:
            gl.append("| %s | %s | %s | %s | %s |" % (r.get("term_id", ""), r.get("source_term", ""),
                                                      r.get("target_term", ""), r.get("variants", ""),
                                                      r.get("note", "")))
    else:
        gl = ["# 术语表", "", "_未建立术语表。_"]
    with open(os.path.join(args.out, "glossary.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(gl) + "\n")

    # 4) 问题清单
    report = json.loads(read_text(os.path.join(args.work, "verify_report.json"), "{}") or "{}")
    manual = read_text(os.path.join(args.work, "manual_confirm.md"))
    iss = ["# 核验问题与需人工确认项", ""]
    errs = [i for i in report.get("items", []) if i.get("level") in ("error", "warn")]
    if errs:
        iss.append("## 自动核验未通过/待判断")
        for i in errs:
            iss.append("- [%s] %s" % (i["code"], i["message"]))
        iss.append("")
    if manual.strip():
        iss.append("## 作者确认")
        iss.append(manual.strip())
    with open(os.path.join(args.out, "issues.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(iss) + "\n")

    # 5) GITHUB_URL.txt 透传
    for cand in (os.path.join(args.work, "GITHUB_URL.txt"), os.path.join("/input", "GITHUB_URL.txt")):
        if os.path.isfile(cand):
            shutil.copyfile(cand, os.path.join(args.out, "GITHUB_URL.txt"))
            break

    translated = sum(1 for u in units if (u["target"] or "").strip())
    uncertain = list(units_data.get("warnings", []))
    if translated < len(units):
        uncertain.append("有 %d 段未译。" % (len(units) - translated))
    contract = case.get("output_contract") or {}
    required = [f for f in (contract.get("required_fields") or []) if isinstance(f, str)]
    extra = {}
    ep = os.path.join(args.work, "contract_fields.json")
    if os.path.isfile(ep):
        extra = json.loads(read_text(ep, "{}") or "{}")

    result = {
        "schema": "paper-translator/result/v1",
        "case_id": case_id,
        "status": "partial",
        "source": bi.get("source"),
        "source_lang": bi.get("source_lang"),
        "target_lang": tgt_lang,
        "summary": "共 %d 段，已译 %d 段；术语 %d 条。" % (len(units), translated, len(gl) - 4),
        "deliverables": {
            "bilingual": "bilingual.md",
            "translation": "translation.md",
            "glossary": "glossary.md",
            "issues": "issues.md",
        },
        "sections": {"bilingual": True, "translation": read_text(os.path.join(args.out, "translation.md"))},
        "counts": {"units": len(units), "translated": translated,
                   "headings": sum(1 for u in units if u["kind"] == "heading"),
                   "captions": sum(1 for u in units if u["kind"] == "caption"),
                   "formulas": sum(1 for u in units if u["kind"] == "formula")},
        "inputs": [{"path": bi.get("source"), "kind": "source_text"}],
        "checks": {"errors": report.get("errors"), "warnings": report.get("warnings"),
                   "passed": report.get("ok"), "report": "issues.md"},
        "manual_confirm": bullets(manual),
        "uncertainties": uncertain,
        "limits": [
            "译文由模型逐段产出，脚本只核验可判定的项目（数字/引用/公式/术语/段号）。",
            "未做人工审校；译法是否地道需作者判断。",
        ],
        "assumptions": ["目标语言按原文语言自动判定（英文原文译中文，中文原文译英文）。"],
        "output_contract": contract if isinstance(contract, dict) else {},
        "sources": [{"path": bi.get("source"), "kind": "source_text"}],
        "uncertainty": uncertain,
        "changes": [],
        "runtime": {"skill": "paper-translator", "skill_version": VERSION,
                    "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")},
    }
    for f in required:
        if f not in result:
            result[f] = extra.get(f)
    satisfy_contract(result, contract, case, args.out, uncertain)
    if report.get("ok") and translated == len(units) and units:
        result["status"] = "success"
    elif translated:
        result["status"] = "partial"
    else:
        result["status"] = "failed"

    with open(os.path.join(args.out, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)

    say(json.dumps({"out": os.path.abspath(args.out), "status": result["status"],
                    "units": len(units), "translated": translated,
                    "files": sorted(os.listdir(args.out))}, ensure_ascii=False, indent=2))
    return 0 if result["status"] != "failed" else 1


if __name__ == "__main__":
    sys.exit(main())
