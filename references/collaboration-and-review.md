# Collaboration and Review Contract

Use real independent agents when the quality profile sets `collaboration_mode` to
`multi-agent-required`. Role folders alone are not evidence of collaboration.

## Required roles

- `captain`: owns gates, task decomposition, artifact acceptance, and final consistency
- `modeler`: owns mathematical contracts, assumptions, validation design, and model depth
- `coder`: owns reproducible implementation, numerical evidence, and figure source data
- `writer`: owns the paper skeleton and drafts only from accepted artifacts
- `reviewer`: independently challenges model validity, computation, evidence, writing, and visuals
- `translator`: owns the controlled English branch when translation is required

One agent may cover adjacent roles only when the quality profile permits it. The reviewer
for an artifact must never be the same agent that authored the artifact.

## Evidence files

Maintain these machine-readable records:

- `02-captain/collaboration/agent-roster.json`
- `02-captain/collaboration/agent-runs.jsonl`
- `02-captain/collaboration/handoffs.jsonl`
- `02-captain/collaboration/evidence-corrections.jsonl`
- `07-reviewer/review-rounds.jsonl`

Each completed agent run must identify the agent, role, bounded task, start and completion
times, input artifact paths and SHA-256 hashes, output artifact paths and SHA-256 hashes,
and status. A handoff must name the sender, receiver, acceptance condition, and transferred
artifact hashes. Do not record private reasoning; record tasks, evidence, decisions, defects,
and changes.

Every agent-run timestamp must be ISO 8601 with a timezone, satisfy
`started_at <= completed_at`, and remain within the five-minute clock-skew tolerance. Do not
edit a historical JSONL line when old timing evidence is invalid. Record a valid replacement
run, then append a correction:

```powershell
python scripts/record_collaboration_event.py correct-run `
  --root <contest-workspace> `
  --bad-run-id <invalid-run> `
  --replacement-run-id <valid-run> `
  --reason <specific-evidence-reason>
```

The audit excludes the superseded run only when the replacement still passes identity,
timestamp, path, and hash validation.

## Review loop

Use the following loop for every question and for the full paper:

1. The author submits a frozen artifact with its hash.
2. An independent reviewer produces a defect list grouped as `blocker`, `major`, or `minor`.
3. The captain assigns each accepted defect to a responsible role.
4. The role writes a response mapping every defect to a concrete change and file.
5. The reviewer verifies the changed artifact and records the new hash.
6. Repeat until the reviewer records `pass` and no blocker or major defect remains.

Require at least two completed review rounds per official question and three full-paper
rounds unless the registered contest profile requires more. At least one round must return
`revise`, and a later round must return `pass`; repeated unchecked passes are not iteration. A round counts only when the
review, author response, and reviewer verification files all exist and the before/after
hashes are valid. Cosmetic comments cannot substitute for model, evidence, numerical, or
compliance review.

## Writer invocation proof

The writer must load `05-writer/prompts/ai-writing-prompts.txt` as the system prompt. Prompt
provenance initializes pending and becomes usable only after `review-provenance` records an
independent pass and `approve-provenance` records a later approval by a distinct captain.
Compile the unique registered Markdown request with `compile-request`. Before the writer is
invoked, run `scripts/record_prompt_run.py freeze`. The immutable package embeds the full
prompt, exact compiled request and schema, complete accepted inputs and acceptance records,
registered writer, section budget and template, nonce, creation time, versioned expected
output, and hashes. The output must not exist yet.

After the writer produces exactly `05-writer/section-drafts/<section>/<run-id>.tex`, save the
runtime invocation record and registered-template page-count evidence in the call-package
directory and run `record_prompt_run.py complete`.
Completion proves exact input-set equality, correct writer identity, ordering of bundle,
hand-written receipt does not satisfy the writing contract.

Never overwrite a writer draft or receipt. A revised run uses a new versioned path and
`--supersedes-run-id`; the new package hash-binds the validated prior receipt and output.

Required section labels are registered in `00-admin/quality-profile.json`. They include
`problem-analysis`, `assumptions-architecture`, every official question, robustness and
evaluation, conclusion, and abstract. See
[invocation-and-translation-protocol.md](invocation-and-translation-protocol.md) for the
commands and schemas.

## Translation proof

For English submissions, freeze one structured translation request per required section
before the English output exists. The source writer, independent source reviewer, and
translator must be three distinct registered agents. Bind the valid writer receipt, exact
source, source review, accepted context manifest, glossary, terminology ledger, bibliography,
instruction/template, source token manifest, label/path registry, output path, nonce, and
request hash. Complete the request with a bound invocation record and receipt. Run
`verify_translation_fidelity.py --write-report`; Phase 4 requires all receipts and a current
passing ordered-fidelity report with no residual Chinese.

## Submission boundary

Keep scorecards, review discussions, candidate comparisons, agent ledgers, prompt receipts,
and handoffs out of the contest submission. The submission explains the accepted model,
evidence, and limits directly. Include collaboration evidence only in the reproducibility
archive.
