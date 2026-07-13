from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

from record_prompt_run import verify_prompt_receipt
from verify_translation_fidelity import verify_workspace as verify_translation_workspace
from workflow_evidence import canonical_hash, parse_utc, require_registered_agent


VERIFICATION_EVENT_KINDS = {
    "official-page", "official-document", "publisher-page", "doi-metadata",
    "bibliographic-database", "dataset-download", "raw-snapshot",
}
EVENT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SOURCE_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
REQUIRED_TOOLCHAIN_SCRIPTS = {
    "audit_quality_contracts.py",
    "migrate_workspace.py",
    "measure_section_span.py",
    "workflow.py",
    "record_prompt_run.py",
    "record_translation_run.py",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path, default=None):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            return []
        if isinstance(payload, dict):
            rows.append(payload)
    return rows


def load_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return [dict(row) for row in csv.DictReader(handle) if any((value or "").strip() for value in row.values())]
    except (OSError, csv.Error):
        return []


def check(name: str, passed: bool, detail: str) -> dict:
    return {"name": name, "passed": bool(passed), "detail": detail}


def path_and_hash_valid(root: Path, item: dict | None) -> bool:
    if not isinstance(item, dict):
        return False
    relative = str(item.get("path", "")).strip()
    expected = str(item.get("sha256", "")).strip().lower()
    if not relative or not re.fullmatch(r"[0-9a-f]{64}", expected):
        return False
    path = (root / relative).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return path.is_file() and sha256(path) == expected


def bibliography_and_citations(root: Path, state: dict, project_name: str | None = None) -> tuple[set[str], set[str]]:
    project_name = project_name or ("english-project" if state.get("language_mode") == "english" else "chinese-project")
    project = root / "05-writer" / project_name
    bib_text = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in project.glob("*.bib"))
    tex_text = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in project.glob("*.tex"))
    bibliography = set(re.findall(r"(?mi)^\s*@\w+\s*\{\s*([^,\s]+)", bib_text))
    citations: set[str] = set()
    for group in re.findall(r"\\cite\w*\s*\{([^}]+)\}", tex_text):
        citations.update(key.strip() for key in group.split(",") if key.strip())
    return bibliography, citations


def bibliography_keys(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    text = path.read_text(encoding="utf-8", errors="replace")
    return set(re.findall(r"(?mi)^\s*@\w+\s*\{\s*([^,\s]+)", text))


def verification_event_valid(root: Path, row: dict) -> bool:
    required_text = (
        "event_id", "event_kind", "recorded_at", "source_key", "platform",
        "final_url", "status_or_identifier", "title", "event_hash",
    )
    if any(not str(row.get(key, "")).strip() for key in required_text):
        return False
    if not EVENT_ID_RE.fullmatch(str(row.get("event_id", ""))):
        return False
    if not SOURCE_KEY_RE.fullmatch(str(row.get("source_key", ""))):
        return False
    if row.get("schema_version") != 1 or row.get("event_kind") not in VERIFICATION_EVENT_KINDS:
        return False
    if not str(row.get("final_url", "")).startswith("https://"):
        return False
    try:
        recorded = parse_utc(str(row["recorded_at"]))
    except (ValueError, KeyError):
        return False
    if recorded > datetime.now(timezone.utc) + timedelta(minutes=5):
        return False
    if row.get("event_hash") != canonical_hash(row, omit=("event_hash",)):
        return False
    if not isinstance(row.get("numeric_critical"), bool):
        return False
    snapshot = row.get("raw_snapshot")
    if snapshot is not None and not path_and_hash_valid(root, snapshot):
        return False
    if row["numeric_critical"]:
        if (
            not path_and_hash_valid(root, snapshot)
            or not str(row.get("license_or_terms", "")).strip()
            or not str(row.get("acquired_at", "")).strip()
        ):
            return False
        try:
            acquired = parse_utc(str(row["acquired_at"]))
        except ValueError:
            return False
        if acquired > recorded + timedelta(minutes=5):
            return False
    return True


def active_verification_events(root: Path) -> tuple[dict[str, dict], list[str], int]:
    rows = load_jsonl(root / "01-shared" / "literature" / "verification-events.jsonl")
    ids = [str(row.get("event_id", "")).strip() for row in rows]
    invalid = [event_id or "<missing-id>" for event_id, row in zip(ids, rows) if not verification_event_valid(root, row)]
    if len(set(ids)) != len(ids) or any(not event_id for event_id in ids):
        invalid.append("duplicate-or-missing-event-id")
    valid_by_id = {
        str(row["event_id"]): row
        for row in rows
        if verification_event_valid(root, row) and ids.count(str(row.get("event_id", ""))) == 1
    }
    corrections = load_jsonl(root / "01-shared" / "literature" / "verification-corrections.jsonl")
    superseded: set[str] = set()
    valid_corrections = 0
    correction_ids: set[str] = set()
    for row in corrections:
        correction_id = str(row.get("correction_id", "")).strip()
        old = str(row.get("superseded_event_id", "")).strip()
        replacement = str(row.get("replacement_event_id", "")).strip()
        valid = (
            row.get("schema_version") == 1
            and correction_id
            and bool(EVENT_ID_RE.fullmatch(correction_id))
            and correction_id not in correction_ids
            and row.get("status") == "superseded"
            and old in valid_by_id
            and replacement in valid_by_id
            and bool(EVENT_ID_RE.fullmatch(old))
            and bool(EVENT_ID_RE.fullmatch(replacement))
            and old != replacement
            and valid_by_id[old].get("source_key") == valid_by_id[replacement].get("source_key")
            and bool(str(row.get("reason", "")).strip())
            and row.get("correction_hash") == canonical_hash(row, omit=("correction_hash",))
        )
        try:
            correction_time = parse_utc(str(row.get("recorded_at", "")))
            valid = valid and correction_time <= datetime.now(timezone.utc) + timedelta(minutes=5)
        except ValueError:
            valid = False
        if valid:
            correction_ids.add(correction_id)
            superseded.add(old)
            valid_corrections += 1
        else:
            invalid.append(f"invalid-correction:{correction_id or '<missing-id>'}")
    return {key: value for key, value in valid_by_id.items() if key not in superseded}, invalid, valid_corrections


def ambiguity_register_valid(root: Path) -> tuple[bool, list[str]]:
    rows = load_csv(root / "01-shared" / "official-ambiguity-register.csv")
    if not rows:
        return False, ["<register-empty; record each conflict or a reviewed-no-conflict attestation>"]
    unresolved: list[str] = []
    seen: set[str] = set()
    for row in rows:
        ambiguity_id = row.get("ambiguity_id", "").strip()
        if not ambiguity_id or ambiguity_id in seen:
            unresolved.append(ambiguity_id or "<missing-id>")
            continue
        seen.add(ambiguity_id)
        if row.get("status", "").strip().lower() == "reviewed-no-conflict":
            if not (
                row.get("impact", "").strip().lower() in {"none", "not-applicable"}
                and row.get("resolved_by", "").strip()
                and row.get("resolved_at", "").strip()
                and row.get("notes", "").strip()
            ):
                unresolved.append(ambiguity_id)
            continue
        high_impact = row.get("impact", "").strip().lower() in {"high", "critical", "blocker"}
        if high_impact:
            resolved = row.get("status", "").strip().lower() == "resolved"
            mode = row.get("resolution_mode", "").strip().lower()
            evidence = row.get("evidence_or_scenario_ids", "").strip()
            metadata = row.get("resolved_by", "").strip() and row.get("resolved_at", "").strip()
            if not (
                resolved
                and mode in {"multi-scenario", "evidence-based"}
                and evidence
                and metadata
                and row.get("official_statement_a", "").strip()
                and row.get("official_statement_b", "").strip()
                and row.get("affected_questions", "").strip()
            ):
                unresolved.append(ambiguity_id)
    return not unresolved, unresolved


def assumption_ids(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    result = set()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and re.fullmatch(r"[A-Za-z]+\d+[A-Za-z0-9._-]*", cells[0]):
            result.add(cells[0])
    return result


def valid_parameter_registry(rows: list[dict]) -> tuple[dict[str, dict], list[str]]:
    by_id: dict[str, dict] = {}
    config_keys: set[str] = set()
    invalid: list[str] = []
    for row in rows:
        parameter_id = row.get("parameter_id", "").strip()
        config_key = row.get("config_key", "").strip()
        if not parameter_id or parameter_id in by_id or not config_key or config_key in config_keys:
            invalid.append(parameter_id or "<missing-id>")
            continue
        try:
            central = float(row.get("central", ""))
            low = float(row.get("low", ""))
            high = float(row.get("high", ""))
        except (TypeError, ValueError):
            invalid.append(parameter_id)
            continue
        if not (
            low <= central <= high
            and row.get("name", "").strip()
            and row.get("unit", "").strip()
            and row.get("status", "").strip().lower()
            in {"active", "active-high-impact", "locked", "source-locked", "accepted"}
        ):
            invalid.append(parameter_id)
            continue
        by_id[parameter_id] = row
        config_keys.add(config_key)
    return by_id, invalid


def model_evidence_coverage(
    root: Path,
    questions: int,
    selected_keys: set[str],
    active_events: dict[str, dict],
) -> dict[str, tuple[bool, str]]:
    method_rows = load_csv(root / "03-modeler" / "phase-1" / "model-method-literature-coverage.csv")
    method_ids = [row.get("method_id", "").strip() for row in method_rows if row.get("method_id", "").strip()]
    method_by_id = {row.get("method_id", "").strip(): row for row in method_rows if row.get("method_id", "").strip()}
    input_rows = load_csv(root / "03-modeler" / "phase-1" / "model-input-coverage.csv")
    input_keys = [
        (row.get("question", "").strip().lower(), row.get("input_id", "").strip())
        for row in input_rows if row.get("question", "").strip() and row.get("input_id", "").strip()
    ]
    input_by_key = {
        (row.get("question", "").strip().lower(), row.get("input_id", "").strip()): row
        for row in input_rows
        if row.get("question", "").strip() and row.get("input_id", "").strip()
    }
    parameter_rows = load_csv(root / "03-modeler" / "phase-1" / "parameter-registry.csv")
    parameters, invalid_parameters = valid_parameter_registry(parameter_rows)
    parameter_ids = set(parameters)
    assumptions = assumption_ids(root / "01-shared" / "assumption-register.md")
    missing_methods: list[str] = []
    invalid_method_rows: list[str] = []
    missing_inputs: list[str] = []
    invalid_input_rows: list[str] = []
    if len(method_ids) != len(set(method_ids)):
        invalid_method_rows.append("<duplicate-method-id>")
    if len(input_keys) != len(set(input_keys)):
        invalid_input_rows.append("<duplicate-question-input-id>")
    invalid_input_rows.extend(f"invalid-parameter:{item}" for item in invalid_parameters)
    for index in range(1, questions + 1):
        question = f"q{index}"
        contract = load_json(root / "03-modeler" / "questions" / question / f"{question}-depth-contract.json", {})
        methods = contract.get("core_methods", []) if isinstance(contract, dict) else []
        inputs = contract.get("critical_inputs", []) if isinstance(contract, dict) else []
        if not isinstance(methods, list) or not methods:
            missing_methods.append(f"{question}:<no-core-methods>")
        for item in methods if isinstance(methods, list) else []:
            method_id = str(item.get("method_id", "")).strip() if isinstance(item, dict) else ""
            method_name = str(item.get("name", "")).strip() if isinstance(item, dict) else ""
            row = method_by_id.get(method_id)
            if not method_id or not method_name or row is None:
                missing_methods.append(f"{question}:{method_id or '<missing-id>'}")
                continue
            event_id = row.get("verification_event_id", "").strip()
            if not (
                row.get("question", "").strip().lower() == question
                and row.get("core_method", "").strip().lower() == "yes"
                and row.get("direct_support", "").strip().lower() == "yes"
                and row.get("status", "").strip().lower() in {"accepted", "verified"}
                and row.get("source_key", "").strip() in selected_keys
                and event_id in active_events
                and active_events[event_id].get("source_key") == row.get("source_key", "").strip()
            ):
                invalid_method_rows.append(method_id)
        kinds: set[str] = set()
        if not isinstance(inputs, list) or not inputs:
            missing_inputs.append(f"{question}:<no-critical-inputs>")
        for item in inputs if isinstance(inputs, list) else []:
            input_id = str(item.get("input_id", "")).strip() if isinstance(item, dict) else ""
            input_kind = str(item.get("kind", "")).strip().lower() if isinstance(item, dict) else ""
            description = str(item.get("description", "")).strip() if isinstance(item, dict) else ""
            kinds.add(input_kind)
            row = input_by_key.get((question, input_id))
            if not input_id or input_kind not in {"state", "constraint", "objective"} or not description or row is None:
                missing_inputs.append(f"{question}:{input_id or '<missing-id>'}")
                continue
            coverage_kind = row.get("coverage_kind", "").strip().lower()
            parameter_id = row.get("parameter_id", "").strip()
            assumption_id = row.get("assumption_id", "").strip()
            valid_target = (
                coverage_kind == "parameter" and parameter_id in parameter_ids and not assumption_id
            ) or (
                coverage_kind == "assumption" and assumption_id in assumptions and not parameter_id
            )
            if not (
                row.get("input_kind", "").strip().lower() == input_kind
                and row.get("status", "").strip().lower() in {"accepted", "verified"}
                and valid_target
            ):
                invalid_input_rows.append(f"{question}:{input_id}")
        if not {"state", "constraint", "objective"}.issubset(kinds):
            missing_inputs.append(f"{question}:missing-kinds-{sorted({'state', 'constraint', 'objective'} - kinds)}")
    return {
        "methods": (
            not missing_methods and not invalid_method_rows,
            f"missing={missing_methods}, invalid={invalid_method_rows}",
        ),
        "inputs": (
            not missing_inputs and not invalid_input_rows,
            f"missing={missing_inputs}, invalid={invalid_input_rows}, parameters={len(parameter_ids)}, assumptions={len(assumptions)}",
        ),
    }


def numerical_lineage_valid(
    root: Path, active_events: dict[str, dict]
) -> tuple[bool, str]:
    parameter_rows = load_csv(root / "03-modeler" / "phase-1" / "parameter-registry.csv")
    parameters, invalid_parameters = valid_parameter_registry(parameter_rows)
    critical_parameters = {
        key: row for key, row in parameters.items()
        if row.get("numeric_critical", "").strip().lower() in {"yes", "true", "1"}
    }
    rows = load_csv(root / "01-shared" / "numerical-evidence-lineage.csv")
    valid_ids: set[str] = set()
    invalid: list[str] = []
    seen: set[str] = set()
    for row in rows:
        lineage_id = row.get("lineage_id", "").strip()
        parameter_id = row.get("parameter_id", "").strip()
        critical = row.get("criticality", "").strip().lower() in {"critical", "high", "key"}
        if not lineage_id or lineage_id in seen:
            invalid.append(lineage_id or "<missing-id>")
            continue
        seen.add(lineage_id)
        if not critical:
            continue
        event_id = row.get("verification_event_id", "").strip()
        event = active_events.get(event_id)
        chain_valid = (
            row.get("status", "").strip().lower() == "verified"
            and parameter_id in parameters
            and bool(row.get("activity_factor", "").strip())
            and bool(row.get("license_or_terms", "").strip())
            and bool(row.get("acquired_at", "").strip())
            and path_and_hash_valid(root, {"path": row.get("raw_snapshot", ""), "sha256": row.get("raw_sha256", "")})
            and path_and_hash_valid(root, {"path": row.get("processing_script", ""), "sha256": row.get("processing_script_sha256", "")})
            and path_and_hash_valid(root, {"path": row.get("derived_table", ""), "sha256": row.get("derived_table_sha256", "")})
            and isinstance(event, dict)
            and event.get("numeric_critical") is True
            and isinstance(event.get("raw_snapshot"), dict)
            and event["raw_snapshot"].get("path") == row.get("raw_snapshot", "").strip()
            and event["raw_snapshot"].get("sha256") == row.get("raw_sha256", "").strip()
        )
        if chain_valid:
            valid_ids.add(lineage_id)
        else:
            invalid.append(lineage_id)
    missing = [
        parameter_id
        for parameter_id, row in critical_parameters.items()
        if not row.get("lineage_id", "").strip() or row.get("lineage_id", "").strip() not in valid_ids
    ]
    invalid.extend(f"invalid-parameter:{item}" for item in invalid_parameters)
    return not invalid and not missing and bool(valid_ids), f"valid={len(valid_ids)}, invalid={invalid}, missing_critical_parameters={missing}"


def bibliography_compile_valid(root: Path) -> tuple[bool, str]:
    payload = load_json(root / "02-captain" / "reviews" / "bibliography-template-compile.json", {})
    if not isinstance(payload, dict) or payload.get("status") != "pass" or int(payload.get("exit_code", 1)) != 0:
        return False, "compile receipt missing, invalid, or nonzero"
    artifacts_valid = all(
        path_and_hash_valid(root, payload.get(key))
        for key in ("entrypoint", "source_bib", "log", "output_pdf")
    )
    warnings = payload.get("warnings", [])
    if not isinstance(warnings, list):
        return False, "warnings must be a list"
    warnings_valid = all(
        isinstance(item, dict)
        and str(item.get("warning_id", "")).strip()
        and str(item.get("text", "")).strip()
        and item.get("explained") is True
        and str(item.get("explanation", "")).strip()
        and str(item.get("accepted_by_agent_id", "")).strip()
        for item in warnings
    )
    log_item = payload.get("log", {})
    log_path = root / str(log_item.get("path", ""))
    log_lines = []
    if log_path.is_file():
        log_lines = [
            line.strip() for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines()
            if re.search(r"warning|undefined citations?|citation.*undefined|empty.*bibliography", line, re.IGNORECASE)
        ]
    captured = [str(item.get("text", "")).strip() for item in warnings if isinstance(item, dict)]
    uncaptured = [line for line in log_lines if not any(line in text or text in line for text in captured)]
    try:
        recorded = parse_utc(str(payload.get("recorded_at", "")))
        time_valid = recorded <= datetime.now(timezone.utc) + timedelta(minutes=5)
    except ValueError:
        time_valid = False
    passed = (
        artifacts_valid
        and warnings_valid
        and not uncaptured
        and time_valid
        and bool(str(payload.get("command", "")).strip())
    )
    return passed, f"warnings={len(warnings)}, uncaptured={uncaptured}, artifacts_valid={artifacts_valid}"


def toolchain_snapshot_valid(root: Path) -> tuple[bool, str, dict]:
    manifest_path = root / "09-reproducibility" / "toolchain-manifest.json"
    manifest = load_json(manifest_path, {})
    if not isinstance(manifest, dict):
        return False, "manifest missing", {}
    entries = manifest.get("entries", [])
    if not isinstance(entries, list):
        return False, "manifest entries invalid", manifest
    names = [str(item.get("name", "")) for item in entries if isinstance(item, dict)]
    valid = (
        manifest.get("schema_version") == 1
        and manifest.get("manifest_hash") == canonical_hash(manifest, omit=("manifest_hash",))
        and len(names) == len(set(names))
        and REQUIRED_TOOLCHAIN_SCRIPTS.issubset(names)
        and all(
            isinstance(item, dict)
            and item.get("source_repo_path") == f"scripts/{item.get('name')}"
            and path_and_hash_valid(root, item.get("snapshot"))
            for item in entries
        )
    )
    return valid, f"entries={len(entries)}, missing={sorted(REQUIRED_TOOLCHAIN_SCRIPTS - set(names))}", manifest


def toolchain_execution_valid(root: Path, stage: str, manifest: dict) -> tuple[bool, str]:
    receipt = load_json(root / "00-admin" / "quality-audits" / f"{stage}-execution.json", {})
    entry = next(
        (item for item in manifest.get("entries", []) if item.get("name") == "audit_quality_contracts.py"),
        None,
    ) if isinstance(manifest, dict) else None
    command_value = receipt.get("command") if isinstance(receipt, dict) else None
    command_valid = (
        isinstance(command_value, str) and bool(command_value.strip())
    ) or (
        isinstance(command_value, list)
        and bool(command_value)
        and all(isinstance(item, str) and item.strip() for item in command_value)
    )
    valid = (
        isinstance(receipt, dict)
        and receipt.get("schema_version") == 1
        and receipt.get("stage") == stage
        and receipt.get("entrypoint") == (entry or {}).get("snapshot")
        and receipt.get("toolchain_manifest_sha256") == (
            sha256(root / "09-reproducibility" / "toolchain-manifest.json")
            if (root / "09-reproducibility" / "toolchain-manifest.json").is_file() else ""
        )
        and receipt.get("project_state_sha256") == (
            sha256(root / "00-admin" / "project-state.json")
            if (root / "00-admin" / "project-state.json").is_file() else ""
        )
        and receipt.get("exit_code") == 0
        and command_valid
        and receipt.get("receipt_hash") == canonical_hash(receipt, omit=("receipt_hash",))
    )
    try:
        completed = parse_utc(str(receipt.get("completed_at", "")))
        valid = valid and completed <= datetime.now(timezone.utc) + timedelta(minutes=5)
    except ValueError:
        valid = False
    return valid, f"receipt={bool(receipt)}, entrypoint={(entry or {}).get('snapshot') if entry else None}"


def valid_prompt_receipts(root: Path) -> dict[str, dict]:
    receipts: dict[str, dict] = {}
    for path in sorted((root / "05-writer" / "prompt-runs").glob("*.json")):
        payload = load_json(path)
        verified = verify_prompt_receipt(root, payload)
        if verified is None:
            continue
        section = str(verified.get("section", "")).strip()
        if section:
            receipts[section] = verified
    return receipts


def valid_review_round(root: Path, row: dict) -> bool:
    author = str(row.get("author_agent_id", "")).strip()
    reviewer = str(row.get("reviewer_agent_id", "")).strip()
    if not author or not reviewer or author == reviewer:
        return False
    for key in ("artifact_snapshot", "review", "response", "verification"):
        if not path_and_hash_valid(root, row.get(key)):
            return False
    return str(row.get("status", "")).lower() == "verified"


def valid_agent_run(root: Path, row: dict) -> bool:
    if str(row.get("status", "")).lower() != "complete":
        return False
    if not str(row.get("agent_id", "")).strip() or not str(row.get("role", "")).strip():
        return False
    inputs = row.get("inputs", [])
    outputs = row.get("outputs", [])
    try:
        require_registered_agent(
            root,
            str(row.get("agent_id", "")).strip(),
            str(row.get("role", "")).strip(),
        )
        started = parse_utc(str(row.get("started_at", "")))
        completed = parse_utc(str(row.get("completed_at", "")))
    except ValueError:
        return False
    if started > completed or completed > datetime.now(timezone.utc) + timedelta(minutes=5):
        return False
    return bool(outputs) and all(path_and_hash_valid(root, item) for item in [*inputs, *outputs])


def active_agent_runs(root: Path, rows: list[dict]) -> tuple[list[dict], list[dict]]:
    valid_by_id = {
        str(row.get("run_id")): row
        for row in rows
        if str(row.get("run_id", "")).strip() and valid_agent_run(root, row)
    }
    corrections = load_jsonl(root / "02-captain" / "collaboration" / "evidence-corrections.jsonl")
    valid_corrections: list[dict] = []
    superseded: set[str] = set()
    for row in corrections:
        bad = str(row.get("bad_run_id", "")).strip()
        replacement = str(row.get("replacement_run_id", "")).strip()
        if (
            row.get("status") == "superseded"
            and bad
            and replacement
            and bad != replacement
            and replacement in valid_by_id
            and str(row.get("reason", "")).strip()
        ):
            superseded.add(bad)
            valid_corrections.append(row)
    return [row for run_id, row in valid_by_id.items() if run_id not in superseded], valid_corrections


def valid_handoff(root: Path, row: dict) -> bool:
    sender = str(row.get("sender_agent_id", "")).strip()
    receiver = str(row.get("receiver_agent_id", "")).strip()
    artifacts = row.get("artifacts", [])
    return (
        bool(sender)
        and bool(receiver)
        and sender != receiver
        and bool(str(row.get("acceptance_condition", "")).strip())
        and str(row.get("status", "")).lower() == "accepted"
        and bool(artifacts)
        and all(path_and_hash_valid(root, item) for item in artifacts)
    )


def depth_contract_valid(path: Path, minimums: dict) -> bool:
    payload = load_json(path)
    if not isinstance(payload, dict):
        return False
    list_requirements = {
        "core_methods": 1,
        "mechanism_layers": minimums["minimum_mechanism_layers"],
        "core_equations_or_operators": minimums["minimum_core_equations"],
        "state_or_decision_variables": minimums["minimum_state_or_decision_variables"],
        "validation_tests": minimums["minimum_validation_tests"],
        "uncertainty_sources": minimums["minimum_uncertainty_sources"],
        "critical_inputs": 3,
    }
    if any(len(payload.get(key, [])) < minimum for key, minimum in list_requirements.items()):
        return False
    scalar_requirements = (
        "official_task",
        "system_boundary",
        "time_resolution",
        "cross_question_inputs",
        "cross_question_outputs",
        "binding_constraints",
        "baseline_or_bound",
        "decision_insight",
    )
    return all(payload.get(key) for key in scalar_requirements)


def phase0_contract_checks(profile: dict, questions: int) -> list[dict]:
    paper = profile.get("paper", {})
    minimum = int(paper.get("minimum_counted_pages", 0) or 0)
    maximum = int(paper.get("maximum_counted_pages", 0) or 0)
    writer_sections = set(profile.get("writer", {}).get("required_sections", []))
    visual = profile.get("visuals", {})
    per_question = visual.get("per_question_minimum", {})
    exemptions = visual.get("zero_figure_exemptions", {})
    expected_questions = {f"q{i}" for i in range(1, questions + 1)}
    map_valid = isinstance(per_question, dict) and set(per_question) == expected_questions
    values_valid = map_valid and all(
        isinstance(per_question[key], int)
        and (per_question[key] == 0 or per_question[key] >= 2)
        for key in expected_questions
    )
    zeros = {key for key in expected_questions if values_valid and per_question[key] == 0}
    zeros_valid = (
        values_valid
        and isinstance(exemptions, dict)
        and set(exemptions) == zeros
        and all(str(exemptions.get(key, "")).strip() for key in zeros)
    )
    forbidden_aliases = {
        "minimum_figures_per_question_applies_to",
        "question_figure_minimums",
        "q5_letter_visual_exception",
    }
    schema_clean = not (forbidden_aliases & set(visual))
    global_visuals = (
        int(visual.get("minimum_numbered_figures", 0) or 0) >= 15
        and int(visual.get("minimum_numbered_tables", 0) or 0) >= 9
        and int(visual.get("minimum_figure_types", 0) or 0) >= 6
    )
    try:
        typography = {
            "body": float(paper.get("minimum_body_font_pt", 0) or 0),
            "table": float(paper.get("minimum_table_font_pt", 0) or 0),
            "caption": float(paper.get("minimum_caption_font_pt", 0) or 0),
        }
        typography_valid = min(typography.values()) > 0
    except (TypeError, ValueError):
        typography = {"body": 0.0, "table": 0.0, "caption": 0.0}
        typography_valid = False
    return [
        check("counted-page target registered", minimum >= 20 and maximum >= minimum, f"target={minimum}--{maximum}"),
        check("minimum paper typography registered", typography_valid, f"minimum_font_pt={typography}"),
        check("quality profile question count agrees", len(writer_sections) >= questions + 5, "writer section receipts cover assumptions-architecture, all questions, and synthesis"),
        check("assumptions and architecture writer section registered", "assumptions-architecture" in writer_sections, "section=assumptions-architecture"),
        check("visual quality-profile schema canonical", schema_clean, f"forbidden_aliases_present={sorted(forbidden_aliases & set(visual))}"),
        check("per-question visual minimum registered", values_valid and zeros_valid, f"minimums={per_question}, zero_exemptions={exemptions}"),
        check("global visual targets not weakened", global_visuals, f"figures={visual.get('minimum_numbered_figures')}, tables={visual.get('minimum_numbered_tables')}, types={visual.get('minimum_figure_types')}"),
    ]


def stage_checks(
    root: Path, state: dict, stage: str, *, require_execution_receipt: bool = True
) -> list[dict]:
    profile = load_json(root / "00-admin" / "quality-profile.json")
    if not isinstance(profile, dict):
        return [check("quality profile valid", False, "00-admin/quality-profile.json is missing or invalid")]
    questions = int(state.get("question_count", 0))
    results: list[dict] = phase0_contract_checks(profile, questions)
    toolchain_valid, toolchain_detail, toolchain_manifest = toolchain_snapshot_valid(root)
    results.append(check("workspace-local immutable toolchain snapshot valid", toolchain_valid, toolchain_detail))

    if stage == "phase-0":
        return results

    if require_execution_receipt:
        execution_valid, execution_detail = toolchain_execution_valid(root, stage, toolchain_manifest)
        results.append(check("quality audit execution bound to workspace toolchain", execution_valid, execution_detail))

    literature = profile["literature"]
    query_rows = load_csv(root / "01-shared" / "literature" / "literature-query-log.csv")
    coverage_rows = load_csv(root / "01-shared" / "literature" / "literature-coverage-matrix.csv")
    selected = [row for row in query_rows if row.get("selection_status", "").strip().lower() == "selected"]
    selected_by_key = {
        row.get("source_key", "").strip(): row
        for row in selected
        if row.get("source_key", "").strip()
    }
    primary = [
        row
        for row in selected_by_key.values()
        if row.get("source_tier", "").strip().upper() in {"T1", "T2"}
        and row.get("source_type", "").strip().lower() in {"official", "peer-reviewed", "standard", "government", "technical-report"}
    ]
    shared_bib = bibliography_keys(root / "01-shared" / "literature" / "refs.bib")
    selected_keys = set(selected_by_key)
    active_events, invalid_events, valid_event_corrections = active_verification_events(root)
    active_source_keys = {str(row.get("source_key", "")).strip() for row in active_events.values()}
    verified_modules = {
        row.get("module_id", "").strip()
        for row in coverage_rows
        if row.get("verified", "").strip().lower() == "yes"
        and row.get("status", "").strip().lower() == "selected"
        and row.get("source_key", "").strip() in selected_keys
        and row.get("source_key", "").strip() in active_source_keys
        and row.get("module_id", "").strip()
    }
    invalid_coverage_rows = [
        index
        for index, row in enumerate(coverage_rows, start=2)
        if row.get("verified", "").strip().lower() == "yes"
        and row.get("status", "").strip().lower() == "selected"
        and (
            row.get("source_key", "").strip() not in selected_keys
            or row.get("source_key", "").strip() not in active_source_keys
        )
    ]
    invalid_selected_events = []
    numeric_snapshot_failures = []
    for source_key, row in selected_by_key.items():
        event_id = row.get("verification_event_id", "").strip()
        event = active_events.get(event_id)
        if not isinstance(event, dict) or event.get("source_key") != source_key:
            invalid_selected_events.append(source_key)
            continue
        numeric = row.get("numeric_critical", "").strip().lower() in {"yes", "true", "1"}
        if numeric and not (
            event.get("numeric_critical") is True
            and path_and_hash_valid(root, event.get("raw_snapshot"))
            and str(event.get("license_or_terms", "")).strip()
            and str(event.get("acquired_at", "")).strip()
        ):
            numeric_snapshot_failures.append(source_key)
    ambiguity_valid, unresolved_ambiguities = ambiguity_register_valid(root)
    model_coverage = model_evidence_coverage(root, questions, selected_keys, active_events)
    lineage_valid, lineage_detail = numerical_lineage_valid(root, active_events)
    results.extend(
        [
            check("literature search queries recorded", len(query_rows) >= int(literature["minimum_query_log_rows"]), f"rows={len(query_rows)}"),
            check("verified selected sources reach target", len(selected_by_key) >= int(literature["minimum_bibliography_entries"]), f"unique_selected={len(selected_by_key)}"),
            check("primary or authoritative sources reach target", len(primary) >= int(literature["minimum_primary_sources"]), f"primary={len(primary)}"),
            check("literature modules covered", len(verified_modules) >= int(literature["minimum_coverage_modules"]) and not invalid_coverage_rows, f"verified_modules={len(verified_modules)}, invalid_rows={invalid_coverage_rows}"),
            check("shared BibTeX reaches source target", len(shared_bib) >= int(literature["minimum_bibliography_entries"]), f"bib_entries={len(shared_bib)}"),
            check("selected sources resolve to shared BibTeX", selected_keys.issubset(shared_bib) and len(selected_keys) == len(selected_by_key), f"unresolved={sorted(selected_keys - shared_bib)}, selected_keys={len(selected_keys)}"),
            check("append-only literature verification events valid", not invalid_events and bool(active_events), f"active={len(active_events)}, corrections={valid_event_corrections}, invalid={invalid_events}"),
            check("every selected source binds an active verification event", not invalid_selected_events and len(selected_keys) == len(selected), f"invalid={invalid_selected_events}, duplicate_selected_rows={len(selected) - len(selected_keys)}"),
            check("numeric-critical selected sources bind raw snapshots", not numeric_snapshot_failures, f"invalid={numeric_snapshot_failures}"),
            check("high-impact official ambiguities resolved", ambiguity_valid, f"unresolved={unresolved_ambiguities}"),
            check("core model methods have direct literature support", model_coverage["methods"][0], model_coverage["methods"][1]),
            check("critical model inputs bind parameters or assumptions", model_coverage["inputs"][0], model_coverage["inputs"][1]),
            check("numeric evidence lineage is complete", lineage_valid, lineage_detail),
        ]
    )

    collaboration = profile["collaboration"]
    roster = load_json(root / "02-captain" / "collaboration" / "agent-roster.json", {})
    agents = roster.get("agents", []) if isinstance(roster, dict) else []
    distinct_agents = {str(item.get("agent_id", "")).strip() for item in agents if str(item.get("agent_id", "")).strip()}
    roles = {role for item in agents for role in item.get("roles", [])}
    required_roles = set(collaboration["required_roles"])
    agent_runs = load_jsonl(root / "02-captain" / "collaboration" / "agent-runs.jsonl")
    valid_runs, valid_corrections = active_agent_runs(root, agent_runs)
    handoffs = load_jsonl(root / "02-captain" / "collaboration" / "handoffs.jsonl")
    valid_handoffs = [row for row in handoffs if valid_handoff(root, row)]
    results.extend(
        [
            check("distinct agents registered", len(distinct_agents) >= int(collaboration["minimum_distinct_agents"]), f"agents={len(distinct_agents)}"),
            check("required collaboration roles registered", required_roles.issubset(roles), f"missing={sorted(required_roles - roles)}"),
            check("hashed agent runs recorded", len(valid_runs) >= int(collaboration["minimum_completed_agent_runs"]), f"active_valid_runs={len(valid_runs)}, valid_corrections={len(valid_corrections)}"),
            check("hashed role handoffs accepted", len(valid_handoffs) >= int(collaboration["minimum_handoffs"]), f"valid_handoffs={len(valid_handoffs)}"),
        ]
    )

    depth_matrix = load_csv(root / "03-modeler" / "phase-1" / "model-depth-matrix.csv")
    matrix_questions = {row.get("question", "").strip().lower() for row in depth_matrix}
    results.append(check("model-depth matrix covers every question", all(f"q{i}" in matrix_questions for i in range(1, questions + 1)), f"covered={sorted(matrix_questions)}"))

    if stage == "phase-1":
        phase1_receipts = valid_prompt_receipts(root)
        required_phase1_sections = {"problem-analysis", "assumptions-architecture"}
        results.append(
            check(
                "phase-1 writer invocation proofs complete",
                required_phase1_sections.issubset(phase1_receipts),
                f"missing={sorted(required_phase1_sections - phase1_receipts.keys())}",
            )
        )
        return results

    reviews = load_jsonl(root / "07-reviewer" / "review-rounds.jsonl")
    valid_reviews = [row for row in reviews if valid_review_round(root, row)]
    receipts = valid_prompt_receipts(root)

    if re.fullmatch(r"q\d+", stage):
        depth_path = root / "03-modeler" / "questions" / stage / f"{stage}-depth-contract.json"
        q_reviews = [row for row in valid_reviews if str(row.get("scope", "")).lower() == stage]
        pass_reviews = [row for row in q_reviews if str(row.get("verdict", "")).lower() == "pass" and int(row.get("open_blockers", 1)) == 0 and int(row.get("open_majors", 1)) == 0]
        revise_reviews = [row for row in q_reviews if str(row.get("verdict", "")).lower() == "revise"]
        q_figures = [row for row in load_csv(root / "01-shared" / "style" / "figure-manifest.csv") if row.get("question", "").strip().lower() == stage and row.get("qa_status", "").strip().lower() == "pass"]
        visual_profile = profile["visuals"]
        per_question = visual_profile.get("per_question_minimum", {})
        question_minimum = int(per_question.get(stage, visual_profile.get("minimum_figures_per_question", 2)))
        results.extend(
            [
                check("question depth contract valid", depth_contract_valid(depth_path, profile["model_depth"]), depth_path.relative_to(root).as_posix()),
                check("independent question review rounds complete", len(q_reviews) >= int(collaboration["minimum_question_review_rounds"]) and bool(revise_reviews) and bool(pass_reviews), f"valid_rounds={len(q_reviews)}, revise_rounds={len(revise_reviews)}, pass_rounds={len(pass_reviews)}"),
                check("writer prompt receipt valid", stage in receipts, f"section={stage}"),
                check("question visual minimum met", len(q_figures) >= question_minimum, f"passed_figures={len(q_figures)}, required={question_minimum}"),
            ]
        )
        return results

    project_name = "chinese-project" if stage == "phase-3" else None
    bibliography, citations = bibliography_and_citations(root, state, project_name)
    manifest_rows = load_csv(root / "01-shared" / "style" / "figure-manifest.csv")
    qa_rows = [row for row in manifest_rows if row.get("qa_status", "").strip().lower() == "pass"]
    figure_types = {row.get("figure_type", "").strip().lower() for row in qa_rows if row.get("figure_type", "").strip()}
    required_figure_fields = ("paper_font", "palette", "legend_qa", "label_qa", "grayscale_qa", "caption_claim")
    visual_rows_complete = all(all(row.get(field, "").strip() for field in required_figure_fields) for row in qa_rows)
    required_sections = set(profile["writer"]["required_sections"])
    full_reviews = [row for row in valid_reviews if str(row.get("scope", "")).lower().startswith("full-paper")]
    full_passes = [row for row in full_reviews if str(row.get("verdict", "")).lower() == "pass" and int(row.get("open_blockers", 1)) == 0 and int(row.get("open_majors", 1)) == 0]
    full_revisions = [row for row in full_reviews if str(row.get("verdict", "")).lower() == "revise"]
    bibliography_compile_passed, bibliography_compile_detail = bibliography_compile_valid(root)
    results.extend(
        [
            check("bibliography entry target met", len(bibliography) >= int(literature["minimum_bibliography_entries"]), f"entries={len(bibliography)}"),
            check("in-text citation target met", len(citations) >= int(literature["minimum_distinct_citation_keys"]), f"citations={len(citations)}"),
            check("citation keys resolve", citations.issubset(bibliography), f"unresolved={sorted(citations - bibliography)}"),
            check("required writer prompt receipts complete", required_sections.issubset(receipts), f"missing={sorted(required_sections - receipts.keys())}"),
            check("numbered visual manifest target met", len(qa_rows) >= int(profile["visuals"]["minimum_numbered_figures"]), f"passed_rows={len(qa_rows)}"),
            check("visual type diversity met", len(figure_types) >= int(profile["visuals"]["minimum_figure_types"]), f"types={sorted(figure_types)}"),
            check("visual QA fields complete", bool(qa_rows) and visual_rows_complete, "font, palette, legend, labels, grayscale, and caption claim are registered"),
            check("independent full-paper review rounds complete", len(full_reviews) >= int(collaboration["minimum_full_paper_review_rounds"]) and bool(full_revisions) and bool(full_passes), f"valid_rounds={len(full_reviews)}, revise_rounds={len(full_revisions)}, pass_rounds={len(full_passes)}"),
            check("bibliography and template compile warnings explained", bibliography_compile_passed, bibliography_compile_detail),
        ]
    )
    if stage == "phase-3":
        return results

    if stage == "phase-4":
        metrics = load_json(root / "00-admin" / "final-paper-metrics.json", {})
        counted = int(metrics.get("counted_pages", 0) or 0) if isinstance(metrics, dict) else 0
        source_metrics = metrics.get("source_metrics", {}) if isinstance(metrics, dict) else {}
        minimum_pages = int(profile["paper"]["minimum_counted_pages"])
        maximum_pages = int(profile["paper"]["maximum_counted_pages"])
        results.extend(
            [
                check("final counted pages within target", minimum_pages <= counted <= maximum_pages, f"counted_pages={counted}, target={minimum_pages}--{maximum_pages}"),
                check("final numbered figure target met", int(source_metrics.get("numbered_figures", 0) or 0) >= int(profile["visuals"]["minimum_numbered_figures"]), f"figures={source_metrics.get('numbered_figures', 0)}"),
                check("final numbered table target met", int(source_metrics.get("numbered_tables", 0) or 0) >= int(profile["visuals"]["minimum_numbered_tables"]), f"tables={source_metrics.get('numbered_tables', 0)}"),
                check("embedded font inventory recorded", bool(metrics.get("embedded_fonts")) if isinstance(metrics, dict) else False, "pdffonts inventory must be non-empty"),
                check("final font inventory matches paper style", bool(metrics.get("font_consistency_pass")) if isinstance(metrics, dict) else False, f"forbidden_fonts={metrics.get('forbidden_fonts', []) if isinstance(metrics, dict) else []}"),
            ]
        )
        if state.get("language_mode") == "english":
            translation = verify_translation_workspace(root)
            stored_report = load_json(root / "06-translator" / "translation-fidelity-report.json", {})
            stored_current = (
                isinstance(stored_report, dict)
                and stored_report.get("passed") is True
                and stored_report.get("verification_digest") == translation.get("verification_digest")
            )
            results.extend(
                [
                    check("translation receipt set complete", bool(translation.get("all_receipts_present")), f"required_sections={translation.get('required_sections', [])}"),
                    check("translation machine fidelity passed", bool(translation.get("passed")), "numbers, units, LaTeX commands, labels, references, citation keys, and formula structure"),
                    check("translation fidelity report current", stored_current, "06-translator/translation-fidelity-report.json matches current source, output, and receipt hashes"),
                ]
            )
        return results
    return [check("known quality-contract stage", False, f"unsupported stage={stage}")]


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit high-constraint contest quality contracts.")
    parser.add_argument("--root", required=True)
    parser.add_argument("--stage", required=True, help="phase-0, phase-1, qN, phase-3, or phase-4")
    parser.add_argument("--write-report", action="store_true")
    args = parser.parse_args()
    try:
        root = Path(args.root).expanduser().resolve()
        state = load_json(root / "00-admin" / "project-state.json")
        if not isinstance(state, dict):
            raise FileNotFoundError("00-admin/project-state.json is missing or invalid")
        checks = stage_checks(
            root,
            state,
            args.stage,
            require_execution_receipt=not args.write_report,
        )
        if args.write_report:
            report_dir = root / "00-admin" / "quality-audits"
            report_dir.mkdir(parents=True, exist_ok=True)
            entrypoint = Path(__file__).resolve()
            try:
                entrypoint_path = entrypoint.relative_to(root).as_posix()
            except ValueError:
                entrypoint_path = str(entrypoint)
            receipt = {
                "schema_version": 1,
                "stage": args.stage,
                "command": [sys.executable, *sys.argv],
                "entrypoint": {"path": entrypoint_path, "sha256": sha256(entrypoint)},
                "toolchain_manifest_sha256": sha256(root / "09-reproducibility" / "toolchain-manifest.json"),
                "project_state_sha256": sha256(root / "00-admin" / "project-state.json"),
                "completed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                "exit_code": 0 if all(item["passed"] for item in checks) else 2,
            }
            receipt["receipt_hash"] = canonical_hash(receipt)
            (report_dir / f"{args.stage}-execution.json").write_text(
                json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            checks = stage_checks(root, state, args.stage, require_execution_receipt=True)
        payload = {
            "stage": args.stage,
            "passed": all(item["passed"] for item in checks),
            "checks": checks,
        }
        if args.write_report:
            (report_dir / f"{args.stage}.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
                newline="\n",
            )
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if payload["passed"] else 2
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
