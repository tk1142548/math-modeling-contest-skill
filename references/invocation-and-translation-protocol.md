# Invocation and Translation Evidence Protocol

This protocol makes writer and translator evidence prospective. A receipt is valid only
when its immutable request package existed before the generated section and a bound
invocation record was finalized after the output.

## Writer sequence

### 1. Register and accept inputs

Register the writer in `02-captain/collaboration/agent-roster.json`. Create a structured
section request with `request_status` equal to `frozen-for-invocation`. Create an accepted
input manifest that records every input path and SHA-256, the acceptance-record identifiers
for each input, and hash-bound acceptance records signed by registered agents.

Only `05-writer/section-drafts/<section>.tex` is a legal draft output.

### 2. Freeze before invocation

```powershell
python scripts/record_prompt_run.py freeze `
  --root <contest-workspace> `
  --run-id q1-draft-01 `
  --section q1 `
  --writer-agent-id writer-01 `
  --request-file 05-writer/requests/q1.request.json `
  --accepted-input-manifest 05-writer/requests/q1.accepted-inputs.json `
  --output-file 05-writer/section-drafts/q1.tex
```

The command creates
`05-writer/call-packages/q1-draft-01/frozen-call-package.json`. It embeds the full approved
canonical system prompt, prompt-provenance manifest, structured request, accepted-input
manifest, accepted inputs, and acceptance records. It also binds the registered writer,
section, output path, creation time, nonce, and canonical bundle hash. The package directory
must not already exist, and the output must not exist.

### 3. Invoke from the frozen package

Give the writer exactly the embedded system prompt, request, and accepted inputs. The
runtime record must be written to
`05-writer/call-packages/<run-id>/invocation-record.json` after the draft exists. It must
contain:

```json
{
  "schema_version": 1,
  "invocation_id": "runtime-invocation-id",
  "status": "completed",
  "bundle_hash": "frozen bundle hash",
  "bundle_nonce": "frozen nonce",
  "writer_agent_id": "writer-01",
  "section": "q1",
  "accepted_inputs": [{"path": "workspace-relative path", "sha256": "64 hex"}],
  "draft_output": {"path": "05-writer/section-drafts/q1.tex", "sha256": "64 hex"},
  "started_at": "ISO-8601 timestamp with timezone",
  "completed_at": "ISO-8601 timestamp with timezone"
}
```

When a recorded agent run or handoff exists, add `collaboration_evidence` with type
`agent-run` or `handoff` and its identifier. The completion checker validates referenced
evidence when present.

### 4. Complete and audit

```powershell
python scripts/record_prompt_run.py complete `
  --root <contest-workspace> `
  --run-id q1-draft-01 `
  --writer-agent-id writer-01 `
  --output-file 05-writer/section-drafts/q1.tex `
  --invocation-record 05-writer/call-packages/q1-draft-01/invocation-record.json
```

Completion rejects bundle tampering, changed or incomplete input sets, an unregistered or
different writer, an illegal output path, output creation before freezing, inconsistent or
future invocation times, and an invocation record that predates the output. The resulting
receipt is stored in `05-writer/prompt-runs/<run-id>.json`. Later quality audits repeat the
same semantic validation rather than trusting the receipt alone.

## Prompt provenance

The repository preserves three distinct artifacts:

- the byte-identical immutable original at
  `references/writer-prompts/original-ai-writing-prompts.txt`;
- the approved canonical adaptation at `references/ai-writing-prompts.txt`;
- the reviewed unified difference and approval manifest under `references/writer-prompts/`.

Initialization verifies every approved source hash, scans prompt text for identity, email,
and absolute local-path leakage, and copies the canonical prompt to
`05-writer/prompts/ai-writing-prompts.txt`. Writer freezing accepts only that canonical path
and the approved hash recorded in the workspace provenance manifest.

## Translation sequence

Translation begins only after the Chinese source section has a valid writer receipt. The
translator must be a registered translator and must differ from the source-section writer.

```powershell
python scripts/record_translation_run.py freeze `
  --root <contest-workspace> `
  --section q1 `
  --translator-agent-id translator-01 `
  --source-file 05-writer/section-drafts/q1.tex `
  --output-file 06-translator/translated-sections/q1.tex `
  --glossary 06-translator/glossary/bilingual-glossary.csv `
  --writer-prompt-receipt 05-writer/prompt-runs/q1-draft-01.json
```

After the translated section and canonical invocation record exist, complete the request:

```powershell
python scripts/record_translation_run.py complete `
  --root <contest-workspace> `
  --section q1 `
  --translator-agent-id translator-01 `
  --output-file 06-translator/translated-sections/q1.tex `
  --invocation-record 06-translator/requests/q1.invocation.json
```

The translation invocation record binds the frozen `request_hash`, `request_nonce`, source,
output, translator, section, runtime invocation identifier, and timezone-aware start and
completion times. The frozen request and resulting receipt shapes are documented in
`references/translation-request-schema.json` and
`references/translation-receipt-schema.json`.

Verify the complete required section set before Phase 4:

```powershell
python scripts/verify_translation_fidelity.py --root <contest-workspace> --write-report
```

The verifier compares the exact multisets of numbers, units, LaTeX commands, labels,
references, citation keys, and normalized formula structures. Phase 4 requires all expected
translation receipts, a passing fidelity result, and a persisted report whose digest matches
the current source, translation, and receipt hashes.
