# Contest Rubric

This is an internal quality rubric, not an official award formula. Score each dimension from 0 to 10 and cite artifact evidence for every score.

| Dimension | Weight | 9-point anchor |
|---|---:|---|
| Task coverage | 15% | Every requested output is explicit, correctly scoped, and linked across questions. |
| Model validity | 20% | Assumptions, equations, constraints, units, and system boundaries are coherent and defensible. |
| Computational rigor | 15% | Results reproduce cleanly and pass baselines, bounds, convergence, and plausibility checks. |
| Validation and uncertainty | 15% | Central claims survive meaningful validation, sensitivity, or stress tests with limitations stated. |
| Insight and decision value | 10% | Results identify mechanisms, bottlenecks, thresholds, and actionable trade-offs beyond numerical reporting. |
| Communication and figures | 10% | The paper has a clear global narrative, readable figures, disciplined notation, and efficient page use. |
| Evidence and integrity | 10% | Claims, data, parameters, citations, and generated outputs are traceable with calibrated certainty. |
| Compliance and delivery | 5% | Template, anonymity, page rule, AI-use report, filenames, and package contents comply with registered rules. |

## Hard Fails

Regardless of weighted score, do not pass a stage with:

- an unanswered official task
- fabricated or unverifiable evidence
- a central numerical result without a reproducible source
- physically impossible output left unexplained
- a broken official template, page violation, or missing required deliverable
- inconsistent team number or problem identifier
- undefined references or citations in the final PDF

## Thresholds

- below 6.5: structural rework required
- 6.5 to below 7.5: internal draft
- 7.5 to below 8.0: strong draft with targeted revisions
- 8.0 to below 8.7: competition-ready after final audit
- 8.7 or higher: distinction-level internal target; still not an award guarantee

Phase 1 requires at least 8.0 on task coverage, model validity, and evidence/integrity. Phase 3 requires every dimension at least 7.5 and weighted overall at least 8.0.

## Revision Loop

1. Score the full artifact before changing prose.
2. Separate structural failures from presentation defects.
3. Fix the lowest high-weight dimension first.
4. Re-run affected numerical and provenance checks.
5. Stop after three rounds or two consecutive weighted improvements below 0.2; report the unresolved bottleneck instead of polishing around it.

