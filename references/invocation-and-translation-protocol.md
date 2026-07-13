# Invocation and Translation Evidence Protocol

Writer and translator evidence is prospective. Every request, control input, identity, and
acceptance decision must exist before generation. Completion receipts are derived evidence;
the validators re-open and re-check the underlying artifacts instead of trusting a receipt.

## Writer sequence

### 1. Approve prompt provenance

Initialization creates `05-writer/prompts/prompt-adaptation-manifest.json` with
`approval_status: pending`. Register the agents first, then record an independent review and
a later approval by a different captain:

```powershell
python scripts/record_prompt_run.py review-provenance `
  --root <contest-workspace> `
  --review-id prompt-review-01 `
  --reviewer-agent-id reviewer-01

python scripts/record_prompt_run.py approve-provenance `
  --root <contest-workspace> `
  --approval-id prompt-approval-01 `
  --captain-agent-id captain-01
```

The single manifest stores human-readable status and machine state. Its record hashes bind
the prompt subject hash, identities, and timestamps. Approval fails when identities overlap,
time order is invalid, state conflicts, or any prompt artifact changed.

### 2. Compile the canonical section request

Initialization registers one schema and one canonical Markdown request per required section:

- `05-writer/prompts/request-schemas/<section>.schema.json`
- `05-writer/prompts/requests/<section>.request.md`

Compile the only legal executable request:

```powershell
python scripts/record_prompt_run.py compile-request `
  --root <contest-workspace> `
  --section q1
```

The result is `05-writer/requests/q1.request.json`. It is hash-bound to the exact Markdown
and schema. The validator reconstructs the compiler output byte-semantically; an alternate,
weakened, or manually edited JSON request fails even when its self-hash is recomputed.

### 3. Accept the complete section contract

Create `05-writer/requests/<section>.accepted-inputs.json` with schema version 2. Its input
rows must match every `(category, path)` in the registered section schema exactly. Its
acceptance records must likewise match the complete registered set for captain input
acceptance, independent input verification, figure QA, citation audit, and review acceptance.
Every accepted input binds the full record-ID set. Missing, extra, renamed, or hash-stale rows
fail freezing.

### 4. Freeze before invocation

Use a unique run identifier and a versioned output path:

```powershell
python scripts/record_prompt_run.py freeze `
  --root <contest-workspace> `
  --run-id q1-actual-01 `
  --section q1 `
  --writer-agent-id writer-01 `
  --request-file 05-writer/requests/q1.request.json `
  --accepted-input-manifest 05-writer/requests/q1.accepted-inputs.json `
  --output-file 05-writer/section-drafts/q1/q1-actual-01.tex
```

The immutable package at
`05-writer/call-packages/q1-actual-01/frozen-call-package.json` embeds the approved prompt
state, exact request and schema, complete inputs and records, writer identity, section page
budget, registered template, nonce, expected output, and canonical bundle hash. The output
must not exist.

For a revision, preserve the earlier output and receipt and bind them explicitly:

```powershell
python scripts/record_prompt_run.py freeze `
  --root <contest-workspace> `
  --run-id q1-actual-02 `
  --section q1 `
  --writer-agent-id writer-01 `
  --request-file 05-writer/requests/q1.request.json `
  --accepted-input-manifest 05-writer/requests/q1.accepted-inputs.json `
  --output-file 05-writer/section-drafts/q1/q1-actual-02.tex `
  --supersedes-run-id q1-actual-01
```

Supersession validates the prior receipt and output, records both hashes, and requires a new
path. No command overwrites historical writer evidence.

### 5. Invoke, render, and complete

Give the writer exactly the frozen prompt, request, and accepted inputs. Store the runtime
record at `05-writer/call-packages/<run-id>/invocation-record.json`; it binds the bundle
hash, nonce, identity, section, exact accepted-input set, versioned output hash, and ordered
timestamps.

Render the isolated section with the template in its registered page budget. Store
`05-writer/call-packages/<run-id>/page-count-evidence.json` with schema version 2 and status
`pass`. It binds the writer output, registered template, exact compiled source, actual class
file, document-class name and options, rendered PDF, physical pages, maximum effective pages,
hash-bound `section_span`, render command, and `font-settings-audit.json`. Place unique rendered
single-token markers immediately before and after the complete semantic section, then run the
workspace-local `09-reproducibility/scripts/measure_section_span.py`. Its self-hashed receipt
binds the PDF, compiled source, normalized page-top coordinates, effective-page arithmetic,
command, time, and measurement-script hash. The separate self-hashed font audit records the observed
minimum body, table, and caption sizes, the measurement method, reviewer identity, and time.
Each observed size must meet the typography contract frozen in the canonical section request
and the current quality profile.

```powershell
python scripts/record_prompt_run.py complete `
  --root <contest-workspace> `
  --run-id q1-actual-01 `
  --writer-agent-id writer-01 `
  --output-file 05-writer/section-drafts/q1/q1-actual-01.tex `
  --invocation-record 05-writer/call-packages/q1-actual-01/invocation-record.json `
  --page-count-evidence 05-writer/call-packages/q1-actual-01/page-count-evidence.json
```

Completion revalidates the physical PDF page count and marker receipt, then rejects any section
whose effective span exceeds its canonical budget or falls below its registered font minima.
Moving required architecture or other section content outside the markers is a contract
violation. A bare TeX string is not typography evidence: the
compiled-source hash, class artifact/options, and independently hashed font-settings audit must
agree. Completion also rejects bundle tampering, incomplete inputs, identity/path drift, stale
hashes, or impossible time order. The receipt is stored at
`05-writer/prompt-runs/<run-id>.json`.

## Translation sequence

Translation begins only after the exact versioned Chinese source has a valid writer receipt.
The registered source reviewer, source writer, and translator must be three distinct agents.

Before freezing, create:

- a hash-bound passing source review at
  `07-reviewer/verifications/<section>-translation-source-review.json`;
- an accepted context manifest at
  `06-translator/requests/<section>.context-manifest.json`, with a nonempty exact artifact
  list and canonical `manifest_hash`;
- the locked glossary at `06-translator/glossary/bilingual-glossary.csv`.

```powershell
python scripts/record_translation_run.py freeze `
  --root <contest-workspace> `
  --section q1 `
  --translator-agent-id translator-01 `
  --source-file 05-writer/section-drafts/q1/q1-actual-01.tex `
  --output-file 06-translator/section-drafts/q1.tex `
  --glossary 06-translator/glossary/bilingual-glossary.csv `
  --writer-prompt-receipt 05-writer/prompt-runs/q1-actual-01.json `
  --source-review-record 07-reviewer/verifications/q1-translation-source-review.json `
  --context-manifest 06-translator/requests/q1.context-manifest.json
```

The schema-version-2 request binds the source, writer receipt, reviewer record, glossary,
canonical instruction and request template, terminology ledger, shared bibliography, context
manifest and every accepted context artifact. It also generates and freezes ordered source
tokens plus the label/reference/citation/path registry. Every control path is canonical.

After the translated output and canonical invocation record exist, complete the request:

```powershell
python scripts/record_translation_run.py complete `
  --root <contest-workspace> `
  --section q1 `
  --translator-agent-id translator-01 `
  --output-file 06-translator/section-drafts/q1.tex `
  --invocation-record 06-translator/requests/q1.invocation.json
```

The resulting schema-version-2 receipt preserves all three identities and revalidates the
request and invocation. Reference shapes are documented in
`translation-request-schema.json` and `translation-receipt-schema.json`.

Verify the exact `quality-profile.translation.required_sections` set before Phase 4:

```powershell
python scripts/verify_translation_fidelity.py --root <contest-workspace> --write-report
```

Verification is ordered, not multiset-based. It rejects residual Chinese, number order or
significant-digit changes, unit changes, LaTeX command/environment drift, label/reference/
citation drift, normalized formula drift, file-path drift, and locked-glossary drift. Phase 4
requires every receipt and a passing persisted report whose digest matches all current
requests, receipts, sources, and outputs.
