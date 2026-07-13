from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import secrets
import sys
from typing import Any

from workflow_evidence import (
    artifact,
    artifact_valid,
    atomic_replace_json,
    atomic_write_json,
    canonical_hash,
    embedded_content_valid,
    load_json,
    now_utc,
    parse_utc,
    require_registered_agent,
    sha256,
    validate_id,
    workspace_path,
)
from writer_request_contract import (
    accepted_manifest_path,
    compile_request,
    executable_request_path,
    load_registered_contract,
    validate_executable_request,
)


CANONICAL_PROMPT = "05-writer/prompts/ai-writing-prompts.txt"
PROMPT_PROVENANCE = "05-writer/prompts/prompt-adaptation-manifest.json"
FUTURE_TOLERANCE = timedelta(minutes=5)
POPPLER_CFF_WARNING = "Syntax Warning: Mismatch between font type and embedded font file"
FONT_SOURCE_FACES = {"regular", "bold", "italic", "bold_italic", "math"}


def prompt_subject(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        key: manifest.get(key)
        for key in ("original", "canonical", "difference", "machine_enforcement_note", "privacy_scan")
    }


def validate_prompt_provenance_state(root: Path, *, require_approved: bool) -> dict[str, Any]:
    manifest_path, _ = workspace_path(root, PROMPT_PROVENANCE)
    manifest = load_json(manifest_path)
    if manifest.get("schema_version") != 3:
        raise ValueError("Prompt provenance manifest must use the single-state schema version 3.")
    if manifest.get("state_hash") != canonical_hash(manifest, omit=("state_hash",)):
        raise ValueError("Prompt provenance manifest state_hash is invalid or the state is conflicted.")
    subject = prompt_subject(manifest)
    if manifest.get("subject_hash") != canonical_hash(subject):
        raise ValueError("Prompt provenance subject hash is invalid.")
    for key in ("original", "canonical", "difference", "machine_enforcement_note"):
        if not artifact_valid(root, manifest.get(key)):
            raise ValueError(f"Prompt provenance artifact is missing or hash-invalid: {key}")
    if manifest.get("privacy_scan", {}).get("status") != "passed":
        raise ValueError("Prompt provenance privacy scan is not passing.")
    status = manifest.get("approval_status")
    review = manifest.get("independent_review")
    approval = manifest.get("captain_approval")
    if status == "pending":
        if review is not None or approval is not None:
            raise ValueError("Pending prompt provenance cannot contain review or approval records.")
    elif status == "review-passed-awaiting-captain":
        if not isinstance(review, dict) or approval is not None:
            raise ValueError("Prompt provenance review state is internally inconsistent.")
    elif status == "approved":
        if not isinstance(review, dict) or not isinstance(approval, dict):
            raise ValueError("Approved prompt provenance lacks its two-stage approval chain.")
    else:
        raise ValueError(f"Unknown prompt provenance approval_status: {status!r}")
    if isinstance(review, dict):
        reviewer = str(review.get("reviewer_agent_id", ""))
        require_registered_agent(root, reviewer, "reviewer")
        if review.get("verdict") != "pass" or review.get("subject_hash") != manifest.get("subject_hash"):
            raise ValueError("Independent prompt review does not pass or bind the current subject.")
        if review.get("record_hash") != canonical_hash(review, omit=("record_hash",)):
            raise ValueError("Independent prompt review record hash is invalid.")
        parse_utc(str(review.get("reviewed_at", "")))
    if isinstance(approval, dict):
        captain = str(approval.get("captain_agent_id", ""))
        reviewer = str(review.get("reviewer_agent_id", "")) if isinstance(review, dict) else ""
        require_registered_agent(root, captain, "captain")
        if captain == reviewer:
            raise ValueError("Prompt provenance reviewer and captain approver must be distinct agents.")
        if approval.get("subject_hash") != manifest.get("subject_hash") or approval.get("review_record_hash") != review.get("record_hash"):
            raise ValueError("Captain approval does not bind the current subject and independent review.")
        if approval.get("record_hash") != canonical_hash(approval, omit=("record_hash",)):
            raise ValueError("Captain prompt approval record hash is invalid.")
        reviewed = parse_utc(str(review.get("reviewed_at", "")))
        approved = parse_utc(str(approval.get("approved_at", "")))
        if approved < reviewed:
            raise ValueError("Captain approval predates the independent prompt review.")
    if require_approved and status != "approved":
        raise ValueError("Prompt provenance is not approved; independent review and later captain approval are required before freeze.")
    return manifest


def exact_draft_path(section: str, run_id: str) -> str:
    return f"05-writer/section-drafts/{section}/{run_id}.tex"


def package_path(root: Path, run_id: str) -> Path:
    return root / "05-writer" / "call-packages" / run_id / "frozen-call-package.json"


def invocation_path(root: Path, run_id: str) -> Path:
    return root / "05-writer" / "call-packages" / run_id / "invocation-record.json"


def receipt_path(root: Path, run_id: str) -> Path:
    return root / "05-writer" / "prompt-runs" / f"{run_id}.json"


def validate_prompt_provenance(root: Path, system_prompt: str) -> tuple[dict[str, Any], dict[str, Any]]:
    prompt = artifact(root, system_prompt, include_content=True)
    if prompt["path"] != CANONICAL_PROMPT:
        raise ValueError(f"Approved system prompt must use canonical path {CANONICAL_PROMPT!r}.")
    manifest = validate_prompt_provenance_state(root, require_approved=True)
    canonical = manifest.get("canonical")
    if not isinstance(canonical, dict):
        raise ValueError("Prompt adaptation manifest lacks canonical prompt metadata.")
    if canonical.get("path") != CANONICAL_PROMPT or canonical.get("sha256") != prompt["sha256"]:
        raise ValueError("Canonical prompt path or hash does not match the approved adaptation manifest.")
    return prompt, artifact(root, PROMPT_PROVENANCE, include_content=True)


def validate_request(root: Path, raw: str, section: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    return validate_executable_request(root, raw, section)


def compile_registered_request(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root).expanduser().resolve()
    validate_id(args.section, "section")
    payload = compile_request(root, args.section)
    target = root / executable_request_path(args.section)
    if target.exists() and load_json(target) != payload:
        raise ValueError("Executable request already exists with content that differs from the canonical compiler output.")
    atomic_replace_json(target, payload)
    return payload


def independent_review_provenance(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root).expanduser().resolve()
    validate_id(args.review_id, "review_id")
    require_registered_agent(root, args.reviewer_agent_id, "reviewer")
    manifest = validate_prompt_provenance_state(root, require_approved=False)
    if manifest.get("approval_status") != "pending":
        raise ValueError("Independent prompt review can only be recorded from the pending state.")
    record = {
        "review_id": args.review_id,
        "reviewer_agent_id": args.reviewer_agent_id,
        "reviewer_role": "reviewer",
        "verdict": "pass",
        "subject_hash": manifest["subject_hash"],
        "reviewed_at": now_utc(),
    }
    record["record_hash"] = canonical_hash(record)
    manifest["independent_review"] = record
    manifest["approval_status"] = "review-passed-awaiting-captain"
    manifest["state_hash"] = canonical_hash(manifest, omit=("state_hash",))
    atomic_replace_json(root / PROMPT_PROVENANCE, manifest)
    validate_prompt_provenance_state(root, require_approved=False)
    return manifest


def captain_approve_provenance(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root).expanduser().resolve()
    validate_id(args.approval_id, "approval_id")
    require_registered_agent(root, args.captain_agent_id, "captain")
    manifest = validate_prompt_provenance_state(root, require_approved=False)
    if manifest.get("approval_status") != "review-passed-awaiting-captain":
        raise ValueError("Captain approval requires a current passing independent prompt review.")
    review = manifest["independent_review"]
    if args.captain_agent_id == review["reviewer_agent_id"]:
        raise ValueError("Captain approver must be independent from the prompt reviewer.")
    record = {
        "approval_id": args.approval_id,
        "captain_agent_id": args.captain_agent_id,
        "captain_role": "captain",
        "subject_hash": manifest["subject_hash"],
        "review_record_hash": review["record_hash"],
        "approved_at": now_utc(),
    }
    record["record_hash"] = canonical_hash(record)
    manifest["captain_approval"] = record
    manifest["approval_status"] = "approved"
    manifest["state_hash"] = canonical_hash(manifest, omit=("state_hash",))
    atomic_replace_json(root / PROMPT_PROVENANCE, manifest)
    validate_prompt_provenance_state(root, require_approved=True)
    return manifest


def validate_accepted_manifest(
    root: Path,
    raw: str,
    section: str,
    contract: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    path, relative = workspace_path(root, raw)
    if relative != accepted_manifest_path(section):
        raise ValueError(f"Accepted-input manifest must use {accepted_manifest_path(section)!r}.")
    manifest = load_json(path)
    if manifest.get("schema_version") != 2:
        raise ValueError("Accepted-input manifest must use schema_version=2.")
    if manifest.get("request_status") != "frozen-for-invocation":
        raise ValueError("Accepted-input manifest must have request_status=frozen-for-invocation.")
    if manifest.get("section") != section:
        raise ValueError("Accepted-input manifest section does not match --section.")
    inputs = manifest.get("accepted_inputs")
    records = manifest.get("acceptance_records")
    if not isinstance(inputs, list) or not inputs:
        raise ValueError("Accepted-input manifest must contain a nonempty accepted_inputs list.")
    if not isinstance(records, list) or not records:
        raise ValueError("Accepted-input manifest must contain a nonempty acceptance_records list.")

    record_map: dict[str, dict[str, Any]] = {}
    frozen_records: list[dict[str, Any]] = []
    expected_records = {
        (str(row["category"]), str(row["path"]))
        for row in contract.get("required_acceptance_records", [])
    }
    for row in records:
        if not isinstance(row, dict):
            raise ValueError("Every acceptance record entry must be an object.")
        record_id = str(row.get("record_id", "")).strip()
        if not record_id or record_id in record_map:
            raise ValueError("Acceptance record IDs must be nonempty and unique.")
        if row.get("status") != "accepted":
            raise ValueError(f"Acceptance record {record_id!r} is not accepted.")
        accepted_by = str(row.get("accepted_by_agent_id", "")).strip()
        if not accepted_by:
            raise ValueError(f"Acceptance record {record_id!r} lacks accepted_by_agent_id.")
        category = str(row.get("category", "")).strip()
        expected_role = "captain" if category == "captain-input-acceptance" else "reviewer"
        if str(row.get("accepted_by_role", "")).strip() != expected_role:
            raise ValueError(f"Acceptance record {record_id!r} must be accepted by role {expected_role!r}.")
        require_registered_agent(root, accepted_by, expected_role)
        evidence = artifact(root, str(row.get("path", "")), include_content=True)
        if row.get("path") != evidence["path"]:
            raise ValueError(f"Acceptance record path must be workspace-relative POSIX form: {evidence['path']!r}")
        if row.get("sha256") != evidence["sha256"]:
            raise ValueError(f"Acceptance record hash mismatch for {record_id!r}.")
        frozen = {**row, **evidence}
        record_map[record_id] = frozen
        frozen_records.append(frozen)
    actual_records = {(str(row.get("category", "")), str(row.get("path", ""))) for row in records}
    if actual_records != expected_records or len(actual_records) != len(records):
        raise ValueError(
            f"Acceptance records are not the exact registered set; missing={sorted(expected_records - actual_records)}, extra={sorted(actual_records - expected_records)}"
        )

    frozen_inputs: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    expected_inputs = {
        (str(row["category"]), str(row["path"]))
        for row in contract.get("required_inputs", [])
    }
    for row in inputs:
        if not isinstance(row, dict):
            raise ValueError("Every accepted input entry must be an object.")
        evidence = artifact(root, str(row.get("path", "")), include_content=True)
        if row.get("path") != evidence["path"]:
            raise ValueError(f"Accepted input path must be workspace-relative POSIX form: {evidence['path']!r}")
        if evidence["path"] in seen_paths:
            raise ValueError(f"Duplicate accepted input path: {evidence['path']}")
        seen_paths.add(evidence["path"])
        if row.get("sha256") != evidence["sha256"]:
            raise ValueError(f"Accepted input hash mismatch: {evidence['path']}")
        category = str(row.get("category", "")).strip()
        if not category:
            raise ValueError(f"Accepted input lacks its registered category: {evidence['path']}")
        record_ids = row.get("acceptance_record_ids")
        if not isinstance(record_ids, list) or not record_ids:
            raise ValueError(f"Accepted input lacks acceptance_record_ids: {evidence['path']}")
        if any(str(record_id) not in record_map for record_id in record_ids):
            raise ValueError(f"Accepted input references an unknown acceptance record: {evidence['path']}")
        if set(map(str, record_ids)) != set(record_map):
            raise ValueError(f"Accepted input does not bind the complete acceptance-record set: {evidence['path']}")
        frozen_inputs.append({**row, **evidence, "acceptance_record_ids": [str(item) for item in record_ids]})

    actual_inputs = {(str(row.get("category", "")), str(row.get("path", ""))) for row in inputs}
    if actual_inputs != expected_inputs or len(actual_inputs) != len(inputs):
        raise ValueError(
            f"Accepted inputs are not the exact registered section contract; missing={sorted(expected_inputs - actual_inputs)}, extra={sorted(actual_inputs - expected_inputs)}"
        )

    return manifest, artifact(root, raw, include_content=True), frozen_inputs, frozen_records


def verify_bundle(root: Path, bundle: dict[str, Any], bundle_file: Path | None = None) -> None:
    if bundle.get("schema_version") != 3 or bundle.get("request_status") != "frozen-for-invocation":
        raise ValueError("Frozen call package schema or status is invalid.")
    expected = str(bundle.get("bundle_hash", ""))
    if expected != canonical_hash(bundle, omit=("bundle_hash",)):
        raise ValueError("Frozen call package bundle_hash is invalid.")
    run_id = str(bundle.get("run_id", ""))
    section = str(bundle.get("section", ""))
    writer = str(bundle.get("writer_agent_id", ""))
    validate_id(run_id, "run_id")
    validate_id(section, "section")
    require_registered_agent(root, writer, "writer")
    if bundle.get("draft_output", {}).get("path") != exact_draft_path(section, run_id):
        raise ValueError("Frozen call package draft_output is outside the canonical section-drafts path.")
    for key in ("approved_system_prompt", "prompt_provenance", "request", "accepted_input_manifest"):
        if not artifact_valid(root, bundle.get(key)) or not embedded_content_valid(bundle.get(key)):
            raise ValueError(f"Frozen call package artifact is hash-invalid: {key}")
    inputs = bundle.get("accepted_inputs")
    records = bundle.get("acceptance_records")
    if not isinstance(inputs, list) or not inputs or not all(artifact_valid(root, item) and embedded_content_valid(item) for item in inputs):
        raise ValueError("Frozen call package accepted_inputs are incomplete or hash-invalid.")
    if not isinstance(records, list) or not records or not all(artifact_valid(root, item) and embedded_content_valid(item) for item in records):
        raise ValueError("Frozen call package acceptance_records are incomplete or hash-invalid.")
    if len({item["path"] for item in inputs}) != len(inputs):
        raise ValueError("Frozen call package accepted input paths are not unique.")
    created = parse_utc(str(bundle.get("created_at", "")))
    if created > datetime.now(timezone.utc) + FUTURE_TOLERANCE:
        raise ValueError("Frozen call package creation time is in the future beyond the five-minute tolerance.")
    if not isinstance(bundle.get("nonce"), str) or len(bundle["nonce"]) < 16:
        raise ValueError("Frozen call package nonce is missing or too short.")
    request_path_value, _ = workspace_path(root, str(bundle["request"]["path"]))
    manifest_path_value, _ = workspace_path(root, str(bundle["accepted_input_manifest"]["path"]))
    request_payload, _, contract = validate_executable_request(root, str(bundle["request"]["path"]), section)
    manifest_payload_validated, _, validated_inputs, validated_records = validate_accepted_manifest(
        root, str(bundle["accepted_input_manifest"]["path"]), section, contract
    )
    request_structured = bundle["request"].get("structured")
    manifest_structured = bundle["accepted_input_manifest"].get("structured")
    if request_structured != request_payload or request_structured != load_json(request_path_value):
        raise ValueError("Frozen structured request does not equal the current hash-bound request artifact.")
    if bundle.get("section_contract") != contract:
        raise ValueError("Frozen section contract differs from the registered canonical request schema.")
    if manifest_structured != manifest_payload_validated or manifest_structured != load_json(manifest_path_value):
        raise ValueError("Frozen accepted-input manifest does not equal the current hash-bound manifest artifact.")
    manifest_inputs = manifest_structured.get("accepted_inputs", []) if isinstance(manifest_structured, dict) else []
    manifest_records = manifest_structured.get("acceptance_records", []) if isinstance(manifest_structured, dict) else []
    bundle_input_set = sorted((str(item.get("category", "")), item["path"], item["sha256"], tuple(item.get("acceptance_record_ids", []))) for item in inputs)
    manifest_input_set = sorted((str(item.get("category", "")), str(item.get("path", "")), str(item.get("sha256", "")), tuple(str(value) for value in item.get("acceptance_record_ids", []))) for item in manifest_inputs if isinstance(item, dict))
    if bundle_input_set != manifest_input_set or len(manifest_input_set) != len(manifest_inputs):
        raise ValueError("Frozen accepted_inputs are not exactly equal to the structured accepted-input manifest.")
    bundle_record_set = sorted((str(item.get("record_id", "")), str(item.get("category", "")), item["path"], item["sha256"]) for item in records)
    manifest_record_set = sorted((str(item.get("record_id", "")), str(item.get("category", "")), str(item.get("path", "")), str(item.get("sha256", ""))) for item in manifest_records if isinstance(item, dict))
    if bundle_record_set != manifest_record_set or len(manifest_record_set) != len(manifest_records):
        raise ValueError("Frozen acceptance_records are not exactly equal to the structured accepted-input manifest.")
    supersedes = bundle.get("supersedes")
    if supersedes is not None:
        if not isinstance(supersedes, dict) or not artifact_valid(root, supersedes.get("receipt")) or not artifact_valid(root, supersedes.get("preserved_output")):
            raise ValueError("Frozen supersession evidence is missing or hash-invalid.")
        prior_receipt_path, _ = workspace_path(root, str(supersedes["receipt"]["path"]))
        prior_receipt = verify_prompt_receipt(root, load_json(prior_receipt_path))
        if prior_receipt is None or prior_receipt.get("run_id") != supersedes.get("run_id") or prior_receipt.get("section") != section:
            raise ValueError("Frozen supersession does not bind a valid prior run for the same section.")
        if prior_receipt.get("output") != supersedes.get("preserved_output"):
            raise ValueError("Frozen supersession does not preserve the prior output artifact exactly.")
    if bundle_file is not None and bundle_file.resolve() != package_path(root, run_id).resolve():
        raise ValueError("Frozen call package is not stored at its canonical immutable path.")


def freeze(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root).expanduser().resolve()
    validate_id(args.run_id, "run_id")
    validate_id(args.section, "section")
    require_registered_agent(root, args.writer_agent_id, "writer")
    prompt, provenance = validate_prompt_provenance(root, args.system_prompt)
    request_payload, request, contract = validate_request(root, args.request_file, args.section)
    manifest_payload, manifest, inputs, records = validate_accepted_manifest(
        root, args.accepted_input_manifest, args.section, contract
    )
    output_path, output_relative = workspace_path(root, args.output_file, must_exist=False)
    if output_relative != exact_draft_path(args.section, args.run_id):
        raise ValueError(
            f"Draft output must be exactly {exact_draft_path(args.section, args.run_id)!r}, got {output_relative!r}."
        )
    if output_path.exists():
        raise ValueError("Draft output already exists; the call package must be frozen before output creation.")
    target = package_path(root, args.run_id)
    if target.parent.exists() or target.exists():
        raise FileExistsError(f"Immutable call-package directory already exists: {target.parent}")
    nonce = args.nonce or secrets.token_hex(24)
    if len(nonce) < 16:
        raise ValueError("--nonce must contain at least 16 characters.")
    supersedes = None
    if args.supersedes_run_id:
        validate_id(args.supersedes_run_id, "supersedes_run_id")
        if args.supersedes_run_id == args.run_id:
            raise ValueError("A writer run cannot supersede itself.")
        prior_path = receipt_path(root, args.supersedes_run_id)
        prior_receipt = verify_prompt_receipt(root, load_json(prior_path))
        if prior_receipt is None or prior_receipt.get("section") != args.section:
            raise ValueError("Superseded writer receipt is invalid or belongs to a different section.")
        if prior_receipt.get("output", {}).get("path") == output_relative:
            raise ValueError("A superseding run must use a new immutable output path.")
        supersedes = {
            "run_id": args.supersedes_run_id,
            "receipt": artifact(root, prior_path.relative_to(root).as_posix()),
            "preserved_output": prior_receipt["output"],
        }
    payload: dict[str, Any] = {
        "schema_version": 3,
        "run_id": args.run_id,
        "section": args.section,
        "writer_agent_id": args.writer_agent_id,
        "request_status": "frozen-for-invocation",
        "created_at": now_utc(),
        "nonce": nonce,
        "approved_system_prompt": prompt,
        "prompt_provenance": provenance,
        "request": {**request, "structured": request_payload},
        "accepted_input_manifest": {**manifest, "structured": manifest_payload},
        "accepted_inputs": inputs,
        "acceptance_records": records,
        "section_contract": contract,
        "draft_output": {"path": output_relative},
        "supersedes": supersedes,
    }
    payload["bundle_hash"] = canonical_hash(payload)
    atomic_write_json(target, payload)
    return payload


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if isinstance(row, dict):
                rows.append(row)
    return rows


def optional_collaboration_evidence_valid(
    root: Path,
    record: dict[str, Any],
    bundle: dict[str, Any],
    output: dict[str, Any],
) -> bool:
    evidence = record.get("collaboration_evidence")
    if evidence is None:
        return True
    if not isinstance(evidence, dict):
        return False
    evidence_type = evidence.get("type")
    evidence_id = evidence.get("id")
    if evidence_type == "agent-run":
        rows = load_jsonl(root / "02-captain" / "collaboration" / "agent-runs.jsonl")
        row = next((item for item in rows if item.get("run_id") == evidence_id), None)
        if (
            not row
            or row.get("status") != "complete"
            or row.get("agent_id") != bundle.get("writer_agent_id")
            or row.get("role") != "writer"
        ):
            return False
        try:
            require_registered_agent(root, str(row["agent_id"]), "writer")
            started = parse_utc(str(row.get("started_at", "")))
            finished = parse_utc(str(row.get("completed_at", "")))
            if started > finished or finished > datetime.now(timezone.utc) + FUTURE_TOLERANCE:
                return False
        except (OSError, ValueError, KeyError, TypeError):
            return False
        outputs = row.get("outputs", [])
        return (
            isinstance(outputs, list)
            and any(item == output for item in outputs)
            and all(artifact_valid(root, item) for item in outputs)
        )
    if evidence_type == "handoff":
        rows = load_jsonl(root / "02-captain" / "collaboration" / "handoffs.jsonl")
        row = next((item for item in rows if item.get("handoff_id") == evidence_id), None)
        if (
            not row
            or row.get("status") != "accepted"
            or row.get("sender_agent_id") != bundle.get("writer_agent_id")
        ):
            return False
        artifacts = row.get("artifacts", [])
        return (
            isinstance(artifacts, list)
            and any(item == output for item in artifacts)
            and all(artifact_valid(root, item) for item in artifacts)
        )
    return False


def validate_invocation_record(
    root: Path,
    bundle: dict[str, Any],
    record_path: Path,
    output: dict[str, Any],
) -> tuple[dict[str, Any], str]:
    run_id = str(bundle["run_id"])
    if record_path.resolve() != invocation_path(root, run_id).resolve():
        raise ValueError("Invocation record must be stored inside the immutable call-package directory.")
    record = load_json(record_path)
    if record.get("schema_version") != 1 or record.get("status") != "completed":
        raise ValueError("Invocation record schema or status is invalid.")
    invocation_id = str(record.get("invocation_id", ""))
    validate_id(invocation_id, "invocation_id")
    if record.get("bundle_hash") != bundle["bundle_hash"] or record.get("bundle_nonce") != bundle["nonce"]:
        raise ValueError("Invocation record is not bound to the frozen call package.")
    if record.get("writer_agent_id") != bundle["writer_agent_id"] or record.get("section") != bundle["section"]:
        raise ValueError("Invocation record writer agent or section does not match the bundle.")
    if record.get("draft_output") != output:
        raise ValueError("Invocation record output path or hash does not match the completed draft.")
    frozen_inputs = sorted((item["path"], item["sha256"]) for item in bundle["accepted_inputs"])
    record_inputs = record.get("accepted_inputs")
    if not isinstance(record_inputs, list):
        raise ValueError("Invocation record must list the exact accepted_inputs set.")
    actual_inputs = sorted(
        (str(item.get("path", "")), str(item.get("sha256", "")))
        for item in record_inputs
        if isinstance(item, dict)
    )
    if actual_inputs != frozen_inputs or len(actual_inputs) != len(record_inputs):
        raise ValueError("Invocation accepted-input set is not exactly equal to the frozen input set.")
    started = parse_utc(str(record.get("started_at", "")))
    finished = parse_utc(str(record.get("completed_at", "")))
    if started < parse_utc(bundle["created_at"]) or finished < started:
        raise ValueError("Invocation timestamps are inconsistent with the frozen bundle.")
    if finished > datetime.now(timezone.utc) + FUTURE_TOLERANCE:
        raise ValueError("Invocation completion time is in the future beyond the five-minute clock tolerance.")
    output_path, _ = workspace_path(root, str(output["path"]))
    if output_path.stat().st_mtime_ns <= package_path(root, run_id).stat().st_mtime_ns:
        raise ValueError("Draft output predates or is not later than the frozen call package.")
    if record_path.stat().st_mtime_ns < output_path.stat().st_mtime_ns:
        raise ValueError("Invocation record was not finalized after the draft output.")
    if not optional_collaboration_evidence_valid(root, record, bundle, output):
        raise ValueError("Referenced agent-run or handoff evidence is invalid.")
    return record, invocation_id


def pdf_page_count(path: Path) -> int:
    data = path.read_bytes()
    count = len(re.findall(rb"/Type\s*/Page(?!s)\b", data))
    if count < 1:
        raise ValueError("Rendered page-evidence PDF has no parseable page objects.")
    return count


def page_evidence_path(root: Path, run_id: str) -> Path:
    return root / "05-writer" / "call-packages" / run_id / "page-count-evidence.json"


def font_settings_audit_path(root: Path, run_id: str) -> Path:
    return root / "05-writer" / "call-packages" / run_id / "font-settings-audit.json"


def section_span_receipt_path(root: Path, run_id: str) -> Path:
    return root / "05-writer" / "call-packages" / run_id / "section-span-measurement.json"


def validate_section_span(
    root: Path,
    evidence: dict[str, Any],
    compiled_source_path: Path,
    rendered_pages: int,
) -> tuple[float, Path, datetime]:
    span = evidence.get("section_span")
    if not isinstance(span, dict) or span.get("coordinate_system") != "page-top-normalized-0-to-1":
        raise ValueError("Page-count evidence lacks a normalized section-span measurement.")
    start = span.get("start")
    end = span.get("end")
    if not isinstance(start, dict) or not isinstance(end, dict):
        raise ValueError("Section-span boundary coordinates are missing.")
    try:
        start_page = int(start.get("page", 0))
        end_page = int(end.get("page", 0))
        start_y = float(start.get("y_from_top_normalized", -1))
        end_y = float(end.get("y_from_top_normalized", -1))
        effective_pages = float(span.get("effective_pages", 0))
    except (TypeError, ValueError) as error:
        raise ValueError("Section-span page and normalized-y coordinates must be numeric.") from error
    if not (1 <= start_page <= end_page <= rendered_pages and 0 <= start_y <= 1 and 0 <= end_y <= 1):
        raise ValueError("Section-span coordinates lie outside the rendered PDF.")
    computed_pages = (end_page - start_page) + end_y - start_y
    if computed_pages <= 0 or abs(effective_pages - computed_pages) > 1e-9:
        raise ValueError("Section-span effective_pages differs from its boundary coordinates.")
    start_marker = str(span.get("start_marker", ""))
    end_marker = str(span.get("end_marker", ""))
    if (
        not start_marker
        or not end_marker
        or start_marker == end_marker
        or any(character.isspace() for character in start_marker + end_marker)
    ):
        raise ValueError("Section-span markers must be distinct nonempty single tokens.")
    compiled_text = compiled_source_path.read_text(encoding="utf-8")
    if compiled_text.count(start_marker) != 1 or compiled_text.count(end_marker) != 1:
        raise ValueError("Each section-span marker must occur exactly once in the bound compiled source.")
    receipt_item = span.get("measurement_receipt")
    if not artifact_valid(root, receipt_item):
        raise ValueError("Section-span measurement receipt is missing or hash-invalid.")
    receipt_path, _ = workspace_path(root, str(receipt_item["path"]))
    run_id = str(evidence.get("run_id", ""))
    if receipt_path.resolve() != section_span_receipt_path(root, run_id).resolve():
        raise ValueError("Section-span measurement receipt must use the canonical call-package path.")
    receipt = load_json(receipt_path)
    if not (
        receipt.get("schema_version") == 1
        and receipt.get("status") == "pass"
        and receipt.get("rendered_pdf") == evidence.get("rendered_pdf")
        and receipt.get("compiled_source") == evidence.get("compiled_source")
        and receipt.get("coordinate_system") == span.get("coordinate_system")
        and receipt.get("start_marker") == start_marker
        and receipt.get("end_marker") == end_marker
        and receipt.get("start") == start
        and receipt.get("end") == end
        and abs(float(receipt.get("effective_pages", 0)) - effective_pages) <= 1e-9
        and str(receipt.get("measurement_command", "")).strip()
        and int(receipt.get("exit_code", -1)) == 0
        and receipt.get("record_hash") == canonical_hash(receipt, omit=("record_hash",))
    ):
        raise ValueError("Section-span measurement receipt is inconsistent with page-count evidence.")
    script_item = receipt.get("measurement_script")
    if not artifact_valid(root, script_item):
        raise ValueError("Section-span measurement script is missing or hash-invalid.")
    _, script_relative = workspace_path(root, str(script_item["path"]))
    if script_relative != "09-reproducibility/scripts/measure_section_span.py":
        raise ValueError("Section spans must be measured by the workspace-local registered toolchain script.")
    return effective_pages, receipt_path, parse_utc(str(receipt.get("measured_at", "")))


def validate_font_tool_audit(root: Path, payload: object) -> None:
    if not isinstance(payload, dict):
        raise ValueError("Font-settings audit lacks the required pdffonts evidence.")
    if payload.get("tool") != "pdffonts" or int(payload.get("exit_code", -1)) != 0:
        raise ValueError("Font tool audit must bind a successful pdffonts execution.")
    stderr_lines = payload.get("stderr_lines")
    font_rows = payload.get("font_rows")
    if not (
        isinstance(stderr_lines, list)
        and all(isinstance(line, str) and line.strip() == line and line for line in stderr_lines)
        and isinstance(font_rows, list)
        and font_rows
        and all(isinstance(row, str) and row.strip() for row in font_rows)
    ):
        raise ValueError("pdffonts stderr lines or font inventory rows are invalid.")
    row_flags = [re.search(r"\s(yes|no)\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+\s*$", row) for row in font_rows]
    if not all(match is not None for match in row_flags):
        raise ValueError("pdffonts inventory rows cannot be parsed for emb/sub/uni fields.")
    all_embedded = all(match.group(1) == "yes" for match in row_flags if match)
    unicode_mapped = all(match.group(3) == "yes" for match in row_flags if match)
    type3_present = any("Type 3" in row for row in font_rows)
    cff_count = sum("CID Type 0C (OT)" in row for row in font_rows)
    if not (
        payload.get("all_embedded") is all_embedded
        and payload.get("unicode_mapped") is unicode_mapped
        and payload.get("type3_present") is type3_present
        and int(payload.get("cff_font_object_count", -1)) == cff_count
        and all_embedded
        and unicode_mapped
        and not type3_present
    ):
        raise ValueError("Rendered PDF fonts must be fully embedded, Unicode-mapped, and non-Type-3.")
    warning_policy = payload.get("warning_policy")
    if not isinstance(warning_policy, dict):
        raise ValueError("pdffonts warning policy is missing.")
    expected_warning_hash = hashlib.sha256(POPPLER_CFF_WARNING.encode("utf-8")).hexdigest()
    if not (
        warning_policy.get("allowed_exact_text") == POPPLER_CFF_WARNING
        and warning_policy.get("allowed_exact_text_sha256") == expected_warning_hash
        and int(warning_policy.get("accepted_warning_count", -1)) == len(stderr_lines)
        and artifact_valid(root, warning_policy.get("policy_source"))
    ):
        raise ValueError("pdffonts warning policy is not bound to the registered exact-text rule.")
    policy_path, policy_relative = workspace_path(root, str(warning_policy["policy_source"]["path"]))
    if policy_relative != "01-shared/style/contest_plot_style.py" or POPPLER_CFF_WARNING not in policy_path.read_text(
        encoding="utf-8"
    ):
        raise ValueError("pdffonts warning policy source is not the registered workspace-local style module.")
    if stderr_lines:
        if warning_policy.get("status") != "strict-exact-allowlist":
            raise ValueError("Nonempty pdffonts stderr requires the strict exact allowlist status.")
        if any(line != POPPLER_CFF_WARNING for line in stderr_lines):
            raise ValueError("pdffonts emitted an unregistered warning; extra warnings are prohibited.")
        if len(stderr_lines) != len(font_rows) or cff_count != len(font_rows):
            raise ValueError("The controlled CFF warning must occur exactly once per CID Type 0C (OT) font object.")
    elif warning_policy.get("status") != "no-warning":
        raise ValueError("Empty pdffonts stderr must be recorded with no-warning status.")
    registered = payload.get("registered_source_fonts")
    if not isinstance(registered, list) or len(registered) != len(FONT_SOURCE_FACES):
        raise ValueError("Font audit must bind the five registered source font files.")
    faces = {str(item.get("face", "")) for item in registered if isinstance(item, dict)}
    if faces != FONT_SOURCE_FACES or any(not artifact_valid(root, item) for item in registered):
        raise ValueError("Registered source font whitelist is incomplete or hash-invalid.")
    registered_sha256 = sorted(str(item["sha256"]) for item in registered)
    observed_sha256 = payload.get("observed_source_font_sha256")
    if (
        len(set(registered_sha256)) != len(FONT_SOURCE_FACES)
        or not isinstance(observed_sha256, list)
        or sorted(observed_sha256) != registered_sha256
        or len(observed_sha256) != len(set(observed_sha256))
    ):
        raise ValueError("Observed source font SHA-256 set differs from the registered five-font whitelist.")


def validate_page_count_evidence(
    root: Path,
    bundle: dict[str, Any],
    evidence_path: Path,
    output: dict[str, Any],
) -> dict[str, Any]:
    run_id = str(bundle["run_id"])
    if evidence_path.resolve() != page_evidence_path(root, run_id).resolve():
        raise ValueError("Page-count evidence must be stored inside the immutable call-package directory.")
    evidence = load_json(evidence_path)
    if evidence.get("schema_version") != 2 or evidence.get("status") != "pass":
        raise ValueError("Page-count evidence schema or status is invalid.")
    if evidence.get("record_hash") != canonical_hash(evidence, omit=("record_hash",)):
        raise ValueError("Page-count evidence record hash is invalid.")
    if evidence.get("section") != bundle.get("section") or evidence.get("run_id") != run_id:
        raise ValueError("Page-count evidence section or run ID differs from the frozen call package.")
    if evidence.get("source") != output or not artifact_valid(root, evidence.get("source")):
        raise ValueError("Page-count evidence does not bind the current writer output.")
    page_budget = bundle.get("section_contract", {}).get("page_budget", {})
    template_path = str(page_budget.get("template_path", ""))
    if evidence.get("template", {}).get("path") != template_path or not artifact_valid(root, evidence.get("template")):
        raise ValueError("Page-count evidence does not bind the registered rendering template.")
    if not artifact_valid(root, evidence.get("compiled_source")):
        raise ValueError("Page-count evidence does not bind the exact compiled source artifact.")
    compiled_source_path, _ = workspace_path(root, str(evidence["compiled_source"]["path"]))
    if not artifact_valid(root, evidence.get("class_file")):
        raise ValueError("Page-count evidence does not bind the actual document-class file.")
    document_class = evidence.get("document_class")
    if not (
        isinstance(document_class, dict)
        and str(document_class.get("name", "")).strip()
        and isinstance(document_class.get("options"), list)
        and all(isinstance(item, str) and item.strip() for item in document_class["options"])
    ):
        raise ValueError("Page-count evidence must record the actual document class and options.")
    class_file_path, _ = workspace_path(root, str(evidence["class_file"]["path"]))
    if class_file_path.stem != str(document_class["name"]).strip():
        raise ValueError("Recorded document class name differs from the bound class file.")
    typography_contract = page_budget.get("typography")
    if not isinstance(typography_contract, dict):
        raise ValueError("Frozen section request lacks the registered typography contract.")
    profile = load_json(root / "00-admin" / "quality-profile.json")
    paper = profile.get("paper", {}) if isinstance(profile, dict) else {}
    registered_keys = {
        "body": "minimum_body_font_pt",
        "table": "minimum_table_font_pt",
        "caption": "minimum_caption_font_pt",
    }
    try:
        registered = {kind: float(paper.get(key, 0) or 0) for kind, key in registered_keys.items()}
        frozen = {kind: float(typography_contract.get(key, 0) or 0) for kind, key in registered_keys.items()}
        observed_raw = evidence.get("minimum_observed_font_pt", {})
        observed = {kind: float(observed_raw.get(kind, 0) or 0) for kind in registered_keys}
    except (AttributeError, TypeError, ValueError) as error:
        raise ValueError("Page-count typography values must be numeric.") from error
    if min(registered.values()) <= 0 or frozen != registered:
        raise ValueError("Frozen section typography differs from the current registered quality profile.")
    undersized = {
        kind: {"observed": observed[kind], "required": registered[kind]}
        for kind in registered
        if observed[kind] < registered[kind]
    }
    if undersized:
        raise ValueError(f"Rendered section font size is below the registered minimum: {undersized}")
    font_audit_item = evidence.get("font_settings_audit")
    if not artifact_valid(root, font_audit_item):
        raise ValueError("Page-count evidence font-settings audit is missing or hash-invalid.")
    font_audit_path_value, _ = workspace_path(root, str(font_audit_item["path"]))
    if font_audit_path_value.resolve() != font_settings_audit_path(root, run_id).resolve():
        raise ValueError("Font-settings audit must use the canonical call-package path.")
    font_audit = load_json(font_audit_path_value)
    if not (
        font_audit.get("schema_version") == 2
        and font_audit.get("status") == "pass"
        and font_audit.get("run_id") == run_id
        and font_audit.get("section") == bundle.get("section")
        and font_audit.get("compiled_source") == evidence.get("compiled_source")
        and font_audit.get("template") == evidence.get("template")
        and font_audit.get("class_file") == evidence.get("class_file")
        and font_audit.get("document_class") == document_class
        and font_audit.get("minimum_observed_font_pt") == evidence.get("minimum_observed_font_pt")
        and str(font_audit.get("measurement_method", "")).strip()
        and font_audit.get("record_hash") == canonical_hash(font_audit, omit=("record_hash",))
    ):
        raise ValueError("Font-settings audit is internally inconsistent or not bound to the render evidence.")
    validate_font_tool_audit(root, font_audit.get("font_tool_audit"))
    if not artifact_valid(root, evidence.get("rendered_pdf")):
        raise ValueError("Page-count evidence rendered PDF is missing or hash-invalid.")
    pdf_path, _ = workspace_path(root, str(evidence["rendered_pdf"]["path"]))
    actual_pages = pdf_page_count(pdf_path)
    recorded_pages = int(evidence.get("rendered_pages", 0) or 0)
    maximum_pages = float(page_budget.get("maximum_pages", 0) or 0)
    if actual_pages != recorded_pages:
        raise ValueError(f"Page-count evidence reports {recorded_pages} pages but the PDF contains {actual_pages}.")
    effective_pages, span_receipt_path, measured_at = validate_section_span(
        root, evidence, compiled_source_path, actual_pages
    )
    if float(evidence.get("maximum_pages", 0) or 0) != maximum_pages:
        raise ValueError("Page-count evidence maximum differs from the canonical section request.")
    if effective_pages > maximum_pages + 1e-9:
        raise ValueError(
            f"Rendered section has {effective_pages:g} effective pages and exceeds its {maximum_pages:g}-page budget."
        )
    verifier_role = str(evidence.get("verified_by_role", ""))
    if verifier_role not in {"reviewer", "captain"}:
        raise ValueError("Page-count evidence must be verified by a registered reviewer or captain.")
    verifier = str(evidence.get("verified_by_agent_id", ""))
    require_registered_agent(root, verifier, verifier_role)
    if verifier == bundle.get("writer_agent_id"):
        raise ValueError("Writer cannot self-verify rendered page-count evidence.")
    audit_role = str(font_audit.get("audited_by_role", ""))
    audit_agent = str(font_audit.get("audited_by_agent_id", ""))
    if audit_role not in {"reviewer", "captain"}:
        raise ValueError("Font-settings audit must be performed by a reviewer or captain.")
    require_registered_agent(root, audit_agent, audit_role)
    if audit_agent == bundle.get("writer_agent_id"):
        raise ValueError("Writer cannot self-audit render font settings.")
    rendered_at = parse_utc(str(evidence.get("rendered_at", "")))
    audited_at = parse_utc(str(font_audit.get("audited_at", "")))
    output_path_value, _ = workspace_path(root, str(output["path"]))
    output_time = datetime.fromtimestamp(output_path_value.stat().st_mtime, timezone.utc)
    if (
        rendered_at + timedelta(seconds=1) < output_time
        or audited_at + timedelta(seconds=1) < output_time
        or measured_at + timedelta(seconds=1) < output_time
    ):
        raise ValueError("Render, font-audit, or section-span evidence timestamp predates the completed writer output.")
    if compiled_source_path.stat().st_mtime_ns < output_path_value.stat().st_mtime_ns:
        raise ValueError("Bound compiled source predates the completed writer output.")
    if font_audit_path_value.stat().st_mtime_ns < output_path_value.stat().st_mtime_ns:
        raise ValueError("Font-settings audit file predates the completed writer output.")
    if span_receipt_path.stat().st_mtime_ns < output_path_value.stat().st_mtime_ns:
        raise ValueError("Section-span measurement receipt predates the completed writer output.")
    if evidence_path.stat().st_mtime_ns < output_path_value.stat().st_mtime_ns:
        raise ValueError("Page-count evidence file predates the completed writer output.")
    if not str(evidence.get("render_command", "")).strip() or int(evidence.get("exit_code", -1)) != 0:
        raise ValueError("Page-count evidence lacks a successful registered render command.")
    return evidence


def complete(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root).expanduser().resolve()
    validate_id(args.run_id, "run_id")
    target_bundle = package_path(root, args.run_id)
    bundle = load_json(target_bundle)
    verify_bundle(root, bundle, target_bundle)
    if args.writer_agent_id != bundle["writer_agent_id"]:
        raise ValueError("Completion writer agent does not match the frozen call package.")
    require_registered_agent(root, args.writer_agent_id, "writer")

    output_path, output_relative = workspace_path(root, args.output_file)
    if output_relative != bundle["draft_output"]["path"]:
        raise ValueError("Completion output does not match the frozen draft_output path.")
    if output_path.stat().st_mtime_ns <= target_bundle.stat().st_mtime_ns:
        raise ValueError("Draft output predates or is not later than the frozen call package.")
    output = artifact(root, output_relative)

    record_path, record_relative = workspace_path(root, args.invocation_record)
    record, invocation_id = validate_invocation_record(root, bundle, record_path, output)
    page_record_path, page_record_relative = workspace_path(root, args.page_count_evidence)
    validate_page_count_evidence(root, bundle, page_record_path, output)
    frozen_inputs = sorted((item["path"], item["sha256"]) for item in bundle["accepted_inputs"])

    payload = {
        "schema_version": 2,
        "run_id": args.run_id,
        "section": bundle["section"],
        "writer_agent_id": bundle["writer_agent_id"],
        "bundle": {"path": target_bundle.relative_to(root).as_posix(), "sha256": sha256(target_bundle), "bundle_hash": bundle["bundle_hash"]},
        "invocation": {"path": record_relative, "sha256": sha256(record_path), "invocation_id": invocation_id},
        "page_count_evidence": {"path": page_record_relative, "sha256": sha256(page_record_path)},
        "accepted_inputs": [{"path": path, "sha256": digest} for path, digest in frozen_inputs],
        "output": output,
        "supersedes": bundle.get("supersedes"),
        "completed_at": now_utc(),
        "status": "complete",
    }
    atomic_write_json(receipt_path(root, args.run_id), payload)
    return payload


def verify_prompt_receipt(root: Path, payload: object) -> dict[str, Any] | None:
    if not isinstance(payload, dict) or payload.get("schema_version") != 2 or payload.get("status") != "complete":
        return None
    try:
        run_id = str(payload.get("run_id", ""))
        validate_id(run_id, "run_id")
        bundle_item = payload.get("bundle")
        invocation_item = payload.get("invocation")
        page_item = payload.get("page_count_evidence")
        output = payload.get("output")
        if not artifact_valid(root, bundle_item) or not artifact_valid(root, invocation_item) or not artifact_valid(root, page_item) or not artifact_valid(root, output):
            return None
        bundle_path_value, _ = workspace_path(root, str(bundle_item["path"]))
        bundle = load_json(bundle_path_value)
        verify_bundle(root, bundle, bundle_path_value)
        if bundle_item.get("bundle_hash") != bundle.get("bundle_hash"):
            return None
        record_path_value, _ = workspace_path(root, str(invocation_item["path"]))
        record, invocation_id = validate_invocation_record(root, bundle, record_path_value, output)
        if invocation_id != invocation_item.get("invocation_id"):
            return None
        page_path_value, _ = workspace_path(root, str(page_item["path"]))
        validate_page_count_evidence(root, bundle, page_path_value, output)
        expected_inputs = sorted((item["path"], item["sha256"]) for item in bundle["accepted_inputs"])
        receipt_inputs = payload.get("accepted_inputs", [])
        actual_inputs = sorted((str(item.get("path", "")), str(item.get("sha256", ""))) for item in receipt_inputs if isinstance(item, dict))
        if actual_inputs != expected_inputs or len(actual_inputs) != len(receipt_inputs):
            return None
        if payload.get("writer_agent_id") != bundle.get("writer_agent_id") or payload.get("section") != bundle.get("section"):
            return None
        if str(output.get("path", "")) != exact_draft_path(str(bundle.get("section", "")), run_id):
            return None
        if Path(root / str(output["path"])).stat().st_mtime_ns <= bundle_path_value.stat().st_mtime_ns:
            return None
        return payload
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(
        description="Freeze a writer invocation before generation, then bind its completion evidence."
    )
    sub = main.add_subparsers(dest="command", required=True)
    compile_parser = sub.add_parser("compile-request", help="Compile the unique registered Markdown request into executable JSON.")
    compile_parser.add_argument("--root", required=True)
    compile_parser.add_argument("--section", required=True)
    review_parser = sub.add_parser("review-provenance", help="Record the required independent prompt-provenance review.")
    review_parser.add_argument("--root", required=True)
    review_parser.add_argument("--review-id", required=True)
    review_parser.add_argument("--reviewer-agent-id", required=True)
    approve_parser = sub.add_parser("approve-provenance", help="Approve prompt provenance after an independent passing review.")
    approve_parser.add_argument("--root", required=True)
    approve_parser.add_argument("--approval-id", required=True)
    approve_parser.add_argument("--captain-agent-id", required=True)
    freeze_parser = sub.add_parser("freeze", help="Create an immutable pre-invocation call package.")
    freeze_parser.add_argument("--root", required=True)
    freeze_parser.add_argument("--run-id", required=True)
    freeze_parser.add_argument("--section", required=True)
    freeze_parser.add_argument("--writer-agent-id", required=True)
    freeze_parser.add_argument("--request-file", required=True)
    freeze_parser.add_argument("--accepted-input-manifest", required=True)
    freeze_parser.add_argument("--output-file", required=True)
    freeze_parser.add_argument("--system-prompt", default=CANONICAL_PROMPT)
    freeze_parser.add_argument("--nonce", default=None)
    freeze_parser.add_argument("--supersedes-run-id", default=None)

    for name in ("complete", "record"):
        complete_parser = sub.add_parser(
            name,
            help="Complete a frozen call package; 'record' is a compatibility alias.",
        )
        complete_parser.add_argument("--root", required=True)
        complete_parser.add_argument("--run-id", required=True)
        complete_parser.add_argument("--writer-agent-id", required=True)
        complete_parser.add_argument("--output-file", required=True)
        complete_parser.add_argument("--invocation-record", required=True)
        complete_parser.add_argument("--page-count-evidence", required=True)
    return main


def main() -> int:
    args = parser().parse_args()
    try:
        handlers = {
            "compile-request": compile_registered_request,
            "review-provenance": independent_review_provenance,
            "approve-provenance": captain_approve_provenance,
            "freeze": freeze,
            "complete": complete,
            "record": complete,
        }
        payload = handlers[args.command](args)
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
