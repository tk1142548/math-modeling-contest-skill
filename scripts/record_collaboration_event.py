from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def artifact(root: Path, raw: str) -> dict:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = root / path
    path = path.resolve()
    try:
        relative = path.relative_to(root)
    except ValueError as error:
        raise ValueError(f"Artifact is outside the workspace: {path}") from error
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"Artifact is missing or empty: {path}")
    return {"path": relative.as_posix(), "sha256": sha256(path)}


def append_unique(path: Path, key: str, value: str, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSONL in {path}: {error}") from error
            existing.append(row)
    if any(row.get(key) == value for row in existing):
        raise ValueError(f"Duplicate {key}={value!r} in {path}")
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(description="Record hashed agent runs, handoffs, and review rounds.")
    sub = main.add_subparsers(dest="event", required=True)

    run = sub.add_parser("run")
    run.add_argument("--root", required=True)
    run.add_argument("--run-id", required=True)
    run.add_argument("--agent-id", required=True)
    run.add_argument("--role", required=True)
    run.add_argument("--task", required=True)
    run.add_argument("--started-at", required=True)
    run.add_argument("--completed-at", default=None)
    run.add_argument("--input", action="append", default=[])
    run.add_argument("--output", action="append", required=True)

    handoff = sub.add_parser("handoff")
    handoff.add_argument("--root", required=True)
    handoff.add_argument("--handoff-id", required=True)
    handoff.add_argument("--sender", required=True)
    handoff.add_argument("--receiver", required=True)
    handoff.add_argument("--acceptance-condition", required=True)
    handoff.add_argument("--artifact", action="append", required=True)

    review = sub.add_parser("review")
    review.add_argument("--root", required=True)
    review.add_argument("--round-id", required=True)
    review.add_argument("--scope", required=True)
    review.add_argument("--author", required=True)
    review.add_argument("--reviewer", required=True)
    review.add_argument("--artifact-snapshot", required=True)
    review.add_argument("--review-file", required=True)
    review.add_argument("--response-file", required=True)
    review.add_argument("--verification-file", required=True)
    review.add_argument("--verdict", required=True, choices=("revise", "pass"))
    review.add_argument("--open-blockers", type=int, required=True)
    review.add_argument("--open-majors", type=int, required=True)
    return main


def main() -> int:
    args = parser().parse_args()
    try:
        root = Path(args.root).expanduser().resolve()
        if args.event == "run":
            payload = {
                "run_id": args.run_id,
                "agent_id": args.agent_id,
                "role": args.role,
                "task": args.task,
                "started_at": args.started_at,
                "completed_at": args.completed_at or now_utc(),
                "inputs": [artifact(root, raw) for raw in args.input],
                "outputs": [artifact(root, raw) for raw in args.output],
                "status": "complete",
            }
            target = root / "02-captain" / "collaboration" / "agent-runs.jsonl"
            append_unique(target, "run_id", args.run_id, payload)
        elif args.event == "handoff":
            if args.sender == args.receiver:
                raise ValueError("Sender and receiver must differ.")
            payload = {
                "handoff_id": args.handoff_id,
                "sender_agent_id": args.sender,
                "receiver_agent_id": args.receiver,
                "acceptance_condition": args.acceptance_condition,
                "artifacts": [artifact(root, raw) for raw in args.artifact],
                "accepted_at": now_utc(),
                "status": "accepted",
            }
            target = root / "02-captain" / "collaboration" / "handoffs.jsonl"
            append_unique(target, "handoff_id", args.handoff_id, payload)
        else:
            if args.author == args.reviewer:
                raise ValueError("The artifact author and reviewer must differ.")
            if args.open_blockers < 0 or args.open_majors < 0:
                raise ValueError("Open finding counts cannot be negative.")
            if args.verdict == "pass" and (args.open_blockers or args.open_majors):
                raise ValueError("A pass cannot retain open blocker or major findings.")
            payload = {
                "round_id": args.round_id,
                "scope": args.scope,
                "author_agent_id": args.author,
                "reviewer_agent_id": args.reviewer,
                "artifact_snapshot": artifact(root, args.artifact_snapshot),
                "review": artifact(root, args.review_file),
                "response": artifact(root, args.response_file),
                "verification": artifact(root, args.verification_file),
                "verdict": args.verdict,
                "open_blockers": args.open_blockers,
                "open_majors": args.open_majors,
                "verified_at": now_utc(),
                "status": "verified",
            }
            target = root / "07-reviewer" / "review-rounds.jsonl"
            append_unique(target, "round_id", args.round_id, payload)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
