from __future__ import annotations

import argparse
import copy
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
from record_prompt_run import validate_prompt_provenance_state
from workflow_evidence import canonical_hash, parse_utc


LEGACY_ENFORCEMENT_NOTE_HASHES = {
    "919627a9a071ec469be2ce7391d7aa3076e0f2a49051a44e5336903268f5f121",
}
PROMPT_PATHS = {
    "original": "05-writer/prompts/original-ai-writing-prompts.txt",
    "canonical": "05-writer/prompts/ai-writing-prompts.txt",
    "difference": "05-writer/prompts/original-to-canonical.diff",
    "machine_enforcement_note": "05-writer/prompts/canonical-adaptation.txt",
}
MIGRATION_SOURCE_TREES = ("scripts", "references", "assets")
MIGRATION_SOURCE_MANIFEST = "references/migration-source-files.txt"
BYTE_EXACT_SOURCE_FILES = {
    "references/ai-writing-prompts.txt",
    "references/writer-prompts/canonical-adaptation.txt",
    "references/writer-prompts/original-ai-writing-prompts.txt",
    "references/writer-prompts/original-to-canonical.diff",
}

LEGACY_VISUAL_ALIASES = {
    "minimum_figures_per_question_applies_to",
    "question_figure_minimums",
    "q5_letter_visual_exception",
}
SET_LIKE_PROFILE_LISTS = {
    "forbidden_font_fragments",
    "required_machine_checks",
    "required_receipt_sections",
    "required_roles",
    "required_sections",
}
PRESERVE_IF_PRESENT_CONTRACT_FILES = {
    "01-shared/official-ambiguity-register.csv",
    "01-shared/numerical-evidence-lineage.csv",
    "03-modeler/phase-1/parameter-registry.csv",
    "03-modeler/phase-1/model-method-literature-coverage.csv",
    "03-modeler/phase-1/model-input-coverage.csv",
}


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


def source_file_contract_hash(path: Path, relative: str) -> str:
    content = path.read_bytes()
    if relative not in BYTE_EXACT_SOURCE_FILES:
        content = content.replace(b"\r\n", b"\n")
    return sha256_bytes(content)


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
    manifest_path = skill_root / MIGRATION_SOURCE_MANIFEST
    if not manifest_path.is_file():
        raise ValueError(f"Migration source manifest is missing: {MIGRATION_SOURCE_MANIFEST}")
    published = [
        line.strip()
        for line in manifest_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(published) != len(set(published)) or published != sorted(published):
        raise ValueError("Migration source manifest must be unique and sorted.")
    allowed_prefixes = tuple(f"{name}/" for name in MIGRATION_SOURCE_TREES)
    if MIGRATION_SOURCE_MANIFEST not in published or any(
        not relative.startswith(allowed_prefixes) or "\\" in relative or relative.startswith("/")
        for relative in published
    ):
        raise ValueError("Migration source manifest contains an invalid or incomplete path set.")

    git_root = subprocess.run(
        ["git", "-C", str(skill_root), "rev-parse", "--show-toplevel"],
        text=True,
        capture_output=True,
        check=False,
    )
    contract_paths = published
    if git_root.returncode == 0 and Path(git_root.stdout.strip()).resolve() == skill_root.resolve():
        tracked_result = subprocess.run(
            ["git", "-C", str(skill_root), "ls-files", "--", *MIGRATION_SOURCE_TREES],
            text=True,
            capture_output=True,
            check=False,
        )
        if tracked_result.returncode != 0:
            raise ValueError("Git could not enumerate migration source files.")
        tracked = sorted(line.strip() for line in tracked_result.stdout.splitlines() if line.strip())
        if tracked != published:
            missing = sorted(set(tracked) - set(published))
            untracked_manifest_entries = sorted(set(published) - set(tracked))
            raise ValueError(
                "Migration source manifest differs from Git tracked files: "
                f"missing={missing}, nontracked={untracked_manifest_entries}"
            )
        contract_paths = tracked

    hashes: dict[str, str] = {}
    for relative in contract_paths:
        path = skill_root / relative
        if not path.is_file():
            raise ValueError(f"Migration source contract file is missing: {relative}")
        hashes[relative] = source_file_contract_hash(path, relative)
    if not hashes:
        raise ValueError("Migration source contract contains no source files.")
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
    manifest = validate_prompt_provenance_state(root, require_approved=False)
    for key, relative in PROMPT_PATHS.items():
        if not artifact_matches(root, manifest.get(key), relative, expected_hashes[key]):
            raise ValueError(f"Migrated prompt provenance artifact is invalid: {key}")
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


def _is_sha256(value: Any) -> bool:
    text_value = str(value)
    return len(text_value) == 64 and all(character in "0123456789abcdef" for character in text_value)


def _safe_relative(value: Any) -> str:
    relative = str(value)
    path = Path(relative)
    if not relative or path.is_absolute() or ".." in path.parts or "\\" in relative:
        raise ValueError(f"Unsafe path in prior migration evidence: {relative!r}")
    return path.as_posix()


def validate_prior_migration_receipt(
    root: Path,
    receipt_path: Path,
) -> tuple[datetime, dict[str, Any] | None]:
    try:
        evidence_root = receipt_path.parent.relative_to(root).as_posix()
    except ValueError as error:
        raise ValueError("Prior migration receipt is outside the workspace.") from error
    migration_id = receipt_path.parent.name
    receipt = load_json(receipt_path)
    source_files = receipt.get("source_contract_files")
    changes = receipt.get("changes")
    if not (
        receipt.get("schema_version") == 1
        and receipt.get("migration_id") == migration_id
        and receipt.get("status") == "complete"
        and receipt.get("exit_code") == 0
        and isinstance(source_files, dict)
        and source_files
        and all(_safe_relative(path) and _is_sha256(value) for path, value in source_files.items())
        and receipt.get("source_contract_hash") == canonical_hash(source_files)
        and isinstance(changes, list)
        and receipt.get("change_set_hash")
        == sha256_bytes(
            json.dumps(changes, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        )
        and receipt.get("receipt_hash") == canonical_hash(receipt, omit=("receipt_hash",))
    ):
        raise ValueError(f"Prior migration receipt is not self-consistent: {evidence_root}")
    source_commit = str(receipt.get("source_commit", "")).lower()
    if len(source_commit) != 40 or any(character not in "0123456789abcdef" for character in source_commit):
        raise ValueError(f"Prior migration source commit is invalid: {evidence_root}")
    started_at = parse_utc(str(receipt.get("started_at", "")))
    completed_at = parse_utc(str(receipt.get("completed_at", "")))
    if completed_at < started_at:
        raise ValueError(f"Prior migration completion predates its start: {evidence_root}")

    backup = receipt.get("backup_manifest")
    expected_manifest = f"{evidence_root}/before-manifest.json"
    if not isinstance(backup, dict) or not artifact_matches(
        root, backup, expected_manifest, str(backup.get("sha256", ""))
    ):
        raise ValueError(f"Prior migration backup manifest is missing or hash-invalid: {evidence_root}")
    backup_payload = load_json(root / expected_manifest)
    entries = backup_payload.get("entries")
    if not (
        backup_payload.get("schema_version") == 1
        and backup_payload.get("migration_id") == migration_id
        and backup_payload.get("before_workspace_tree_hash") == receipt.get("before_workspace_tree_hash")
        and backup_payload.get("manifest_hash") == canonical_hash(backup_payload, omit=("manifest_hash",))
        and isinstance(entries, list)
    ):
        raise ValueError(f"Prior migration backup manifest is not self-consistent: {evidence_root}")
    parse_utc(str(backup_payload.get("captured_at", "")))
    by_path: dict[str, dict[str, Any]] = {}
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError(f"Prior migration backup entry is invalid: {evidence_root}")
        original = _safe_relative(item.get("path"))
        backup_path = _safe_relative(item.get("backup_path"))
        expected_backup = f"{evidence_root}/before/{original}"
        expected_hash = str(item.get("sha256", ""))
        if (
            original in by_path
            or backup_path != expected_backup
            or not _is_sha256(expected_hash)
            or not artifact_matches(
                root,
                {"path": backup_path, "sha256": expected_hash},
                backup_path,
                expected_hash,
            )
            or int(item.get("size_bytes", -1)) != (root / backup_path).stat().st_size
        ):
            raise ValueError(f"Prior migration backup entry is missing or hash-invalid: {backup_path}")
        by_path[original] = item

    quality_path = "00-admin/quality-profile.json"
    quality_changes = [item for item in changes if isinstance(item, dict) and item.get("path") == quality_path]
    if not quality_changes:
        return started_at, None
    if len(quality_changes) != 1 or quality_path not in by_path:
        raise ValueError(f"Prior migration quality-profile change lacks a unique backup: {evidence_root}")
    quality_change = quality_changes[0]
    quality_backup = by_path[quality_path]
    if not (
        quality_change.get("action") == "replace"
        and quality_change.get("before_sha256") == quality_backup.get("sha256")
        and _is_sha256(quality_change.get("after_sha256"))
    ):
        raise ValueError(f"Prior migration quality-profile hashes are inconsistent: {evidence_root}")
    recovered = load_json(root / str(quality_backup["backup_path"]))
    return started_at, recovered


def recover_verified_pre_migration_profile(
    root: Path,
    current_profile: dict[str, Any],
    questions: int,
) -> dict[str, Any]:
    migration_root = root / "00-admin/migrations"
    receipt_paths = sorted(migration_root.glob("*/migration-receipt.json")) if migration_root.is_dir() else []
    if not receipt_paths:
        raise ValueError("Schema-version-3 upgrade requires a verified prior migration receipt.")
    recovered: list[tuple[datetime, dict[str, Any]]] = []
    for receipt_path in receipt_paths:
        started_at, profile = validate_prior_migration_receipt(root, receipt_path)
        if profile is not None:
            recovered.append((started_at, profile))
    if not recovered:
        raise ValueError("Verified prior migrations contain no quality-profile backup to recover.")
    recovered.sort(key=lambda item: item[0])
    effective = recovered[0][1]
    for _, profile in recovered[1:]:
        effective = merged_quality_profile(effective, profile, questions)
    return merged_quality_profile(effective, current_profile, questions)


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
    schema_version = manifest.get("schema_version")
    if schema_version not in {2, 3}:
        raise ValueError("Only verified schema-version-2 or schema-version-3 prompt provenance can enter migration.")
    expected = {**prompt_hashes, "machine_enforcement_note": note_hash}
    if any(
        not artifact_matches(root, manifest.get(key), PROMPT_PATHS[key], expected[key])
        for key in PROMPT_PATHS
    ):
        raise ValueError("Legacy prompt manifest does not bind its actual immutable artifacts.")
    if schema_version == 2:
        if not (
            manifest.get("approval_status") == "approved"
            and manifest.get("approved_by_role") == "captain"
            and str(manifest.get("approved_at", "")).strip()
            and manifest.get("privacy_scan", {}).get("status") == "passed"
        ):
            raise ValueError("Legacy prompt manifest approval or privacy evidence is invalid.")
        return state, profile
    if note_hash != prompt_hashes["machine_enforcement_note"]:
        raise ValueError("Schema-version-3 migration input must bind the current machine-enforcement note.")
    current_manifest = validate_current_prompt_manifest(root, prompt_hashes)
    if not (
        current_manifest.get("approval_status") == "pending"
        and current_manifest.get("independent_review") is None
        and current_manifest.get("captain_approval") is None
    ):
        raise ValueError(
            "Schema-version-3 upgrade input must remain pending with no review or captain approval."
        )
    return state, recover_verified_pre_migration_profile(
        root, profile, int(state["question_count"])
    )


def _profile_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _stable_union(existing: list[Any], required: list[Any]) -> list[Any]:
    merged = copy.deepcopy(existing)
    for item in required:
        if item not in merged:
            merged.append(copy.deepcopy(item))
    return merged


def deep_preserving_profile_merge(
    existing: Any,
    required: Any,
    path: tuple[str, ...] = (),
) -> Any:
    """Add current requirements without discarding stricter workspace policy.

    Existing problem-specific and unknown fields are authoritative.  Current
    contract defaults only fill gaps, raise minimum thresholds, enable required
    boolean gates, and extend the few list-valued registries that are sets in
    the quality-profile contract.
    """

    if isinstance(existing, dict) and isinstance(required, dict):
        merged = copy.deepcopy(existing)
        for key, required_value in required.items():
            if key not in merged:
                merged[key] = copy.deepcopy(required_value)
            else:
                merged[key] = deep_preserving_profile_merge(
                    merged[key], required_value, (*path, key)
                )
        return merged
    key = path[-1] if path else ""
    if key == "schema_version" and _profile_number(existing) and _profile_number(required):
        return max(existing, required)
    if key.startswith("minimum_") and _profile_number(existing) and _profile_number(required):
        return max(existing, required)
    if key in SET_LIKE_PROFILE_LISTS and isinstance(existing, list) and isinstance(required, list):
        return _stable_union(existing, required)
    if isinstance(existing, bool) and isinstance(required, bool) and required:
        return True
    return copy.deepcopy(existing)


def normalize_legacy_visual_profile(profile: dict[str, Any], questions: int) -> dict[str, Any]:
    """Translate known visual aliases while preserving their full semantics.

    Canonical visual maps must contain exactly q1..qN.  A zero is accepted only
    with an explicit, nonempty official-task exemption; migration never guesses
    that a particular question is a letter deliverable.
    """

    normalized = copy.deepcopy(profile)
    visuals = normalized.get("visuals")
    if not isinstance(visuals, dict):
        raise ValueError("Legacy quality-profile visuals must be an object.")
    expected = [f"q{index}" for index in range(1, questions + 1)]
    expected_set = set(expected)
    candidates: dict[str, list[int]] = {question: [] for question in expected}
    zero_claims: set[str] = set()

    def collect_minima(value: Any, label: str) -> None:
        if value is None:
            return
        if not isinstance(value, dict):
            raise ValueError(f"Legacy {label} must be an object.")
        unexpected = set(value) - expected_set
        if unexpected:
            raise ValueError(f"Legacy {label} has unknown question keys: {sorted(unexpected)}")
        for question, minimum in value.items():
            if isinstance(minimum, bool) or not isinstance(minimum, int):
                raise ValueError(f"Legacy visual minimum must be an integer: {question}")
            if minimum == 0:
                zero_claims.add(question)
            elif minimum >= 2:
                candidates[question].append(minimum)
            else:
                raise ValueError(f"Legacy visual minimum must be zero or at least two: {question}")

    collect_minima(visuals.get("per_question_minimum"), "per_question_minimum")
    collect_minima(visuals.get("question_figure_minimums"), "question_figure_minimums")

    applies_to = visuals.get("minimum_figures_per_question_applies_to")
    if applies_to is not None:
        if not isinstance(applies_to, list) or any(not isinstance(item, str) for item in applies_to):
            raise ValueError("Legacy minimum_figures_per_question_applies_to must be a question list.")
        applied = {item.strip().lower() for item in applies_to}
        unexpected = applied - expected_set
        if unexpected:
            raise ValueError(
                "Legacy minimum_figures_per_question_applies_to has unknown questions: "
                f"{sorted(unexpected)}"
            )
        default_minimum = visuals.get("minimum_figures_per_question", 2)
        if (
            isinstance(default_minimum, bool)
            or not isinstance(default_minimum, int)
            or default_minimum < 2
        ):
            raise ValueError("Legacy minimum_figures_per_question must be an integer of at least two.")
        for question in applied:
            candidates[question].append(default_minimum)

    exemptions: dict[str, str] = {}
    exemption_contracts = visuals.get("zero_figure_exemption_contracts", {})
    if not isinstance(exemption_contracts, dict):
        raise ValueError("Legacy zero_figure_exemption_contracts must be an object.")
    exemption_contracts = copy.deepcopy(exemption_contracts)
    existing_exemptions = visuals.get("zero_figure_exemptions")
    if existing_exemptions is not None:
        if not isinstance(existing_exemptions, dict):
            raise ValueError("Legacy zero_figure_exemptions must be an object.")
        unexpected = set(existing_exemptions) - expected_set
        if unexpected:
            raise ValueError(
                f"Legacy zero_figure_exemptions has unknown question keys: {sorted(unexpected)}"
            )
        for question, reason in existing_exemptions.items():
            reason_text = str(reason).strip()
            if not reason_text:
                raise ValueError(f"Legacy zero-figure exemption reason is empty: {question}")
            exemptions[question] = reason_text

    legacy_q5_exception = visuals.get("q5_letter_visual_exception")
    if legacy_q5_exception is not None:
        if "q5" not in expected_set:
            raise ValueError("Legacy q5 letter exception is invalid when the workspace has fewer than five questions.")
        if isinstance(legacy_q5_exception, dict):
            enabled = legacy_q5_exception.get("enabled") is True
            reason = str(legacy_q5_exception.get("reason", "")).strip()
            exemption_contracts["q5"] = deep_preserving_profile_merge(
                exemption_contracts.get("q5", {}),
                legacy_q5_exception,
                ("visuals", "zero_figure_exemption_contracts", "q5"),
            )
        elif isinstance(legacy_q5_exception, str):
            enabled = True
            reason = legacy_q5_exception.strip()
        elif isinstance(legacy_q5_exception, bool):
            enabled = legacy_q5_exception
            reason = ""
        else:
            raise ValueError("Legacy q5_letter_visual_exception has an unsupported value.")
        if enabled:
            if not reason:
                raise ValueError("Enabled legacy q5 letter exception requires a nonempty reason.")
            exemptions["q5"] = reason
            zero_claims.add("q5")

    unproven_zeros = zero_claims - set(exemptions)
    if unproven_zeros:
        raise ValueError(
            "Zero visual minimum lacks an explicit official-task exemption: "
            f"{sorted(unproven_zeros)}"
        )
    canonical_minima = {
        question: 0 if question in exemptions else max([2, *candidates[question]])
        for question in expected
    }
    visuals["per_question_minimum"] = canonical_minima
    visuals["zero_figure_exemptions"] = {
        question: exemptions[question]
        for question in expected
        if canonical_minima[question] == 0
    }
    if exemption_contracts:
        visuals["zero_figure_exemption_contracts"] = exemption_contracts
    for alias in LEGACY_VISUAL_ALIASES:
        visuals.pop(alias, None)
    return normalized


def normalize_legacy_quality_profile(profile: dict[str, Any], questions: int) -> dict[str, Any]:
    normalized = normalize_legacy_visual_profile(profile, questions)
    legacy_translator = normalized.get("translator")
    if legacy_translator is not None:
        if not isinstance(legacy_translator, dict):
            raise ValueError("Legacy quality-profile translator must be an object.")
        canonical_translation = normalized.get("translation", {})
        if not isinstance(canonical_translation, dict):
            raise ValueError("Legacy quality-profile translation must be an object.")
        normalized["translation"] = deep_preserving_profile_merge(
            legacy_translator,
            canonical_translation,
            ("translation",),
        )
    return normalized


def merged_quality_profile(
    existing: dict[str, Any],
    baseline: dict[str, Any],
    questions: int,
) -> dict[str, Any]:
    normalized = normalize_legacy_quality_profile(existing, questions)
    merged = deep_preserving_profile_merge(normalized, baseline)
    return normalize_legacy_quality_profile(merged, questions)


def validate_preserved_csv(target: Path, baseline: Path, relative: str) -> None:
    if not target.is_file():
        raise ValueError(f"Existing contract path is not a regular file: {relative}")
    actual_lines = target.read_text(encoding="utf-8-sig").splitlines()
    baseline_lines = baseline.read_text(encoding="utf-8-sig").splitlines()
    if not actual_lines or not actual_lines[0].strip():
        raise ValueError(f"Existing contract CSV is empty: {relative}")
    if not baseline_lines or actual_lines[0] != baseline_lines[0]:
        raise ValueError(f"Existing contract CSV header is incompatible: {relative}")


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
        if isinstance(value, int) and not isinstance(value, bool) and value > 0
    ]
    minimum_per_question = 2
    minimum_figures = max(
        15,
        int(visuals.get("minimum_numbered_figures", 0) or 0),
        sum(positive_question_minima),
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
        "--paper-min-pages", str(max(20, int(paper.get("minimum_counted_pages", 20) or 20))),
        "--paper-max-pages", str(max(1, int(paper.get("maximum_counted_pages", 25) or 25))),
        "--minimum-body-font-pt", str(max(0.1, float(paper.get("minimum_body_font_pt", 12) or 12))),
        "--minimum-table-font-pt", str(max(0.1, float(paper.get("minimum_table_font_pt", paper.get("minimum_body_font_pt", 12)) or 12))),
        "--minimum-caption-font-pt", str(max(0.1, float(paper.get("minimum_caption_font_pt", paper.get("minimum_body_font_pt", 12)) or 12))),
        "--min-literature", str(max(20, minimum_literature)),
        "--min-primary-literature", str(max(14, minimum_primary)),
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
    legacy_profile: dict[str, Any],
) -> tuple[dict[str, bytes], set[str], set[str]]:
    writes: dict[str, bytes] = {}
    required_directories: set[str] = set()
    question_count = int(load_json(root / "00-admin/project-state.json")["question_count"])
    current_profile = merged_quality_profile(
        legacy_profile,
        load_json(baseline / "00-admin/quality-profile.json"),
        question_count,
    )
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
        if relative in PRESERVE_IF_PRESENT_CONTRACT_FILES and target.exists():
            validate_preserved_csv(target, source, relative)
            continue
        if not target.exists() or controlled_path(relative):
            content = (
                json_bytes(current_profile)
                if relative == "00-admin/quality-profile.json"
                else source.read_bytes()
            )
            if not target.is_file() or target.read_bytes() != content:
                writes[relative] = content
    for index in range(1, question_count + 1):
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
    normalized_profile = normalize_legacy_quality_profile(profile, int(state["question_count"]))
    source_commit = resolve_source_commit(skill_root, args.source_commit)
    init_arguments, required_sections = initialization_arguments(state, normalized_profile)
    baseline, temporary = make_baseline(skill_root, root.parent, init_arguments)
    try:
        writes, deletes, required_directories = build_active_plan(
            root, baseline, required_sections, normalized_profile
        )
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
