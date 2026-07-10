# Stage Checklists

## Phase 0

- [ ] Register contest, problem, language, question count, deadline, page rule, template rule, AI-use rule, deliverables, and execution mode.
- [ ] Preserve official statements, attachments, and template with provenance and hashes.
- [ ] Complete `rules-evidence.md` from authoritative sources.
- [ ] Compile an empty registered template and record the evidence.
- [ ] Approve a global paper skeleton and page budget.
- [ ] Run `workflow.py check --gate phase-0`.
- [ ] Write a checkpoint and follow interactive or continuous mode.

## Phase 1

- [ ] Parse objectives, outputs, constraints, ambiguities, and cross-question dependencies.
- [ ] Register literature, external facts, data, terminology, and assumptions.
- [ ] Compare candidate model families in the internal scorecard.
- [ ] Write the global architecture and validation plan.
- [ ] Run at least one captain review round.
- [ ] Score the foundation; task coverage, model validity, and evidence/integrity are each at least 8.0.
- [ ] Draft only low-risk paper sections.
- [ ] Run `workflow.py check --gate phase-1`.
- [ ] Write a checkpoint and follow the selected execution mode.

## Phase 2 Per Question

- [ ] Complete the modeling and figure contracts.
- [ ] Run captain review on the modeling document.
- [ ] Complete code, configuration, machine-readable outputs, figures, and run note.
- [ ] Run relevant unit, bound, limiting-case, conservation, baseline, convergence, reproducibility, plausibility, sensitivity, and stress checks.
- [ ] Run captain review on computation and results.
- [ ] Insert the accepted LaTeX content into the global skeleton.
- [ ] Run captain review on claim-result consistency, figures, units, dependencies, and page budget.
- [ ] Run `workflow.py check --gate qk`.
- [ ] Write a checkpoint and follow the selected execution mode.

## Phase 3

- [ ] Define sensitivity, uncertainty, robustness, and ablation demands from the weakest central claims.
- [ ] Generate machine-readable analyses and source-linked figures.
- [ ] Draft validation, sensitivity, strengths, limitations, conclusion, and abstract.
- [ ] Score the full Chinese paper; every dimension is at least 7.5 and overall is at least 8.0.
- [ ] Run `workflow.py check --gate phase-3`.
- [ ] Write a checkpoint and follow the selected execution mode.

## English Branch

- [ ] Lock a bilingual glossary from the terminology ledger.
- [ ] Translate the finalized Chinese LaTeX section by section.
- [ ] Preserve labels, citations, equations, values, and table/figure identifiers.
- [ ] Scan for untranslated Chinese, command damage, numerical drift, and term inconsistency.

## Phase 4

- [ ] Compile from a clean build directory.
- [ ] Check logs for errors, missing files, undefined references/citations, and layout-affecting warnings.
- [ ] Count pages using the registered rule.
- [ ] Render and inspect every PDF page.
- [ ] Run `audit_workspace.py --write-report`.
- [ ] Build required archives with SHA-256 manifests and verify them.
- [ ] Run `workflow.py check --gate phase-4`.
- [ ] Deliver the final paper, audits, and archive map.

## Blocker Rule

Stop when a mandatory dependency, rule, source, permission, template, input, or evidence item is unavailable. Record the exact blocker and attempted checks. Do not replace the blocked requirement with a weaker workaround without explicit user approval.
