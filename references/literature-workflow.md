# Literature Workflow

Literature work is a model-design input, not bibliography decoration. Complete it before
freezing the global architecture and keep it active when new parameters or methods appear.

## Search protocol

1. Decompose the problem into evidence modules: official rules, domain mechanisms, model
   methods, parameter values, validation comparators, environmental or social effects, and
   implementation constraints.
2. Write reproducible queries for each module in
   `01-shared/literature/literature-search-plan.md`.
3. Search authoritative and primary sources first. Record every useful search in
   `literature-query-log.csv`, including database or site, query, date, result URL, source
   tier, source type, selection status, and reason.
4. Open the primary page or document. Verify title, authors, year, venue, identifier, and the
   exact claim supported. Search snippets are discovery aids, not evidence.
5. Write a structured note, create verified BibTeX, and register supported claims in the
   evidence ledger.
6. Map each selected source to a problem module, model component, parameter, validation
   claim, or limitation in `literature-coverage-matrix.csv`.
7. Before drafting, run `scripts/audit_quality_contracts.py --stage phase-1`. Resolve missing
   modules, weak numerical parameters, duplicate identifiers, and uncited selected sources.

Every selected query-log source must have one unique `source_key` that resolves to the shared
`refs.bib`. Phase 1 fails when the selected-source count and BibTeX count disagree.

## Default contest-depth target

For a 20--25 page MCM-style paper, register at least 20 verified bibliography entries, at
least 14 T1 or T2 primary/authoritative sources, and at least 14 distinct in-text citation
keys. Every central external parameter needs a source or must be marked as an assumption
with a sensitivity test. These are minimum coverage gates, not a quota: continue searching
until every model and major factual claim has defensible support.

## Coverage matrix

Use columns:

```text
module_id,module,required_claim_or_parameter,source_key,source_tier,source_type,question,usage,verified,status,notes
```

Every registered module must have at least one `verified=yes,status=selected` row. The
architecture review must reject a model component that relies on an uncovered external
mechanism or parameter.

## Final citation audit

- all selected sources have verified notes and BibTeX entries
- every cited key exists and every bibliography entry intended for submission is cited
- no citation is used for a claim it does not support
- author, year, title, venue, DOI or report identifier match authoritative metadata
- citation placement makes the supported claim unambiguous
- references cover the domain and the mathematical methods, not only the problem statement
