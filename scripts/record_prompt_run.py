from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
import sys
from typing import Any

from workflow_evidence import (
    artifact,
    artifact_valid,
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


CANONICAL_PROMPT = "05-writer/prompts/ai-writing-prompts.txt"
PROMPT_PROVENANCE = "05-writer/prompts/prompt-adaptation-manifest.json"
FUTURE_TOLERANCE = timedelta(minutes=5)


def exact_draft_path(section: str) -> str:
    return f"05-writer/section-drafts/{section}.tex"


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
    manifest_path, _ = workspace_path(root, PROMPT_PROVENANCE)
    manifest = load_json(manifest_path)
    if manifest.get("approval_status") != "approved":
        raise ValueError("Prompt adaptation manifest is not approved.")
    if manifest.get("privacy_scan", {}).get("status") != "passed":
        raise ValueError("Prompt adaptation manifest does not have a passing privacy scan.")
    canonical = manifest.get("canonical")
    if not isinstance(canonical, dict):
        raise ValueError("Prompt adaptation manifest lacks canonical prompt metadata.")
    if canonical.get("path") != CANONICAL_PROMPT or canonical.get("sha256") != prompt["sha256"]:
        raise ValueError("Canonical prompt path or hash does not match the approved adaptation manifest.")
    original = manifest.get("original")
    difference = manifest.get("difference")
    if not artifact_valid(root, original) or not artifact_valid(root, difference):
        raise ValueError("Original prompt or adaptation-difference evidence is missing or hash-invalid.")
    return prompt, artifact(root, PROMPT_PROVENANCE, include_content=True)


def validate_request(root: Path, raw: str, section: str) -> tuple[dict[str, Any], dict[str, Any]]:
    path, _ = workspace_path(root, raw)
    payload = load_json(path)
    if payload.get("request_status") != "frozen-for-invocation":
        raise ValueError("Structured section request must have request_status=frozen-for-invocation.")
    if payload.get("section") != section:
        raise ValueError("Structured section request section does not match --section.")
    if not isinstance(payload.get("request_text"), str) or not payload["request_text"].strip():
        raise ValueError("Structured section request must contain nonempty request_text.")
    return payload, artifact(root, raw, include_content=True)


def validate_accepted_manifest(
    root: Path,
    raw: str,
    section: str,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    path, _ = workspace_path(root, raw)
    manifest = load_json(path)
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
        require_registered_agent(root, accepted_by, str(row.get("accepted_by_role", "")).strip())
        evidence = artifact(root, str(row.get("path", "")), include_content=True)
        if row.get("path") != evidence["path"]:
            raise ValueError(f"Acceptance record path must be workspace-relative POSIX form: {evidence['path']!r}")
        if row.get("sha256") != evidence["sha256"]:
            raise ValueError(f"Acceptance record hash mismatch for {record_id!r}.")
        frozen = {**row, **evidence}
        record_map[record_id] = frozen
        frozen_records.append(frozen)

    frozen_inputs: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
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
        record_ids = row.get("acceptance_record_ids")
        if not isinstance(record_ids, list) or not record_ids:
            raise ValueError(f"Accepted input lacks acceptance_record_ids: {evidence['path']}")
        if any(str(record_id) not in record_map for record_id in record_ids):
            raise ValueError(f"Accepted input references an unknown acceptance record: {evidence['path']}")
        frozen_inputs.append({**row, **evidence, "acceptance_record_ids": [str(item) for item in record_ids]})

    return manifest, artifact(root, raw, include_content=True), frozen_inputs, frozen_records


def verify_bundle(root: Path, bundle: dict[str, Any], bundle_file: Path | None = None) -> None:
    if bundle.get("schema_version") != 2 or bundle.get("request_status") != "frozen-for-invocation":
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
    if bundle.get("draft_output", {}).get("path") != exact_draft_path(section):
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
    request_structured = bundle["request"].get("structured")
    manifest_structured = bundle["accepted_input_manifest"].get("structured")
    if request_structured != load_json(request_path_value):
        raise ValueError("Frozen structured request does not equal the current hash-bound request artifact.")
    if manifest_structured != load_json(manifest_path_value):
        raise ValueError("Frozen accepted-input manifest does not equal the current hash-bound manifest artifact.")
    manifest_inputs = manifest_structured.get("accepted_inputs", []) if isinstance(manifest_structured, dict) else []
    manifest_records = manifest_structured.get("acceptance_records", []) if isinstance(manifest_structured, dict) else []
    bundle_input_set = sorted((item["path"], item["sha256"], tuple(item.get("acceptance_record_ids", []))) for item in inputs)
    manifest_input_set = sorted((str(item.get("path", "")), str(item.get("sha256", "")), tuple(str(value) for value in item.get("acceptance_record_ids", []))) for item in manifest_inputs if isinstance(item, dict))
    if bundle_input_set != manifest_input_set or len(manifest_input_set) != len(manifest_inputs):
        raise ValueError("Frozen accepted_inputs are not exactly equal to the structured accepted-input manifest.")
    bundle_record_set = sorted((str(item.get("record_id", "")), item["path"], item["sha256"]) for item in records)
    manifest_record_set = sorted((str(item.get("record_id", "")), str(item.get("path", "")), str(item.get("sha256", ""))) for item in manifest_records if isinstance(item, dict))
    if bundle_record_set != manifest_record_set or len(manifest_record_set) != len(manifest_records):
        raise ValueError("Frozen acceptance_records are not exactly equal to the structured accepted-input manifest.")
    if bundle_file is not None and bundle_file.resolve() != package_path(root, run_id).resolve():
        raise ValueError("Frozen call package is not stored at its canonical immutable path.")


def freeze(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root).expanduser().resolve()
    validate_id(args.run_id, "run_id")
    validate_id(args.section, "section")
    require_registered_agent(root, args.writer_agent_id, "writer")
    prompt, provenance = validate_prompt_provenance(root, args.system_prompt)
    request_payload, request = validate_request(root, args.request_file, args.section)
    manifest_payload, manifest, inputs, records = validate_accepted_manifest(
        root, args.accepted_input_manifest, args.section
    )
    output_path, output_relative = workspace_path(root, args.output_file, must_exist=False)
    if output_relative != exact_draft_path(args.section):
        raise ValueError(
            f"Draft output must be exactly {exact_draft_path(args.section)!r}, got {output_relative!r}."
        )
    if output_path.exists():
        raise ValueError("Draft output already exists; the call package must be frozen before output creation.")
    target = package_path(root, args.run_id)
    if target.parent.exists() or target.exists():
        raise FileExistsError(f"Immutable call-package directory already exists: {target.parent}")
    nonce = args.nonce or secrets.token_hex(24)
    if len(nonce) < 16:
        raise ValueError("--nonce must contain at least 16 characters.")
    payload: dict[str, Any] = {
        "schema_version": 2,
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
        "draft_output": {"path": output_relative},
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
    frozen_inputs = sorted((item["path"], item["sha256"]) for item in bundle["accepted_inputs"])

    payload = {
        "schema_version": 2,
        "run_id": args.run_id,
        "section": bundle["section"],
        "writer_agent_id": bundle["writer_agent_id"],
        "bundle": {"path": target_bundle.relative_to(root).as_posix(), "sha256": sha256(target_bundle), "bundle_hash": bundle["bundle_hash"]},
        "invocation": {"path": record_relative, "sha256": sha256(record_path), "invocation_id": invocation_id},
        "accepted_inputs": [{"path": path, "sha256": digest} for path, digest in frozen_inputs],
        "output": output,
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
        output = payload.get("output")
        if not artifact_valid(root, bundle_item) or not artifact_valid(root, invocation_item) or not artifact_valid(root, output):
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
        expected_inputs = sorted((item["path"], item["sha256"]) for item in bundle["accepted_inputs"])
        receipt_inputs = payload.get("accepted_inputs", [])
        actual_inputs = sorted((str(item.get("path", "")), str(item.get("sha256", ""))) for item in receipt_inputs if isinstance(item, dict))
        if actual_inputs != expected_inputs or len(actual_inputs) != len(receipt_inputs):
            return None
        if payload.get("writer_agent_id") != bundle.get("writer_agent_id") or payload.get("section") != bundle.get("section"):
            return None
        if str(output.get("path", "")) != exact_draft_path(str(bundle.get("section", ""))):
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
    return main


def main() -> int:
    args = parser().parse_args()
    try:
        payload = freeze(args) if args.command == "freeze" else complete(args)
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
