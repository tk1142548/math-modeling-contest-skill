from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from record_translation_run import receipt_path, verify_translation_receipt
from translation_contract import section_fidelity
from workflow_evidence import atomic_replace_json, canonical_hash, load_json, sha256, workspace_path


def verify_workspace(root: Path) -> dict[str, Any]:
    state = load_json(root / "00-admin" / "project-state.json")
    profile = load_json(root / "00-admin" / "quality-profile.json")
    required = profile.get("translation", {}).get("required_sections")
    if not isinstance(required, list) or not required:
        raise ValueError("quality-profile.json must define the nonempty translation.required_sections list.")
    required_sections = [str(item) for item in required]
    sections: dict[str, Any] = {}
    digest_artifacts: list[dict[str, str]] = []
    for section in required_sections:
        receipt_file = receipt_path(root, section)
        if not receipt_file.is_file():
            sections[section] = {"passed": False, "error": "translation receipt missing"}
            continue
        try:
            receipt = load_json(receipt_file)
            valid = verify_translation_receipt(root, receipt)
            if valid is None:
                sections[section] = {"passed": False, "error": "translation receipt invalid"}
                continue
            request_file, _ = workspace_path(root, str(valid["request"]["path"]))
            request = load_json(request_file)
            source_file, _ = workspace_path(root, str(valid["source"]["path"]))
            output_file, _ = workspace_path(root, str(valid["output"]["path"]))
            glossary_file, _ = workspace_path(root, str(request["glossary"]["path"]))
            fidelity = section_fidelity(
                source_file.read_text(encoding="utf-8"),
                output_file.read_text(encoding="utf-8"),
                glossary_file.read_text(encoding="utf-8-sig"),
            )
            sections[section] = {
                **fidelity,
                "translator_agent_id": valid["translator_agent_id"],
                "reviewer_agent_id": valid["reviewer_agent_id"],
                "writer_agent_id": valid["writer_agent_id"],
                "source": valid["source"],
                "output": valid["output"],
                "receipt": {"path": receipt_file.relative_to(root).as_posix(), "sha256": sha256(receipt_file)},
            }
            digest_artifacts.extend(
                [
                    {"path": receipt_file.relative_to(root).as_posix(), "sha256": sha256(receipt_file)},
                    {"path": request_file.relative_to(root).as_posix(), "sha256": sha256(request_file)},
                    valid["source"],
                    valid["output"],
                ]
            )
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
            sections[section] = {"passed": False, "error": str(error)}
    payload: dict[str, Any] = {
        "schema_version": 2,
        "language_mode": state.get("language_mode"),
        "required_sections": required_sections,
        "sections": sections,
        "all_receipts_present": set(sections) == set(required_sections) and all("error" not in item for item in sections.values()),
    }
    payload["passed"] = bool(required_sections) and payload["all_receipts_present"] and all(item.get("passed") for item in sections.values())
    payload["verification_digest"] = canonical_hash(
        {"required_sections": required_sections, "artifacts": sorted(digest_artifacts, key=lambda item: (item["path"], item["sha256"]))}
    )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify strict section-level Chinese-to-English translation fidelity and receipts."
    )
    parser.add_argument("--root", required=True)
    parser.add_argument("--write-report", action="store_true")
    args = parser.parse_args()
    try:
        root = Path(args.root).expanduser().resolve()
        payload = verify_workspace(root)
        if args.write_report:
            atomic_replace_json(root / "06-translator" / "translation-fidelity-report.json", payload)
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 0 if payload["passed"] else 2
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
