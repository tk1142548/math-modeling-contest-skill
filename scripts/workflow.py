from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

from audit_quality_contracts import stage_checks as quality_stage_checks


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_state(root: Path) -> dict:
    path = root / "00-admin" / "project-state.json"
    if not path.exists():
        raise FileNotFoundError(f"Missing workflow state: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def gates_for(state: dict) -> list[str]:
    return ["phase-0", "phase-1", *[f"q{i}" for i in range(1, int(state["question_count"]) + 1)], "phase-3", "phase-4"]


def nonempty(path: Path, minimum: int = 1) -> bool:
    return path.is_file() and path.stat().st_size >= minimum


def any_nonempty(root: Path, pattern: str, minimum: int = 1) -> bool:
    return any(nonempty(path, minimum) for path in root.glob(pattern))


def csv_rows(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return sum(1 for row in csv.DictReader(handle) if any(str(value).strip() for value in row.values()))


def profile_complete(path: Path) -> bool:
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8")
    required = (
        "Contest name",
        "Problem identifier",
        "Submission language",
        "Question count",
        "Deadline",
        "Page limit",
        "Official template rule",
        "AI-use rule",
        "Required deliverables",
        "Execution mode",
    )
    for key in required:
        match = re.search(
            rf"^-\s*{re.escape(key)}[^:\r\n]*:[ \t]*([^\r\n]+)$",
            text,
            re.MULTILINE | re.IGNORECASE,
        )
        if not match or not match.group(1).strip() or match.group(1).strip().lower() in {"unknown", "tbd", "pending"}:
            return False
    return True


def check_gate(root: Path, state: dict, gate: str) -> list[dict]:
    checks: list[tuple[str, bool]] = []
    if gate == "phase-0":
        checks = [
            ("contest profile complete", profile_complete(root / "00-admin/contest-profile.md")),
            ("rules evidence populated", nonempty(root / "00-admin/rules-evidence.md", 300)),
            ("global skeleton and page budget populated", nonempty(root / "00-admin/global-paper-skeleton.md", 300)),
            ("official problem input present", any_nonempty(root, "01-shared/problem/**/*", 500)),
            ("template compile review present", any_nonempty(root, "02-captain/reviews/phase0-template-compile*.md", 200)),
        ]
    elif gate == "phase-1":
        checks = [
            ("background analysis populated", nonempty(root / "03-modeler/phase-1/background-analysis.md", 500)),
            ("global architecture populated", nonempty(root / "03-modeler/phase-1/idea-draft.md", 700)),
            ("model scorecard populated", nonempty(root / "03-modeler/phase-1/model-scorecard.md", 500)),
            ("validation plan populated", nonempty(root / "03-modeler/phase-1/validation-plan.md", 400)),
            ("evidence ledger has rows", csv_rows(root / "01-shared/evidence-ledger.csv") > 0),
            ("terminology ledger has rows", csv_rows(root / "01-shared/terminology-ledger.csv") > 0),
            ("literature notes populated", nonempty(root / "01-shared/literature/literature-notes.md", 700)),
            ("assumption register populated", nonempty(root / "01-shared/assumption-register.md", 300)),
            ("captain Phase 1 review present", any_nonempty(root, "02-captain/reviews/phase1*.md", 200)),
        ]
    elif re.fullmatch(r"q\d+", gate):
        q = gate
        reviews = list((root / "02-captain/reviews").glob(f"{q}-*.md"))
        checks = [
            ("modeling document populated", nonempty(root / f"03-modeler/questions/{q}/{q}-modeling-document.md", 800)),
            ("figure contracts populated", nonempty(root / f"03-modeler/questions/{q}/{q}-figure-contracts.md", 250)),
            ("coding task populated", nonempty(root / f"04-coder/questions/{q}/{q}-coding-task.md", 250)),
            ("executable source present", any(any_nonempty(root, f"04-coder/questions/{q}/src/*{ext}", 100) for ext in (".py", ".R", ".m", ".jl", ".ipynb"))),
            ("reproducibility README populated", nonempty(root / f"04-coder/questions/{q}/README.md", 350)),
            ("durable result present", any_nonempty(root, f"04-coder/questions/{q}/results/*", 80)),
            ("run note present", any_nonempty(root, f"04-coder/questions/{q}/results/*run-note*.md", 200)),
            ("model, result, and writing reviews present", sum(nonempty(path, 150) for path in reviews) >= 3),
            ("writer project populated", any_nonempty(root, "05-writer/*-project/*.tex", 3000)),
        ]
    elif gate == "phase-3":
        checks = [
            ("sensitivity or robustness output present", any_nonempty(root, "04-coder/questions/*/results/*sensitivity*", 80) or any_nonempty(root, "04-coder/questions/*/results/*robust*", 80)),
            ("full paper source populated", any_nonempty(root, "05-writer/*-project/*.tex", 8000)),
            ("full-paper rubric review present", any_nonempty(root, "02-captain/reviews/*rubric*.md", 500)),
        ]
    elif gate == "phase-4":
        project = "english-project" if state.get("language_mode") == "english" else "chinese-project"
        checks = [
            ("final PDF present", any_nonempty(root, f"05-writer/{project}/*.pdf", 10000)),
            ("workspace JSON audit present", nonempty(root / "00-admin/workspace-audit.json", 100)),
            ("workspace Markdown audit present", nonempty(root / "00-admin/workspace-audit.md", 100)),
            ("final visual PDF audit present", any_nonempty(root, "02-captain/reviews/final-pdf-audit*.md", 300)),
        ]
    else:
        raise ValueError(f"Unknown gate: {gate}")
    results = [{"name": name, "passed": passed} for name, passed in checks]
    results.extend(quality_stage_checks(root, state, gate))
    return results


def print_check(gate: str, results: list[dict]) -> None:
    print(f"Gate: {gate}")
    for result in results:
        detail = f" -- {result['detail']}" if result.get("detail") else ""
        print(f"[{'PASS' if result['passed'] else 'FAIL'}] {result['name']}{detail}")
    print(f"Overall: {'PASS' if all(item['passed'] for item in results) else 'FAIL'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check and advance contest workflow gates.")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("status", "check", "advance"):
        child = sub.add_parser(command)
        child.add_argument("--root", required=True)
        if command != "status":
            child.add_argument("--gate", required=True)
    args = parser.parse_args()
    root = Path(args.root).expanduser().resolve()
    try:
        state = load_state(root)
        gates = gates_for(state)
        if args.command == "status":
            print(json.dumps(state, ensure_ascii=False, indent=2))
            return 0
        if args.gate not in gates:
            raise ValueError(f"Gate {args.gate!r} is not valid for this workspace: {gates}")
        results = check_gate(root, state, args.gate)
        print_check(args.gate, results)
        if not all(item["passed"] for item in results):
            return 2
        if args.command == "check":
            return 0
        if state.get("current_gate") != args.gate:
            raise ValueError(
                f"Out-of-order transition: current gate is {state.get('current_gate')}, requested {args.gate}."
            )
        index = gates.index(args.gate)
        if args.gate not in state["completed_gates"]:
            state["completed_gates"].append(args.gate)
        if index + 1 < len(gates):
            state["current_gate"] = gates[index + 1]
            state["status"] = "active"
        else:
            state["current_gate"] = None
            state["status"] = "complete"
        state["updated_at"] = now_utc()
        (root / "00-admin/project-state.json").write_text(
            json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"Advanced workflow. Next gate: {state['current_gate']}")
        return 0
    except (FileNotFoundError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
