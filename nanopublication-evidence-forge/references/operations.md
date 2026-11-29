# Operations and exception handling

## Contents

- Text extraction
- Scanned PDFs and OCR
- Figures and tables
- Evidence conflicts
- Contract ambiguity
- Time-budget protocol
- Final preflight

## Text extraction

Run `nanopub.py index` on the actual material. Inspect `sources[].extraction`, `units`, and warnings. A nonzero source count does not prove that every file is readable. Compare page count with the unit count for PDFs.

If text is duplicated, out of order, or contains hidden decoy content, preserve the source hash and extraction warning. Prefer the visible logical reading order only when the task asks for a cleaned answer; evidence offsets must still point to the indexed unit.

## Scanned PDFs and OCR

When the text layer is empty or implausibly short:

1. Verify that the PDF is the actual supplied source and is not corrupt/password-protected.
2. Use the runtime `pdf-render-tool` and `ocr-tool`, or rerun the indexer with `--ocr always`.
3. Inspect the rendered page for crop, rotation, tables, labels, and superscripts.
4. Add OCR quality to `confidence_basis` and `uncertainties`.
5. Keep the OCR quote and locator tied to the page actually inspected. Do not claim character-perfect typography.

If OCR is unavailable or unreadable, produce a partial result identifying the exact pages/files that require manual review.

## Figures and tables

Use the caption plus the minimum data cells/labels needed to interpret the claim. Record the figure/table label in `location.section` or the evidence `note`. If the value comes from a plotted mark whose numeric value is not printed, describe it as an estimate and lower confidence. Never invent a table value from an unlabeled plot.

For a claim spanning multiple panels, use one evidence item per panel or combine only when the comparison itself is explicitly shown.

## Evidence conflicts

When the material reports conflicting values:

- keep both values with separate locators;
- check populations, protocols, versions, units, and rounding;
- add a `conflicts[]` record with `resolution: "unresolved"`, `"source-specific"`, or `"task-condition-resolved"`;
- make the main result conditional or partial instead of averaging unrelated values.

When the assertion and evidence conflict, change the assertion, not the quote.

## Contract ambiguity

Read `case.json` and `task.md` together. The task prose controls scientific intent; `output_contract` controls shape. If a required field is not defined, use a transparent object with `value`, `unit`, `conditions`, and `evidence_claim_ids`, state the interpretation in `status_detail`, and preserve the original contract.

Do not rename, omit, or flatten required fields merely because the generic template uses another name.

## Time-budget protocol

Save an honest partial result after the first useful answer. Spend remaining budget on:

1. unsupported or missing task outputs;
2. exact anchoring of material claims;
3. source metadata and uncertainty;
4. duplicate/compound-claim cleanup;
5. final validation.

Do not spend time generating decorative artifacts unless the case contract requires them. Office/slide outputs, when explicitly required, need real PDF/PNG renders and must not displace `result.json`.

## Final preflight

1. Run `nanopub.py validate`.
2. Confirm every quoted evidence item is anchored and has page, paragraph, and character offsets, or a row/JSON-path locator.
3. Confirm every required output field exists at top level.
4. Confirm sources are the actual supplied files and hashes match.
5. Confirm missing provenance and uncertainty are visible rather than guessed.
6. Confirm the artifact contains no API token, password, cookie, hidden test, or private path.
7. Keep `result.json` even if extraction is partial.
