# Stage Checklists

## Phase 0

- [ ] Register contest, problem, language, question count, deadline, page rule, template rule, AI-use rule, deliverables, and execution mode.
- [ ] Preserve official statements, attachments, and template with provenance and hashes.
- [ ] Complete `rules-evidence.md` from authoritative sources.
- [ ] Compile an empty registered template and record the evidence.
- [ ] Approve a global paper skeleton and page budget.
- [ ] Register the binding quality profile, including counted-page, literature, collaboration, review, depth, and visual targets.
- [ ] Run `workflow.py check --gate phase-0`.
- [ ] Write a checkpoint and follow interactive or continuous mode.

## Phase 1

- [ ] Parse objectives, outputs, constraints, ambiguities, and cross-question dependencies.
- [ ] Register literature, external facts, data, terminology, and assumptions.
- [ ] Complete the literature search plan, query log, verified source notes, BibTeX, and coverage matrix.
- [ ] Register independent agents and hashed role runs and handoffs.
- [ ] Compare candidate model families in the internal scorecard.
- [ ] Write the global architecture and validation plan.
- [ ] Complete the model-depth matrix, question depth contracts, locked figure style, and visual storyboard.
- [ ] Run at least one captain review round.
- [ ] Score the foundation; the overall foundation score is at least 8.5 and no hard-fail item remains.
- [ ] Freeze accepted inputs and requests before drafting `problem-analysis` and `assumptions-architecture`.
- [ ] Invoke the registered writer from each immutable package and complete the bound receipts.
- [ ] Run `audit_quality_contracts.py --stage phase-1`.
- [ ] Run `workflow.py check --gate phase-1`.
- [ ] Write a checkpoint and follow the selected execution mode.

## Phase 2 Per Question

- [ ] Complete the modeling and figure contracts.
- [ ] Complete the question depth contract.
- [ ] Run captain review on the modeling document.
- [ ] Complete code, configuration, machine-readable outputs, figures, and run note.
- [ ] Run relevant unit, bound, limiting-case, conservation, baseline, convergence, reproducibility, plausibility, sensitivity, and stress checks.
- [ ] Run captain review on computation and results.
- [ ] Run figure QA for font, palette, legend, labels, grayscale, caption claim, and final-width legibility.
- [ ] Freeze the canonical prompt, question request, accepted inputs, and acceptance records before drafting.
- [ ] Complete the bound question invocation and receipt, then insert the accepted LaTeX content into the global skeleton.
- [ ] Complete at least two independent reviewer rounds and close every blocker and major defect.
- [ ] Run captain review on claim-result consistency, figures, units, citations, dependencies, and page budget.
- [ ] Run `audit_quality_contracts.py --stage qk`.
- [ ] Run `workflow.py check --gate qk`.
- [ ] Write a checkpoint and follow the selected execution mode.

## Phase 3

- [ ] Define sensitivity, uncertainty, robustness, and ablation demands from the weakest central claims.
- [ ] Generate machine-readable analyses and source-linked figures.
- [ ] Draft validation, sensitivity, strengths, limitations, conclusion, and abstract.
- [ ] Freeze and complete writer invocation evidence for robustness and evaluation, conclusion, and abstract.
- [ ] Complete at least three independent full-paper review rounds ending in a pass with no blocker or major defect.
- [ ] Score the full Chinese paper; every dimension is at least 8.0 and overall is at least 8.7.
- [ ] Run `audit_quality_contracts.py --stage phase-3`.
- [ ] Run `workflow.py check --gate phase-3`.
- [ ] Write a checkpoint and follow the selected execution mode.

## English Branch

- [ ] Lock a bilingual glossary from the terminology ledger.
- [ ] Freeze one structured request with an independent registered translator before each English output exists.
- [ ] Translate the finalized Chinese LaTeX section by section and complete each bound invocation receipt.
- [ ] Preserve labels, citations, equations, values, and table/figure identifiers.
- [ ] Run `verify_translation_fidelity.py --write-report` and close every number, unit, command, label, reference, citation, and formula-structure mismatch.

## Phase 4

- [ ] Compile from a clean build directory.
- [ ] Check logs for errors, missing files, undefined references/citations, and layout-affecting warnings.
- [ ] Count pages using the registered rule.
- [ ] Render and inspect every PDF page.
- [ ] Generate `final-paper-metrics.json`; verify counted pages, numbered figures and tables, citations, and embedded fonts.
- [ ] Run `audit_quality_contracts.py --stage phase-4 --write-report`.
- [ ] Run `audit_workspace.py --write-report`.
- [ ] Build required archives with SHA-256 manifests and verify them.
- [ ] Run `workflow.py check --gate phase-4`.
- [ ] Deliver the final paper, audits, and archive map.

## Blocker Rule

Stop when a mandatory dependency, rule, source, permission, template, input, or evidence item is unavailable. Record the exact blocker and attempted checks. Do not replace the blocked requirement with a weaker workaround without explicit user approval.
