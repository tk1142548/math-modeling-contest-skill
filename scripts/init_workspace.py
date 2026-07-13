from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil

from workflow_evidence import canonical_hash
from writer_request_contract import register_request_files


QUESTION_SUBDIRS = ("src", "config", "data-prep", "results", "figures")


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def write_text(path: Path, content: str, *, overwrite: bool = False) -> bool:
    if path.exists() and not overwrite:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return True


def write_json(path: Path, payload: dict, *, overwrite: bool = False) -> bool:
    return write_text(
        path,
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        overwrite=overwrite,
    )


def create_question_dirs(base: Path, count: int, *, overwrite: bool = False) -> None:
    for idx in range(1, count + 1):
        qdir = base / f"q{idx}"
        qdir.mkdir(parents=True, exist_ok=True)
        for subdir in QUESTION_SUBDIRS:
            (qdir / subdir).mkdir(parents=True, exist_ok=True)
        write_text(
            qdir / "README.md",
            (
                f"# Question {idx} Reproducibility\n\n"
                "Complete every field before computational review.\n\n"
                "- Modeling document:\n"
                "- Entry command:\n"
                "- Input data files and manifest IDs:\n"
                "- Configuration files:\n"
                "- Environment and package versions:\n"
                "- Random seeds or deterministic statement:\n"
                "- Output tables:\n"
                "- Output figures and source data:\n"
                "- Numerical checks performed:\n"
                "- Runtime and hardware notes:\n"
                "- Known limitations:\n"
            ),
            overwrite=overwrite,
        )


def copy_reference(src: Path, dst: Path, *, overwrite: bool = False) -> bool:
    if not src.exists():
        raise FileNotFoundError(f"Required reference file not found: {src}")
    if dst.exists() and not overwrite:
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True


def copy_tree_contents(src_dir: Path, dst_dir: Path, *, overwrite: bool = False) -> None:
    if not src_dir.exists():
        raise FileNotFoundError(f"Required template directory not found: {src_dir}")
    dst_dir.mkdir(parents=True, exist_ok=True)
    for item in src_dir.iterdir():
        target = dst_dir / item.name
        if item.is_dir():
            copy_tree_contents(item, target, overwrite=overwrite)
        elif overwrite or not target.exists():
            shutil.copy2(item, target)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_toolchain(skill_root: Path, root: Path, *, overwrite: bool = False) -> None:
    destination = root / "09-reproducibility" / "scripts"
    manifest_path = root / "09-reproducibility" / "toolchain-manifest.json"
    if manifest_path.exists() and not overwrite:
        return
    destination.mkdir(parents=True, exist_ok=True)
    entries = []
    for source in sorted((skill_root / "scripts").glob("*.py")):
        target = destination / source.name
        shutil.copy2(source, target)
        entries.append(
            {
                "name": source.name,
                "source_repo_path": f"scripts/{source.name}",
                "snapshot": {
                    "path": target.relative_to(root).as_posix(),
                    "sha256": sha256(target),
                },
            }
        )
    payload = {
        "schema_version": 1,
        "manifest_id": "workspace-toolchain-snapshot-v1",
        "created_at": now_utc(),
        "immutability_rule": (
            "These workspace-local scripts are the only valid gate entrypoints for frozen review; "
            "replace the complete snapshot and manifest together when the toolchain changes."
        ),
        "entries": entries,
    }
    payload["manifest_hash"] = canonical_hash(payload)
    write_json(manifest_path, payload, overwrite=True)


def prompt_privacy_scan(text: str) -> dict:
    email_addresses = re.findall(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", text)
    absolute_local_paths = [
        *re.findall(r"(?i)\b[A-Z]:[\\/][^\r\n\t ]+", text),
        *re.findall(r"/(?:home|Users)/[^\r\n\t ]+", text),
    ]
    identity_markers = re.findall(r"(?i)(?:student name|team member|control number|advisor id)\s*[:：]\s*\S+", text)
    return {
        "identity_markers": len(identity_markers),
        "email_addresses": len(email_addresses),
        "absolute_local_paths": len(absolute_local_paths),
        "status": "passed" if not (identity_markers or email_addresses or absolute_local_paths) else "failed",
    }


def validated_prompt_sources(skill_root: Path) -> dict:
    refs = skill_root / "references"
    source_dir = refs / "writer-prompts"
    manifest_path = source_dir / "adaptation-manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("Writer prompt source manifest is missing or invalid.") from error
    expected_paths = {
        "original": "references/writer-prompts/original-ai-writing-prompts.txt",
        "canonical": "references/ai-writing-prompts.txt",
        "difference": "references/writer-prompts/original-to-canonical.diff",
        "machine_enforcement_note": "references/writer-prompts/canonical-adaptation.txt",
    }
    if manifest.get("approval_status") != "approved":
        raise ValueError("Writer prompt adaptation manifest is not approved.")
    if manifest.get("original", {}).get("path") != expected_paths["original"]:
        raise ValueError("Writer prompt manifest original path is not canonical.")
    if manifest.get("canonical", {}).get("source_path") != expected_paths["canonical"]:
        raise ValueError("Writer prompt manifest canonical source path is not canonical.")
    if manifest.get("canonical", {}).get("workspace_path") != "05-writer/prompts/ai-writing-prompts.txt":
        raise ValueError("Writer prompt manifest canonical workspace path is not canonical.")
    if manifest.get("difference", {}).get("path") != expected_paths["difference"]:
        raise ValueError("Writer prompt manifest difference path is not canonical.")
    if manifest.get("machine_enforcement_note", {}).get("path") != expected_paths["machine_enforcement_note"]:
        raise ValueError("Writer prompt manifest machine-enforcement path is not canonical.")
    sources = {
        "original": source_dir / "original-ai-writing-prompts.txt",
        "canonical": refs / "ai-writing-prompts.txt",
        "difference": source_dir / "original-to-canonical.diff",
        "machine_enforcement_note": source_dir / "canonical-adaptation.txt",
    }
    for key, path in sources.items():
        if not path.is_file() or sha256(path) != manifest[key]["sha256"]:
            raise ValueError(f"Writer prompt source is missing or hash-invalid: {key}")
    text = "\n".join(
        sources[key].read_text(encoding="utf-8")
        for key in ("original", "canonical", "machine_enforcement_note")
    )
    privacy = prompt_privacy_scan(text)
    if privacy["status"] != "passed":
        raise ValueError(f"Writer prompts contain identity, email, or absolute-path markers: {privacy}")
    return {"manifest": manifest, "sources": sources, "privacy": privacy}


def preflight_resume_prompt_contract(root: Path, bundle: dict) -> None:
    target_paths = {
        "original": "05-writer/prompts/original-ai-writing-prompts.txt",
        "canonical": "05-writer/prompts/ai-writing-prompts.txt",
        "difference": "05-writer/prompts/original-to-canonical.diff",
        "machine_enforcement_note": "05-writer/prompts/canonical-adaptation.txt",
    }
    expected_artifacts = {}
    for key, relative in target_paths.items():
        target = root / relative
        source = bundle["sources"][key]
        expected_artifacts[key] = {"path": relative, "sha256": sha256(source)}
        if target.exists() and (not target.is_file() or sha256(target) != sha256(source)):
            raise ValueError(
                f"Workspace immutable prompt artifact differs from the current source: {key}. "
                "Use migrate_workspace.py for a verified contract upgrade."
            )
    manifest_path = root / "05-writer" / "prompts" / "prompt-adaptation-manifest.json"
    if not manifest_path.exists():
        return
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("Workspace prompt provenance manifest is invalid.") from error
    if manifest.get("schema_version") != 3:
        raise ValueError(
            "Workspace prompt provenance uses a legacy contract. "
            "Run migrate_workspace.py; --resume never upgrades provenance contracts."
        )
    if manifest.get("state_hash") != canonical_hash(manifest, omit=("state_hash",)):
        raise ValueError("Workspace prompt provenance state hash is invalid.")
    subject = {
        key: manifest.get(key)
        for key in ("original", "canonical", "difference", "machine_enforcement_note", "privacy_scan")
    }
    if manifest.get("subject_hash") != canonical_hash(subject):
        raise ValueError("Workspace prompt provenance subject hash is invalid.")
    if any(manifest.get(key) != value for key, value in expected_artifacts.items()):
        raise ValueError(
            "Workspace prompt provenance does not bind the current immutable artifacts. "
            "Run migrate_workspace.py for a verified contract upgrade."
        )
    if manifest.get("privacy_scan", {}).get("status") != "passed":
        raise ValueError("Workspace prompt provenance privacy scan is not passing.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Initialize a constraint-driven mathematical modeling contest workspace."
    )
    parser.add_argument("--root", required=True, help="Target contest workspace directory.")
    parser.add_argument(
        "--questions",
        type=int,
        default=4,
        help="Number of official sub-questions. Default: 4.",
    )
    parser.add_argument(
        "--english",
        action="store_true",
        help="Create translator and English-project folders.",
    )
    parser.add_argument(
        "--execution-mode",
        choices=("interactive", "continuous"),
        default=None,
        help="Checkpoint behavior. Default for new workspaces: interactive.",
    )
    parser.add_argument(
        "--collaboration-mode",
        choices=("multi-agent-required", "role-simulated"),
        default="multi-agent-required",
        help="Require hashed independent-agent evidence or explicitly register serial role simulation.",
    )
    parser.add_argument("--paper-min-pages", type=int, default=20)
    parser.add_argument("--paper-max-pages", type=int, default=25)
    parser.add_argument("--minimum-body-font-pt", type=float, default=12.0)
    parser.add_argument(
        "--minimum-table-font-pt",
        type=float,
        default=None,
        help="Minimum table font size. Defaults to the registered body minimum.",
    )
    parser.add_argument(
        "--minimum-caption-font-pt",
        type=float,
        default=None,
        help="Minimum figure-caption font size. Defaults to the registered body minimum.",
    )
    parser.add_argument("--min-literature", type=int, default=20)
    parser.add_argument("--min-primary-literature", type=int, default=14)
    parser.add_argument("--min-numbered-figures", type=int, default=15)
    parser.add_argument("--min-numbered-tables", type=int, default=9)
    parser.add_argument(
        "--min-figures-per-question",
        type=int,
        default=2,
        help="Minimum for each modeled question. Must be at least 2.",
    )
    parser.add_argument(
        "--letter-question",
        action="append",
        default=[],
        help="Question identifier for an official letter-only task, for example q5. Its per-question figure minimum is 0 while the full-paper figure target remains unchanged.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Add missing folders and files without overwriting existing work.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite scaffold files and bundled templates in a disposable workspace.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.resume and args.force:
        parser.error("--resume and --force cannot be used together.")
    if args.questions < 1:
        parser.error("--questions must be at least 1.")
    if args.paper_min_pages < 1 or args.paper_max_pages < args.paper_min_pages:
        parser.error("The paper page range must be positive and ordered.")
    minimum_table_font_pt = (
        args.minimum_body_font_pt
        if args.minimum_table_font_pt is None else args.minimum_table_font_pt
    )
    minimum_caption_font_pt = (
        args.minimum_body_font_pt
        if args.minimum_caption_font_pt is None else args.minimum_caption_font_pt
    )
    if min(args.minimum_body_font_pt, minimum_table_font_pt, minimum_caption_font_pt) <= 0:
        parser.error("Registered body, table, and caption font minimums must be positive.")
    if args.min_literature < 1 or args.min_primary_literature < 1:
        parser.error("Literature targets must be positive.")
    if args.min_primary_literature > args.min_literature:
        parser.error("Primary-literature target cannot exceed total literature target.")
    if args.min_figures_per_question < 2:
        parser.error("The modeled-question figure minimum must be at least 2.")
    if args.min_numbered_figures < 15:
        parser.error("The full-paper figure target must remain at least 15 unless the skill contract is formally revised for an official rule.")
    if args.min_numbered_tables < 9:
        parser.error("The full-paper table target must remain at least 9 unless the skill contract is formally revised for an official rule.")
    letter_questions = set(args.letter_question)
    expected_questions = {f"q{idx}" for idx in range(1, args.questions + 1)}
    if not letter_questions.issubset(expected_questions):
        parser.error(f"Letter questions must be among {sorted(expected_questions)}.")
    per_question_figures = {
        question: 0 if question in letter_questions else args.min_figures_per_question
        for question in sorted(expected_questions, key=lambda value: int(value[1:]))
    }
    if args.min_numbered_figures < sum(per_question_figures.values()):
        parser.error("The full-paper figure target cannot be below the sum of per-question minimums.")
    root = Path(args.root).expanduser().resolve()
    existed_with_content = root.exists() and any(root.iterdir())
    if existed_with_content and not (args.resume or args.force):
        parser.error(
            f"Target workspace is not empty: {root}. Use --resume to preserve work "
            "or --force only for a disposable workspace."
        )

    skill_root = Path(__file__).resolve().parents[1]
    refs = skill_root / "references"
    assets = skill_root / "assets" / "writer-templates"
    prompt_bundle = validated_prompt_sources(skill_root)
    if args.resume and existed_with_content:
        preflight_resume_prompt_contract(root, prompt_bundle)
    overwrite = bool(args.force)
    execution_mode = args.execution_mode or "interactive"
    root.mkdir(parents=True, exist_ok=True)

    directories = [
        root / "00-admin",
        root / "01-shared" / "problem",
        root / "01-shared" / "data" / "raw",
        root / "01-shared" / "data" / "processed",
        root / "01-shared" / "data" / "external",
        root / "01-shared" / "literature",
        root / "01-shared" / "style",
        root / "02-captain" / "reviews",
        root / "02-captain" / "decisions",
        root / "02-captain" / "user-communication",
        root / "02-captain" / "collaboration",
        root / "03-modeler" / "phase-1",
        root / "03-modeler" / "questions",
        root / "04-coder" / "questions",
        root / "05-writer" / "prompts",
        root / "05-writer" / "requests",
        root / "05-writer" / "call-packages",
        root / "05-writer" / "prompt-runs",
        root / "05-writer" / "section-drafts",
        root / "05-writer" / "chinese-project",
        root / "07-reviewer" / "reviews",
        root / "07-reviewer" / "responses",
        root / "07-reviewer" / "verifications",
        root / "07-reviewer" / "snapshots",
        root / "09-reproducibility" / "scripts",
        root / "99-logs",
    ]
    if args.english:
        directories.extend(
            [
                root / "05-writer" / "english-project",
                root / "06-translator" / "glossary",
                root / "06-translator" / "requests",
                root / "06-translator" / "receipts",
                root / "06-translator" / "section-drafts",
            ]
        )
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)

    for idx in range(1, args.questions + 1):
        model_question = root / "03-modeler" / "questions" / f"q{idx}"
        model_question.mkdir(parents=True, exist_ok=True)
        write_json(
            model_question / f"q{idx}-depth-contract.json",
            {
                "schema_version": 1,
                "question": f"q{idx}",
                "official_task": "",
                "system_boundary": "",
                "time_resolution": "",
                "mechanism_layers": [],
                "core_methods": [],
                "core_equations_or_operators": [],
                "state_or_decision_variables": [],
                "critical_inputs": [],
                "binding_constraints": "",
                "baseline_or_bound": "",
                "validation_tests": [],
                "uncertainty_sources": [],
                "cross_question_inputs": "",
                "cross_question_outputs": "",
                "decision_insight": "",
                "status": "draft",
            },
            overwrite=overwrite,
        )
    create_question_dirs(
        root / "04-coder" / "questions", args.questions, overwrite=overwrite
    )

    scaffold = {
        "00-admin/contest-profile.md": (
            "# Contest Profile\n\n"
            "- Contest name:\n- Problem identifier:\n- Submission language:\n"
            f"- Question count: {args.questions}\n"
            "- Deadline and timezone:\n- Page limit and counting rule:\n"
            "- Official template rule:\n- Template source and version:\n"
            f"- Minimum body font size (pt): {args.minimum_body_font_pt:g}\n"
            f"- Minimum table font size (pt): {minimum_table_font_pt:g}\n"
            f"- Minimum figure-caption font size (pt): {minimum_caption_font_pt:g}\n"
            "- AI-use rule:\n- Required deliverables:\n"
            f"- Execution mode: {execution_mode}\n"
            "- Current stage: Phase 0\n- Notes:\n"
        ),
        "00-admin/rules-evidence.md": (
            "# Rules Evidence\n\n"
            "For each registered rule record the authoritative URL or official file, "
            "access date, exact interpretation, and local SHA-256 when applicable.\n"
        ),
        "00-admin/global-paper-skeleton.md": (
            "# Global Paper Skeleton and Page Budget\n\n"
            "| Section | Purpose | Inputs | Page budget | Status |\n"
            "|---|---|---|---:|---|\n"
        ),
        "01-shared/literature/literature-search-plan.md": (
            "# Literature Search Plan\n\n"
            "| Module ID | Evidence need | Databases or official sites | Query | "
            "Inclusion rule | Completion condition |\n"
            "|---|---|---|---|---|---|\n"
        ),
        "01-shared/literature/literature-query-log.csv": (
            "query_id,module_id,database_or_site,query,searched_at,result_url,source_key,"
            "source_tier,source_type,selection_status,reason,verification_event_id,"
            "numeric_critical,verified_at,notes\n"
        ),
        "01-shared/literature/literature-coverage-matrix.csv": (
            "module_id,module,required_claim_or_parameter,source_key,source_tier,source_type,"
            "question,usage,verified,status,notes\n"
        ),
        "01-shared/literature/verification-events.jsonl": "",
        "01-shared/literature/verification-corrections.jsonl": "",
        "01-shared/official-ambiguity-register.csv": (
            "ambiguity_id,official_statement_a,official_statement_b,impact,affected_questions,"
            "status,resolution_mode,evidence_or_scenario_ids,resolved_by,resolved_at,notes\n"
        ),
        "00-admin/progress-checkpoints.md": (
            "# Progress Checkpoints\n\n"
            "- Phase 0: pending\n- Phase 1: pending\n- Phase 2: pending\n"
            "- Phase 3: pending\n- Phase 4: pending\n"
        ),
        "01-shared/evidence-ledger.csv": (
            "id,type,statement,source_path_or_url,source_tier,accessed_at,used_in,"
            "uncertainty,status,notes\n"
        ),
        "01-shared/data-manifest.csv": (
            "dataset_id,file_path,origin_url,license_or_terms,acquired_at,sha256,"
            "processing_script,derived_outputs,notes\n"
        ),
        "01-shared/terminology-ledger.csv": (
            "canonical_term,first_use_definition,variants,scope,status,notes\n"
        ),
        "01-shared/assumption-register.md": (
            "# Assumption Register\n\n"
            "| ID | Assumption | Rationale | Affected equations or outputs | "
            "Validation or sensitivity test | Status |\n"
            "|---|---|---|---|---|---|\n"
        ),
        "01-shared/literature/literature-notes.md": (
            "# Literature Notes\n\nFollow the skill literature template.\n"
        ),
        "01-shared/literature/refs.bib": "",
        "01-shared/style/figure-style.md": (
            "# Figure Style\n\n- Paper font family: TeX Gyre Termes\n"
            "- Palette and semantic color mapping: Ocean Dusk with stable scenario colors\n"
            "- Final label size: 8.3--10.2 pt at insertion width\n- Legend language: submission language\n"
            "- Legend placement: outside data-dense regions; no overlap accepted\n"
            "- Line, marker, and uncertainty rules: color plus redundant line/marker encoding\n"
            "- Export formats: vector PDF and 320 DPI PNG\n"
            "- Figure naming convention: fig_<question>_<claim>\n"
        ),
        "01-shared/numerical-evidence-lineage.csv": (
            "lineage_id,activity_factor,criticality,raw_snapshot,raw_sha256,license_or_terms,"
            "acquired_at,verification_event_id,processing_script,processing_script_sha256,"
            "derived_table,derived_table_sha256,parameter_id,status,notes\n"
        ),
        "01-shared/style/figure-manifest.csv": (
            "figure_id,question,figure_type,paper_section,core_conclusion,source_data,"
            "generation_script,outputs,paper_font,palette,legend_qa,label_qa,grayscale_qa,"
            "caption_claim,caption_status,qa_status,notes\n"
        ),
        "01-shared/style/visual-storyboard.md": (
            "# Visual Storyboard\n\n"
            "| Order | Figure ID | Reader question | Core conclusion | Preceding claim | "
            "Next decision | Target page | Status |\n"
            "|---:|---|---|---|---|---|---:|---|\n"
        ),
        "03-modeler/phase-1/background-analysis.md": (
            "# Background Analysis\n\n## Official objectives and outputs\n\n"
            "## Constraints and ambiguities\n\n## Cross-question dependencies\n\n"
            "## Data and evidence gaps\n\n"
        ),
        "03-modeler/phase-1/idea-draft.md": (
            "# Global Model Architecture\n\n## Decomposition\n\n## Information flow\n\n"
            "## Candidate methods\n\n## Risks and open questions\n"
        ),
        "03-modeler/phase-1/model-scorecard.md": (
            "# Internal Model Scorecard\n\n"
            "This file is internal and must not be copied into the submission.\n\n"
            "| Question | Candidate | Task fit | Data demand | Validation path | "
            "Interpretability | Numerical risk | Time/page cost | Decision |\n"
            "|---|---|---:|---:|---:|---:|---:|---:|---|\n"
        ),
        "03-modeler/phase-1/validation-plan.md": (
            "# Validation Plan\n\n"
            "| Question | Central claim | Baseline or bound | Validation data | "
            "Sensitivity or stress test | Pass condition |\n"
            "|---|---|---|---|---|---|\n"
        ),
        "03-modeler/phase-1/model-depth-matrix.csv": (
            "question,mechanism_layers,state_or_decision_variables,binding_constraints,"
            "baseline_or_bound,validation_tests,uncertainty_sources,cross_question_link,"
            "decision_insight,status\n"
        ),
        "03-modeler/phase-1/parameter-registry.csv": (
            "parameter_id,config_key,name,symbol,unit,central,low,high,evidence_id,assumption_id,"
            "numeric_critical,lineage_id,status,notes\n"
        ),
        "03-modeler/phase-1/model-method-literature-coverage.csv": (
            "method_id,question,method_name,core_method,source_key,direct_support,"
            "verification_event_id,status,notes\n"
        ),
        "03-modeler/phase-1/model-input-coverage.csv": (
            "question,input_id,input_kind,input_description,coverage_kind,parameter_id,"
            "assumption_id,status,notes\n"
        ),
        "02-captain/reviews/bibliography-template-compile.json": "{}\n",
        "02-captain/collaboration/agent-runs.jsonl": "",
        "02-captain/collaboration/handoffs.jsonl": "",
        "02-captain/collaboration/evidence-corrections.jsonl": "",
        "07-reviewer/review-rounds.jsonl": "",
        "99-logs/master-iteration-log.md": "# Master Iteration Log\n\n",
        "99-logs/stop-checkpoints.md": "# Stop Checkpoints\n\n",
    }
    for relative, content in scaffold.items():
        write_text(root / relative, content, overwrite=overwrite)

    state_path = root / "00-admin" / "project-state.json"
    state = {
        "schema_version": 2,
        "question_count": args.questions,
        "language_mode": "english" if args.english else "chinese",
        "execution_mode": execution_mode,
        "current_gate": "phase-0",
        "completed_gates": [],
        "status": "reconciliation-required" if existed_with_content and args.resume else "active",
        "blockers": [],
        "created_at": now_utc(),
        "updated_at": now_utc(),
    }
    write_json(state_path, state, overwrite=overwrite)

    required_sections = [
        "problem-analysis",
        "assumptions-architecture",
        *[f"q{idx}" for idx in range(1, args.questions + 1)],
        "robustness-evaluation",
        "conclusion",
        "abstract",
    ]
    quality_profile = {
        "schema_version": 2,
        "paper": {
            "minimum_counted_pages": args.paper_min_pages,
            "maximum_counted_pages": args.paper_max_pages,
            "minimum_body_font_pt": args.minimum_body_font_pt,
            "minimum_table_font_pt": minimum_table_font_pt,
            "minimum_caption_font_pt": minimum_caption_font_pt,
            "excluded_tail_pages": 1 if args.english else 0,
            "counting_rule": "Register the official rule in contest-profile.md and count the AI-use report according to that rule.",
        },
        "literature": {
            "minimum_bibliography_entries": args.min_literature,
            "minimum_primary_sources": args.min_primary_literature,
            "minimum_distinct_citation_keys": max(12, args.min_primary_literature),
            "minimum_query_log_rows": args.min_literature,
            "minimum_coverage_modules": max(args.questions + 3, 8),
            "minimum_critical_numeric_lineages": 1,
            "require_append_only_verification_events": True,
            "require_raw_snapshots_for_numeric_critical_sources": True,
        },
        "collaboration": {
            "mode": args.collaboration_mode,
            "minimum_distinct_agents": 4 if args.collaboration_mode == "multi-agent-required" else 1,
            "required_roles": ["captain", "modeler", "coder", "writer", "reviewer"] + (["translator"] if args.english else []),
            "minimum_completed_agent_runs": 4 if args.collaboration_mode == "multi-agent-required" else 1,
            "minimum_handoffs": 3 if args.collaboration_mode == "multi-agent-required" else 0,
            "minimum_question_review_rounds": 2,
            "minimum_full_paper_review_rounds": 3,
        },
        "model_depth": {
            "minimum_mechanism_layers": 2,
            "minimum_core_equations": 3,
            "minimum_state_or_decision_variables": 3,
            "minimum_validation_tests": 3,
            "minimum_uncertainty_sources": 2,
        },
        "visuals": {
            "minimum_numbered_figures": args.min_numbered_figures,
            "minimum_numbered_tables": args.min_numbered_tables,
            "minimum_figure_types": 6,
            "minimum_figures_per_question": args.min_figures_per_question,
            "per_question_minimum": per_question_figures,
            "zero_figure_exemptions": {
                question: "Official letter-only deliverable; full-paper figure target remains binding."
                for question in sorted(letter_questions)
            },
            "forbidden_font_fragments": ["DejaVuSans", "LiberationSans", "Arial", "Calibri"],
        },
        "writer": {"required_sections": required_sections},
    }
    if args.english:
        quality_profile["translation"] = {
            "required_sections": required_sections,
            "request_status": "frozen-for-translation",
            "require_independent_translator": True,
            "fidelity_report": "06-translator/translation-fidelity-report.json",
        }
    write_json(root / "00-admin" / "quality-profile.json", quality_profile, overwrite=overwrite)
    roster = {
        "schema_version": 1,
        "collaboration_mode": args.collaboration_mode,
        "agents": [],
    }
    write_json(root / "02-captain" / "collaboration" / "agent-roster.json", roster, overwrite=overwrite)

    prompt_source_manifest = prompt_bundle["manifest"]
    original_source = prompt_bundle["sources"]["original"]
    canonical_source = prompt_bundle["sources"]["canonical"]
    enforcement_note_source = prompt_bundle["sources"]["machine_enforcement_note"]
    difference_source = prompt_bundle["sources"]["difference"]
    privacy = prompt_bundle["privacy"]
    prompt_dir = root / "05-writer" / "prompts"
    original_target = prompt_dir / "original-ai-writing-prompts.txt"
    canonical_target = prompt_dir / "ai-writing-prompts.txt"
    enforcement_note_target = prompt_dir / "canonical-adaptation.txt"
    difference_target = prompt_dir / "original-to-canonical.diff"
    copy_reference(original_source, original_target, overwrite=overwrite)
    copy_reference(canonical_source, canonical_target, overwrite=overwrite)
    copy_reference(enforcement_note_source, enforcement_note_target, overwrite=overwrite)
    copy_reference(difference_source, difference_target, overwrite=overwrite)
    if sha256(original_target) != sha256(original_source):
        raise ValueError("Workspace immutable original prompt differs from the approved source.")
    if sha256(canonical_target) != sha256(canonical_source):
        raise ValueError("Workspace canonical writer prompt differs from the approved source.")
    if sha256(enforcement_note_target) != sha256(enforcement_note_source):
        raise ValueError("Workspace prompt machine-enforcement note differs from the approved source.")
    if sha256(difference_target) != sha256(difference_source):
        raise ValueError("Workspace prompt difference record differs from the approved source.")
    prompt_subject = {
        "original": {"path": "05-writer/prompts/original-ai-writing-prompts.txt", "sha256": sha256(original_target)},
        "canonical": {"path": "05-writer/prompts/ai-writing-prompts.txt", "sha256": sha256(canonical_target)},
        "difference": {"path": "05-writer/prompts/original-to-canonical.diff", "sha256": sha256(difference_target)},
        "machine_enforcement_note": {"path": "05-writer/prompts/canonical-adaptation.txt", "sha256": sha256(enforcement_note_target)},
        "privacy_scan": privacy,
    }
    prompt_workspace_manifest = {
        "schema_version": 3,
        **prompt_subject,
        "subject_hash": canonical_hash(prompt_subject),
        "approval_status": "pending",
        "independent_review": None,
        "captain_approval": None,
    }
    prompt_workspace_manifest["state_hash"] = canonical_hash(prompt_workspace_manifest)
    write_json(prompt_dir / "prompt-adaptation-manifest.json", prompt_workspace_manifest, overwrite=overwrite)
    write_json(
        root / "05-writer" / "requests" / "section-request-template.json",
        {
            "schema_version": 2,
            "section": "",
            "request_status": "draft",
            "canonical_markdown": {"path": "", "sha256": ""},
            "request_schema": {"path": "", "sha256": ""},
            "contract_hash": "",
            "request_text": "",
            "page_budget": {
                "maximum_pages": 0,
                "template_path": "",
                "evidence_required_at_completion": True,
                "typography": {
                    "minimum_body_font_pt": args.minimum_body_font_pt,
                    "minimum_table_font_pt": minimum_table_font_pt,
                    "minimum_caption_font_pt": minimum_caption_font_pt,
                },
            },
            "request_hash": "",
        },
        overwrite=overwrite,
    )
    write_json(
        root / "05-writer" / "requests" / "accepted-input-manifest-template.json",
        {
            "schema_version": 2,
            "section": "",
            "request_status": "draft",
            "accepted_inputs": [{"category": "", "path": "", "sha256": "", "acceptance_record_ids": []}],
            "acceptance_records": [{"record_id": "", "category": "", "path": "", "sha256": "", "accepted_by_agent_id": "", "accepted_by_role": "", "status": "draft"}],
        },
        overwrite=overwrite,
    )
    register_request_files(
        root,
        required_sections,
        args.questions,
        letter_questions,
        overwrite=overwrite,
    )
    copy_reference(
        assets.parent / "plotting" / "contest_plot_style.py",
        root / "01-shared" / "style" / "contest_plot_style.py",
        overwrite=overwrite,
    )
    copy_reference(
        refs / "bibliography-compile-receipt-schema.json",
        root / "02-captain" / "reviews" / "bibliography-template-compile.schema.json",
        overwrite=overwrite,
    )
    copy_reference(
        refs / "page-count-evidence-schema.json",
        root / "00-admin" / "contracts" / "page-count-evidence.schema.json",
        overwrite=overwrite,
    )
    copy_reference(
        refs / "font-settings-audit-schema.json",
        root / "00-admin" / "contracts" / "font-settings-audit.schema.json",
        overwrite=overwrite,
    )
    copy_reference(
        refs / "literature-verification-event-schema.json",
        root / "01-shared" / "literature" / "verification-event.schema.json",
        overwrite=overwrite,
    )
    copy_reference(
        refs / "literature-verification-correction-schema.json",
        root / "01-shared" / "literature" / "verification-correction.schema.json",
        overwrite=overwrite,
    )
    copy_tree_contents(
        assets / "chinese-project",
        root / "05-writer" / "chinese-project",
        overwrite=overwrite,
    )
    if args.english:
        copy_tree_contents(
            assets / "english-project",
            root / "05-writer" / "english-project",
            overwrite=overwrite,
        )
        copy_reference(
            refs / "translation-agent-instruction.txt",
            root / "06-translator" / "requests" / "translation-agent-instruction.txt",
            overwrite=overwrite,
        )
        copy_reference(
            refs / "translation-request-template.txt",
            root / "06-translator" / "requests" / "translation-request-template.txt",
            overwrite=overwrite,
        )
        copy_reference(
            refs / "translation-request-schema.json",
            root / "06-translator" / "requests" / "translation-request-schema.json",
            overwrite=overwrite,
        )
        copy_reference(
            refs / "translation-receipt-schema.json",
            root / "06-translator" / "requests" / "translation-receipt-schema.json",
            overwrite=overwrite,
        )

    snapshot_toolchain(skill_root, root, overwrite=overwrite)

    print(f"Initialized workspace at: {root}")
    print(f"Prepared {args.questions} question folders.")
    print(f"Language mode: {'english' if args.english else 'chinese'}")
    print(f"Execution mode: {execution_mode}")
    print(f"Collaboration mode: {args.collaboration_mode}")
    print(f"Counted-page target: {args.paper_min_pages}-{args.paper_max_pages}")
    actual_state = json.loads(state_path.read_text(encoding="utf-8"))
    print(f"State: {actual_state['status']}")
    print(f"Overwrite mode: {'yes' if overwrite else 'no'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
