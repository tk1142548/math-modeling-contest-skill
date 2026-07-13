# Artifact Contracts

An artifact is accepted only when it exists, is non-empty, identifies its inputs and outputs, and passes the relevant quality gate. A captain exemption must name the failed condition, explain why it is inapplicable, and identify the compensating check.

## Phase 0

Required:

- `00-admin/contest-profile.md`: all rule fields completed with no unknown mandatory item
- `00-admin/rules-evidence.md`: authoritative URL or official file for each rule, access date, and local hash when applicable
- `00-admin/global-paper-skeleton.md`: section purpose and page budget totaling no more than the registered limit
- `00-admin/quality-profile.json`: counted-page range, minimum body/table/caption font sizes, literature, model-depth, collaboration, review, and visual minimums
- `05-writer/prompts/prompt-adaptation-manifest.json`: one hash-bound state record initialized pending, independently reviewed, then approved by a distinct captain
- canonical per-section request schemas and Markdown requests registered during initialization
- `01-shared/problem/`: official statement and attachments
- `01-shared/official-ambiguity-register.csv`: every official conflict or a reviewed-no-conflict attestation
- `09-reproducibility/toolchain-manifest.json` and the complete workspace-local script snapshot
- for an upgraded legacy workspace, append-only `00-admin/migrations/<migration-id>/` backups and a self-hashed migration receipt
- `02-captain/reviews/phase0-template-compile.md`: engine, command, exit code, warnings, PDF path, and template provenance

Acceptance:

- official inputs are locally preserved and hashed
- template compiles without a fatal error
- language, question count, page rule, AI-use rule, and deliverables are known
- the immutable workspace-local toolchain snapshot validates without consulting the installed skill

## Phase 1

Required:

- `03-modeler/phase-1/background-analysis.md`
- `03-modeler/phase-1/idea-draft.md`
- `03-modeler/phase-1/model-scorecard.md`
- `03-modeler/phase-1/validation-plan.md`
- `01-shared/literature/literature-notes.md` and `refs.bib`
- `01-shared/literature/literature-search-plan.md`, `literature-query-log.csv`, and `literature-coverage-matrix.csv`
- append-only `verification-events.jsonl` and `verification-corrections.jsonl`
- `03-modeler/phase-1/model-method-literature-coverage.csv`, `model-input-coverage.csv`, and `parameter-registry.csv`
- `01-shared/numerical-evidence-lineage.csv`
- `01-shared/evidence-ledger.csv`
- `01-shared/data-manifest.csv`
- `01-shared/terminology-ledger.csv`
- `01-shared/assumption-register.md`
- at least one captain review and an accepted rubric score
- `02-captain/collaboration/agent-roster.json`, valid hashed agent runs, and handoffs
- `03-modeler/phase-1/model-depth-matrix.csv` and complete question depth contracts
- `01-shared/style/visual-storyboard.md` and a locked figure style
- valid pre-invocation writer packages and completion receipts for `problem-analysis` and `assumptions-architecture`
- complete section-specific writer inputs and figure, citation, input-verification, and review acceptance records
- schema-version-2 registered-template page-count evidence within each section budget, binding total physical pages plus a hash-bound `section_span` measured from unique rendered boundary markers and normalized page-top coordinates; the gate compares effective pages to the budget while retaining the exact compiled source, class file and options, a schema-version-2 hash-bound font-settings audit, and observed body/table/caption minima at or above the registered contract; any nonempty `pdffonts` stderr is accepted only under the exact registered Poppler OpenType/CFF warning rule, with one warning per CFF font object, full embedding, Unicode mapping, no Type 3 fonts, and an exact five-source-font SHA-256 whitelist match
- `00-admin/quality-audits/phase-1-execution.json`, binding the workspace-local audit entrypoint, toolchain manifest, project state, command, time, and exit code

Acceptance:

- every question has an output contract and a dependency map
- every external fact, parameter, and planned dataset has a provenance status
- every literature module has a verified selected source and the registered source-count minimum is met
- every selected source binds a current verification event; numeric-critical sources bind immutable raw snapshots
- every core method has direct literature support and every critical model input binds a valid parameter or explicit assumption
- every critical activity factor has complete raw-source-to-parameter lineage
- no high-impact official ambiguity remains unresolved
- selected models have a feasible validation path
- the registered distinct-agent and role requirements have valid evidence
- foundation score is at least 8.5/10 with no hard-fail item

## Question `qk`

Required:

- `03-modeler/questions/qk/qk-modeling-document.md`
- `03-modeler/questions/qk/qk-figure-contracts.md`
- `03-modeler/questions/qk/qk-depth-contract.json`
- `04-coder/questions/qk/qk-coding-task.md`
- one executable source file in `src/`
- completed `04-coder/questions/qk/README.md`
- durable machine-readable outputs in `results/`
- a run note recording configuration, runtime, checks, and limitations
- source-linked figures in `figures/` when the contract requires figures
- captain reviews for modeling, computation, and writing
- at least two independent verified reviewer rounds, with the author and reviewer separated
- a valid pre-invocation writer package, bound invocation record, registered-template page-count evidence, and completion receipt for the versioned question-section output
- accepted LaTeX content in the global writer project

Acceptance:

- the question output directly answers the official task
- reported values are reproducible from the documented command
- baseline, bound, limiting-case, or independent checks pass or have a valid exemption
- all figure claims trace to source data and code
- at least the registered number of question figures pass font, palette, legend, label, grayscale, and caption QA
- the paper agrees with the accepted result files
- revisions preserve prior output/receipt hashes and declare a valid supersession chain instead of overwriting

## Phase 3

Required:

- sensitivity or uncertainty task and machine-readable outputs
- robustness figures or tables when needed
- model evaluation, limitations, conclusion, and abstract
- full-paper rubric report
- valid pre-invocation writer packages and completion receipts for robustness and evaluation, conclusion, and abstract
- at least three independent full-paper review rounds ending in a pass with no open blocker or major defect
- hash-bound final bibliography/template compile receipt with every warning captured and explained

Acceptance:

- each central conclusion has a validation or robustness basis
- no conclusion exceeds the evidence ledger status
- every rubric dimension is at least 8.0 and the overall score is at least 8.7
- the literature, citation, visual-storytelling, collaboration, and review-loop quality contracts pass

## Phase 4

Required:

- clean-build final PDF
- compilation log
- `02-captain/reviews/final-pdf-audit.md`
- `00-admin/workspace-audit.json` and `.md`
- `00-admin/final-paper-metrics.json` and `00-admin/quality-audits/phase-4.json`
- `00-admin/quality-audits/phase-4-execution.json` and the exact `09-reproducibility` toolchain it binds
- for English submissions, a complete translation receipt set and current passing `06-translator/translation-fidelity-report.json`
- official submission package when required
- reproducibility archive when requested

Acceptance:

- no fatal compile error, undefined reference/citation, placeholder, or missing required file
- page count complies with the registered rule
- counted pages fall inside the registered target range and final figure/table counts meet the quality profile
- every rendered page passes visual inspection
- English translation has distinct writer, source-reviewer, and translator identities and binds the full control-input set
- English translation preserves ordered numbers and significant digits, units, LaTeX commands and environments, labels, references, citations, formula structure, file paths, and locked glossary terms, with no residual Chinese
- archive manifests match their contents

