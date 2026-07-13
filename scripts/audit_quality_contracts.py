from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys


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


def valid_prompt_receipts(root: Path) -> dict[str, dict]:
    receipts: dict[str, dict] = {}
    for path in sorted((root / "05-writer" / "prompt-runs").glob("*.json")):
        payload = load_json(path)
        if not isinstance(payload, dict) or payload.get("status") != "complete":
            continue
        if payload.get("system_prompt", {}).get("path") != "05-writer/prompts/ai-writing-prompts.txt":
            continue
        if not path_and_hash_valid(root, payload.get("system_prompt")):
            continue
        if not path_and_hash_valid(root, payload.get("request")):
            continue
        if not path_and_hash_valid(root, payload.get("output")):
            continue
        inputs = payload.get("inputs", [])
        if not inputs or not all(path_and_hash_valid(root, item) for item in inputs):
            continue
        if not str(payload.get("output", {}).get("path", "")).startswith("05-writer/section-drafts/"):
            continue
        section = str(payload.get("section", "")).strip()
        if section:
            receipts[section] = payload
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
    return bool(outputs) and all(path_and_hash_valid(root, item) for item in [*inputs, *outputs])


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
        "mechanism_layers": minimums["minimum_mechanism_layers"],
        "core_equations_or_operators": minimums["minimum_core_equations"],
        "state_or_decision_variables": minimums["minimum_state_or_decision_variables"],
        "validation_tests": minimums["minimum_validation_tests"],
        "uncertainty_sources": minimums["minimum_uncertainty_sources"],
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


def stage_checks(root: Path, state: dict, stage: str) -> list[dict]:
    profile = load_json(root / "00-admin" / "quality-profile.json")
    if not isinstance(profile, dict):
        return [check("quality profile valid", False, "00-admin/quality-profile.json is missing or invalid")]
    results: list[dict] = []
    questions = int(state.get("question_count", 0))

    if stage == "phase-0":
        paper = profile.get("paper", {})
        minimum = int(paper.get("minimum_counted_pages", 0) or 0)
        maximum = int(paper.get("maximum_counted_pages", 0) or 0)
        results.append(check("counted-page target registered", minimum >= 1 and maximum >= minimum, f"target={minimum}--{maximum}"))
        results.append(check("quality profile question count agrees", len(profile.get("writer", {}).get("required_sections", [])) >= questions + 4, "writer section receipts cover all questions and synthesis"))
        return results

    literature = profile["literature"]
    query_rows = load_csv(root / "01-shared" / "literature" / "literature-query-log.csv")
    coverage_rows = load_csv(root / "01-shared" / "literature" / "literature-coverage-matrix.csv")
    selected = [row for row in query_rows if row.get("selection_status", "").strip().lower() == "selected"]
    primary = [
        row
        for row in selected
        if row.get("source_tier", "").strip().upper() in {"T1", "T2"}
        and row.get("source_type", "").strip().lower() in {"official", "peer-reviewed", "standard", "government", "technical-report"}
    ]
    verified_modules = {
        row.get("module_id", "").strip()
        for row in coverage_rows
        if row.get("verified", "").strip().lower() == "yes" and row.get("status", "").strip().lower() == "selected"
    }
    shared_bib = bibliography_keys(root / "01-shared" / "literature" / "refs.bib")
    selected_keys = {row.get("source_key", "").strip() for row in selected if row.get("source_key", "").strip()}
    results.extend(
        [
            check("literature search queries recorded", len(query_rows) >= int(literature["minimum_query_log_rows"]), f"rows={len(query_rows)}"),
            check("verified selected sources reach target", len(selected) >= int(literature["minimum_bibliography_entries"]), f"selected={len(selected)}"),
            check("primary or authoritative sources reach target", len(primary) >= int(literature["minimum_primary_sources"]), f"primary={len(primary)}"),
            check("literature modules covered", len(verified_modules) >= int(literature["minimum_coverage_modules"]), f"verified_modules={len(verified_modules)}"),
            check("shared BibTeX reaches source target", len(shared_bib) >= int(literature["minimum_bibliography_entries"]), f"bib_entries={len(shared_bib)}"),
            check("selected sources resolve to shared BibTeX", selected_keys.issubset(shared_bib) and len(selected_keys) == len(selected), f"unresolved={sorted(selected_keys - shared_bib)}, selected_keys={len(selected_keys)}"),
        ]
    )

    collaboration = profile["collaboration"]
    roster = load_json(root / "02-captain" / "collaboration" / "agent-roster.json", {})
    agents = roster.get("agents", []) if isinstance(roster, dict) else []
    distinct_agents = {str(item.get("agent_id", "")).strip() for item in agents if str(item.get("agent_id", "")).strip()}
    roles = {role for item in agents for role in item.get("roles", [])}
    required_roles = set(collaboration["required_roles"])
    agent_runs = load_jsonl(root / "02-captain" / "collaboration" / "agent-runs.jsonl")
    valid_runs = [row for row in agent_runs if valid_agent_run(root, row)]
    handoffs = load_jsonl(root / "02-captain" / "collaboration" / "handoffs.jsonl")
    valid_handoffs = [row for row in handoffs if valid_handoff(root, row)]
    results.extend(
        [
            check("distinct agents registered", len(distinct_agents) >= int(collaboration["minimum_distinct_agents"]), f"agents={len(distinct_agents)}"),
            check("required collaboration roles registered", required_roles.issubset(roles), f"missing={sorted(required_roles - roles)}"),
            check("hashed agent runs recorded", len(valid_runs) >= int(collaboration["minimum_completed_agent_runs"]), f"valid_runs={len(valid_runs)}"),
            check("hashed role handoffs accepted", len(valid_handoffs) >= int(collaboration["minimum_handoffs"]), f"valid_handoffs={len(valid_handoffs)}"),
        ]
    )

    depth_matrix = load_csv(root / "03-modeler" / "phase-1" / "model-depth-matrix.csv")
    matrix_questions = {row.get("question", "").strip().lower() for row in depth_matrix}
    results.append(check("model-depth matrix covers every question", all(f"q{i}" in matrix_questions for i in range(1, questions + 1)), f"covered={sorted(matrix_questions)}"))

    if stage == "phase-1":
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
        results.extend(
            [
                check("question depth contract valid", depth_contract_valid(depth_path, profile["model_depth"]), depth_path.relative_to(root).as_posix()),
                check("independent question review rounds complete", len(q_reviews) >= int(collaboration["minimum_question_review_rounds"]) and bool(revise_reviews) and bool(pass_reviews), f"valid_rounds={len(q_reviews)}, revise_rounds={len(revise_reviews)}, pass_rounds={len(pass_reviews)}"),
                check("writer prompt receipt valid", stage in receipts, f"section={stage}"),
                check("question visual minimum met", len(q_figures) >= int(profile["visuals"]["minimum_figures_per_question"]), f"passed_figures={len(q_figures)}"),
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
        checks = stage_checks(root, state, args.stage)
        payload = {
            "stage": args.stage,
            "passed": all(item["passed"] for item in checks),
            "checks": checks,
        }
        if args.write_report:
            report_dir = root / "00-admin" / "quality-audits"
            report_dir.mkdir(parents=True, exist_ok=True)
            (report_dir / f"{args.stage}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if payload["passed"] else 2
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
