#!/usr/bin/env python3
"""Compare structural quality of baseline and skill-assisted results.

This is a transparent diagnostic, not a scientific benchmark, hidden-test
score, or substitute for the organiser's fixed-case evaluation.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8-sig") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 4) if denominator else 0.0


def summarize(result: dict[str, Any]) -> dict[str, Any]:
    claims = result.get("claims")
    claims = claims if isinstance(claims, list) else []
    sources = result.get("sources")
    sources = sources if isinstance(sources, list) else []
    evidence = [
        item
        for claim in claims
        if isinstance(claim, dict)
        for item in (
            claim.get("evidence") if isinstance(claim.get("evidence"), list) else []
        )
        if isinstance(item, dict)
    ]
    contract = result.get("contract_coverage")
    contract = contract if isinstance(contract, dict) else {}
    required = contract.get("required") if isinstance(contract.get("required"), list) else []
    provided = contract.get("provided") if isinstance(contract.get("provided"), list) else []
    answer_claim_map = result.get("answer_claim_map")
    answer_claim_map = answer_claim_map if isinstance(answer_claim_map, dict) else {}
    mapped_required = sum(
        1
        for field in required
        if isinstance(answer_claim_map.get(field), list) and answer_claim_map[field]
    )
    anchored = sum(1 for item in evidence if item.get("anchored") is True)
    paged = sum(
        1
        for item in evidence
        if isinstance(item.get("location"), dict)
        and (
            item["location"].get("page") is not None
            or item["location"].get("row") is not None
            or item["location"].get("json_path")
        )
    )
    direct_claims = sum(
        1 for claim in claims if isinstance(claim, dict) and claim.get("support") == "direct"
    )
    atomic_claims = sum(
        1
        for claim in claims
        if isinstance(claim, dict)
        and not (claim.get("atomicity_warnings") or [])
        and claim.get("review_status") == "verified"
    )
    metadata_complete = sum(
        1 for source in sources if isinstance(source, dict) and source.get("metadata_complete")
    )
    traceable_claims = sum(
        1
        for claim in claims
        if isinstance(claim, dict)
        and claim.get("evidence")
        and all(
            item.get("anchored") is True and item.get("source_id")
            for item in claim.get("evidence", [])
            if isinstance(item, dict)
        )
    )
    return {
        "status": result.get("status"),
        "claim_count": len(claims),
        "evidence_count": len(evidence),
        "contract_field_coverage": ratio(len(provided), len(required)),
        "answer_claim_coverage": ratio(mapped_required, len(required)),
        "claim_traceability_rate": ratio(traceable_claims, len(claims)),
        "evidence_anchor_rate": ratio(anchored, len(evidence)),
        "locator_rate": ratio(paged, len(evidence)),
        "direct_support_rate": ratio(direct_claims, len(claims)),
        "review_ready_claim_rate": ratio(atomic_claims, len(claims)),
        "source_metadata_complete_rate": ratio(metadata_complete, len(sources)),
        "needs_review_claim_count": sum(
            1
            for claim in claims
            if isinstance(claim, dict) and claim.get("review_status") == "needs_review"
        ),
        "quality_errors": len((result.get("quality_checks") or {}).get("errors") or []),
    }


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="Compare structural evidence quality between two result.json files."
    )
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--skill", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    baseline = summarize(read_json(args.baseline))
    skill = summarize(read_json(args.skill))
    numeric_keys = [
        key for key, value in baseline.items() if isinstance(value, (int, float))
    ]
    deltas = {
        key: round(float(skill[key]) - float(baseline[key]), 4)
        for key in numeric_keys
        if isinstance(skill.get(key), (int, float))
    }
    report = {
        "schema_version": "nanopublication-structural-comparison/v1",
        "baseline": baseline,
        "skill": skill,
        "delta_skill_minus_baseline": deltas,
        "interpretation_limit": (
            "Structural diagnostics only. This does not establish scientific correctness, "
            "replace the organiser's fixed cases, or constitute a benchmark score."
        ),
    }
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
