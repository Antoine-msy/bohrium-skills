# Calibration examples and question set

Everything in this file is **EXAMPLE ONLY**. It is an interface and reasoning calibration aid, not a platform case answer, formal test result, or whiteboard.

## Minimal input

`example-source.md`:

```markdown
# EXAMPLE ONLY: controlled filtration note

## Table 1

| Treatment | n | Pre mean (SD), particles/mL | Post mean (SD), particles/mL | Pressure drop |
|---|---:|---:|---:|---:|
| Filter A | 12 | 120 (8) | 90 (6) | 12 kPa |
| Filter B | 12 | 118 (7) | 105 (7) | 9 kPa |

Both treatments were observed for 30 minutes at 20 °C. The authors reported a
post-treatment mean difference of 15 particles/mL, p = 0.02, using a two-sided
alpha of 0.05. The note did not report performance beyond 30 minutes.
```

`case.json` excerpt:

```json
{
  "case_id": "example-only-filtration",
  "output_contract": {
    "required_fields": ["main_result"]
  }
}
```

## Call

```bash
python scripts/nanopub.py index example-source.md --input-root . --out work/source-index.json
python scripts/nanopub.py finalize \
  --index work/source-index.json \
  --claims work/claims-input.json \
  --case case.json \
  --out output/result.json
python scripts/nanopub.py validate --result output/result.json --case case.json
```

## Abbreviated illustrative output

```json
{
  "case_id": "example-only-filtration",
  "status": "partial",
  "main_result": "Filter A reduced the mean particle count by 30 particles/mL.",
  "answer_claim_map": {
    "main_result": [
      "c010"
    ]
  },
  "claims": [
    {
      "claim_id": "c001",
      "assertion": "Filter A reduced the mean particle count from 120 to 90 particles/mL after 30 minutes at 20 °C.",
      "subject": "Filter A",
      "relation": "decreases",
      "object": "mean particle count",
      "value": "30 particles/mL",
      "support": "direct",
      "evidence": [
        {
          "quote": "Filter A reduced the mean particle count from 120 particles/mL to 90 particles/mL",
          "location": {
            "section": "Results",
            "paragraph": 1,
            "char_start": 48,
            "char_end": 120
          }
        }
      ]
    }
  ],
  "uncertainties": [
    {
      "kind": "uncertainty_not_reported",
      "detail": "The example note gives no confidence interval."
    }
  ]
}
```

The real finalizer adds source IDs, hashes, exact offsets, checks, and an honest `partial`/`success` status. The offsets above are illustrative only; do not reuse them.

## Twenty EXAMPLE ONLY claims

All twenty rows below are atomic assertions about the invented example above. The exact evidence cell is intentionally short. `Direct` copies what the source states; `Indirect` records arithmetic needed to combine two stated cells and must include those premises.

| ID | Type / relation | Atomic assertion | Exact evidence | Support |
|---|---|---|---|---|
| C01 | definition / uses | Filter A is a treatment in the example table. | `Filter A` | Direct |
| C02 | definition / defines | The reported endpoint is mean particle count. | `Pre mean (SD), particles/mL` / `Post mean (SD), particles/mL` | Direct |
| C03 | empirical / equals | Filter A's pre-treatment mean was 120 particles/mL. | `Filter A \| 12 \| 120 (8)` | Direct |
| C04 | empirical / equals | Filter A's pre-treatment SD was 8 particles/mL. | `120 (8)` | Direct |
| C05 | empirical / equals | Filter A's post-treatment mean was 90 particles/mL. | `90 (6)` | Direct |
| C06 | empirical / equals | Filter A's post-treatment SD was 6 particles/mL. | `90 (6)` | Direct |
| C07 | empirical / equals | Filter A's sample size was 12. | `Filter A \| 12` | Direct |
| C08 | methodological / equals | The stated observation period was 30 minutes. | `observed for 30 minutes` | Direct |
| C09 | methodological / equals | The stated temperature was 20 °C. | `at 20 °C` | Direct |
| C10 | comparative / decreases | Filter A's post mean was 30 particles/mL lower than its pre mean. | `120 (8)` and `90 (6)` | Indirect: 120 − 90 = 30 |
| C11 | comparative / decreases | Filter A's reported relative reduction was 25%. | `120 (8)` and `90 (6)` | Indirect: (120 − 90) / 120 = 0.25 |
| C12 | empirical / equals | Filter B's post-treatment mean was 105 particles/mL. | `Filter B \| 12 \| 118 (7) \| 105 (7)` | Direct |
| C13 | empirical / equals | Filter B's post-treatment SD was 7 particles/mL. | `105 (7)` | Direct |
| C14 | empirical / equals | Filter B's sample size was 12. | `Filter B \| 12` | Direct |
| C15 | comparative / greater_than | The reported post-treatment mean difference was 15 particles/mL. | `post-treatment mean difference of 15 particles/mL` | Direct |
| C16 | empirical / equals | The reported difference had p = 0.02. | `p = 0.02` | Direct |
| C17 | methodological / equals | The authors used a two-sided alpha of 0.05. | `two-sided alpha of 0.05` | Direct |
| C18 | inferential / less_than | The reported p value was below the stated alpha threshold. | `p = 0.02` and `alpha of 0.05` | Indirect: 0.02 < 0.05 |
| C19 | empirical / equals | Filter A's pressure drop was 12 kPa. | `Filter A \| 12 \| ... \| 12 kPa` | Direct |
| C20 | comparative / greater_than | Filter A's pressure drop was 3 kPa higher than Filter B's. | `12 kPa` and `9 kPa` | Indirect: 12 − 9 = 3 |

The example does **not** establish persistence after 30 minutes, performance at
another temperature, or an exhaustive causal mechanism. Those are omissions to
record under `uncertainties`, not additional assertions.

## Reusable question set

Use these checks on a generated set:

1. Can each assertion be judged true or false independently?
2. Are conjunction, comparison, and causality split when they have separate truth conditions?
3. Are units, direction, baseline, comparator, and population retained?
4. Is the quote contiguous and exact?
5. Is the quote the minimum sufficient span?
6. Is a table caption needed to interpret the quoted cell?
7. Does the evidence directly state the assertion or require an inference?
8. If inferred, is every premise recorded?
9. Does the locator return to the same source with the same hash?
10. Are authors, year, DOI, and version observed rather than guessed?
11. Are absent confidence intervals or uncertainty propagated?
12. Are OCR/scan limits disclosed?
13. Are conflicts retained instead of averaged away?
14. Are duplicate normalized assertions marked?
15. Are claim identifiers stable across reruns with unchanged input?
16. Are output-contract fields preserved at top level?
17. Does the status match actual coverage?
18. Are unsupported statements marked `partial` or `uncertain`?
19. Can a downstream parser consume `result.json` without free-text cleanup?
20. Can a human reopen the cited page, row, or JSON path and verify the claim?
