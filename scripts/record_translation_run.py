from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
import sys
from typing import Any

from record_prompt_run import verify_prompt_receipt
from translation_contract import source_token_snapshot
from workflow_evidence import (
    artifact,
    artifact_valid,
    atomic_write_json,
    canonical_hash,
    load_json,
    now_utc,
    parse_utc,
    require_registered_agent,
    sha256,
    validate_id,
    workspace_path,
)


INSTRUCTION_PATH = "06-translator/requests/translation-agent-instruction.txt"
REQUEST_TEMPLATE_PATH = "06-translator/requests/translation-request-template.txt"
TERMINOLOGY_PATH = "01-shared/terminology-ledger.csv"
BIBLIOGRAPHY_PATH = "01-shared/literature/refs.bib"
FUTURE_TOLERANCE = timedelta(minutes=5)


def output_path(section: str) -> str:
    return f"06-translator/section-drafts/{section}.tex"


def request_path(root: Path, section: str) -> Path:
    return root / "06-translator" / "requests" / f"{section}.request.json"


def invocation_path(root: Path, section: str) -> Path:
    return root / "06-translator" / "requests" / f"{section}.invocation.json"


def token_manifest_path(root: Path, section: str) -> Path:
    return root / "06-translator" / "requests" / f"{section}.source-tokens.json"


def label_registry_path(root: Path, section: str) -> Path:
    return root / "06-translator" / "requests" / f"{section}.label-registry.json"


def receipt_path(root: Path, section: str) -> Path:
    return root / "06-translator" / "receipts" / f"{section}.receipt.json"


def validate_source_review(root: Path, raw: str, section: str, source: dict[str, Any], writer: str, translator: str) -> tuple[dict[str, Any], dict[str, Any]]:
    path, relative = workspace_path(root, raw)
    payload = load_json(path)
    if payload.get("schema_version") != 1 or payload.get("status") != "pass" or payload.get("section") != section:
        raise ValueError("Chinese source review record schema, status, or section is invalid.")
    if payload.get("record_hash") != canonical_hash(payload, omit=("record_hash",)):
        raise ValueError("Chinese source review record hash is invalid.")
    reviewer = str(payload.get("reviewer_agent_id", ""))
    require_registered_agent(root, reviewer, "reviewer")
    if reviewer in {writer, translator}:
        raise ValueError("Writer, Chinese-source reviewer, and translator must be three distinct agents.")
    if payload.get("source") != source or not artifact_valid(root, payload.get("source")):
        raise ValueError("Chinese source review does not bind the exact writer output.")
    reviewed = parse_utc(str(payload.get("reviewed_at", "")))
    source_path_value, _ = workspace_path(root, str(source["path"]))
    source_time = datetime.fromtimestamp(source_path_value.stat().st_mtime, timezone.utc)
    if reviewed + timedelta(seconds=1) < source_time:
        raise ValueError("Chinese source review timestamp predates the writer output.")
    return payload, artifact(root, relative)


def validate_context_manifest(root: Path, raw: str, section: str) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    path, relative = workspace_path(root, raw)
    payload = load_json(path)
    if payload.get("schema_version") != 1 or payload.get("status") != "accepted" or payload.get("section") != section:
        raise ValueError("Translation context manifest schema, status, or section is invalid.")
    if payload.get("manifest_hash") != canonical_hash(payload, omit=("manifest_hash",)):
        raise ValueError("Translation context manifest hash is invalid.")
    values = payload.get("accepted_context")
    if not isinstance(values, list) or not values:
        raise ValueError("Translation context manifest must bind a nonempty accepted_context list.")
    frozen: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in values:
        if not isinstance(item, dict) or not artifact_valid(root, item):
            raise ValueError("Translation context manifest contains a missing or hash-invalid artifact.")
        relative_item = str(item["path"])
        if relative_item in seen:
            raise ValueError("Translation context manifest contains duplicate paths.")
        seen.add(relative_item)
        frozen.append(artifact(root, relative_item, include_content=True))
    return payload, artifact(root, relative), frozen


def verify_translation_request(root: Path, payload: dict[str, Any], path: Path | None = None) -> None:
    if payload.get("schema_version") != 2 or payload.get("request_status") != "frozen-for-translation":
        raise ValueError("Translation request schema or status is invalid.")
    if payload.get("request_hash") != canonical_hash(payload, omit=("request_hash",)):
        raise ValueError("Translation request hash is invalid.")
    section = str(payload.get("section", ""))
    translator = str(payload.get("translator_agent_id", ""))
    reviewer = str(payload.get("reviewer_agent_id", ""))
    writer = str(payload.get("writer_agent_id", ""))
    validate_id(section, "section")
    require_registered_agent(root, translator, "translator")
    require_registered_agent(root, reviewer, "reviewer")
    require_registered_agent(root, writer, "writer")
    if len({translator, reviewer, writer}) != 3:
        raise ValueError("Writer, Chinese-source reviewer, and translator must be three distinct agents.")
    if not str(payload.get("source", {}).get("path", "")).startswith(f"05-writer/section-drafts/{section}/"):
        raise ValueError("Translation source must use the versioned canonical writer section path.")
    if payload.get("draft_output", {}).get("path") != output_path(section):
        raise ValueError("Translation output must use the canonical 06-translator/section-drafts path.")
    fixed_paths = {
        "instruction": INSTRUCTION_PATH,
        "request_template": REQUEST_TEMPLATE_PATH,
        "terminology_ledger": TERMINOLOGY_PATH,
        "bibliography": BIBLIOGRAPHY_PATH,
    }
    for key, expected in fixed_paths.items():
        if payload.get(key, {}).get("path") != expected:
            raise ValueError(f"Translation request control path is not canonical: {key}")
    if not str(payload.get("glossary", {}).get("path", "")).startswith("06-translator/glossary/"):
        raise ValueError("Translation glossary must be stored under 06-translator/glossary/.")
    required_artifacts = (
        "source",
        "glossary",
        "instruction",
        "request_template",
        "writer_prompt_receipt",
        "source_review",
        "terminology_ledger",
        "bibliography",
        "context_manifest",
        "source_token_manifest",
        "label_registry",
    )
    for key in required_artifacts:
        if not artifact_valid(root, payload.get(key)):
            raise ValueError(f"Translation request artifact is hash-invalid: {key}")
    writer_receipt_path, _ = workspace_path(root, str(payload["writer_prompt_receipt"]["path"]))
    writer_receipt = verify_prompt_receipt(root, load_json(writer_receipt_path))
    if writer_receipt is None or writer_receipt.get("section") != section or writer_receipt.get("writer_agent_id") != writer:
        raise ValueError("Translation request writer receipt is invalid, wrong-section, or wrong-writer.")
    if writer_receipt.get("output") != payload.get("source"):
        raise ValueError("Translation source is not the exact output bound by the writer receipt.")
    review_payload = load_json(root / str(payload["source_review"]["path"]))
    if review_payload.get("reviewer_agent_id") != reviewer or review_payload.get("source") != payload.get("source"):
        raise ValueError("Translation source review identity or source binding is invalid.")
    context_payload = load_json(root / str(payload["context_manifest"]["path"]))
    current_context = context_payload.get("accepted_context", [])
    frozen_context = payload.get("accepted_context", [])
    if [(item.get("path"), item.get("sha256")) for item in current_context] != [(item.get("path"), item.get("sha256")) for item in frozen_context]:
        raise ValueError("Frozen translation context differs from its manifest.")
    if not all(artifact_valid(root, item) for item in frozen_context):
        raise ValueError("Frozen translation context contains a hash-invalid artifact.")
    source_file, _ = workspace_path(root, str(payload["source"]["path"]))
    current_tokens = source_token_snapshot(source_file.read_text(encoding="utf-8"))
    token_payload = load_json(root / str(payload["source_token_manifest"]["path"]))
    if token_payload != current_tokens:
        raise ValueError("Source-token manifest no longer equals the exact Chinese source.")
    expected_labels = {
        "schema_version": 1,
        "section": section,
        "labels_ordered": current_tokens["labels_ordered"],
        "references_ordered": current_tokens["references_ordered"],
        "citation_keys_ordered": current_tokens["citation_keys_ordered"],
        "file_paths_ordered": current_tokens["file_paths_ordered"],
    }
    if load_json(root / str(payload["label_registry"]["path"])) != expected_labels:
        raise ValueError("Translation label/path registry no longer equals the exact Chinese source.")
    created = parse_utc(str(payload.get("created_at", "")))
    if created > datetime.now(timezone.utc) + FUTURE_TOLERANCE:
        raise ValueError("Translation request creation time is in the future beyond tolerance.")
    if not isinstance(payload.get("nonce"), str) or len(payload["nonce"]) < 16:
        raise ValueError("Translation request nonce is missing or too short.")
    if path is not None and path.resolve() != request_path(root, section).resolve():
        raise ValueError("Translation request is not stored at its canonical path.")


def freeze(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root).expanduser().resolve()
    validate_id(args.section, "section")
    require_registered_agent(root, args.translator_agent_id, "translator")
    target = request_path(root, args.section)
    if target.exists():
        raise FileExistsError(f"Immutable translation request already exists: {target}")
    source, source_relative = workspace_path(root, args.source_file)
    output, output_relative = workspace_path(root, args.output_file, must_exist=False)
    if output_relative != output_path(args.section):
        raise ValueError(f"Translation output must be exactly {output_path(args.section)!r}.")
    if output.exists():
        raise ValueError("Translation output already exists; freeze the request before translation.")
    writer_receipt_path, _ = workspace_path(root, args.writer_prompt_receipt)
    verified_writer_receipt = verify_prompt_receipt(root, load_json(writer_receipt_path))
    if verified_writer_receipt is None or verified_writer_receipt.get("section") != args.section:
        raise ValueError("Writer prompt receipt is invalid or belongs to a different section.")
    writer_agent_id = str(verified_writer_receipt.get("writer_agent_id", ""))
    if verified_writer_receipt.get("output", {}).get("path") != source_relative:
        raise ValueError("Translation source is not the exact versioned output in the writer receipt.")
    source_artifact = artifact(root, source_relative)
    review_payload, review_artifact = validate_source_review(
        root, args.source_review_record, args.section, source_artifact, writer_agent_id, args.translator_agent_id
    )
    context_payload, context_artifact, accepted_context = validate_context_manifest(root, args.context_manifest, args.section)
    nonce = args.nonce or secrets.token_hex(24)
    if len(nonce) < 16:
        raise ValueError("--nonce must contain at least 16 characters.")
    tokens = source_token_snapshot(source.read_text(encoding="utf-8"))
    atomic_write_json(token_manifest_path(root, args.section), tokens)
    labels = {
        "schema_version": 1,
        "section": args.section,
        "labels_ordered": tokens["labels_ordered"],
        "references_ordered": tokens["references_ordered"],
        "citation_keys_ordered": tokens["citation_keys_ordered"],
        "file_paths_ordered": tokens["file_paths_ordered"],
    }
    atomic_write_json(label_registry_path(root, args.section), labels)
    payload: dict[str, Any] = {
        "schema_version": 2,
        "request_status": "frozen-for-translation",
        "section": args.section,
        "translator_agent_id": args.translator_agent_id,
        "reviewer_agent_id": review_payload["reviewer_agent_id"],
        "writer_agent_id": writer_agent_id,
        "created_at": now_utc(),
        "nonce": nonce,
        "source": source_artifact,
        "glossary": artifact(root, args.glossary),
        "instruction": artifact(root, INSTRUCTION_PATH),
        "request_template": artifact(root, REQUEST_TEMPLATE_PATH),
        "writer_prompt_receipt": artifact(root, args.writer_prompt_receipt),
        "source_review": review_artifact,
        "terminology_ledger": artifact(root, TERMINOLOGY_PATH),
        "bibliography": artifact(root, BIBLIOGRAPHY_PATH),
        "context_manifest": context_artifact,
        "accepted_context": accepted_context,
        "source_token_manifest": artifact(root, token_manifest_path(root, args.section).relative_to(root).as_posix()),
        "label_registry": artifact(root, label_registry_path(root, args.section).relative_to(root).as_posix()),
        "draft_output": {"path": output_relative},
    }
    payload["request_hash"] = canonical_hash(payload)
    atomic_write_json(target, payload)
    verify_translation_request(root, payload, target)
    return payload


def validate_translation_invocation(root: Path, request: dict[str, Any], record_path: Path, output_artifact: dict[str, Any]) -> tuple[dict[str, Any], str]:
    section = str(request["section"])
    if record_path.resolve() != invocation_path(root, section).resolve():
        raise ValueError("Translation invocation record must use the canonical request directory path.")
    invocation = load_json(record_path)
    if invocation.get("schema_version") != 1 or invocation.get("status") != "completed":
        raise ValueError("Translation invocation record schema or status is invalid.")
    invocation_id = str(invocation.get("invocation_id", ""))
    validate_id(invocation_id, "invocation_id")
    if invocation.get("request_hash") != request["request_hash"] or invocation.get("request_nonce") != request["nonce"]:
        raise ValueError("Translation invocation record is not bound to the frozen request.")
    if invocation.get("translator_agent_id") != request["translator_agent_id"] or invocation.get("section") != section:
        raise ValueError("Translation invocation identity or section does not match the frozen request.")
    if invocation.get("source") != request["source"] or invocation.get("output") != output_artifact:
        raise ValueError("Translation invocation source or output does not match current artifacts.")
    started = parse_utc(str(invocation.get("started_at", "")))
    finished = parse_utc(str(invocation.get("completed_at", "")))
    if started < parse_utc(request["created_at"]) or finished < started:
        raise ValueError("Translation invocation timestamps are inconsistent with the frozen request.")
    if finished > datetime.now(timezone.utc) + FUTURE_TOLERANCE:
        raise ValueError("Translation completion time is in the future beyond tolerance.")
    output_file, _ = workspace_path(root, str(output_artifact["path"]))
    if output_file.stat().st_mtime_ns <= request_path(root, section).stat().st_mtime_ns:
        raise ValueError("Translation output predates or is not later than the frozen request.")
    if record_path.stat().st_mtime_ns < output_file.stat().st_mtime_ns:
        raise ValueError("Translation invocation record was not finalized after the output.")
    return invocation, invocation_id


def complete(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root).expanduser().resolve()
    validate_id(args.section, "section")
    target_request = request_path(root, args.section)
    request = load_json(target_request)
    verify_translation_request(root, request, target_request)
    if request.get("translator_agent_id") != args.translator_agent_id:
        raise ValueError("Completion translator does not match the frozen request.")
    output, output_relative = workspace_path(root, args.output_file)
    if output_relative != request["draft_output"]["path"]:
        raise ValueError("Translation output does not match the frozen request.")
    if output.stat().st_mtime_ns <= target_request.stat().st_mtime_ns:
        raise ValueError("Translation output predates or is not later than the frozen request.")
    output_artifact = artifact(root, output_relative)
    record, record_relative = workspace_path(root, args.invocation_record)
    invocation, invocation_id = validate_translation_invocation(root, request, record, output_artifact)
    payload = {
        "schema_version": 2,
        "section": args.section,
        "translator_agent_id": request["translator_agent_id"],
        "reviewer_agent_id": request["reviewer_agent_id"],
        "writer_agent_id": request["writer_agent_id"],
        "request": {"path": target_request.relative_to(root).as_posix(), "sha256": sha256(target_request), "request_hash": request["request_hash"]},
        "invocation": {"path": record_relative, "sha256": sha256(record), "invocation_id": invocation_id},
        "source": request["source"],
        "output": output_artifact,
        "completed_at": now_utc(),
        "status": "complete",
    }
    atomic_write_json(receipt_path(root, args.section), payload)
    return payload


def verify_translation_receipt(root: Path, payload: object) -> dict[str, Any] | None:
    if not isinstance(payload, dict) or payload.get("schema_version") != 2 or payload.get("status") != "complete":
        return None
    try:
        section = str(payload.get("section", ""))
        validate_id(section, "section")
        for key in ("request", "invocation", "source", "output"):
            if not artifact_valid(root, payload.get(key)):
                return None
        request_file, _ = workspace_path(root, str(payload["request"]["path"]))
        request = load_json(request_file)
        verify_translation_request(root, request, request_file)
        if payload["request"].get("request_hash") != request.get("request_hash"):
            return None
        invocation_file, _ = workspace_path(root, str(payload["invocation"]["path"]))
        invocation, invocation_id = validate_translation_invocation(root, request, invocation_file, payload["output"])
        if invocation_id != payload["invocation"].get("invocation_id"):
            return None
        if any(payload.get(key) != request.get(key) for key in ("translator_agent_id", "reviewer_agent_id", "writer_agent_id")):
            return None
        if len({payload["translator_agent_id"], payload["reviewer_agent_id"], payload["writer_agent_id"]}) != 3:
            return None
        return payload
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(description="Freeze and complete one strict section-level translation request.")
    sub = main.add_subparsers(dest="command", required=True)
    freeze_parser = sub.add_parser("freeze")
    freeze_parser.add_argument("--root", required=True)
    freeze_parser.add_argument("--section", required=True)
    freeze_parser.add_argument("--translator-agent-id", required=True)
    freeze_parser.add_argument("--source-file", required=True)
    freeze_parser.add_argument("--output-file", required=True)
    freeze_parser.add_argument("--glossary", required=True)
    freeze_parser.add_argument("--writer-prompt-receipt", required=True)
    freeze_parser.add_argument("--source-review-record", required=True)
    freeze_parser.add_argument("--context-manifest", required=True)
    freeze_parser.add_argument("--nonce", default=None)
    complete_parser = sub.add_parser("complete")
    complete_parser.add_argument("--root", required=True)
    complete_parser.add_argument("--section", required=True)
    complete_parser.add_argument("--translator-agent-id", required=True)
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
