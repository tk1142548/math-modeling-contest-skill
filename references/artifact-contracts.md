# Artifact Contracts

An artifact is accepted only when it exists, is non-empty, identifies its inputs and outputs, and passes the relevant quality gate. A captain exemption must name the failed condition, explain why it is inapplicable, and identify the compensating check.

## Phase 0

Required:

- `00-admin/contest-profile.md`: all rule fields completed with no unknown mandatory item
- `00-admin/rules-evidence.md`: authoritative URL or official file for each rule, access date, and local hash when applicable
- `00-admin/global-paper-skeleton.md`: section purpose and page budget totaling no more than the registered limit
- `01-shared/problem/`: official statement and attachments
- `02-captain/reviews/phase0-template-compile.md`: engine, command, exit code, warnings, PDF path, and template provenance

Acceptance:

- official inputs are locally preserved and hashed
- template compiles without a fatal error
- language, question count, page rule, AI-use rule, and deliverables are known

## Phase 1

Required:

- `03-modeler/phase-1/background-analysis.md`
- `03-modeler/phase-1/idea-draft.md`
- `03-modeler/phase-1/model-scorecard.md`
- `03-modeler/phase-1/validation-plan.md`
- `01-shared/literature/literature-notes.md` and `refs.bib`
- `01-shared/evidence-ledger.csv`
- `01-shared/data-manifest.csv`
- `01-shared/terminology-ledger.csv`
- `01-shared/assumption-register.md`
- at least one captain review and an accepted rubric score

Acceptance:

- every question has an output contract and a dependency map
- every external fact, parameter, and planned dataset has a provenance status
- selected models have a feasible validation path
- foundation score is at least 8.0/10 with no hard-fail item

## Question `qk`

Required:

- `03-modeler/questions/qk/qk-modeling-document.md`
- `03-modeler/questions/qk/qk-figure-contracts.md`
- `04-coder/questions/qk/qk-coding-task.md`
- one executable source file in `src/`
- completed `04-coder/questions/qk/README.md`
- durable machine-readable outputs in `results/`
- a run note recording configuration, runtime, checks, and limitations
- source-linked figures in `figures/` when the contract requires figures
- captain reviews for modeling, computation, and writing
- accepted LaTeX content in the global writer project

Acceptance:

- the question output directly answers the official task
- reported values are reproducible from the documented command
- baseline, bound, limiting-case, or independent checks pass or have a valid exemption
- all figure claims trace to source data and code
- the paper agrees with the accepted result files

## Phase 3

Required:

- sensitivity or uncertainty task and machine-readable outputs
- robustness figures or tables when needed
- model evaluation, limitations, conclusion, and abstract
- full-paper rubric report

Acceptance:

- each central conclusion has a validation or robustness basis
- no conclusion exceeds the evidence ledger status
- every rubric dimension is at least 7.5 and the overall score is at least 8.0

## Phase 4

Required:

- clean-build final PDF
- compilation log
- `02-captain/reviews/final-pdf-audit.md`
- `00-admin/workspace-audit.json` and `.md`
- official submission package when required
- reproducibility archive when requested

Acceptance:

- no fatal compile error, undefined reference/citation, placeholder, or missing required file
- page count complies with the registered rule
- every rendered page passes visual inspection
- archive manifests match their contents

