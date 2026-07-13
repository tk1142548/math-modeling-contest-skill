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

All file replacements are staged and hash-checked. If any commit or post-write validation fails,
the migration restores every original file and removes newly created paths. A valid existing
receipt makes reruns a no-op. A missing, tampered, or partial receipt is never overwritten.

An archive installation without Git metadata must pass the exact 40-character source commit
with `--source-commit`.
