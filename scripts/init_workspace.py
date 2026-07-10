from __future__ import annotations

import argparse
from pathlib import Path
import shutil


QUESTION_SUBDIRS = ("src", "data-prep", "results", "figures")


def write_text(path: Path, content: str, *, overwrite: bool = False) -> bool:
    if path.exists() and not overwrite:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def create_question_dirs(
    base: Path,
    count: int,
    with_runtime_dirs: bool,
    *,
    overwrite: bool = False,
) -> None:
    for idx in range(1, count + 1):
        qdir = base / f"q{idx}"
        qdir.mkdir(parents=True, exist_ok=True)
        if with_runtime_dirs:
            for subdir in QUESTION_SUBDIRS:
                (qdir / subdir).mkdir(parents=True, exist_ok=True)
            write_text(
                qdir / "README.md",
                (
                    f"# Question {idx} Reproducibility\n\n"
                    "Fill this before handing results to the writer.\n\n"
                    "- Modeling document:\n"
                    "- Input data files:\n"
                    "- Environment or package requirements:\n"
                    "- Run commands:\n"
                    "- Random seeds:\n"
                    "- Output tables:\n"
                    "- Output figures:\n"
                    "- Sanity checks:\n"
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
        else:
            if target.exists() and not overwrite:
                continue
            shutil.copy2(item, target)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Initialize a mathematical modeling contest workspace."
    )
    parser.add_argument("--root", required=True, help="Target contest workspace directory.")
    parser.add_argument(
        "--questions",
        type=int,
        default=4,
        help="Number of sub-questions to prepare folders for. Default: 4.",
    )
    parser.add_argument(
        "--english",
        action="store_true",
        help="Create translator and English-project folders for English submission.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Create missing folders and files in an existing workspace without overwriting.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite scaffold files and bundled templates in the target workspace.",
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
    skill_root = Path(__file__).resolve().parents[1]
    refs = skill_root / "references"
    assets = skill_root / "assets" / "writer-templates"
    overwrite = bool(args.force)

    if root.exists() and any(root.iterdir()) and not (args.resume or args.force):
        parser.error(
            f"Target workspace is not empty: {root}. "
            "Use --resume to preserve existing files or --force to overwrite scaffold files."
        )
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

    create_question_dirs(
        root / "03-modeler" / "questions",
        args.questions,
        False,
        overwrite=overwrite,
    )
    create_question_dirs(
        root / "04-coder" / "questions",
        args.questions,
        True,
        overwrite=overwrite,
    )

    write_text(
        root / "00-admin" / "contest-profile.md",
        (
            "# Contest Profile\n\n"
            "- Contest name:\n"
            "- Problem identifier:\n"
            "- Submission language:\n"
            "- Question count:\n"
            "- Deadline:\n"
            "- Page limit rule:\n"
            "- Official template rule:\n"
            "- Template source:\n"
            "- AI-use rule:\n"
            "- Extra deliverables:\n"
            "- Current stage: Phase 0\n"
            "- Notes:\n"
        ),
        overwrite=overwrite,
    )
    write_text(
        root / "00-admin" / "progress-checkpoints.md",
        "# Progress Checkpoints\n\n- Phase 0: pending\n- Phase 1: pending\n- Phase 2: pending\n- Phase 3: pending\n- Phase 4: pending\n",
        overwrite=overwrite,
    )
    write_text(
        root / "01-shared" / "literature" / "literature-notes.md",
        "# Literature Notes\n\nFollow the template in the skill reference before adding entries.\n",
        overwrite=overwrite,
    )
    write_text(
        root / "01-shared" / "literature" / "refs.bib",
        "",
        overwrite=overwrite,
    )
    write_text(
        root / "01-shared" / "style" / "figure-style.md",
        "# Figure Style\n\n- Preferred palette:\n- Font family:\n- Legend language:\n- Line width / marker rules:\n- Figure naming convention:\n",
        overwrite=overwrite,
    )
    write_text(
        root / "03-modeler" / "phase-1" / "background-analysis.md",
        "# Background Analysis\n\n- Problem background:\n- Core setting:\n- Key uncertainties:\n- Data to search:\n- First modeling thoughts:\n",
        overwrite=overwrite,
    )
    write_text(
        root / "03-modeler" / "phase-1" / "idea-draft.md",
        "# Idea Draft\n\n## Overall decomposition\n\n## Candidate methods\n\n## Risks and open questions\n",
        overwrite=overwrite,
    )
    write_text(
        root / "99-logs" / "master-iteration-log.md",
        "# Master Iteration Log\n\n",
        overwrite=overwrite,
    )
    write_text(
        root / "99-logs" / "stop-checkpoints.md",
        "# Stop Checkpoints\n\n",
        overwrite=overwrite,
    )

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
    print("English submission mode: yes" if args.english else "English submission mode: no")
    print("Overwrite mode: yes" if overwrite else "Overwrite mode: no")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
