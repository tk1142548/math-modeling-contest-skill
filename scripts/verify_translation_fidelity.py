from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Callable

from record_translation_run import receipt_path, verify_translation_receipt
from workflow_evidence import atomic_replace_json, canonical_hash, load_json, sha256, workspace_path


NUMBER_RE = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:[.,]\d+)*(?:[eE][-+]?\d+)?%?")
COMMAND_RE = re.compile(r"\\[A-Za-z@]+\*?")
SI_UNIT_RE = re.compile(r"\\(?:SI|si)\s*(?:\{[^{}]*\}\s*)?\{([^{}]+)\}")
PLAIN_UNIT_RE = re.compile(
    r"(?<![A-Za-z])(?:kg|mg|g|tonnes?|tons?|kt|Mt|mm|cm|km|m|s|min|h|d|days?|yr|years?|"
    r"W|kW|MW|GW|Wh|kWh|MWh|J|kJ|MJ|GJ|N|Pa|kPa|MPa|USD|CNY|RMB)(?![A-Za-z])"
)
LABEL_RE = re.compile(r"\\label\s*\{([^{}]+)\}")
REFERENCE_RE = re.compile(r"\\(?:ref|eqref|autoref|cref|Cref)\s*\{([^{}]+)\}")
CITATION_RE = re.compile(r"\\cite[A-Za-z*]*\s*\{([^{}]+)\}")


def normalized_counter(items: list[str]) -> Counter[str]:
    return Counter(item.strip() for item in items if item.strip())


def compare_tokens(source: list[str], translated: list[str]) -> dict[str, Any]:
    source_counter = normalized_counter(source)
    translated_counter = normalized_counter(translated)
    missing = list((source_counter - translated_counter).elements())
    extra = list((translated_counter - source_counter).elements())
    return {
        "passed": not missing and not extra,
        "source_count": sum(source_counter.values()),
        "translated_count": sum(translated_counter.values()),
        "missing": missing,
        "extra": extra,
    }


def extract_math(text: str) -> list[str]:
    patterns = [
        re.compile(r"\\begin\{(equation\*?|align\*?|gather\*?|multline\*?|alignat\*?)\}(.*?)\\end\{\1\}", re.DOTALL),
        re.compile(r"\\\[(.*?)\\\]", re.DOTALL),
        re.compile(r"\\\((.*?)\\\)", re.DOTALL),
        re.compile(r"(?<!\\)\$\$(.*?)(?<!\\)\$\$", re.DOTALL),
        re.compile(r"(?<![\\$])\$(?!\$)(.*?)(?<!\\)\$(?!\$)", re.DOTALL),
    ]
    matches: list[tuple[int, str]] = []
    for pattern in patterns:
        for match in pattern.finditer(text):
            content = match.group(2) if match.lastindex and match.lastindex >= 2 else match.group(1)
            normalized = re.sub(r"\s+", "", content)
            matches.append((match.start(), hashlib.sha256(normalized.encode("utf-8")).hexdigest()))
    return [digest for _, digest in sorted(matches)]


def extract_citation_keys(text: str) -> list[str]:
    keys: list[str] = []
    for group in CITATION_RE.findall(text):
        keys.extend(item.strip() for item in group.split(",") if item.strip())
    return keys


def extract_units(text: str) -> list[str]:
    return [*SI_UNIT_RE.findall(text), *PLAIN_UNIT_RE.findall(text)]


def section_fidelity(source_text: str, translated_text: str) -> dict[str, Any]:
    checks = {
        "numbers": compare_tokens(NUMBER_RE.findall(source_text), NUMBER_RE.findall(translated_text)),
        "units": compare_tokens(extract_units(source_text), extract_units(translated_text)),
        "latex_commands": compare_tokens(COMMAND_RE.findall(source_text), COMMAND_RE.findall(translated_text)),
        "labels": compare_tokens(LABEL_RE.findall(source_text), LABEL_RE.findall(translated_text)),
        "references": compare_tokens(REFERENCE_RE.findall(source_text), REFERENCE_RE.findall(translated_text)),
        "citation_keys": compare_tokens(extract_citation_keys(source_text), extract_citation_keys(translated_text)),
        "formula_structure": compare_tokens(extract_math(source_text), extract_math(translated_text)),
    }
    return {"passed": all(item["passed"] for item in checks.values()), "checks": checks}


def verify_workspace(root: Path) -> dict[str, Any]:
    state = load_json(root / "00-admin" / "project-state.json")
    profile = load_json(root / "00-admin" / "quality-profile.json")
    required = profile.get("translation", {}).get("required_sections")
    if not isinstance(required, list):
        required = profile.get("writer", {}).get("required_sections", [])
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
            source_file, _ = workspace_path(root, str(valid["source"]["path"]))
            output_file, _ = workspace_path(root, str(valid["output"]["path"]))
            fidelity = section_fidelity(
                source_file.read_text(encoding="utf-8"),
                output_file.read_text(encoding="utf-8"),
            )
            sections[section] = {
                **fidelity,
                "translator_agent_id": valid["translator_agent_id"],
                "writer_agent_id": valid["writer_agent_id"],
                "source": valid["source"],
                "output": valid["output"],
                "receipt": {"path": receipt_file.relative_to(root).as_posix(), "sha256": sha256(receipt_file)},
            }
            digest_artifacts.extend(
                [
                    {"path": receipt_file.relative_to(root).as_posix(), "sha256": sha256(receipt_file)},
                    valid["source"],
                    valid["output"],
                ]
            )
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
            sections[section] = {"passed": False, "error": str(error)}
    payload: dict[str, Any] = {
        "schema_version": 1,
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
        description="Verify section-level Chinese-to-English translation fidelity and receipts."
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
