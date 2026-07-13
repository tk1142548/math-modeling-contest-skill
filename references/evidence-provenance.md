# Evidence and Provenance

## Source Tiers

Use sources in this order:

1. `T1`: official contest rules, official datasets, government or agency data, standards, manufacturer technical documents, and primary peer-reviewed research
2. `T2`: reputable reviews, institutional reports, curated databases, and established secondary references
3. `T3`: news, commercial summaries, blogs, snippets, and unverified mirrors

Use T3 only when T1 and T2 are unavailable. Never use T3 as the sole basis for a high-impact numeric parameter without an explicit captain risk decision.

## Claim Status

Every evidence-ledger row must use one status:

- `evidence-backed`: directly supported by a registered source or generated result
- `plausible-inference`: derived from registered evidence; derivation and uncertainty are stated
- `assumption`: introduced to make the model solvable; rationale and affected equations are stated
- `hypothesis`: testable claim not yet established
- `unsupported`: not usable in the paper

Writing must not silently promote a claim to a stronger status.

## Evidence Ledger

Use `01-shared/evidence-ledger.csv` with columns:

```text
id,type,statement,source_path_or_url,source_tier,accessed_at,used_in,uncertainty,status,notes
```

Register external facts, parameters, formulas imported from literature, generated results, and material assumptions. The `used_in` field names the question, section, table, or figure.

## Data Manifest

Use `01-shared/data-manifest.csv` with columns:

```text
dataset_id,file_path,origin_url,license_or_terms,acquired_at,sha256,processing_script,derived_outputs,notes
```

Keep raw data immutable. Write processed data to a separate path. Record each transformation script and derived output. If access terms are unknown, mark them unknown rather than inventing a license.

## Result Traceability

For every table or figure in the paper, preserve this chain:

```text
official or external input -> manifest -> preprocessing script -> model configuration -> result table -> figure script -> paper claim
```

If any link is missing, the result is not ready for the writer.

## Citation Verification

Before using a citation:

1. open the primary page or document
2. verify title, authors, year, venue, and identifier
3. verify that the cited passage supports the exact claim
4. store BibTeX from authoritative metadata or construct it from verified fields
5. record access date and limitations

Do not cite search-result snippets as evidence.

Record every selected source in the append-only `verification-events.jsonl`. A selected
query-log row must bind one active verification event with the same `source_key`. Correct a
bad event by appending a verified replacement and a same-source supersession record; never
edit the historical event in place.

For a numeric-critical source, preserve the raw snapshot, SHA-256, license or access terms,
and acquisition time. Then register the full numerical chain in
`01-shared/numerical-evidence-lineage.csv`:

```text
raw snapshot -> processing script -> derived table -> parameter_id
```

Every critical model method must have direct support from a selected, actively verified
source. Every critical state, constraint, and objective input must bind a valid parameter or
an explicit registered assumption.

## Official Ambiguity Register

Compare all official statements, attachments, data dictionaries, and template instructions.
Register every conflict in `01-shared/official-ambiguity-register.csv`. An unresolved
high-impact conflict blocks model acceptance. Resolve it with evidence or preserve the
competing interpretations as explicit scenarios. If the comparison finds no conflict, record
a reviewed-no-conflict attestation instead of leaving the register empty.

