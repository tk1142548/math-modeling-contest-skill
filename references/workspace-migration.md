# Workspace Contract Migration

`init_workspace.py --resume` is non-mutating until every existing immutable prompt artifact
and its schema-version-3 provenance record pass preflight. It only resumes a workspace that
already uses the current contract. A legacy prompt note or provenance schema is never updated
implicitly.

Preview a verified legacy upgrade:

```powershell
python scripts/migrate_workspace.py --root <contest-workspace> --dry-run
```

Apply it only after the preview succeeds:

```powershell
python scripts/migrate_workspace.py --root <contest-workspace>
```

The migration accepts only a recognized legacy machine-enforcement note and a schema-version-2
manifest that binds the unchanged original prompt, canonical prompt, difference record, and
actual legacy note hashes. It stages the current contracts, backs up every replaced or retired
file under `00-admin/migrations/<migration-id>/before/`, and writes a self-hashed receipt with
the source commit, command, timestamps, exit code, and every before/after artifact hash.

The prompt provenance state becomes schema version 3 with `approval_status: pending`. Legacy
approval is historical evidence, not authorization for the new enforcement contract. Writer
freeze remains blocked until a new independent review and distinct captain approval complete.
Later contract upgrades may accept an existing schema-version-3 manifest only when its state and
subject hashes, four immutable artifacts, privacy scan, and exact pending/no-review/no-approval
state all validate. The upgrade must also validate the complete prior migration receipt, source
contract, change-set hash, backup-manifest self-hash, and every backup artifact before trusting
prior evidence.

The quality profile is migrated by preservation-first deep merge. Existing unknown fields,
stricter minimums, writer controls, and translator controls remain effective; current mandatory
fields are added and mandatory minimums are raised without replacing the problem-specific
contract. The known visual aliases are translated to `per_question_minimum` and
`zero_figure_exemptions`. A zero local figure target is retained only when the legacy profile
contains an explicit nonempty official-task exemption, so migration never guesses that Q5 or any
other question is a letter deliverable. Legacy `translator` controls are also copied into the
canonical `translation` object while the original object remains as migration evidence.

Existing ambiguity, numerical-lineage, parameter, method-literature, model-input, and question
depth contracts are validated and preserved rather than regenerated. Missing current contract
files are created; existing depth contracts receive only absent keys. Populated rows and lists are
never cleared by migration.

For a chained upgrade, recover the earliest quality profile only from those fully verified receipt
backups, then preservation-merge later verified profiles, the current workspace profile, and the
new baseline. This restores problem-specific policy lost by an earlier migrator without trusting
an arbitrary file placed under `00-admin/migrations/`.

All file replacements are staged and hash-checked. If any commit or post-write validation fails,
the migration restores every original file and removes newly created paths. A valid existing
receipt makes reruns a no-op. A missing, tampered, or partial receipt is never overwritten.

An archive installation without Git metadata must pass the exact 40-character source commit
with `--source-commit`.

`references/migration-source-files.txt` enumerates every published script, reference, prompt,
template, and plotting asset that can affect migration output or the workspace-local toolchain.
A Git checkout must match that tracked-file list exactly; an archive uses the same list. Any
published source change therefore creates a new source-contract hash and migration identifier,
while untracked cache files never affect the contract. Text source hashes normalize checkout
line endings so Windows worktrees and Git archives bind the same content; the four immutable
prompt-provenance files remain byte-exact and are never normalized.
