# Math Modeling Contest Skill

[![CI](https://github.com/tk1142548/math-modeling-contest-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/tk1142548/math-modeling-contest-skill/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A constraint-driven Codex skill for university mathematical modeling contests. It turns an official problem package into a source-tracked, multi-agent, independently reviewed, reproducible, and visually audited submission through explicit workflow gates.

The skill is designed for MCM/ICM, CUMCM, IMMC, and similar contests. It borrows rigorous provenance, review, and validation practices from research workflows while keeping the deliverable centered on contest modeling, decision value, page limits, and team execution.

## What It Enforces

- official rules, inputs, templates, and hashes are registered before modeling;
- literature, data, assumptions, terminology, and numerical claims remain traceable;
- formal search plans, unique selected-source counts, append-only verification events, raw numeric snapshots, source notes, coverage matrices, and citation audits prevent token bibliographies and bulk fake logs;
- official ambiguities, direct method sources, critical model inputs, and raw-source-to-parameter numeric lineage are machine-gated before model acceptance;
- a registered 20--25 page target and per-question depth contracts prevent underdeveloped papers;
- real agent identities, hashed handoffs, author/reviewer separation, and repeated verification rounds prove collaboration;
- prompt provenance starts pending and requires hash-bound independent review followed by distinct captain approval;
- every substantive section has one canonical Markdown request, an exact compiled JSON request, and a pre-invocation package containing the complete section-specific inputs and acceptance records;
- writer completion receipts bind runtime invocation identifiers, immutable versioned outputs, exact input sets, registered-template page evidence, output hashes, and verifiable time ordering;
- candidate models are screened before implementation;
- each official question has model, code, result, figure, writing, and captain-review contracts;
- numerical outputs pass applicable baseline, bound, conservation, reproducibility, sensitivity, and stress checks;
- the paper is assembled in one approved skeleton with a machine-checked page range;
- visual storyboards require diverse figure types, paper-matching typography, colorblind-safe palettes, non-overlapping legends, and final-width QA;
- English translation separates writer, source reviewer, and translator identities, freezes the complete control-input set, and rejects ordered value, significant-digit, path, glossary, LaTeX-structure, or residual-Chinese drift;
- final PDFs are compiled cleanly, rendered, inspected page by page, and packaged with SHA-256 manifests.
- every initialized workspace snapshots the actual gate scripts under `09-reproducibility/`, records their hashes, and supports isolated review replay without the installed skill.

The workflow supports `interactive` checkpoints and `continuous` end-to-end execution. New workspaces default to `multi-agent-required`. Use `role-simulated` only when the runtime genuinely cannot create subagents and register that limitation before Phase 1.

## Workflow

```mermaid
flowchart LR
  P0["Phase 0: rules and inputs"] --> P1["Phase 1: evidence and architecture"]
  P1 --> Q["Phase 2: question loop"]
  Q --> P3["Phase 3: robustness and synthesis"]
  P3 --> EN["Controlled English branch"]
  EN --> P4["Phase 4: PDF audit and delivery"]
```

Every transition is checked against filesystem evidence in `00-admin/project-state.json`. A failed gate blocks advancement.

## Install

Place this repository at:

```text
$CODEX_HOME/skills/math-modeling-contest
```

For a standard clone:

```bash
git clone https://github.com/tk1142548/math-modeling-contest-skill.git "$CODEX_HOME/skills/math-modeling-contest"
```

Restart Codex after installation. Invoke the skill as `$math-modeling-contest` or ask Codex to run a university mathematical modeling contest project end to end.

## Quick Start

Initialize a five-question English-submission workspace in continuous mode:

```powershell
python scripts/init_workspace.py `
  --root <contest-workspace> `
  --questions 5 `
  --english `
  --execution-mode continuous `
  --collaboration-mode multi-agent-required `
  --paper-min-pages 20 `
  --paper-max-pages 25 `
  --minimum-body-font-pt 12 `
  --minimum-table-font-pt 12 `
  --minimum-caption-font-pt 12 `
  --min-literature 20 `
  --min-primary-literature 14 `
  --min-numbered-figures 15 `
  --min-numbered-tables 9 `
  --min-figures-per-question 2
```

For an official letter-only task such as `q5`, add `--letter-question q5`. Its local figure
minimum is zero; the global figure target is unchanged.

`--resume` accepts only a workspace already on the current immutable prompt contract. Preview
and apply a legacy upgrade with `migrate_workspace.py --dry-run` and then
`migrate_workspace.py`; the migration records append-only backups and resets prompt provenance
to pending review. See [workspace-migration.md](references/workspace-migration.md).

Then place official files under `01-shared/`, register the contest profile, and run the first gate:

```powershell
python <contest-workspace>/09-reproducibility/scripts/workflow.py check --root <contest-workspace> --gate phase-0
python <contest-workspace>/09-reproducibility/scripts/workflow.py advance --root <contest-workspace> --gate phase-0
```

Final audit and reproducibility packaging:

```powershell
python <contest-workspace>/09-reproducibility/scripts/audit_workspace.py --root <contest-workspace> --write-report
python <contest-workspace>/09-reproducibility/scripts/build_archive.py `
  --root <contest-workspace> `
  --mode reproducibility `
  --output <reproducibility.zip>
```

Each archive contains `SHA256SUMS.txt`, and the archive builder reopens the ZIP and verifies every listed member before returning success.

## Example Requests

```text
Use $math-modeling-contest in continuous mode. Read the official MCM problem and rules, preserve all source files, build and validate every model, write the English paper, inspect the final PDF page by page, and deliver both submission and reproducibility archives.
```

```text
Use $math-modeling-contest interactively for this CUMCM problem. Stop after Phase 1 so I can review the assumptions, model-family scorecard, validation plan, and paper skeleton.
```

## Repository Map

| Path | Purpose |
|---|---|
| `SKILL.md` | Binding operating procedure and routing instructions |
| `references/` | Artifact contracts, provenance rules, quality gates, rubric, prompts, and release policy |
| `scripts/init_workspace.py` | Non-destructive contest workspace scaffold |
| `scripts/migrate_workspace.py` | Dry-run, append-only evidence, and atomic legacy contract migration |
| `scripts/measure_section_span.py` | Hash-bound rendered-marker measurement for effective section-page budgets |
| `scripts/workflow.py` | Ordered gate checking and state transition control |
| `scripts/audit_quality_contracts.py` | Literature, collaboration, prompt, review, depth, page, and visual contract audit |
| `scripts/writer_request_contract.py` | Canonical section request schemas, Markdown requests, and exact executable JSON compilation |
| `scripts/record_prompt_run.py` | Provenance approval, immutable pre-invocation writer packages, page evidence, and supersession-bound receipts |
| `scripts/record_translation_run.py` | Structured pre-output translation requests and bound receipts |
| `scripts/translation_contract.py` | Ordered source-token, path, glossary, environment, formula, and residual-language checks |
| `scripts/verify_translation_fidelity.py` | Strict required-section translation verification with current-input digests |
| `scripts/record_collaboration_event.py` | Hash-verified agent runs, handoffs, review rounds, and append-only run corrections |
| `scripts/record_literature_event.py` | Hash-bound source verification, numeric raw snapshots, and append-only supersession records |
| `scripts/inspect_pdf.py` | Counted pages, figures, tables, citations, and embedded-font metrics |
| `scripts/audit_workspace.py` | Final source, manifest, translation, and build audit |
| `scripts/build_archive.py` | Deterministic verified submission and reproducibility ZIPs |
| `assets/` | LaTeX drafting assets; third-party license details are in `THIRD_PARTY_NOTICES.md` |
| `tests/` | Cross-platform contract and regression tests |

Rendered-font evidence is fail-closed. The only admissible nonempty `pdffonts` diagnostic is
the registered exact Poppler OpenType/CFF warning, once per matching font object, with full
embedding, Unicode mapping, no Type 3 fonts, and an exact five-file source-font SHA-256
whitelist match. Any extra warning blocks the receipt.

Section budgets use hash-bound rendered boundary markers, normalized page-top coordinates,
and `section_span.effective_pages`; total physical `rendered_pages` remains recorded. This
allows an auditable 1.5-page section spanning two physical pages while rejecting 1.51 pages,
without permitting required architecture content to be relabeled outside the section.

## Quality Model

The internal rubric scores task coverage, model validity, computational rigor, validation and uncertainty, insight and decision value, communication and figures, evidence and integrity, and compliance and delivery. Hard failures override scores. A final paper cannot pass Phase 3 with an unanswered official task, fabricated evidence, an unreproducible central result, a broken template, or an undefined citation.

The skill keeps internal model selection and review discussions outside the submission. The paper explains the accepted model and its calibrated limitations directly.

## Privacy and Scope

The reusable skill and a contest workspace are separate scopes. Publishing this repository does not authorize publishing problem files, student identities, control numbers, private data, licensed datasets, internal contest work, or credentials. Run a dedicated privacy and license scan before making any contest artifact public.

This project provides a workflow, not an award guarantee. Teams remain responsible for contest rules, assumptions, source verification, submitted code, final wording, and compliance.

## Development

The scripts use the Python standard library. Run the test suite with:

```powershell
python -m py_compile scripts/init_workspace.py scripts/migrate_workspace.py scripts/measure_section_span.py scripts/workflow.py scripts/workflow_evidence.py scripts/audit_quality_contracts.py scripts/writer_request_contract.py scripts/record_prompt_run.py scripts/translation_contract.py scripts/record_translation_run.py scripts/verify_translation_fidelity.py scripts/record_collaboration_event.py scripts/record_literature_event.py scripts/inspect_pdf.py scripts/audit_workspace.py scripts/build_archive.py assets/plotting/contest_plot_style.py
python -m unittest discover -s tests -v
```

Continuous integration runs these checks on Ubuntu and Windows with Python 3.11 and 3.13.

## License

Code and original documentation are released under the [MIT License](LICENSE). Bundled third-party LaTeX assets retain their own license terms; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
