# Evidence-quality review

Read this reference after the first claim draft and before `finalize`.

## Three-pass audit

### Pass 1: Task coverage

1. Restate the requested answer and output fields from `case.json` and `task.md`.
2. Confirm every required field has a concrete value, even when that value says `not_reported`.
3. Confirm claims support the main answer rather than only easy nearby facts.
4. Confirm translation, verification, or question-answering requirements are explicitly represented.

### Pass 2: Claim granularity and direction

For every assertion, read only the assertion and ask:

1. Can it be true or false independently of a second outcome?
2. Does it preserve the population/sample, comparator, condition, duration, unit, and direction?
3. Did a word such as `and`, `while`, or `whereas` combine two truth conditions?
4. Does the relation match the source's direction? `A lowers B` is `subject=A`, `relation=decreases`, `object=B`.
5. Did quantization or rounding turn a reported approximate value into an exact one?
6. Are negative, null, or `not reported` findings distinct from positive claims?

Split or narrow any claim that fails one of these checks.

### Pass 3: Evidence sufficiency

For every evidence item, answer all of the following:

1. Does the quoted passage state the subject, relation, direction, and result?
2. Is the quote contiguous and copied from the actual source unit?
3. Does removing a sentence from the quote change its meaning? If yes, the original span was not minimally sufficient.
4. Is a table caption, column header, unit, or footnote needed? Include the minimum context and name that dependency.
5. Is the claim directly stated, or did arithmetic/logic create it?
6. If indirect, are each arithmetic premise or logical premise explicit and locatable?
7. Does the page/row/JSON path plus character offsets reopen the same source and same quote?
8. Does the source metadata identify the actual paper, author list, year, version, and an identifier where available?

## Red-team patterns

Mark `review_status=needs_review` or weaken the claim when any of these appears:

- the assertion is broader than the sample;
- the quote contains a result for a different group;
- significance is confused with effect size;
- correlation is rewritten as causation;
- a percentage is computed from incomparable denominators;
- a rounded table value is treated as more precise than the table;
- a figure caption is used for a data value visible only in an unlabeled plot;
- OCR changed minus signs, decimal points, superscripts, or units;
- a later paragraph corrects or qualifies an earlier statement.

## Quality signs

- Every material claim has at least one anchored evidence item.
- Table evidence includes the column meaning and unit.
- Derived values have arithmetic premises separated from source observations.
- Missing information appears in `uncertainties` and does not inflate the claim count.
- Every source has a SHA-256 and only observed provenance fields.
- The output is parseable without correcting prose.
- A human can verify a claim in one round trip to the source.
