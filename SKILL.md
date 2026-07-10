---
name: math-modeling-contest
description: Run university mathematical modeling contest projects through rule registration, evidence and data provenance, candidate-model screening, question-level modeling, reproducible computation, contest-grade figures, Chinese-first LaTeX drafting, controlled English translation, sensitivity and validation analysis, rubric-based captain gates, final PDF inspection, and checksum-based delivery archives. Use for MCM/ICM, CUMCM, IMMC, and similar team modeling contests when Codex must organize or execute an end-to-end entry with high process discipline.
---

# Math Modeling Contest

## Operating Model

Run one contest entry as a gated workflow with these roles:

- `captain`: own scope, state transitions, global consistency, rubric scoring, and user communication
- `modeler`: turn the statement into mathematical objects, screen candidate models, define assumptions, validation, preprocessing, and figures
- `coder`: implement approved models, preserve provenance, run numerical checks, and generate reproducible tables and figures
- `writer`: draft only from accepted evidence, models, and results inside one approved paper skeleton
- `translator`: for English submissions, lock terminology and translate the finalized Chinese LaTeX section by section

When the user explicitly requests subagents, create independent role agents when available. Otherwise simulate the roles serially while preserving role folders, review gates, and logs.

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

## First Actions

1. Read [references/stage-checklists.md](references/stage-checklists.md), [references/artifact-contracts.md](references/artifact-contracts.md), and [references/logging-spec.md](references/logging-spec.md).
2. Register the contest name, problem identifier, language, question count, deadline, page rule, template rule, AI-use rule, deliverables, and execution mode.
3. Select `interactive` or `continuous` execution:
   - `interactive`: stop for user approval at every major checkpoint.
   - `continuous`: write and report every checkpoint, then continue automatically when the gate passes and no blocker exists. Use this only when the user requested end-to-end completion or an active persistent goal.
4. Initialize the workspace only after the profile is known:

```powershell
python scripts/init_workspace.py --root <contest-workspace> --questions 4 --english --execution-mode continuous
```

Use `--resume` to add missing scaffold files without overwriting work. Use `--force` only for a disposable workspace.
5. Copy official statements, attachments, and templates into `01-shared/`; record source URLs, access times, and hashes.
6. Compile the empty official template before content is written. The bundled template is a drafting fallback, not proof that it is the current official submission template.

## State and Gate Commands

Run these from the skill folder:

```powershell
python scripts/workflow.py status --root <contest-workspace>
python scripts/workflow.py check --root <contest-workspace> --gate phase-0
python scripts/workflow.py advance --root <contest-workspace> --gate phase-0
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
5. Run `workflow.py check --gate phase-0`, log the checkpoint, and follow the selected execution mode.

### Phase 1: Evidence, Decomposition, and Model Architecture

Load:

- [references/literature-template.md](references/literature-template.md)
- [references/role-prompts.md](references/role-prompts.md)
- [references/quality-gates.md](references/quality-gates.md)

Execute:

1. Parse objectives, outputs, constraints, ambiguities, coupled decisions, and data gaps.
2. Build the literature package, evidence ledger, data manifest, terminology ledger, and assumption register.
3. Compare viable model families in an internal scorecard. Test fit to the question, data demand, validation path, interpretability, numerical risk, and contest time/page budget.
4. Draft the global model architecture, dependency graph between questions, validation plan, and paper skeleton.
5. Let the captain review and score the foundation. Revise until all hard gates pass and the contest rubric foundation score is at least 8.0/10.
6. Let the writer draft only low-risk sections: problem restatement, assumptions, notation, and approved headings.
7. Run `workflow.py check --gate phase-1`, log the checkpoint, and follow the selected execution mode.

### Phase 2: Question Loop

For each question `qk`:

1. The modeler writes the artifact contract: objective, inputs, outputs, assumptions, equations, constraints, algorithm, validation plan, uncertainty plan, and figure contracts.
2. The captain reviews the modeling document and records concrete changes.
3. The coder implements the accepted model with a single documented entry command, explicit configuration, deterministic seeds when applicable, durable result tables, and source-linked figures.
4. Run applicable numerical gates. Compare against at least one baseline, bound, limiting case, or independent calculation unless mathematically impossible; record why when exempted.
5. The captain reviews code, result plausibility, provenance, and failure modes.
6. The writer inserts the accepted question section into the global paper skeleton and cites only registered evidence and generated results.
7. The captain checks claim-result consistency, units, figures, cross-question dependencies, and page budget.
8. Run `workflow.py check --gate qk`, log the checkpoint, and follow the selected execution mode.

### Phase 3: Robustness and Synthesis

1. Let the writer and modeler define sensitivity, uncertainty, robustness, and ablation demands from the paper's weakest claims.
2. Let the coder run the requested analyses and store machine-readable outputs and figure source data.
3. Draft sensitivity, validation, strengths, limitations, and conclusion sections. Write the abstract last.
4. Score the full Chinese paper with [references/contest-rubric.md](references/contest-rubric.md). Revise any dimension below 7.5 and require an overall score of at least 8.0 before translation.
5. Run `workflow.py check --gate phase-3`, log the checkpoint, and follow the selected execution mode.

### English Submission Branch

1. Read [references/translation-agent-instruction.txt](references/translation-agent-instruction.txt) and [references/translation-request-template.txt](references/translation-request-template.txt).
2. Build and lock a bilingual glossary from the terminology ledger.
3. Translate section by section into the English project. Do not translate generated numbers independently; carry them from accepted tables and macros.
4. Audit for untranslated Chinese, changed labels/citations, inconsistent terminology, unescaped special characters, and numerical drift.

### Phase 4: Final Audit and Delivery

Load [references/release-and-submission.md](references/release-and-submission.md).

1. Compile from a clean build directory and inspect the log for errors, undefined references/citations, missing files, and layout-affecting warnings.
2. Count pages using the registered contest rule, including the AI-use report treatment.
3. Render every page to images and inspect typography, equations, tables, figures, captions, page numbering, and whitespace.
4. Run:

```powershell
python scripts/audit_workspace.py --root <contest-workspace> --write-report
python scripts/workflow.py check --root <contest-workspace> --gate phase-4
```

5. Build two archives when requested: the official submission package and the reproducibility bundle. Use `scripts/build_archive.py`; each archive must contain a SHA-256 manifest.
6. Deliver the final paper, audit report, archive manifest, and a concise map of the workspace.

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
- [references/ai-writing-prompts.txt](references/ai-writing-prompts.txt): section drafting prompts
