from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
import sys
from typing import Any

from record_prompt_run import verify_prompt_receipt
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
FUTURE_TOLERANCE = timedelta(minutes=5)


def source_path(section: str) -> str:
    return f"05-writer/section-drafts/{section}.tex"


def output_path(section: str) -> str:
    return f"06-translator/translated-sections/{section}.tex"


def request_path(root: Path, section: str) -> Path:
    return root / "06-translator" / "requests" / f"{section}.request.json"


def invocation_path(root: Path, section: str) -> Path:
    return root / "06-translator" / "requests" / f"{section}.invocation.json"


def receipt_path(root: Path, section: str) -> Path:
    return root / "06-translator" / "receipts" / f"{section}.receipt.json"


def verify_translation_request(root: Path, payload: dict[str, Any], path: Path | None = None) -> None:
    if payload.get("schema_version") != 1 or payload.get("request_status") != "frozen-for-translation":
        raise ValueError("Translation request schema or status is invalid.")
    if payload.get("request_hash") != canonical_hash(payload, omit=("request_hash",)):
        raise ValueError("Translation request hash is invalid.")
    section = str(payload.get("section", ""))
    translator = str(payload.get("translator_agent_id", ""))
    writer = str(payload.get("writer_agent_id", ""))
    validate_id(section, "section")
    require_registered_agent(root, translator, "translator")
    require_registered_agent(root, writer, "writer")
    if translator == writer:
        raise ValueError("Translator must be independent from the source-section writer.")
    if payload.get("source", {}).get("path") != source_path(section):
        raise ValueError("Translation source must use the canonical section-drafts path.")
    if payload.get("draft_output", {}).get("path") != output_path(section):
        raise ValueError("Translation output must use the canonical translated-sections path.")
    if payload.get("instruction", {}).get("path") != INSTRUCTION_PATH:
        raise ValueError("Translation request must use the canonical translator instruction.")
    if payload.get("request_template", {}).get("path") != REQUEST_TEMPLATE_PATH:
        raise ValueError("Translation request must use the canonical translation request template.")
    if not str(payload.get("glossary", {}).get("path", "")).startswith("06-translator/glossary/"):
        raise ValueError("Translation glossary must be stored under 06-translator/glossary/.")
    for key in ("source", "glossary", "instruction", "request_template", "writer_prompt_receipt"):
        if not artifact_valid(root, payload.get(key)):
            raise ValueError(f"Translation request artifact is hash-invalid: {key}")
    writer_receipt_path, _ = workspace_path(root, str(payload["writer_prompt_receipt"]["path"]))
    writer_receipt = verify_prompt_receipt(root, load_json(writer_receipt_path))
    if writer_receipt is None or writer_receipt.get("section") != section:
        raise ValueError("Translation request writer receipt is invalid or belongs to another section.")
    expected_writer_receipt = root / "05-writer" / "prompt-runs" / f"{writer_receipt['run_id']}.json"
    if writer_receipt_path.resolve() != expected_writer_receipt.resolve():
        raise ValueError("Translation request writer receipt is not stored at its canonical path.")
    if writer_receipt.get("writer_agent_id") != writer:
        raise ValueError("Translation request writer identity does not match its writer receipt.")
    if writer_receipt.get("output") != payload.get("source"):
        raise ValueError("Translation source is not the exact output bound by the writer receipt.")
    created = parse_utc(str(payload.get("created_at", "")))
    if created > datetime.now(timezone.utc) + FUTURE_TOLERANCE:
        raise ValueError("Translation request creation time is in the future beyond the five-minute tolerance.")
    if not isinstance(payload.get("nonce"), str) or len(payload["nonce"]) < 16:
        raise ValueError("Translation request nonce is missing or too short.")
    if path is not None and path.resolve() != request_path(root, section).resolve():
        raise ValueError("Translation request is not stored at its canonical path.")


def freeze(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.root).expanduser().resolve()
    validate_id(args.section, "section")
    require_registered_agent(root, args.translator_agent_id, "translator")
    source, source_relative = workspace_path(root, args.source_file)
    if source_relative != source_path(args.section):
        raise ValueError(f"Translation source must be exactly {source_path(args.section)!r}.")
    output, output_relative = workspace_path(root, args.output_file, must_exist=False)
    if output_relative != output_path(args.section):
        raise ValueError(f"Translation output must be exactly {output_path(args.section)!r}.")
    if output.exists():
        raise ValueError("Translation output already exists; freeze the request before translation.")

    writer_receipt_path, _ = workspace_path(root, args.writer_prompt_receipt)
    writer_receipt = load_json(writer_receipt_path)
    verified_writer_receipt = verify_prompt_receipt(root, writer_receipt)
    if verified_writer_receipt is None or verified_writer_receipt.get("section") != args.section:
        raise ValueError("Writer prompt receipt is invalid or belongs to a different section.")
    writer_agent_id = str(verified_writer_receipt.get("writer_agent_id", ""))
    require_registered_agent(root, writer_agent_id, "writer")
    if writer_agent_id == args.translator_agent_id:
        raise ValueError("Translator must be independent from the source-section writer.")

    target = request_path(root, args.section)
    if target.exists():
        raise FileExistsError(f"Immutable translation request already exists: {target}")
    nonce = args.nonce or secrets.token_hex(24)
    if len(nonce) < 16:
        raise ValueError("--nonce must contain at least 16 characters.")
    payload: dict[str, Any] = {
        "schema_version": 1,
        "request_status": "frozen-for-translation",
        "section": args.section,
        "translator_agent_id": args.translator_agent_id,
        "writer_agent_id": writer_agent_id,
        "created_at": now_utc(),
        "nonce": nonce,
        "source": artifact(root, source_relative),
        "glossary": artifact(root, args.glossary),
        "instruction": artifact(root, INSTRUCTION_PATH),
        "request_template": artifact(root, REQUEST_TEMPLATE_PATH),
        "writer_prompt_receipt": artifact(root, args.writer_prompt_receipt),
        "draft_output": {"path": output_relative},
    }
    payload["request_hash"] = canonical_hash(payload)
    atomic_write_json(target, payload)
    return payload


def validate_translation_invocation(
    root: Path,
    request: dict[str, Any],
    record_path: Path,
    output_artifact: dict[str, Any],
) -> tuple[dict[str, Any], str]:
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
        raise ValueError("Translation completion time is in the future beyond the five-minute clock tolerance.")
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
    require_registered_agent(root, args.translator_agent_id, "translator")

    output, output_relative = workspace_path(root, args.output_file)
    if output_relative != request["draft_output"]["path"]:
        raise ValueError("Translation output does not match the frozen request.")
    if output.stat().st_mtime_ns <= target_request.stat().st_mtime_ns:
        raise ValueError("Translation output predates or is not later than the frozen request.")
    output_artifact = artifact(root, output_relative)

    record, record_relative = workspace_path(root, args.invocation_record)
    invocation, invocation_id = validate_translation_invocation(root, request, record, output_artifact)

    payload = {
        "schema_version": 1,
        "section": args.section,
        "translator_agent_id": request["translator_agent_id"],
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
    if not isinstance(payload, dict) or payload.get("schema_version") != 1 or payload.get("status") != "complete":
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
        invocation, invocation_id = validate_translation_invocation(
            root, request, invocation_file, payload["output"]
        )
        if invocation_id != payload["invocation"].get("invocation_id"):
            return None
        if payload.get("translator_agent_id") != request.get("translator_agent_id"):
            return None
        if payload.get("writer_agent_id") != request.get("writer_agent_id"):
            return None
        if payload.get("translator_agent_id") == payload.get("writer_agent_id"):
            return None
        return payload
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(description="Freeze and complete one section-level translation request.")
    sub = main.add_subparsers(dest="command", required=True)
    freeze_parser = sub.add_parser("freeze")
    freeze_parser.add_argument("--root", required=True)
    freeze_parser.add_argument("--section", required=True)
    freeze_parser.add_argument("--translator-agent-id", required=True)
    freeze_parser.add_argument("--source-file", required=True)
    freeze_parser.add_argument("--output-file", required=True)
    freeze_parser.add_argument("--glossary", required=True)
    freeze_parser.add_argument("--writer-prompt-receipt", required=True)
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
