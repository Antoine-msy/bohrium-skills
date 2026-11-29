# Nanopublication field dictionary

Read this reference when constructing or reviewing `claims-input.json` and `/app/output/result.json`.

## Case and result

| Field | Type | Rule |
|---|---|---|
| `case_id` | string | Use the actual identifier from `case.json`; never substitute the paper title. |
| `status` | enum | `success`, `partial`, `uncertain`, `refused`, or `failed`. |
| `status_detail` | string | Concise factual reason for the status. |
| `output_contract` | JSON value | Copy the original contract unchanged. |
| `required_contract_fields` | array | Mechanical extraction of required names when detectable. |
| `answer` | object | Structured task result. Contract-named fields are also copied to top level. |
| `answer_claim_map` | object | Maps each output field to one or more claim IDs that support its value. |
| `uncertainties` | array | Unreported values, inaccessible evidence, OCR limits, ambiguity, or unresolved provenance. |
| `conflicts` | array | Material or claim conflicts with the compared records and resolution state. |
| `quality_checks` | object | Errors, warnings, and boolean mechanical checks. |
| `quality_checks.metrics` | object | Counts and rates for coverage, anchoring, locators, direct support, review readiness, provenance, duplicates, and conflicts. |
| `contract_coverage` | object | Required/provided/missing contract fields and completion state. |
| `change_log` | array | Real extraction/finalization events; do not invent model or runtime metadata. |

## Claim

| Field | Type | Rule |
|---|---|---|
| `claim_id` | string | Stable within the case, for example `c001`. |
| `assertion` | string | One falsifiable scientific statement. Preserve scope and conditions. |
| `language` | string | Language of the assertion. |
| `subject` | object/string | The entity or group about which the assertion is made. |
| `relation` | controlled enum | Directional relationship; see below. |
| `object` | object/string | Entity compared with or related to the subject. |
| `value` | number/string/object/null | Measured result when applicable, including unit. |
| `measurement.value` | number/string | Reported or explicitly derived quantity. |
| `measurement.unit` | string | Physical/statistical unit. |
| `measurement.statistic` | string | Mean, median, difference, ratio, coefficient, etc. |
| `measurement.comparator` | string/null | Baseline or comparison group. |
| `measurement.denominator` | number/string/null | Sample size, total, exposure, or other denominator. |
| `measurement.uncertainty` | string/null | CI, SD, SE, range, or reported uncertainty. |
| `measurement.conditions` | string/null | When and in which regime the quantity applies. |
| `conditions` | array | Population, setting, time, dose, temperature, model, or other scope limits. |
| `population_or_sample` | string/null | Explicit study population/sample when relevant. |
| `polarity` | string | `positive`, `negative`, or `not_applicable`. |
| `claim_type` | controlled enum | `empirical`, `causal`, `comparative`, `associational`, `methodological`, `definition`, `mechanistic`, `inferential`, or `other`. |
| `support` | enum | `direct` when the passage asserts it; `indirect` when inference is required. |
| `evidence` | array | One or more exact source spans. |
| `premises` | array | Required for indirect support; each premise should itself be locatable. |
| `confidence` | number | `[0,1]`; a calibrated shorthand, not a substitute for evidence. |
| `confidence_basis` | array | Short reasons: direct measurement, exact table value, convergent sources, OCR uncertainty, etc. |
| `limitations` | array | Scope or inference limits that affect use of the claim. |
| `duplicate_of` | string/null | Set by the finalizer when normalized assertion duplicates another claim. |
| `review_status` | enum | `verified` or `needs_review`, derived from anchoring, atomicity, quote length, and provenance. |
| `review_reasons` | array | Machine-readable reasons for `needs_review`. |

## Controlled relations

Use `increases`, `decreases`, `equals`, `differs_from`, `greater_than`, `less_than`, `causes`, `does_not_cause`, `associated_with`, `not_associated_with`, `predicts`, `enables`, `inhibits`, `contains`, `supports`, `contradicts`, `uses`, `reports`, `defines`, or `other`.

Keep direction literal. For "A lowers B relative to C", the subject is `A`, the relation is `decreases`, the object is `B`, and `C` belongs in conditions/comparator text.

## Evidence

The agent supplies:

```json
{
  "source_id": "src_...",
  "quote": "short exact contiguous text",
  "support": "direct",
  "page": 4,
  "unit_id": "src_...:page-4"
}
```

`page`, `unit_id`, `row`, and `json_path` are optional hints. The finalizer computes:

- `location.page`, `location.section`, `location.paragraph`;
- `location.char_start` and `location.char_end` relative to the indexed source unit;
- `location.unit_id`, `location.row`, and `location.json_path` when applicable;
- `match_kind` and `anchored`.
- `quote_sha256`, `quote_characters`, and `minimality`.

The shortest sufficient quote is preferred. It must be contiguous and copied from the supplied source. Do not "clean up" wording, punctuation, units, or numeric notation unless the task explicitly asks for normalization.

## Source provenance

Each source includes its path, filename, SHA-256, media type, extraction method/warnings, and available metadata:

```json
{
  "source_id": "src_...",
  "path": "paper.pdf",
  "sha256": "...",
  "metadata": {
    "title": "Observed title or null",
    "authors": ["Observed author"],
    "year": 2024,
    "version": "input-version",
    "identifiers": {"doi": "..."}
  },
  "extraction": {"status": "ok", "methods": ["pdftotext"], "warnings": []},
  "metadata_candidates": {
    "doi": ["candidate DOI observed in front matter"],
    "years_in_front_matter": [2024]
  }
}
```

Only record values visible in the supplied files, task metadata, or reliable file metadata. `metadata_candidates` are hints observed in the text, not automatically asserted bibliographic facts. Missing metadata is an explicit provenance gap.

## Working claims input

```json
{
  "status": "partial",
  "status_detail": "All requested claims extracted; one provenance field is unavailable.",
  "answer": {},
  "answer_claim_map": {
    "main_result": ["c001"]
  },
  "source_metadata": {
    "src_example": {
      "title": "Title observed in the source",
      "authors": ["Author observed in the source"],
      "year": 2026,
      "version": "input-version",
      "identifiers": {}
    }
  },
  "claims": [
    {
      "claim_id": "c001",
      "assertion": "The reported response increased under the stated condition.",
      "subject": "reported response",
      "relation": "increases",
      "object": "stated condition",
      "value": null,
      "conditions": ["stated condition and unit"],
      "claim_type": "empirical",
      "support": "direct",
      "confidence": 0.9,
      "confidence_basis": ["exact reported comparison"],
      "evidence": [
        {
          "source_id": "src_example",
          "quote": "exact contiguous passage from the input"
        }
      ]
    }
  ],
  "uncertainties": [],
  "conflicts": []
}
```

This snippet is schematic and intentionally not a formal case answer.
