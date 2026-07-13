# Model Depth and Page Budget

Page count is a constraint on demonstrated substance, not a target to reach through filler.
For MCM-style entries with a 25-page limit, register a counted-page target of 20--25 pages
unless official rules impose a narrower range.

## Depth contract

Create `03-modeler/phase-1/model-depth-matrix.csv` and one
`qk-depth-contract.json` per official question. Each question contract must include:

- at least two named mechanism or decision layers
- the system boundary, time resolution, and cross-question inputs and outputs
- core equations or algorithmic operators with units
- endogenous state or decision variables and binding constraints
- one baseline or analytical bound
- at least three validation checks drawn from independent calculation, limiting case,
  conservation, historical or literature comparator, solver diagnostics, or back-testing
- at least two material uncertainty sources with sensitivity or stress treatment
- the distinct decision insight that the question adds to the whole paper

The global model should couple the official questions through shared states, parameters, or
decisions. Do not inflate complexity with unused variables, decorative algorithms, or
duplicated scenarios.

## Page architecture

Register a page budget before modeling and update it after every full-paper review. For a
20--25 page paper, use this coverage logic while adapting section sizes to the actual problem:

- summary sheet: 1 page
- problem framing, assumptions, notation, and global architecture: 2--3 pages
- core question models, algorithms, validation, and results: 13--16 pages
- integrated robustness, environmental or policy synthesis, and recommendations: 2--3 pages
- evaluation, conclusion, and references: 2--3 pages

Initialization also registers a machine-readable `page_budget` inside every writer request
schema. Each completion must render the isolated section with the registered template and
provide hash-bound page-count evidence. The evidence binds the exact compiled source,
document class/options, class file, and a separate font-settings audit for minimum body,
table, and caption sizes. It retains the physical PDF page count and binds a marker-based
`section_span`: unique rendered start/end markers, page numbers, normalized page-top
coordinates, computed effective pages, and the workspace-local measurement script hash. The
section receipt is refused when effective pages exceed the budget or any observed size falls
below the quality profile; a full-paper target cannot conceal a locally oversized or
undersized-font section, and required semantics cannot be moved outside the markers.

Every page must advance a model, validation, result, or decision. The captain must reject
thin sections, repeated problem statements, oversized notation tables, and figures that do
not support a stated conclusion.

## Final metric

Generate `00-admin/final-paper-metrics.json` with `scripts/inspect_pdf.py`. The quality gate
uses counted pages after applying the registered AI-report rule. It also records physical
pages, numbered figures, numbered tables, bibliography entries, citation keys, and embedded
fonts. Phase 4 fails outside the registered counted-page range.
