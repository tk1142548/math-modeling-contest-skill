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
- `07-reviewer/review-rounds.jsonl`

Each completed agent run must identify the agent, role, bounded task, start and completion
times, input artifact paths and SHA-256 hashes, output artifact paths and SHA-256 hashes,
and status. A handoff must name the sender, receiver, acceptance condition, and transferred
artifact hashes. Do not record private reasoning; record tasks, evidence, decisions, defects,
and changes.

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

## Writer prompt receipts

The writer must load `05-writer/prompts/ai-writing-prompts.txt` as the system prompt and
create a section request from the matching prompt-library entry. After every section draft,
run `scripts/record_prompt_run.py`. The receipt records the system-prompt hash, request
hash, accepted input hashes, output hash, writer agent, and section label.

Required section labels are registered in `00-admin/quality-profile.json`. Every receipt must
use the canonical system-prompt path, at least one accepted hashed input, and an immutable
output under `05-writer/section-drafts/`. At minimum use
receipts for problem analysis, each official question, robustness and evaluation, conclusion,
and abstract. A copied prompt file without receipts does not satisfy the writing contract.

## Submission boundary

Keep scorecards, review discussions, candidate comparisons, agent ledgers, prompt receipts,
and handoffs out of the contest submission. The submission explains the accepted model,
evidence, and limits directly. Include collaboration evidence only in the reproducibility
archive.
