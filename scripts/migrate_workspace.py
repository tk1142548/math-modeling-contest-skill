from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Callable

from init_workspace import validated_prompt_sources
from workflow_evidence import canonical_hash


LEGACY_ENFORCEMENT_NOTE_HASHES = {
    "919627a9a071ec469be2ce7391d7aa3076e0f2a49051a44e5336903268f5f121",
}
PROMPT_PATHS = {
    "original": "05-writer/prompts/original-ai-writing-prompts.txt",
    "canonical": "05-writer/prompts/ai-writing-prompts.txt",
    "difference": "05-writer/prompts/original-to-canonical.diff",
    "machine_enforcement_note": "05-writer/prompts/canonical-adaptation.txt",
}
MIGRATION_SOURCE_FILES = (
    "scripts/init_workspace.py",
    "scripts/migrate_workspace.py",
    "scripts/measure_section_span.py",
    "scripts/writer_request_contract.py",
    "scripts/record_prompt_run.py",
    "scripts/record_translation_run.py",
    "scripts/audit_quality_contracts.py",
    "references/writer-prompts/adaptation-manifest.json",
    "references/writer-prompts/canonical-adaptation.txt",
    "references/translation-request-schema.json",
    "references/translation-receipt-schema.json",
    "references/page-count-evidence-schema.json",
    "references/font-settings-audit-schema.json",
    "references/literature-verification-event-schema.json",
    "references/literature-verification-correction-schema.json",
    "references/bibliography-compile-receipt-schema.json",
)


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ValueError(f"Required JSON file is missing: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON file: {path}") from error
    if not isinstance(payload, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return payload


def json_bytes(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def workspace_tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix()
        if path.is_dir():
            digest.update(f"D\0{relative}\0".encode("utf-8"))
        elif path.is_file():
            digest.update(f"F\0{relative}\0{sha256(path)}\0".encode("utf-8"))
        else:
            raise ValueError(f"Unsupported workspace entry during migration: {relative}")
    return digest.hexdigest()


def source_contract(skill_root: Path) -> tuple[str, dict[str, str]]:
    hashes: dict[str, str] = {}
    for relative in MIGRATION_SOURCE_FILES:
        path = skill_root / relative
        if not path.is_file():
            raise ValueError(f"Migration source contract file is missing: {relative}")
        hashes[relative] = sha256(path)
    return canonical_hash(hashes), hashes


def resolve_source_commit(skill_root: Path, explicit: str | None) -> str:
    if explicit:
        if len(explicit) != 40 or any(character not in "0123456789abcdef" for character in explicit.lower()):
            raise ValueError("--source-commit must be a full 40-character hexadecimal commit.")
        return explicit.lower()
    result = subprocess.run(
        ["git", "-C", str(skill_root), "rev-parse", "HEAD"],
        text=True,
        capture_output=True,
        check=False,
    )
    value = result.stdout.strip().lower()
    if result.returncode != 0 or len(value) != 40 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError(
            "The source commit cannot be resolved. Run from a Git checkout or provide --source-commit."
        )
    return value


def artifact_matches(root: Path, item: Any, expected_path: str, expected_hash: str) -> bool:
    if not isinstance(item, dict) or item.get("path") != expected_path or item.get("sha256") != expected_hash:
        return False
    path = (root / expected_path).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return path.is_file() and sha256(path) == expected_hash


def validate_current_prompt_manifest(root: Path, expected_hashes: dict[str, str]) -> dict[str, Any]:
    manifest = load_json(root / "05-writer/prompts/prompt-adaptation-manifest.json")
    if manifest.get("schema_version") != 3:
        raise ValueError("Migrated prompt provenance must use schema version 3.")
    if manifest.get("state_hash") != canonical_hash(manifest, omit=("state_hash",)):
        raise ValueError("Migrated prompt provenance state hash is invalid.")
    subject = {
        key: manifest.get(key)
        for key in ("original", "canonical", "difference", "machine_enforcement_note", "privacy_scan")
    }
    if manifest.get("subject_hash") != canonical_hash(subject):
        raise ValueError("Migrated prompt provenance subject hash is invalid.")
    for key, relative in PROMPT_PATHS.items():
        if not artifact_matches(root, manifest.get(key), relative, expected_hashes[key]):
            raise ValueError(f"Migrated prompt provenance artifact is invalid: {key}")
    if manifest.get("privacy_scan", {}).get("status") != "passed":
        raise ValueError("Migrated prompt provenance privacy scan is not passing.")
    if manifest.get("approval_status") not in {"pending", "review-passed-awaiting-captain", "approved"}:
        raise ValueError("Migrated prompt provenance approval state is invalid.")
    return manifest


def validate_toolchain(root: Path) -> None:
    manifest_path = root / "09-reproducibility/toolchain-manifest.json"
    manifest = load_json(manifest_path)
    if manifest.get("manifest_hash") != canonical_hash(manifest, omit=("manifest_hash",)):
        raise ValueError("Migrated toolchain manifest hash is invalid.")
    entries = manifest.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Migrated toolchain manifest has no entries.")
    for item in entries:
        snapshot = item.get("snapshot") if isinstance(item, dict) else None
        if not isinstance(snapshot, dict) or not artifact_matches(
            root,
            snapshot,
            str(snapshot.get("path", "")),
            str(snapshot.get("sha256", "")),
        ):
            raise ValueError("Migrated toolchain contains a missing or hash-invalid snapshot.")


def current_prompt_hashes(bundle: dict[str, Any]) -> dict[str, str]:
    return {key: sha256(bundle["sources"][key]) for key in PROMPT_PATHS}


def validate_existing_receipt(
    root: Path,
    receipt_path: Path,
    migration_id: str,
    contract_hash: str,
    prompt_hashes: dict[str, str],
) -> dict[str, Any]:
    receipt = load_json(receipt_path)
    valid = (
        receipt.get("schema_version") == 1
        and receipt.get("migration_id") == migration_id
        and receipt.get("status") == "complete"
        and receipt.get("source_contract_hash") == contract_hash
        and receipt.get("exit_code") == 0
        and receipt.get("receipt_hash") == canonical_hash(receipt, omit=("receipt_hash",))
    )
    if not valid:
        raise ValueError("Existing migration receipt is invalid; refusing to overwrite append-only evidence.")
    backup = receipt.get("backup_manifest")
    if not isinstance(backup, dict) or not artifact_matches(
        root, backup, str(backup.get("path", "")), str(backup.get("sha256", ""))
    ):
        raise ValueError("Existing migration backup manifest is missing or hash-invalid.")
    backup_payload = load_json(root / str(backup["path"]))
    if backup_payload.get("manifest_hash") != canonical_hash(backup_payload, omit=("manifest_hash",)):
        raise ValueError("Existing migration backup manifest self-hash is invalid.")
    entries = backup_payload.get("entries")
    if not isinstance(entries, list) or any(
        not isinstance(item, dict)
        or not artifact_matches(
            root,
            {"path": item.get("backup_path"), "sha256": item.get("sha256")},
            str(item.get("backup_path", "")),
            str(item.get("sha256", "")),
        )
        for item in entries
    ):
        raise ValueError("Existing migration backup artifacts are missing or hash-invalid.")
    source_commit = str(receipt.get("source_commit", "")).lower()
    if len(source_commit) != 40 or any(character not in "0123456789abcdef" for character in source_commit):
        raise ValueError("Existing migration receipt source commit is invalid.")
    for key, relative in PROMPT_PATHS.items():
        if not (root / relative).is_file() or sha256(root / relative) != prompt_hashes[key]:
            raise ValueError(f"Migrated immutable prompt artifact drifted after receipt: {key}")
    validate_current_prompt_manifest(root, prompt_hashes)
    validate_toolchain(root)
    return receipt


def validate_legacy_workspace(root: Path, prompt_hashes: dict[str, str]) -> tuple[dict[str, Any], dict[str, Any]]:
    state = load_json(root / "00-admin/project-state.json")
    profile = load_json(root / "00-admin/quality-profile.json")
    if state.get("schema_version") != 2 or int(state.get("question_count", 0) or 0) < 1:
        raise ValueError("Legacy project state is missing or unsupported.")
    if state.get("language_mode") not in {"english", "chinese"}:
        raise ValueError("Legacy project state language_mode is invalid.")
    for key in ("original", "canonical", "difference"):
        path = root / PROMPT_PATHS[key]
        if not path.is_file() or sha256(path) != prompt_hashes[key]:
            raise ValueError(f"Legacy immutable prompt artifact is missing or tampered: {key}")
    note_path = root / PROMPT_PATHS["machine_enforcement_note"]
    if not note_path.is_file():
        raise ValueError("Legacy machine-enforcement note is missing.")
    note_hash = sha256(note_path)
    if note_hash not in LEGACY_ENFORCEMENT_NOTE_HASHES | {prompt_hashes["machine_enforcement_note"]}:
        raise ValueError("Legacy machine-enforcement note is not a recognized verified version.")
    manifest = load_json(root / "05-writer/prompts/prompt-adaptation-manifest.json")
    if manifest.get("schema_version") != 2:
        raise ValueError("Only a verified schema-version-2 prompt manifest can enter this migration.")
    expected = {**prompt_hashes, "machine_enforcement_note": note_hash}
    if any(
        not artifact_matches(root, manifest.get(key), PROMPT_PATHS[key], expected[key])
        for key in PROMPT_PATHS
    ):
        raise ValueError("Legacy prompt manifest does not bind its actual immutable artifacts.")
    if not (
        manifest.get("approval_status") == "approved"
        and manifest.get("approved_by_role") == "captain"
        and str(manifest.get("approved_at", "")).strip()
        and manifest.get("privacy_scan", {}).get("status") == "passed"
    ):
        raise ValueError("Legacy prompt manifest approval or privacy evidence is invalid.")
    return state, profile


def initialization_arguments(state: dict[str, Any], profile: dict[str, Any]) -> tuple[list[str], list[str]]:
    questions = int(state["question_count"])
    paper = profile.get("paper", {})
    literature = profile.get("literature", {})
    visuals = profile.get("visuals", {})
    collaboration = profile.get("collaboration", {})
    per_question = visuals.get("per_question_minimum", {})
    if not isinstance(per_question, dict):
        per_question = {}
    letter_questions = [
        f"q{index}" for index in range(1, questions + 1)
        if int(per_question.get(f"q{index}", 2) or 0) == 0
    ]
    positive_question_minima = [
        int(value) for value in per_question.values()
        if isinstance(value, int) and value > 0
    ]
    minimum_per_question = max([2, *positive_question_minima])
    minimum_figures = max(
        15,
        int(visuals.get("minimum_numbered_figures", 0) or 0),
        minimum_per_question * (questions - len(letter_questions)),
    )
    minimum_tables = max(9, int(visuals.get("minimum_numbered_tables", 0) or 0))
    minimum_literature = max(1, int(literature.get("minimum_bibliography_entries", 20) or 20))
    minimum_primary = max(1, int(literature.get("minimum_primary_sources", 14) or 14))
    if minimum_primary > minimum_literature:
        raise ValueError("Legacy literature thresholds are internally inconsistent.")
    collaboration_mode = str(collaboration.get("mode", "multi-agent-required"))
    if collaboration_mode not in {"multi-agent-required", "role-simulated"}:
        raise ValueError("Legacy collaboration mode is unsupported.")
    execution_mode = str(state.get("execution_mode", "interactive"))
    if execution_mode not in {"interactive", "continuous"}:
        raise ValueError("Legacy execution mode is unsupported.")
    arguments = [
        "--questions", str(questions),
        "--execution-mode", execution_mode,
        "--collaboration-mode", collaboration_mode,
        "--paper-min-pages", str(max(1, int(paper.get("minimum_counted_pages", 20) or 20))),
        "--paper-max-pages", str(max(1, int(paper.get("maximum_counted_pages", 25) or 25))),
        "--minimum-body-font-pt", str(max(0.1, float(paper.get("minimum_body_font_pt", 12) or 12))),
        "--minimum-table-font-pt", str(max(0.1, float(paper.get("minimum_table_font_pt", paper.get("minimum_body_font_pt", 12)) or 12))),
        "--minimum-caption-font-pt", str(max(0.1, float(paper.get("minimum_caption_font_pt", paper.get("minimum_body_font_pt", 12)) or 12))),
        "--min-literature", str(minimum_literature),
        "--min-primary-literature", str(minimum_primary),
        "--min-numbered-figures", str(minimum_figures),
        "--min-numbered-tables", str(minimum_tables),
        "--min-figures-per-question", str(minimum_per_question),
    ]
    if state.get("language_mode") == "english":
        arguments.append("--english")
    for question in letter_questions:
        arguments.extend(["--letter-question", question])
    required_sections = [
        "problem-analysis",
        "assumptions-architecture",
        *[f"q{index}" for index in range(1, questions + 1)],
        "robustness-evaluation",
        "conclusion",
        "abstract",
    ]
    return arguments, required_sections


def make_baseline(skill_root: Path, root_parent: Path, arguments: list[str]) -> tuple[Path, tempfile.TemporaryDirectory[str]]:
    temporary = tempfile.TemporaryDirectory(prefix="mcm-contract-baseline-", dir=root_parent)
    baseline = Path(temporary.name) / "workspace"
    result = subprocess.run(
        [sys.executable, str(skill_root / "scripts/init_workspace.py"), "--root", str(baseline), *arguments],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        temporary.cleanup()
        raise ValueError(f"Current contract baseline generation failed: {result.stderr.strip()}")
    return baseline, temporary


def controlled_path(relative: str) -> bool:
    exact = {
        "00-admin/quality-profile.json",
        "05-writer/prompts/canonical-adaptation.txt",
        "05-writer/prompts/prompt-adaptation-manifest.json",
        "05-writer/prompts/request-registry.json",
        "05-writer/requests/section-request-template.json",
        "05-writer/requests/accepted-input-manifest-template.json",
        "06-translator/requests/translation-agent-instruction.txt",
        "06-translator/requests/translation-request-template.txt",
        "06-translator/requests/translation-request-schema.json",
        "06-translator/requests/translation-receipt-schema.json",
        "01-shared/style/contest_plot_style.py",
        "01-shared/literature/verification-event.schema.json",
        "01-shared/literature/verification-correction.schema.json",
        "02-captain/reviews/bibliography-template-compile.schema.json",
        "00-admin/contracts/page-count-evidence.schema.json",
        "00-admin/contracts/font-settings-audit.schema.json",
    }
    return (
        relative in exact
        or relative.startswith("05-writer/prompts/request-schemas/")
        or relative.startswith("05-writer/prompts/requests/")
        or relative.startswith("09-reproducibility/")
    )


def build_active_plan(
    root: Path,
    baseline: Path,
    required_sections: list[str],
) -> tuple[dict[str, bytes], set[str], set[str]]:
    writes: dict[str, bytes] = {}
    required_directories: set[str] = set()
    for directory in baseline.rglob("*"):
        if directory.is_dir():
            relative = directory.relative_to(baseline).as_posix()
            if relative.startswith("06-translator/") or relative.startswith("09-reproducibility/"):
                required_directories.add(relative)
    for source in baseline.rglob("*"):
        if not source.is_file():
            continue
        relative = source.relative_to(baseline).as_posix()
        target = root / relative
        if not target.exists() or controlled_path(relative):
            content = source.read_bytes()
            if not target.is_file() or target.read_bytes() != content:
                writes[relative] = content
    for index in range(1, int(load_json(root / "00-admin/project-state.json")["question_count"]) + 1):
        relative = f"03-modeler/questions/q{index}/q{index}-depth-contract.json"
        target = root / relative
        if not target.is_file():
            continue
        payload = load_json(target)
        changed = False
        for key in ("core_methods", "critical_inputs"):
            if key not in payload:
                payload[key] = []
                changed = True
        if changed:
            writes[relative] = json_bytes(payload)
    deletes: set[str] = set()
    for section in required_sections:
        for suffix in ("request.json", "accepted-inputs.json"):
            relative = f"05-writer/requests/{section}.{suffix}"
            if (root / relative).is_file():
                deletes.add(relative)
    return writes, deletes, required_directories


def build_evidence_and_receipt(
    root: Path,
    writes: dict[str, bytes],
    deletes: set[str],
    evidence_root: str,
    migration_id: str,
    contract_hash: str,
    contract_files: dict[str, str],
    source_commit: str,
    started_at: str,
    before_tree_hash: str,
) -> tuple[dict[str, bytes], str, dict[str, Any]]:
    active_paths = sorted(set(writes) | deletes)
    changes = []
    backup_entries = []
    evidence_writes: dict[str, bytes] = {}
    backup_paths: set[str] = set()
    for relative in active_paths:
        target = root / relative
        before_hash = sha256(target) if target.is_file() else None
        after_hash = sha256_bytes(writes[relative]) if relative in writes else None
        action = "delete" if relative in deletes else ("create" if before_hash is None else "replace")
        changes.append(
            {
                "path": relative,
                "action": action,
                "before_sha256": before_hash,
                "after_sha256": after_hash,
            }
        )
        if target.is_file():
            backup_paths.add(relative)
    request_roots = (
        root / "05-writer/requests",
        root / "05-writer/prompts/requests",
        root / "05-writer/prompts/request-schemas",
    )
    for request_root in request_roots:
        if request_root.is_dir():
            backup_paths.update(
                path.relative_to(root).as_posix()
                for path in request_root.rglob("*")
                if path.is_file()
            )
    registry = root / "05-writer/prompts/request-registry.json"
    if registry.is_file():
        backup_paths.add(registry.relative_to(root).as_posix())
    for relative in sorted(backup_paths):
        target = root / relative
        backup_relative = f"{evidence_root}/before/{relative}"
        content = target.read_bytes()
        evidence_writes[backup_relative] = content
        backup_entries.append(
            {
                "path": relative,
                "backup_path": backup_relative,
                "sha256": sha256_bytes(content),
                "size_bytes": len(content),
            }
        )
    captured_at = now_utc()
    backup_manifest = {
        "schema_version": 1,
        "migration_id": migration_id,
        "captured_at": captured_at,
        "before_workspace_tree_hash": before_tree_hash,
        "entries": backup_entries,
    }
    backup_manifest["manifest_hash"] = canonical_hash(backup_manifest)
    backup_manifest_relative = f"{evidence_root}/before-manifest.json"
    backup_manifest_content = json_bytes(backup_manifest)
    evidence_writes[backup_manifest_relative] = backup_manifest_content
    receipt = {
        "schema_version": 1,
        "migration_id": migration_id,
        "status": "complete",
        "source_commit": source_commit,
        "source_contract_hash": contract_hash,
        "source_contract_files": contract_files,
        "started_at": started_at,
        "completed_at": captured_at,
        "command": [sys.executable, *sys.argv],
        "exit_code": 0,
        "before_workspace_tree_hash": before_tree_hash,
        "change_set_hash": sha256_bytes(
            json.dumps(changes, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ),
        "changes": changes,
        "backup_manifest": {
            "path": backup_manifest_relative,
            "sha256": sha256_bytes(backup_manifest_content),
        },
    }
    receipt["receipt_hash"] = canonical_hash(receipt)
    receipt_relative = f"{evidence_root}/migration-receipt.json"
    evidence_writes[receipt_relative] = json_bytes(receipt)
    return evidence_writes, receipt_relative, receipt


def apply_transaction(
    root: Path,
    writes: dict[str, bytes],
    deletes: set[str],
    required_directories: set[str],
    receipt_relative: str,
    post_validator: Callable[[], None],
) -> None:
    touched = sorted(set(writes) | deletes)
    for relative in touched:
        target = root / relative
        if target.exists() and not target.is_file():
            raise ValueError(f"Migration target is not a regular file: {relative}")
    created_directories: list[Path] = []
    with tempfile.TemporaryDirectory(prefix="mcm-contract-transaction-", dir=root.parent) as temporary:
        transaction = Path(temporary)
        staged = transaction / "staged"
        rollback = transaction / "rollback"
        for relative, content in writes.items():
            target = staged / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        originals: set[str] = set()
        for relative in touched:
            source = root / relative
            if source.is_file():
                backup = rollback / relative
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, backup)
                originals.add(relative)
        applied: list[str] = []
        try:
            all_directories = set(required_directories)
            for relative in writes:
                parent = Path(relative).parent
                while str(parent) not in {"", "."}:
                    all_directories.add(parent.as_posix())
                    parent = parent.parent
            for relative in sorted(all_directories, key=lambda value: (len(Path(value).parts), value)):
                if relative in {"", "."}:
                    continue
                directory = root / relative
                if not directory.exists():
                    directory.mkdir()
                    created_directories.append(directory)
                elif not directory.is_dir():
                    raise ValueError(f"Required migration directory is blocked by a file: {relative}")
            ordered_writes = [relative for relative in sorted(writes) if relative != receipt_relative]
            ordered_writes.append(receipt_relative)
            for relative in ordered_writes:
                os.replace(staged / relative, root / relative)
                applied.append(relative)
            for relative in sorted(deletes):
                target = root / relative
                if target.is_file():
                    target.unlink()
                    applied.append(relative)
            for relative, content in writes.items():
                target = root / relative
                if not target.is_file() or sha256(target) != sha256_bytes(content):
                    raise OSError(f"Post-migration hash verification failed: {relative}")
            if any((root / relative).exists() for relative in deletes):
                raise OSError("Post-migration deletion verification failed.")
            post_validator()
        except Exception:
            for relative in reversed(applied):
                target = root / relative
                if target.is_file():
                    target.unlink()
                backup = rollback / relative
                if relative in originals and backup.is_file():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(backup, target)
            for directory in sorted(created_directories, key=lambda item: len(item.parts), reverse=True):
                try:
                    directory.rmdir()
                except OSError:
                    pass
            raise


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(
        description="Atomically migrate a verified legacy contest workspace to the current contracts."
    )
    main.add_argument("--root", required=True)
    main.add_argument("--dry-run", action="store_true")
    main.add_argument(
        "--source-commit",
        help="Full source commit for archive installations that do not contain Git metadata.",
    )
    return main


def migrate(args: argparse.Namespace) -> dict[str, Any]:
    started_at = now_utc()
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir() or not any(root.iterdir()):
        raise ValueError("Migration requires an existing non-empty workspace.")
    before_tree_hash = workspace_tree_hash(root)
    skill_root = Path(__file__).resolve().parents[1]
    bundle = validated_prompt_sources(skill_root)
    prompt_hashes = current_prompt_hashes(bundle)
    contract_hash, contract_files = source_contract(skill_root)
    migration_id = f"contracts-v3-{contract_hash[:16]}"
    evidence_root = f"00-admin/migrations/{migration_id}"
    receipt_path = root / evidence_root / "migration-receipt.json"
    if receipt_path.exists():
        receipt = validate_existing_receipt(root, receipt_path, migration_id, contract_hash, prompt_hashes)
        return {
            "status": "already-applied",
            "migration_id": migration_id,
            "receipt_hash": receipt["receipt_hash"],
            "workspace_tree_hash": before_tree_hash,
            "dry_run": bool(args.dry_run),
        }
    if (root / evidence_root).exists():
        raise ValueError("Migration evidence directory exists without a valid receipt; refusing overwrite.")
    state, profile = validate_legacy_workspace(root, prompt_hashes)
    source_commit = resolve_source_commit(skill_root, args.source_commit)
    init_arguments, required_sections = initialization_arguments(state, profile)
    baseline, temporary = make_baseline(skill_root, root.parent, init_arguments)
    try:
        writes, deletes, required_directories = build_active_plan(root, baseline, required_sections)
    finally:
        temporary.cleanup()
    evidence_writes, receipt_relative, receipt = build_evidence_and_receipt(
        root,
        writes,
        deletes,
        evidence_root,
        migration_id,
        contract_hash,
        contract_files,
        source_commit,
        started_at,
        before_tree_hash,
    )
    writes.update(evidence_writes)
    summary = {
        "status": "planned" if args.dry_run else "complete",
        "migration_id": migration_id,
        "dry_run": bool(args.dry_run),
        "source_commit": source_commit,
        "source_contract_hash": contract_hash,
        "before_workspace_tree_hash": before_tree_hash,
        "planned_writes": len(writes),
        "planned_deletes": len(deletes),
        "receipt": receipt_relative,
        "receipt_hash": receipt["receipt_hash"],
    }
    if args.dry_run:
        if workspace_tree_hash(root) != before_tree_hash:
            raise OSError("Dry-run changed the workspace tree.")
        return summary
    apply_transaction(
        root,
        writes,
        deletes,
        required_directories,
        receipt_relative,
        lambda: validate_existing_receipt(
            root, root / receipt_relative, migration_id, contract_hash, prompt_hashes
        ),
    )
    return summary


def main() -> int:
    args = parser().parse_args()
    try:
        print(json.dumps(migrate(args), ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
