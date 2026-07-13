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
4. Open the primary page or document. Verify title, authors, year, venue, identifier, final
   resolved URL, access status, and the exact claim supported. Search snippets are discovery
   aids, not evidence. Record the verification with `record_literature_event.py`; do not type
   an event ID into the query log until the append-only event exists.
5. Write a structured note, create verified BibTeX, and register supported claims in the
   evidence ledger.
6. Map each selected source to a problem module, model component, parameter, validation
   claim, or limitation in `literature-coverage-matrix.csv`.
7. Before drafting, run `scripts/audit_quality_contracts.py --stage phase-1`. Resolve missing
   modules, weak numerical parameters, duplicate identifiers, and uncited selected sources.

Every selected query-log source must have one unique `source_key` that resolves to the shared
`refs.bib` and one current verification event. Duplicate selected rows do not increase the
source count. Phase 1 fails when any selected event is missing, malformed, superseded, bound to
another key, or when selected-source and BibTeX identities disagree.

## Verification events and corrections

Record an ordinary verified source:

```powershell
python scripts/record_literature_event.py verify --root <workspace> --event-id <event-id> --source-key <source-key> --event-kind official-page --platform <platform> --final-url <https-url> --status-or-identifier <status-or-id> --title <verified-title>
```

For a numeric-critical source, also pass `--numeric-critical`, `--raw-snapshot`,
`--license-or-terms`, and timezone-aware `--acquired-at`. The script records the snapshot path
and SHA-256. Verification events are append-only. When an event is wrong or stale, create the
replacement first, then append a correction:

```powershell
python scripts/record_literature_event.py correct --root <workspace> --correction-id <id> --superseded-event-id <old> --replacement-event-id <new> --reason <reason>
```

The replacement must verify the same `source_key`. Never edit or delete the prior event.

## Official ambiguity register

Record conflicting official statements in `01-shared/official-ambiguity-register.csv`.
High-impact rows pass only with `status=resolved`, `resolution_mode=evidence-based` plus bound
evidence, or `resolution_mode=multi-scenario` plus registered scenario IDs. If the official
inputs have no material contradiction, add a `reviewed-no-conflict` attestation with reviewer,
time, and scope notes. An empty register does not pass Phase 1.

## Method, input, and numeric-lineage coverage

- List every depth-contract `core_methods[].method_id` in
  `03-modeler/phase-1/model-method-literature-coverage.csv`. Each row requires direct support
  from a selected source and its active verification event.
- List every depth-contract `critical_inputs[]` item. Each question must identify state,
  constraint, and objective inputs. Map each item in `model-input-coverage.csv` to exactly one
  valid parameter or explicit assumption.
- Mark externally sourced critical parameters with `numeric_critical=yes`. Bind each through
  `numerical-evidence-lineage.csv`: raw snapshot and hash, license and acquisition time,
  verification event, processing script and hash, derived table and hash, and final parameter ID.
  Missing any link blocks model acceptance.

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
- the final bibliography/template compile receipt captures every warning from the actual log;
  every retained warning has an independent explanation and named acceptance
