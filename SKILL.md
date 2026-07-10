---
name: math-modeling-contest
description: Staged workflow for mathematical modeling contest projects, including contest-rule registration, non-destructive workspace setup, background parsing, literature and data sourcing, question-by-question modeling, reproducible code, figure planning, global LaTeX paper drafting, optional Chinese-to-English translation, captain review, iteration logs, and final PDF audit. Use when Codex needs to organize or execute a math modeling contest entry with captain, modeler, coder, writer, and optional translator roles.
---

# Math Modeling Contest

## Overview

Use this skill to run a mathematical modeling contest project as a staged team workflow.

Default roles:

- `captain`: coordinate the team, review every deliverable, decide whether to accept user feedback, and be the only role that reports progress to the user
- `modeler`: analyze the problem, search literature and data, design models, define preprocessing needs, and specify required figures
- `coder`: implement algorithms, preprocess data, generate tables and figures, and support sensitivity analysis
- `writer`: maintain the LaTeX project, draft paper sections, and cite figures and references correctly
- `translator` (English submission only): extract a bilingual glossary and translate the finalized Chinese LaTeX paper section by section

When the user explicitly requests multi-agent collaboration, create these roles as independent subagents if the environment supports them. If subagents are unavailable in that case, stop and ask the user before proceeding. Otherwise, simulate the roles serially while preserving the same folder boundaries, captain gates, and logs.

## Hard Rules

Follow these rules without exception:

1. Keep a truthful iteration log. After every review round, record both the captain's review comments and the actual changes made by the responsible role before starting the next round.
2. Keep independent role folders. Use the workspace layout in [references/workspace-layout.md](references/workspace-layout.md).
3. Stop and ask the user whenever required progress is blocked by permissions, missing packages, failed network access, unavailable data, or missing templates. Do not replace the blocked step with a weaker workaround.
4. Stop at the end of every major stage. Specifically:
   - stop after Phase 0 when contest rules, language, template, page limit, or question count are still uncertain
   - stop after Phase 1
   - stop after each sub-question in Phase 2
   - stop after Phase 3
   - stop after Phase 4
5. Let the captain speak to the user. Other roles write artifacts into their own folders.
6. Do not fabricate literature, BibTeX, experiment results, citations, figures, or LaTeX references.
7. When the contest requires English submission, still do the full modeling and writing workflow in Chinese first unless the user explicitly instructs otherwise.
8. Do not let the writer invent the paper structure independently after Phase 1. The captain must approve one global paper skeleton before question-level writing begins.

## First Actions

1. Read [references/logging-spec.md](references/logging-spec.md) and [references/stage-checklists.md](references/stage-checklists.md).
2. Determine the contest profile: contest name, problem identifier, submission language, question count, page limit, official template rule, AI-use rule, deadline, attachments, and any required one-page memo or extra deliverable.
3. Initialize the contest workspace with `scripts/init_workspace.py` only after choosing the root, question count, and language mode.
4. If the user already provided a LaTeX template, place the template into the writer project directory before writing and record the template source in `00-admin/contest-profile.md`.
5. Use the bundled writer templates in `assets/writer-templates/` as the default Chinese and English paper projects when no user template is supplied.

Suggested command:

```powershell
python scripts/init_workspace.py --root <contest-workspace> --questions 4
```

Add `--english` when the contest must be submitted in English.
Use `--resume` to fill missing folders in an existing workspace without overwriting files. Use `--force` only for disposable workspaces where overwriting scaffold files and templates is intended.

## Workspace Initialization

The initialization script creates:

- a shared area for problem statements, data, literature, bibliography, and figure style
- one folder per role
- Chinese and optional English LaTeX projects for the writer by copying the bundled templates
- coder README files for reproducible per-question runs
- a master iteration log and stage checkpoint files

After initialization, keep all new artifacts inside the generated workspace, not beside it.
Do not replace the bundled templates with newly invented templates unless the user explicitly asks for a different template.
The script is non-destructive by default: it refuses to initialize into a non-empty directory unless `--resume` or `--force` is supplied.

## Workflow

### Phase 0

Load:

- [references/stage-checklists.md](references/stage-checklists.md)
- [references/workspace-layout.md](references/workspace-layout.md)
- [references/logging-spec.md](references/logging-spec.md)

Execute:

1. Register the official problem statement, attachments, submission language, question count, page limit, deadline, template rule, AI-use rule, and extra deliverables in `00-admin/contest-profile.md`.
2. Copy official problem PDFs, data, and user templates into `01-shared/` before any modeling work.
3. Verify that the bundled or user-provided LaTeX template can compile as an empty project. If it cannot, stop and ask before writing into it.
4. Let the captain define the expected global paper skeleton and page budget.
5. Stop and report missing rules or confirm that Phase 1 may begin.

### Phase 1

Load:

- [references/stage-checklists.md](references/stage-checklists.md)
- [references/literature-template.md](references/literature-template.md)
- [references/role-prompts.md](references/role-prompts.md)

Execute:

1. Let the modeler identify the problem background, core setting, key ambiguities, and any data that must be searched or acquired.
2. Let the modeler search and organize literature into a dedicated literature note document with source link, BibTeX, abstract, and how the paper can help this contest problem.
3. Let the modeler draft the initial idea document.
4. Let the captain review the idea draft, issue revision comments, and log them.
5. Iterate modeler revision and captain review until Phase 1 is ready.
6. Let the captain approve one global paper skeleton and page budget that the writer must preserve in later phases.
7. Let the writer draft only the low-risk non-solution sections for this phase, such as background, problem restatement, assumptions, notation, and skeleton headings.
8. Stop and report progress to the user.

### Phase 2

For each sub-question, repeat:

1. Let the modeler build the modeling document, include preprocessing requirements when data is involved, and specify every required figure together with a unified academic color palette.
2. Let the captain review the modeling document and log the requested changes.
3. Iterate until the modeling document is approved.
4. Let the coder implement code, generate results, and deliver figures and outputs.
5. Let the captain review code correctness, result plausibility, and risk points, then log the requested changes.
6. Iterate until the computational result is approved.
7. Let the writer draft the sub-question's content inside the approved global paper skeleton. Cite references and figures properly. Do not create a separate top-level question structure unless the skeleton requires it.
8. Let the captain review the written section for fabrication, logical holes, repetition, verbosity, and consistency with prior text.
9. Iterate until the sub-question is approved.
10. Stop and report progress to the user before the next sub-question.

### Phase 3

1. Let the writer propose where sensitivity analysis should be performed and what outputs are needed.
2. Convert that proposal into a task document for the coder.
3. Let the coder produce the requested analysis and figures.
4. Let the writer draft the sensitivity analysis section.
5. Let the writer draft the model strengths, weaknesses, future work, and then the abstract.
6. Stop and report progress to the user.

### Phase 4

1. Compile the final PDF from a clean LaTeX build directory.
2. Count the total pages before submission. If the paper exceeds the user's stated limit rule, stop and ask the user before editing further.
3. Let the captain audit the compiled PDF, LaTeX log, bibliography output, and source files.
4. Check PDF layout, compile warnings that affect the output, broken references, figure placement, caption quality, table overflow, typos, page numbering, and low-level formatting issues.
5. Cross-check suspicious places against the LaTeX source.
6. Deliver the final paper and explain the workspace layout to the user.
7. Stop.

## English Submission Branch

When the contest requires English submission:

1. Initialize the workspace with `--english`.
2. Keep the coder's figure legends in English.
3. Keep the writer's figure and table captions in English.
4. After the Chinese paper is finalized, load:
   - [references/translation-agent-instruction.txt](references/translation-agent-instruction.txt)
   - [references/translation-request-template.txt](references/translation-request-template.txt)
5. Let the translator first extract a glossary of core terms from the Chinese LaTeX source.
6. Translate section by section, not the entire paper in one request.
7. Write the translated result into the writer's English project.

## Logging

Use [references/logging-spec.md](references/logging-spec.md) as the mandatory format. At minimum, every logged round must include:

- phase and scope
- current artifact under review
- captain review comments
- actual changes made by the responsible role
- new or updated files
- unresolved risks
- whether the workflow must stop for user confirmation

## References

Read only what is needed:

- [references/workspace-layout.md](references/workspace-layout.md): folder plan and expected artifacts
- [references/logging-spec.md](references/logging-spec.md): iteration log requirements
- [references/stage-checklists.md](references/stage-checklists.md): stage-by-stage execution checklist
- [references/role-prompts.md](references/role-prompts.md): role expectations and deliverables
- [references/literature-template.md](references/literature-template.md): literature note structure
- [references/ai-writing-prompts.txt](references/ai-writing-prompts.txt): writer system prompt and section prompts
- [references/translation-agent-instruction.txt](references/translation-agent-instruction.txt): translator system prompt
- [references/translation-request-template.txt](references/translation-request-template.txt): per-section translation request template
- `assets/writer-templates/`: bundled Chinese and English LaTeX template projects copied into the writer workspace during initialization
