---
name: nanopublication-evidence-forge
description: "Create evidence-anchored nanopublications from scientific papers or case inputs. Use when a task asks for falsifiable claims, minimal supporting quotations, page/paragraph provenance, conflict and uncertainty handling, or a machine-readable result.json."
metadata:
  version: "2.2.0"
  last-updated: "2026-11-29"
---

# Nanopublication Evidence Forge

Build a small, verifiable knowledge graph from the supplied case: split conclusions into independently testable claims, bind each claim to the smallest sufficient source passage, retain exact locators and provenance, and write `result.json` without inventing missing science.

## Non-negotiable outcome

- Read the actual `/input/case.json`, `/input/task.md`, and supplied material. The task may require a translation, question answer, extraction, verification, or another output in addition to nanopublication. Preserve every original `output_contract` field at the top level of the result.
- Never use a domain label, filename, or prior expectation as evidence. The supplied files are authoritative.
- Use exact source quotations. If a conclusion requires inference, label support as `indirect` and give all premises. If no supplied passage supports it, use `uncertain` or `partial`; do not turn it into a fact.
- Cite page, section, paragraph, and character offsets whenever available. For structured inputs, use row or JSON path as the locator.
- Do not submit prepared case answers, hidden tests, fabricated benchmark results, fabricated scores, or an invented trace.
- Save an honest partial result early, then improve it within the platform's 64-request, 900-second budget.

## Workflow

`<skill-dir>` below means the directory containing this `SKILL.md`; resolve it from the installed skill before running commands.

### 1. Inspect the contract and preserve a partial result

Inspect `/input/case.json`, `/input/task.md`, `/app/submission`/the skill directory, and the paths named by `environment/resources.yaml`. Enumerate `/input` and any material directory rather than assuming that a paper is a PDF or that a label matches its contents.

Create the partial skeleton before expensive extraction:

```bash
python <skill-dir>/scripts/nanopub.py init \
  --case /input/case.json \
  --task /input/task.md \
  --input-root /input \
  --out /app/output/result.json
```

Record the original output contract, case ID, input hashes, and current status. A partial result is valid evidence of an honest run; a missing result is not.

The contract may be nested inside `case`, `task`, or another metadata object; the finalizer searches nested keys, but read the printed `required_contract_fields` and verify them against the prose. If prose and schema conflict, follow the task prose for meaning and preserve the schema shape.

### 2. Build a source index

Run:

```bash
python <skill-dir>/scripts/nanopub.py index \
  --input-root /input \
  --search-root /input \
  --out /app/work/source-index.json
```

Add explicit source files or additional material directories when the case points outside `/input`. Supported inputs include PDF, UTF-8 text/Markdown, JSON/JSONL, CSV/TSV, HTML, XML, TeX, and DOCX. The runtime-provided `pdftotext`, `pdfinfo`, `pdftoppm`, and `tesseract` are used when available; `pypdf` is an optional fallback. The script uses only the Python standard library otherwise.

Check `counts.empty_sources`, extraction warnings, page counts, and observed content. If a PDF has no text layer, use the runtime OCR tool or rerun with `--ocr always`, then retain an OCR uncertainty/quality note. Do not silently treat OCR text as exact typesetting.

For each used source, inspect `case.json`, `task.md`, the title page/metadata, or actual document text to record title, authors, year, version, and identifier when present. Use `claims-input.json.source_metadata[source_id]` to supply observed metadata. Never fill missing bibliographic fields from memory or from the document's topic.

Use `search` to inspect candidate spans:

```bash
python <skill-dir>/scripts/nanopub.py search \
  --index /app/work/source-index.json \
  --query "the task question or result phrase" \
  --limit 10
```

### 3. Make task-specific scientific judgements

Read the relevant source material before writing claims. Answer the task first; then decompose only the conclusions needed by the task or output contract.

Use three passes before finalization:

1. **Coverage pass:** check the requested answer and every `output_contract` field.
2. **Atomicity and direction pass:** check subject, relation, object, comparator, scope, units, and polarity.
3. **Evidence pass:** re-read every quote in context and remove claims it does not directly or explicitly-indirectly support.

Use [references/quality-review.md](references/quality-review.md) as the red-team checklist. Do not count an omission or an evidence gap as an extracted assertion unless the task specifically asks for a gap report.

For each claim:

1. Make one assertion independently judgeable; split conjunctions, separate outcomes, and distinct causal links.
2. Preserve conditions, comparator, population/sample, direction, polarity, units, and scope.
3. Use a controlled relation from `references/field-dictionary.md`.
4. Copy the shortest contiguous quotation that is sufficient for the assertion. Include surrounding table caption or definition only when needed to interpret the number.
5. Classify support as `direct` or `indirect`. An indirect claim must list its inference premises.
6. Record confidence as a number in `[0,1]` and state the basis. Confidence cannot repair missing evidence.
7. Record source metadata from actual supplied material. Leave unavailable fields null/empty and add an uncertainty; never invent authors, DOI, year, or version.
8. For a table or figure, include the column/panel meaning and unit needed to interpret the quote. Do not use a whole page when one caption plus one cell is sufficient.
9. Add `answer_claim_map` entries linking every output-contract field to the claim IDs supporting its value.
10. For quantitative results, add `measurement` with `value`, `unit`, `statistic`, comparator, denominator, uncertainty, and conditions when reported. Copy all numeric values from evidence or list explicit arithmetic premises.

Put working claims in `/app/work/claims-input.json`. The minimal shape is in `references/field-dictionary.md`; a complete interface example is in `references/calibration-examples.md`.

The finalizer marks quotes over 700 characters for review and rejects quotes over 2,000 characters. These are guards against page-sized "evidence", not a claim that short quotes are automatically sufficient.

### 4. Anchor, check, and finalize

Run:

```bash
python <skill-dir>/scripts/nanopub.py finalize \
  --index /app/work/source-index.json \
  --claims /app/work/claims-input.json \
  --case /input/case.json \
  --task /input/task.md \
  --input-root /input \
  --out /app/output/result.json
```

The finalizer resolves each quote to original character offsets, derives page/paragraph/row locators, checks quote hash/minimality, detects duplicate or contradictory claims, detects compound assertions, records per-claim `review_status`, computes machine-readable quality metrics, and merges contract fields. It writes the result even when checks fail. Resolve `quality_checks.errors`; inspect every claim marked `needs_review`. If an exact quote cannot be found, correct the quote from the indexed source rather than deleting the locator.

The finalizer also writes `/app/output/claims.jsonl`, `assertions.jsonl`, `measured_claims.jsonl`, and a conservative `nanopubs.trig`. `result.json` remains authoritative; the sidecars are downstream ingestion aids.

Validate the written file:

```bash
python <skill-dir>/scripts/nanopub.py validate \
  --result /app/output/result.json \
  --case /input/case.json
```

If a baseline result for the same case is available, measure structural improvement without claiming a scientific benchmark:

```bash
python <skill-dir>/scripts/benchmark.py \
  --baseline /app/work/baseline-result.json \
  --skill /app/output/result.json \
  --out /app/output/structural-comparison.json
```

The comparison reports contract coverage, traceable-claim rate, evidence-anchor rate, locator rate, direct-support rate, review-ready claim rate, and provenance completeness. The platform, not this script, determines the official comparison and score.

Set `status` to:

- `success`: requested output completed and every material scientific claim has adequate support;
- `partial`: some usable output exists but fields, sources, coverage, or evidence remain incomplete;
- `uncertain`: the supplied material does not permit a defensible answer;
- `refused`: the request requires unavailable source access, hidden data, or an unsupported action;
- `failed`: a real execution failure prevented usable output.

State the precise limit in `status_detail` and `uncertainties`.

## Required output shape

`/app/output/result.json` must include:

- `case_id`, `status`, `status_detail`, and `output_contract`;
- all contract-required fields both at top level and, where suitable, under `answer`;
- `answer_claim_map` linking each required output field to supporting claim IDs;
- `claims[]` with subject/relation/object/value, conditions, type, polarity, support, confidence basis, and evidence;
- `sources[]` with path, SHA-256, extraction state, and observed provenance;
- evidence with exact quote, source ID, and page/paragraph/character or row/JSON-path locator;
- `uncertainties[]`, `conflicts[]`, `quality_checks`, and `change_log`;
- `contract_coverage` and `quality_checks.metrics` for downstream auditing;
- input/manifest hashes sufficient to identify the actual material used.

The full field dictionary and serialization rules are in `references/field-dictionary.md`. The machine-readable schema is [references/result.schema.json](references/result.schema.json).

The implementation-to-rubric trace is in [references/evaluation-map.md](references/evaluation-map.md); use it only as an audit of implemented capabilities, never as evidence of a benchmark score.

## Failure and edge-case policy

Read `references/operations.md` when any of these occurs: scanned PDF, missing text, password-protected/corrupt file, inaccessible source, table or figure evidence, claim/evidence conflict, output-contract ambiguity, or time-budget pressure. The essential rule is to preserve what is known, identify what is not, and distinguish those states explicitly.

## Local check

Before packaging, run:

```bash
python <skill-dir>/scripts/nanopub.py selftest
```

It runs a mechanical, clearly labeled `EXAMPLE ONLY` test of indexing, anchoring, contract merging, and validation. It is not a formal case answer or benchmark result.
