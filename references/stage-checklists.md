# Stage Checklists

## Phase 0

- [ ] Register contest, problem, language, question count, deadline, page rule, template rule, AI-use rule, deliverables, and execution mode.
- [ ] Preserve official statements, attachments, and template with provenance and hashes.
- [ ] Complete the official ambiguity register or a reviewed-no-conflict attestation.
- [ ] Complete `rules-evidence.md` from authoritative sources.
- [ ] Compile an empty registered template and record the evidence.
- [ ] Approve a global paper skeleton and page budget.
- [ ] Register the binding quality profile, including counted-page, literature, collaboration, review, depth, and visual targets.
- [ ] Confirm canonical visual schema: global figures at least 15, tables at least 9, at least six figure types, every modeled question at least two local figures, and only registered letter-only questions at zero.
- [ ] Independently review prompt provenance and obtain later approval from a distinct registered captain.
- [ ] Run `workflow.py check --gate phase-0`.
- [ ] Verify the immutable workspace-local toolchain manifest and script hashes.
- [ ] Write a checkpoint and follow interactive or continuous mode.

## Phase 1

- [ ] Parse objectives, outputs, constraints, ambiguities, and cross-question dependencies.
- [ ] Register literature, external facts, data, terminology, and assumptions.
- [ ] Complete the literature search plan, query log, append-only verification events, verified source notes, BibTeX, and coverage matrix.
- [ ] Bind numeric-critical sources to raw snapshots and complete the raw-to-parameter lineage matrix.
- [ ] Register independent agents and hashed role runs and handoffs.
- [ ] Compare candidate model families in the internal scorecard.
- [ ] Write the global architecture and validation plan.
- [ ] Complete the model-depth matrix, question depth contracts, method-literature coverage, critical-input coverage, locked figure style, and visual storyboard.
- [ ] Run at least one captain review round.
- [ ] Score the foundation; the overall foundation score is at least 8.5 and no hard-fail item remains.
- [ ] Compile each canonical Markdown request and freeze its exact executable request, complete inputs, and complete acceptance records before drafting `problem-analysis` and `assumptions-architecture`.
- [ ] Invoke the registered writer from each immutable package; record registered-template page evidence and complete the bound versioned-output receipts.
- [ ] Run the workspace-local `audit_quality_contracts.py --stage phase-1 --write-report` and preserve its execution receipt.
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
- [ ] Compile and freeze the canonical prompt/request, exact section inputs, complete acceptance records, versioned output, and page budget before drafting.
- [ ] Complete schema-version-2 page evidence with total physical pages, a hash-bound marker-based effective section span, the compiled-source hash, actual class file/options, and a schema-version-2 self-hashed body/table/caption font audit at or above the registered minima. Record `pdffonts` stderr explicitly; permit only the registered exact OpenType/CFF warning under its object-count, embedding, Unicode, non-Type-3, and five-file source-hash conditions.
- [ ] Complete the bound invocation with registered-template page evidence; revisions use a new run and valid supersession chain before insertion into the global skeleton.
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
- [ ] Compile the final bibliography and template; capture and explain every warning in the hash-bound compile receipt.
- [ ] Score the full Chinese paper; every dimension is at least 8.0 and overall is at least 8.7.
- [ ] Run the workspace-local `audit_quality_contracts.py --stage phase-3 --write-report`.
- [ ] Run `workflow.py check --gate phase-3`.
- [ ] Write a checkpoint and follow the selected execution mode.

## English Branch

- [ ] Lock a bilingual glossary from the terminology ledger.
- [ ] Freeze one structured request after an independent source review, with distinct writer/reviewer/translator identities and the complete control-input set, before each English output exists.
- [ ] Translate the finalized Chinese LaTeX section by section and complete each bound invocation receipt.
- [ ] Preserve ordered labels, citations, equations, values/significant digits, paths, glossary terms, and table/figure identifiers; remove all residual Chinese.
- [ ] Run `verify_translation_fidelity.py --write-report` and close every ordered token, environment, formula, path, and glossary mismatch.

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
