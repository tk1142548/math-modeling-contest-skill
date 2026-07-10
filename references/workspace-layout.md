# Workspace Layout

Create one contest workspace per problem set.

Recommended layout:

```text
contest-workspace/
├── 00-admin/
│   ├── contest-profile.md
│   └── progress-checkpoints.md
├── 01-shared/
│   ├── problem/
│   ├── data/
│   │   ├── raw/
│   │   ├── processed/
│   │   └── external/
│   ├── literature/
│   │   ├── literature-notes.md
│   │   └── refs.bib
│   └── style/
│       └── figure-style.md
├── 02-captain/
│   ├── reviews/
│   ├── decisions/
│   └── user-communication/
├── 03-modeler/
│   ├── phase-1/
│   │   ├── background-analysis.md
│   │   └── idea-draft.md
│   └── questions/
│       ├── q1/
│       ├── q2/
│       ├── q3/
│       └── q4/
├── 04-coder/
│   └── questions/
│       ├── q1/
│       │   ├── src/
│       │   ├── data-prep/
│       │   ├── results/
│       │   └── figures/
│       ├── q2/
│       ├── q3/
│       └── q4/
├── 05-writer/
│   ├── prompts/
│   ├── chinese-project/
│   └── english-project/        # only for English submission
├── 06-translator/              # only for English submission
│   ├── glossary/
│   ├── requests/
│   └── translated-sections/
└── 99-logs/
    ├── master-iteration-log.md
    └── stop-checkpoints.md
```

Rules:

1. Keep shared raw inputs under `01-shared/`.
2. Let each role write only to its own folder and shared agreed output folders.
3. Put captain review memos in `02-captain/reviews/`.
4. Put question-specific modeling notes in `03-modeler/questions/q*/`.
5. Put executable code, preprocessing scripts, outputs, figures, and a per-question run README in `04-coder/questions/q*/`.
6. Put LaTeX templates and compiled projects in `05-writer/`.
   The initial project content should come from the skill's bundled writer templates, not from a newly improvised LaTeX scaffold.
7. Put translation artifacts only in `06-translator/`.
8. Keep the log folder append-only except for typo fixes.
9. Treat `01-shared/literature/refs.bib` as the shared bibliography source. Synchronize the writer project's `refs.bib` from it when drafting, and record the sync in the log.
