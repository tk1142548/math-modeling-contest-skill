---
name: math-modeling-contest
description: Run university mathematical modeling contest projects through registered page and model-depth targets, formal literature search, hashed multi-agent role handoffs, independent iterative review, prompt-receipted Chinese-first writing, reproducible computation, contest-grade visual storytelling, controlled English translation, final PDF inspection, and checksum-based delivery archives. Use for MCM/ICM, CUMCM, IMMC, and similar team modeling contests when Codex must organize or execute an end-to-end entry with high process discipline.
---

# Math Modeling Contest

## Operating Model

Run one contest entry as a gated workflow with these roles:

- `captain`: own scope, state transitions, global consistency, rubric scoring, and user communication
- `modeler`: turn the statement into mathematical objects, screen candidate models, define assumptions, validation, preprocessing, and figures
- `coder`: implement approved models, preserve provenance, run numerical checks, and generate reproducible tables and figures
- `writer`: draft only from accepted evidence, models, and results inside one approved paper skeleton
- `reviewer`: independently challenge the frozen model, computation, evidence, writing, and visuals until major defects are closed
- `translator`: for English submissions, lock terminology and translate the finalized Chinese LaTeX section by section

Use real independent agents whenever subagents are available. The initialized default is
`multi-agent-required`: register at least four distinct agents, keep authors and reviewers
separate, hash every run and handoff, and preserve only task/evidence records rather than
private reasoning. Use `role-simulated` only when the runtime genuinely cannot create
subagents and register that constraint before Phase 1.

## Hard Rules

1. Keep `99-logs/master-iteration-log.md` truthful and append-only. Record each review round separately and fill the actual changes after they occur.
2. Keep role artifacts in the layout defined by [references/workspace-layout.md](references/workspace-layout.md). Do not draft the paper in scratch files outside the workspace.
3. Treat `00-admin/project-state.json` as the workflow state. Do not advance a gate until `scripts/workflow.py check` passes or the captain records a narrowly scoped, evidence-based exemption.
4. Stop on missing official rules, required inputs, permissions, packages, templates, or evidence. Do not silently substitute a weaker source, method, or output.
5. Do not fabricate literature, BibTeX, data, parameters, results, figures, citations, or LaTeX references. Label inference, assumption, and external fact distinctly in the evidence ledger.
6. Make every reported number traceable to an input, script, configuration, and generated output. Never copy a number from console text into the paper without a durable result file.
7. For each model, run applicable dimensional, boundary, conservation, baseline, plausibility, and reproducibility checks from [references/quality-gates.md](references/quality-gates.md).
8. Use one canonical name, symbol, unit, and abbreviation per concept. Lock them in `01-shared/terminology-ledger.csv` before substantial drafting.
9. Approve one global paper skeleton and page budget in Phase 1. Do not let question-level writing create a competing top-level structure.
10. Keep candidate-model comparisons and rejected alternatives in internal decision files. In the submission, explain the accepted model directly and honestly; do not expose internal option-selection narration.
11. When English is required, complete the modeling and full Chinese paper first unless the user explicitly overrides this order. Preserve LaTeX commands and use the locked glossary during translation.
12. Render and inspect the final PDF. Text extraction alone is not a layout review.
13. Distinguish the official submission package from the reproducibility archive. Never imply that internal logs or code should be uploaded to a contest portal unless the rules require them.
14. Treat `00-admin/quality-profile.json` as a binding contract. For a 25-page MCM-style entry, default to 20--25 counted pages, 12 pt minimum body/table/caption text, at least 20 verified references including 14 primary or authoritative sources, 15 numbered figures, 9 numbered tables, and the registered model-depth minimums. Change these only to match an official rule or a stricter user requirement.
15. A role folder is not multi-agent evidence. Record agent identities, hashed inputs and outputs, handoffs, author/reviewer separation, responses, and verification rounds using [references/collaboration-and-review.md](references/collaboration-and-review.md).
16. Prompt provenance initializes as `pending`. A registered independent reviewer must pass it and a distinct registered captain must approve it through `record_prompt_run.py`; only then may the canonical Markdown request be compiled to its unique hash-bound executable JSON request.
17. Before every substantive draft, freeze the approved canonical prompt, exact compiled request, complete section-specific input categories, complete figure/citation/review acceptance records, registered writer, versioned legal output path, and registered page budget with `scripts/record_prompt_run.py freeze`. Complete the receipt only after a bound runtime invocation record and registered-template page-count evidence exist. A copied prompt, weakened alternate request, incomplete input manifest, overwritten draft, or post-hoc receipt does not pass.
18. Plan figures as a visual narrative. Lock paper-matching fonts, semantic colors, legend rules, figure types, and caption claims before plotting; regenerate any figure with overlap, clipping, inconsistent fonts, or weak decision value.
19. For English submissions, freeze and complete one structured translation request per required section with three distinct registered identities: writer, source reviewer, and translator. Bind the full control-input set. Phase 4 requires a complete receipt set and a current passing ordered machine-fidelity report.
20. A literature-query row is not source verification. Record every selected source with `scripts/record_literature_event.py`, bind its active event ID in the query log, and use append-only corrections when verification is superseded. Numeric-critical sources require a local raw snapshot, SHA-256, license or terms, and acquisition time.
21. Register every material contradiction in the official statement. A high-impact ambiguity blocks model acceptance until an evidence-based resolution or explicit multi-scenario contract is recorded; when none exists, record a reviewed-no-conflict attestation.
22. Bind every core method to a direct selected source, every critical state/constraint/objective input to a valid parameter or explicit assumption, and every critical activity factor through raw source, processing script, derived table, and parameter ID.
23. After initialization, frozen gates run only from `09-reproducibility/scripts/`. Preserve the immutable toolchain manifest and per-stage execution receipt in every review snapshot so isolated replay never depends on the current skill installation.
24. Page-budget evidence must bind the exact compiled source hash, actual document-class file and options, rendered PDF, and a separate self-hashed font-settings audit. Preserve total physical `rendered_pages`, but enforce the budget against `section_span.effective_pages`, computed from unique rendered start/end markers with normalized page-top coordinates by the hash-bound workspace-local measurement script. The markers must bound the complete semantic section; splitting architecture or other required content into another section does not reduce its span. Record the observed minimum body, table, and caption sizes; reject the receipt if any is below the registered quality profile. Nonempty `pdffonts` stderr fails unless every line is the registered exact Poppler OpenType/CFF warning, occurs exactly once per `CID Type 0C (OT)` font object, and the audit proves full embedding, Unicode mapping, no Type 3 fonts, and exact equality with the five-file source-font SHA-256 whitelist. Any additional warning fails.

Record collaboration evidence with `scripts/record_collaboration_event.py`; do not hand-edit hashes.

## First Actions

1. Read [references/stage-checklists.md](references/stage-checklists.md), [references/artifact-contracts.md](references/artifact-contracts.md), [references/logging-spec.md](references/logging-spec.md), [references/collaboration-and-review.md](references/collaboration-and-review.md), [references/invocation-and-translation-protocol.md](references/invocation-and-translation-protocol.md), [references/literature-workflow.md](references/literature-workflow.md), [references/model-depth-and-page-budget.md](references/model-depth-and-page-budget.md), and [references/visual-storytelling.md](references/visual-storytelling.md).
2. Register the contest name, problem identifier, language, question count, deadline, page rule, template rule, AI-use rule, deliverables, and execution mode.
3. Select `interactive` or `continuous` execution:
   - `interactive`: stop for user approval at every major checkpoint.
   - `continuous`: write and report every checkpoint, then continue automatically when the gate passes and no blocker exists. Use this only when the user requested end-to-end completion or an active persistent goal.
4. Initialize the workspace only after the profile is known:

```powershell
python scripts/init_workspace.py --root <contest-workspace> --questions 4 --english --execution-mode continuous --collaboration-mode multi-agent-required --paper-min-pages 20 --paper-max-pages 25 --minimum-body-font-pt 12 --minimum-table-font-pt 12 --minimum-caption-font-pt 12
```

Use `--resume` only when the workspace already passes the current immutable prompt-contract
preflight. It performs no write before that preflight. For a verified legacy workspace, read
[references/workspace-migration.md](references/workspace-migration.md), run
`migrate_workspace.py --dry-run`, then apply the atomic migration. Migration never inherits a
legacy prompt approval. Use `--force` only for a disposable workspace.
5. Copy official statements, attachments, and templates into `01-shared/`; record source URLs, access times, and hashes.
6. Compile the empty official template before content is written. The bundled template is a drafting fallback, not proof that it is the current official submission template.
7. Complete `official-ambiguity-register.csv`, including a reviewed-no-conflict attestation when the official inputs are internally consistent.

## State and Gate Commands

After initialization, run gates from the workspace-local immutable toolchain:

```powershell
python <contest-workspace>/09-reproducibility/scripts/workflow.py status --root <contest-workspace>
python <contest-workspace>/09-reproducibility/scripts/workflow.py check --root <contest-workspace> --gate phase-0
python <contest-workspace>/09-reproducibility/scripts/workflow.py advance --root <contest-workspace> --gate phase-0
```

Valid gates are `phase-0`, `phase-1`, `q1` through `qN`, `phase-3`, and `phase-4`. `advance` refuses an out-of-order transition or a failed contract.

## Workflow

### Phase 0: Rules, Inputs, and Feasibility

Load:

- [references/stage-checklists.md](references/stage-checklists.md)
- [references/evidence-provenance.md](references/evidence-provenance.md)
- [references/workspace-layout.md](references/workspace-layout.md)

Execute:

1. Complete `contest-profile.md` and `rules-evidence.md` from authoritative sources.
2. Register problem files and external data in the manifests with hashes.
3. Compile the empty official or registered fallback template and record the command, engine, exit status, and PDF path.
4. Define the global paper skeleton and page budget.
5. Register the quality profile, including counted pages, minimum body/table/caption font sizes, literature coverage, model depth, collaboration, review rounds, and visual targets.
   Register every letter-only official task with `--letter-question qN`; its local figure minimum becomes zero while the full-paper figure target remains binding. All other questions retain at least two figures.
6. Run `workflow.py check --gate phase-0`, log the checkpoint, and follow the selected execution mode.
7. Confirm `09-reproducibility/toolchain-manifest.json` binds the workspace-local audit, workflow, prompt, translation, and evidence scripts before freezing any review package.

### Phase 1: Evidence, Decomposition, and Model Architecture

Load:

- [references/literature-template.md](references/literature-template.md)
- [references/role-prompts.md](references/role-prompts.md)
- [references/quality-gates.md](references/quality-gates.md)

Execute:

1. Register the agent roster, give each agent a bounded role task, and record hashed inputs and outputs.
2. Parse objectives, outputs, constraints, ambiguities, coupled decisions, and data gaps.
3. Execute the formal search protocol. Complete the search plan, query log, append-only verification events, verified notes, BibTeX, coverage matrix, evidence ledger, data manifest, terminology ledger, assumption register, and numeric lineage matrix before architecture acceptance.
4. Compare viable model families in an internal scorecard. Test fit to the question, data demand, validation path, interpretability, numerical risk, and contest time/page budget.
5. Draft the global model architecture, model-depth matrix, question depth contracts, method-literature coverage, critical-input coverage, dependency graph, validation plan, page architecture, and visual storyboard.
6. Let an independent reviewer challenge the foundation and let the captain score it. Revise until all hard gates pass and the contest rubric foundation score is at least 8.5/10.
7. Freeze and complete separate writer invocations for `problem-analysis` and `assumptions-architecture` using only captain-accepted evidence.
8. Run the workspace-local `audit_quality_contracts.py --stage phase-1 --write-report`, then run the workspace-local `workflow.py check --gate phase-1`; preserve their hashes, project-state hash, command, time, and exit code in the snapshot.

### Phase 2: Question Loop

For each question `qk`:

1. The modeler writes the artifact contract: objective, inputs, outputs, assumptions, equations, constraints, algorithm, validation plan, uncertainty plan, and figure contracts.
2. An independent reviewer critiques the modeling document; the modeler responds and the reviewer verifies the revision.
3. The coder implements the accepted model with a single documented entry command, explicit configuration, deterministic seeds when applicable, durable result tables, and source-linked figures.
4. Run applicable numerical gates. Compare against at least one baseline, bound, limiting case, or independent calculation unless mathematically impossible; record why when exempted.
5. The reviewer and captain inspect code, result plausibility, provenance, failure modes, and visual contracts. Regenerate figures that fail font, color, legend, label, grayscale, or caption QA.
6. Before drafting, compile the registered canonical Markdown request, then freeze it with the exact section contract, complete accepted artifacts and records, a unique versioned output, and page budget. Invoke the registered writer from that package, save the runtime invocation record and registered-template page-count evidence, and complete the receipt. Revisions create a new run and use `--supersedes-run-id`; never overwrite a prior output or receipt.
7. The reviewer checks claim-result consistency, units, citations, figures, cross-question dependencies, and page budget. Complete at least two verified rounds for the question, with a final `pass` and no open blocker or major defect.
8. Run `audit_quality_contracts.py --stage qk`, then run `workflow.py check --gate qk`, log the checkpoint, and follow the selected execution mode.

### Phase 3: Robustness and Synthesis

1. Let the writer and modeler define sensitivity, uncertainty, robustness, and ablation demands from the paper's weakest claims.
2. Let the coder run the requested analyses and store machine-readable outputs and figure source data.
3. Draft sensitivity, validation, strengths, limitations, and conclusion sections. Write the abstract last.
4. Freeze and complete writer invocations for robustness and evaluation, conclusion, and abstract.
5. Compile the final bibliography and registered template, capture every warning from the actual log, and independently explain and accept each safe warning; any uncaptured or unexplained warning blocks synthesis.
6. Run at least three independent full-paper review rounds across model validity, numerical traceability, evidence and citations, visual narrative, writing, compliance, and page architecture. Require a final `pass` with no open blocker or major defect.
7. Score the full Chinese paper with [references/contest-rubric.md](references/contest-rubric.md). Revise any dimension below 8.0 and require an overall score of at least 8.7 before translation.
8. Run the workspace-local `audit_quality_contracts.py --stage phase-3 --write-report`, then run the workspace-local `workflow.py check --gate phase-3`, log the checkpoint, and follow the selected execution mode.

### English Submission Branch

1. Read [references/translation-agent-instruction.txt](references/translation-agent-instruction.txt) and [references/translation-request-template.txt](references/translation-request-template.txt).
2. Build and lock a bilingual glossary from the terminology ledger.
3. For every required section, freeze a structured request with `record_translation_run.py freeze`. Bind the valid writer receipt, exact Chinese source, independent source-review record, accepted context manifest, glossary, terminology ledger, shared bibliography, instruction, source token manifest, label/path registry, registered translator, and legal output path before the translation exists.
4. Translate section by section, save the bound runtime invocation record, and complete the receipt. Do not recompute generated numbers; carry them from accepted tables and macros.
5. Run `verify_translation_fidelity.py --write-report`. Close every ordered mismatch in numbers and significant digits, units, LaTeX commands and environments, labels, references, citation keys, formula structure, file paths, and glossary terms; residual Chinese is a hard failure.

### Phase 4: Final Audit and Delivery

Load [references/release-and-submission.md](references/release-and-submission.md).

1. Compile from a clean build directory and inspect the log for errors, undefined references/citations, missing files, and layout-affecting warnings.
2. Count pages using the registered contest rule, including the AI-use report treatment.
3. Render every page to images and inspect typography, equations, tables, figures, captions, page numbering, and whitespace.
4. Generate counted-page, visual, citation, table, and font metrics:

```powershell
python scripts/inspect_pdf.py --root <contest-workspace> --paper <final-paper.pdf>
```

5. Run:

```powershell
python <contest-workspace>/09-reproducibility/scripts/audit_quality_contracts.py --root <contest-workspace> --stage phase-4 --write-report
python <contest-workspace>/09-reproducibility/scripts/audit_workspace.py --root <contest-workspace> --write-report
python <contest-workspace>/09-reproducibility/scripts/workflow.py check --root <contest-workspace> --gate phase-4
```

6. Build two archives when requested: the official submission package and the reproducibility bundle. Use `scripts/build_archive.py`; each archive must contain a SHA-256 manifest.
7. Deliver the final paper, audit report, archive manifest, and a concise map of the workspace.

## Reference Routing

- [references/artifact-contracts.md](references/artifact-contracts.md): required artifacts and acceptance conditions
- [references/contest-rubric.md](references/contest-rubric.md): contest-specific scoring and revision thresholds
- [references/evidence-provenance.md](references/evidence-provenance.md): source tiers, claim status, data and result traceability
- [references/quality-gates.md](references/quality-gates.md): model, code, numerical, figure, and writing checks
- [references/release-and-submission.md](references/release-and-submission.md): PDF audit and archive policy
- [references/workspace-layout.md](references/workspace-layout.md): folder ownership and expected locations
- [references/logging-spec.md](references/logging-spec.md): mandatory review and checkpoint log format
- [references/role-prompts.md](references/role-prompts.md): role responsibilities and boundaries
- [references/literature-template.md](references/literature-template.md): source note format
- [references/ai-writing-prompts.txt](references/ai-writing-prompts.txt): approved canonical section-drafting prompt
- [references/writer-prompts/adaptation-manifest.json](references/writer-prompts/adaptation-manifest.json): immutable original, approved canonical adaptation, reviewed diff, hashes, and approval provenance
- [references/literature-workflow.md](references/literature-workflow.md): search, verification, coverage, and citation audit
- [references/literature-verification-event-schema.json](references/literature-verification-event-schema.json): immutable source-verification event fields and hashes
- [references/collaboration-and-review.md](references/collaboration-and-review.md): multi-agent evidence, handoffs, prompt receipts, and reviewer loops
- [references/invocation-and-translation-protocol.md](references/invocation-and-translation-protocol.md): pre-invocation packages, completion records, translation receipts, and machine-fidelity commands
- [references/model-depth-and-page-budget.md](references/model-depth-and-page-budget.md): substantive model depth and 20--25 page architecture
- [references/visual-storytelling.md](references/visual-storytelling.md): storyboard, paper-matching typography, palette, legend, and visual QA
