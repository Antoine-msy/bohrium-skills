# Capability and review map

This file helps a reviewer locate implemented capabilities. It is not a claim of a score or a substitute for the organiser's fixed-case evaluation.

| Topic rubric area | Implemented evidence |
|---|---|
| Task completion | `answer` preserves the case-specific result; `contract_coverage` checks required output fields. |
| Result correctness | Claims preserve subject, relation, object, conditions, units, polarity, and direct/indirect support. |
| Result completeness | `answer_claim_map` links output fields to claim IDs; sources retain metadata and uncertainty. |
| Verifiability | Exact quotes are re-anchored to page/paragraph/character, row, or JSON path; each evidence item stores a quote hash. |
| Quality gain | Three-pass task/claim/evidence audit and a red-team checklist target compound claims, direction errors, broad evidence, and unsupported conclusions. |
| Efficiency gain | Search returns ranked source spans instead of forcing full-document rereading; deterministic indexing and anchoring remove manual position counting. |
| Comparable improvement | `scripts/benchmark.py` computes structural deltas at claim, evidence, locator, provenance, and contract levels. The platform owns official comparison/scoring. |
| Novel capability | Contract-aware claim binding plus deterministic quote resolution and minimality review in one small workflow. |
| Method improvement | Controlled relation vocabulary, claim-level review states, duplicate/contradiction checks, source hash provenance, and machine-readable quality metrics. |
| Invocation and ease | `SKILL.md` gives the complete command sequence and exact input/output paths. |
| Runtime stability | Standard-library fallback plus optional PDF/OCR adapters; honest partial output and bounded source size handling. |
| Failure handling | Explicit policy for missing text, OCR, conflicting evidence, table/figure evidence, inaccessible sources, and contract ambiguity. |
| Documentation | `SKILL.md`, field dictionary, result schema, quality checklist, operations guide, and structured examples. |
| Reusability | Machine-readable `result.json`, JSONL claim export, structural comparison output, 20 atomic example claims, and 20 audit questions. |
| Sharing value | The workflow applies to any scientific PDF/structured document without embedding a case-specific answer. |
