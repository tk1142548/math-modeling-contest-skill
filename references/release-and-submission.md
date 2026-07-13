# Release and Submission

## Clean Build

Compile from an empty build directory with the registered engine and command. Preserve the final `.tex`, bibliography, class/style files, figures, log, and PDF. Record tool versions.

Reject a final build with:

- fatal LaTeX errors
- undefined citations or references
- missing figures or bibliography
- placeholder team number, problem letter, title, or keywords
- layout-affecting overfull boxes
- page count above the registered limit

## Visual PDF Audit

Render every page to PNG. Inspect at normal size and zoomed size for:

- readable equations, labels, legends, and footnotes
- consistent margins, headers, page numbers, and section transitions
- unclipped tables and figures
- sensible float placement and whitespace
- sharp figures and correct aspect ratios
- no stray build text, tool tokens, comments, or internal review notes

Record each page as pass or list a concrete defect in `02-captain/reviews/final-pdf-audit.md`.

## Package Types

`submission` contains only files the official rules require for portal upload. It must not include internal reviews, logs, raw code, or extra PDFs unless required.

`reproducibility` contains the final paper, sources, literature notes and BibTeX, manifests, model documents, code, configurations, machine-readable results, figures, audit reports, the immutable `09-reproducibility` toolchain snapshot, project state, and per-stage execution receipts. Exclude caches, temporary builds, credentials, local absolute paths, and unrelated files.

Before freezing a review or delivery archive, unpack a copy in an isolated directory and run
the workspace-local audit and workflow entrypoints. The replay must not import scripts from the
current skill installation. Verify the toolchain-manifest hash, entrypoint hashes, project-state
hash, recorded command, completion time, and exit code.

Build with:

```powershell
python <contest-workspace>/09-reproducibility/scripts/build_archive.py --root <contest-workspace> --mode submission --output <submission.zip>
python <contest-workspace>/09-reproducibility/scripts/build_archive.py --root <contest-workspace> --mode reproducibility --output <reproducibility.zip>
```

Each ZIP contains `SHA256SUMS.txt`. Reopen the archive and verify every listed hash before delivery.

## Privacy and Rule Separation

Do not publish contest work merely because the reusable skill is open source. A public skill repository and a private contest workspace are separate scopes. Before any public release, scan for team number, student names, email, local paths, API keys, licensed datasets, and copyrighted problem files.
