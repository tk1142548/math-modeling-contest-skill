from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil


QUESTION_SUBDIRS = ("src", "config", "data-prep", "results", "figures")


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def write_text(path: Path, content: str, *, overwrite: bool = False) -> bool:
    if path.exists() and not overwrite:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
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
        root / "03-modeler" / "phase-1",
        root / "03-modeler" / "questions",
        root / "04-coder" / "questions",
        root / "05-writer" / "prompts",
        root / "05-writer" / "chinese-project",
        root / "99-logs",
    ]
    if args.english:
        directories.extend(
            [
                root / "05-writer" / "english-project",
                root / "06-translator" / "glossary",
                root / "06-translator" / "requests",
                root / "06-translator" / "translated-sections",
            ]
        )
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)

    for idx in range(1, args.questions + 1):
        (root / "03-modeler" / "questions" / f"q{idx}").mkdir(parents=True, exist_ok=True)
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
            "# Figure Style\n\n- Palette and semantic color mapping:\n"
            "- Font family and final size:\n- Legend language:\n"
            "- Line, marker, and uncertainty rules:\n- Export formats:\n"
            "- Figure naming convention:\n"
        ),
        "01-shared/style/figure-manifest.csv": (
            "figure_id,core_conclusion,source_data,generation_script,outputs,"
            "caption_status,qa_status,notes\n"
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
        "99-logs/master-iteration-log.md": "# Master Iteration Log\n\n",
        "99-logs/stop-checkpoints.md": "# Stop Checkpoints\n\n",
    }
    for relative, content in scaffold.items():
        write_text(root / relative, content, overwrite=overwrite)

    state_path = root / "00-admin" / "project-state.json"
    state = {
        "schema_version": 1,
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

    copy_reference(
        refs / "ai-writing-prompts.txt",
        root / "05-writer" / "prompts" / "ai-writing-prompts.txt",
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

    print(f"Initialized workspace at: {root}")
    print(f"Prepared {args.questions} question folders.")
    print(f"Language mode: {'english' if args.english else 'chinese'}")
    print(f"Execution mode: {execution_mode}")
    actual_state = json.loads(state_path.read_text(encoding="utf-8"))
    print(f"State: {actual_state['status']}")
    print(f"Overwrite mode: {'yes' if overwrite else 'no'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
