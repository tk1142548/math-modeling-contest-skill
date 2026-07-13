# Logging Spec

Use `99-logs/master-iteration-log.md` as the single source of truth for review rounds.

Machine gate runs additionally write one stage execution receipt under
`00-admin/quality-audits/`. The receipt binds the workspace-local entrypoint, immutable
toolchain manifest, project-state hash, exact command, completion time, and exit code. A review
snapshot without this receipt and `09-reproducibility/scripts/` is not independently replayable.

Mandatory rule:

- Log every captain review round immediately after the review. If edits are requested, mark actual changes as `pending`; update the same round after the assigned role finishes the edits.
- Never summarize multiple rounds into one vague note.
- Use concrete timestamps such as `2026-04-24 15:30 CST`; do not leave `<timestamp>` placeholders in real logs.

Required per-round structure:

```markdown
## Round <number> | <timestamp>

- Phase:
- Scope:
- Reviewed artifact:
- Responsible role:
- Captain review comments:
- Requested changes:
- Actual changes completed:
- Files added or updated:
- Remaining doubts or risks:
- Gate or rubric dimensions affected:
- Verification commands and outcomes:
- Stop required before next step: yes / no
```

Use `99-logs/stop-checkpoints.md` for stage boundaries.

Checkpoint structure:

```markdown
## Phase <number> checkpoint | <timestamp>

- Completed scope:
- Artifacts ready for user review:
- Outstanding issues:
- Next planned step after user approval:
```

Logging standards:

1. Write what actually changed, not what was intended.
2. Mention file paths whenever possible.
3. If no change was made, state why.
4. If captain advice is rejected after re-evaluation, record the reason.
5. If user feedback is accepted or rejected by the captain, record that decision explicitly.
6. Keep `99-logs/master-iteration-log.md` append-only except for filling in the `Actual changes completed` field of the current open round or fixing typos.
7. Store reusable empty log examples outside the master log; the master log should not begin with a fake review round.
8. Record an exemption as a separate captain decision; never hide it inside a general review comment.
9. In continuous mode, a passed checkpoint may say `Stop required before next step: no`; the checkpoint must still be written before advancing.
