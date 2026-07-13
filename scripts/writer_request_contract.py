from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from workflow_evidence import artifact, canonical_hash, load_json, sha256, workspace_path


REGISTRY_PATH = "05-writer/prompts/request-registry.json"


def registered_typography(root: Path) -> dict[str, float]:
    profile = load_json(root / "00-admin" / "quality-profile.json")
    paper = profile.get("paper", {}) if isinstance(profile, dict) else {}
    values = {
        "minimum_body_font_pt": float(paper.get("minimum_body_font_pt", 0) or 0),
        "minimum_table_font_pt": float(paper.get("minimum_table_font_pt", 0) or 0),
        "minimum_caption_font_pt": float(paper.get("minimum_caption_font_pt", 0) or 0),
    }
    if min(values.values()) <= 0:
        raise ValueError("Quality profile lacks positive body, table, and caption font minimums.")
    return values


def request_markdown_path(section: str) -> str:
    return f"05-writer/prompts/requests/{section}.request.md"


def request_schema_path(section: str) -> str:
    return f"05-writer/prompts/request-schemas/{section}.schema.json"


def executable_request_path(section: str) -> str:
    return f"05-writer/requests/{section}.request.json"


def accepted_manifest_path(section: str) -> str:
    return f"05-writer/requests/{section}.accepted-inputs.json"


def _item(category: str, path: str) -> dict[str, str]:
    return {"category": category, "path": path}


def _common_inputs() -> list[dict[str, str]]:
    return [
        _item("quality-profile", "00-admin/quality-profile.json"),
        _item("page-architecture", "00-admin/global-paper-skeleton.md"),
        _item("terminology", "01-shared/terminology-ledger.csv"),
        _item("assumptions", "01-shared/assumption-register.md"),
        _item("evidence-ledger", "01-shared/evidence-ledger.csv"),
        _item("literature-notes", "01-shared/literature/literature-notes.md"),
        _item("bibliography", "01-shared/literature/refs.bib"),
        _item("literature-coverage", "01-shared/literature/literature-coverage-matrix.csv"),
        _item("literature-verification-events", "01-shared/literature/verification-events.jsonl"),
        _item("official-ambiguities", "01-shared/official-ambiguity-register.csv"),
        _item("numeric-evidence-lineage", "01-shared/numerical-evidence-lineage.csv"),
        _item("visual-storyboard", "01-shared/style/visual-storyboard.md"),
        _item("figure-manifest", "01-shared/style/figure-manifest.csv"),
    ]


def _phase1_inputs(question_count: int) -> list[dict[str, str]]:
    values = [
        _item("background-analysis", "03-modeler/phase-1/background-analysis.md"),
        _item("global-architecture", "03-modeler/phase-1/idea-draft.md"),
        _item("validation-plan", "03-modeler/phase-1/validation-plan.md"),
        _item("model-depth-matrix", "03-modeler/phase-1/model-depth-matrix.csv"),
        _item("parameter-registry", "03-modeler/phase-1/parameter-registry.csv"),
        _item("method-literature-coverage", "03-modeler/phase-1/model-method-literature-coverage.csv"),
        _item("critical-input-coverage", "03-modeler/phase-1/model-input-coverage.csv"),
        _item("architecture-figure", "03-modeler/phase-1/global-architecture.pdf"),
        _item("architecture-figure-source", "03-modeler/phase-1/global-architecture-source.json"),
        _item("architecture-figure-qa", "03-modeler/phase-1/global-architecture-qa.json"),
    ]
    values.extend(
        _item("question-depth-contract", f"03-modeler/questions/q{index}/q{index}-depth-contract.json")
        for index in range(1, question_count + 1)
    )
    return values


def _question_inputs(section: str) -> list[dict[str, str]]:
    return [
        _item("question-model", f"03-modeler/questions/{section}/{section}-modeling-document.md"),
        _item("question-figure-contracts", f"03-modeler/questions/{section}/{section}-figure-contracts.md"),
        _item("question-depth-contract", f"03-modeler/questions/{section}/{section}-depth-contract.json"),
        _item("question-code-readme", f"04-coder/questions/{section}/README.md"),
        _item("question-code", f"04-coder/questions/{section}/src/main.py"),
        _item("question-config", f"04-coder/questions/{section}/config/config.json"),
        _item("question-results", f"04-coder/questions/{section}/results/result-summary.json"),
        _item("question-run-note", f"04-coder/questions/{section}/results/run-note.md"),
        _item("question-figure-source", f"04-coder/questions/{section}/figures/figure-source.csv"),
        _item("question-figure-qa", f"04-coder/questions/{section}/figures/figure-qa.json"),
    ]


def build_section_contract(section: str, question_count: int, letter_questions: set[str]) -> dict[str, Any]:
    inputs = _common_inputs()
    if section in {"problem-analysis", "assumptions-architecture"}:
        inputs.extend(_phase1_inputs(question_count))
        max_pages = 1.0 if section == "problem-analysis" else 1.5
    elif section.startswith("q") and section[1:].isdigit():
        inputs.extend(_phase1_inputs(question_count))
        inputs.extend(_question_inputs(section))
        max_pages = 1.0 if section in letter_questions else 3.0
    elif section == "robustness-evaluation":
        inputs.extend(_phase1_inputs(question_count))
        for index in range(1, question_count + 1):
            inputs.extend(_question_inputs(f"q{index}"))
        max_pages = 2.0
    elif section in {"conclusion", "abstract"}:
        inputs.extend(_phase1_inputs(question_count))
        for index in range(1, question_count + 1):
            inputs.append(_item("question-results", f"04-coder/questions/q{index}/results/result-summary.json"))
        inputs.append(_item("full-paper-review", "07-reviewer/verifications/full-paper-pass.json"))
        max_pages = 1.0
    else:
        raise ValueError(f"Unsupported writer section: {section}")

    deduplicated = {(row["category"], row["path"]): row for row in inputs}
    required_records = [
        _item("captain-input-acceptance", f"02-captain/reviews/{section}-input-acceptance.json"),
        _item("independent-input-review", f"07-reviewer/verifications/{section}-input-verification.json"),
        _item("figure-acceptance", f"07-reviewer/verifications/{section}-figure-qa.json"),
        _item("citation-acceptance", f"07-reviewer/verifications/{section}-citation-audit.json"),
    ]
    return {
        "schema_version": 1,
        "section": section,
        "status": "registered",
        "required_inputs": list(deduplicated.values()),
        "required_acceptance_records": required_records,
        "page_budget": {
            "maximum_pages": max_pages,
            "template_path": "05-writer/chinese-project/mcmthesis-chinese.tex",
            "evidence_required_at_completion": True,
        },
        "required_content_sets": {
            "figures": ["visual-storyboard", "figure-manifest", "figure-acceptance"],
            "citations": ["literature-notes", "bibliography", "literature-coverage", "literature-verification-events", "citation-acceptance"],
            "review": ["captain-input-acceptance", "independent-input-review"],
        },
    }


def markdown_for_contract(contract: dict[str, Any]) -> str:
    section = contract["section"]
    required_inputs = "\n".join(
        f"- `{row['category']}`: `{row['path']}`" for row in contract["required_inputs"]
    )
    records = "\n".join(
        f"- `{row['category']}`: `{row['path']}`" for row in contract["required_acceptance_records"]
    )
    machine = json.dumps(contract, ensure_ascii=False, indent=2, sort_keys=True)
    return (
        f"# Canonical Writer Request: {section}\n\n"
        "This Markdown file is the sole human-readable request for this section. "
        "The executable JSON request must be compiled from the registered hash of this file; "
        "parallel or weakened requests are invalid.\n\n"
        f"## Page responsibility\n\nMaximum rendered pages: {contract['page_budget']['maximum_pages']}\n\n"
        "## Required accepted inputs\n\n"
        f"{required_inputs}\n\n"
        "## Required acceptance records\n\n"
        f"{records}\n\n"
        "## Machine contract\n\n```json\n"
        f"{machine}\n"
        "```\n"
    )


def load_registered_contract(root: Path, section: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    registry_path, _ = workspace_path(root, REGISTRY_PATH)
    registry = load_json(registry_path)
    if registry.get("schema_version") != 1:
        raise ValueError("Writer request registry schema is invalid.")
    rows = registry.get("sections")
    if not isinstance(rows, dict) or section not in rows:
        raise ValueError(f"Section {section!r} is not registered in the writer request registry.")
    row = rows[section]
    if not isinstance(row, dict):
        raise ValueError("Writer request registry entry is invalid.")
    expected_markdown = request_markdown_path(section)
    expected_schema = request_schema_path(section)
    if row.get("canonical_markdown", {}).get("path") != expected_markdown:
        raise ValueError("Registered canonical Markdown request path is not unique or canonical.")
    if row.get("request_schema", {}).get("path") != expected_schema:
        raise ValueError("Registered writer request schema path is not canonical.")
    markdown = artifact(root, expected_markdown, include_content=True)
    schema = artifact(root, expected_schema, include_content=True)
    if row["canonical_markdown"].get("sha256") != markdown["sha256"]:
        raise ValueError("Canonical Markdown request hash differs from the request registry.")
    if row["request_schema"].get("sha256") != schema["sha256"]:
        raise ValueError("Writer request schema hash differs from the request registry.")
    contract = load_json(root / expected_schema)
    if contract.get("section") != section or contract.get("status") != "registered":
        raise ValueError("Writer request schema section or status is invalid.")
    if row.get("contract_hash") != canonical_hash(contract):
        raise ValueError("Writer request contract hash differs from the registry.")
    return contract, markdown, schema


def compile_request(root: Path, section: str) -> dict[str, Any]:
    contract, markdown, schema = load_registered_contract(root, section)
    payload: dict[str, Any] = {
        "schema_version": 2,
        "section": section,
        "request_status": "frozen-for-invocation",
        "canonical_markdown": {"path": markdown["path"], "sha256": markdown["sha256"]},
        "request_schema": {"path": schema["path"], "sha256": schema["sha256"]},
        "contract_hash": canonical_hash(contract),
        "request_text": markdown["content"],
        "page_budget": contract["page_budget"],
    }
    payload["request_hash"] = canonical_hash(payload)
    return payload


def validate_executable_request(root: Path, raw: str, section: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    path, relative = workspace_path(root, raw)
    if relative != executable_request_path(section):
        raise ValueError(f"Executable writer request must use {executable_request_path(section)!r}.")
    payload = load_json(path)
    expected = compile_request(root, section)
    if payload != expected:
        raise ValueError("Executable JSON request is not the exact compiled canonical Markdown request.")
    contract, _, _ = load_registered_contract(root, section)
    return payload, artifact(root, relative, include_content=True), contract


def register_request_files(root: Path, sections: list[str], question_count: int, letter_questions: set[str], *, overwrite: bool) -> None:
    schema_dir = root / "05-writer" / "prompts" / "request-schemas"
    markdown_dir = root / "05-writer" / "prompts" / "requests"
    schema_dir.mkdir(parents=True, exist_ok=True)
    markdown_dir.mkdir(parents=True, exist_ok=True)
    registry_sections: dict[str, Any] = {}
    typography = registered_typography(root)
    for section in sections:
        contract = build_section_contract(section, question_count, letter_questions)
        contract["page_budget"]["typography"] = typography
        schema_path = root / request_schema_path(section)
        markdown_path = root / request_markdown_path(section)
        if overwrite or not schema_path.exists():
            schema_path.write_text(json.dumps(contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        if overwrite or not markdown_path.exists():
            markdown_path.write_text(markdown_for_contract(contract), encoding="utf-8", newline="\n")
        loaded = load_json(schema_path)
        registry_sections[section] = {
            "canonical_markdown": {"path": request_markdown_path(section), "sha256": sha256(markdown_path)},
            "request_schema": {"path": request_schema_path(section), "sha256": sha256(schema_path)},
            "contract_hash": canonical_hash(loaded),
        }
    registry = {"schema_version": 1, "sections": registry_sections}
    registry_path = root / REGISTRY_PATH
    if overwrite or not registry_path.exists():
        registry_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
