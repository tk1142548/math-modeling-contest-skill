# Workspace Layout

```text
contest-workspace/
├── 00-admin/
│   ├── contest-profile.md
│   ├── rules-evidence.md
│   ├── global-paper-skeleton.md
│   ├── quality-profile.json
│   ├── final-paper-metrics.json
│   ├── project-state.json
│   ├── contracts/{page-count-evidence.schema.json,font-settings-audit.schema.json}
│   ├── migrations/<migration-id>/{before/,before-manifest.json,migration-receipt.json}
│   └── progress-checkpoints.md
├── 01-shared/
│   ├── problem/
│   ├── data/{raw,processed,external}/
│   ├── literature/{literature-notes.md,refs.bib}/
│   ├── literature/{literature-search-plan.md,literature-query-log.csv,literature-coverage-matrix.csv}/
│   ├── literature/{verification-events.jsonl,verification-corrections.jsonl}/
│   ├── style/{figure-style.md,figure-manifest.csv}/
│   ├── official-ambiguity-register.csv
│   ├── numerical-evidence-lineage.csv
│   ├── evidence-ledger.csv
│   ├── data-manifest.csv
│   ├── terminology-ledger.csv
│   └── assumption-register.md
├── 02-captain/
│   ├── reviews/
│   ├── decisions/
│   ├── collaboration/{agent-roster.json,agent-runs.jsonl,handoffs.jsonl,evidence-corrections.jsonl}
│   └── user-communication/
├── 03-modeler/
│   ├── phase-1/
│   │   ├── background-analysis.md
│   │   ├── idea-draft.md
│   │   ├── model-scorecard.md
│   │   ├── validation-plan.md
│   │   ├── parameter-registry.csv
│   │   ├── model-method-literature-coverage.csv
│   │   └── model-input-coverage.csv
│   └── questions/q*/
├── 04-coder/questions/q*/
│   ├── src/
│   ├── config/
│   ├── data-prep/
│   ├── results/
│   ├── figures/
│   └── README.md
├── 05-writer/
│   ├── prompts/{requests,request-schemas}/
│   ├── requests/{<section>.request.json,<section>.accepted-inputs.json}
│   ├── call-packages/<run-id>/{frozen-call-package.json,invocation-record.json}
│   ├── prompt-runs/
│   ├── section-drafts/<section>/<run-id>.tex
│   ├── chinese-project/
│   └── english-project/
├── 06-translator/
│   ├── glossary/
│   ├── requests/
│   ├── receipts/
│   ├── section-drafts/<section>.tex
│   └── translation-fidelity-report.json
├── 07-reviewer/
│   ├── reviews/
│   ├── responses/
│   ├── verifications/
│   ├── snapshots/
│   └── review-rounds.jsonl
├── 09-reproducibility/
│   ├── toolchain-manifest.json
│   └── scripts/*.py
└── 99-logs/
    ├── master-iteration-log.md
    └── stop-checkpoints.md
```

Rules:

1. Keep official and external inputs under `01-shared/`; keep raw data immutable.
2. Let each role write to its own folder. Shared ledgers are updated only with source-backed entries.
3. Store captain reviews and exemptions under `02-captain/`.
4. Store question contracts in `03-modeler/questions/q*/`.
5. Store code, configuration, machine-readable results, figure source data, and run instructions in `04-coder/questions/q*/`.
6. Keep one Chinese and, when needed, one English LaTeX project under `05-writer/`.
7. Treat `01-shared/literature/refs.bib` as the bibliography source of truth and log each sync to writer projects.
8. Treat `00-admin/project-state.json` as machine state and `99-logs/master-iteration-log.md` as human review history.
9. Keep internal model scorecards and rejected alternatives out of the final paper and public release artifacts.
10. Keep agent runs, handoffs, prompt receipts, reviews, responses, and verifications in the reproducibility archive but out of the submission package.
11. Run frozen gates from `09-reproducibility/scripts/`; every review package includes this directory, its manifest, project state, and stage execution receipts.
