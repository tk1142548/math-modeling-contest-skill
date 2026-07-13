from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re

from workflow_evidence import artifact, canonical_hash, now_utc, parse_utc, validate_id


EVENT_KINDS = {
    "official-page",
    "official-document",
    "publisher-page",
    "doi-metadata",
    "bibliographic-database",
    "dataset-download",
    "raw-snapshot",
}
FUTURE_TOLERANCE = timedelta(minutes=5)
URL_RE = re.compile(r"^https://[^\s]+$", re.IGNORECASE)
SOURCE_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def load_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows: list[dict] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid JSONL at {path}:{line_number}: {error}") from error
        if not isinstance(row, dict):
            raise ValueError(f"JSONL row must be an object at {path}:{line_number}")
        rows.append(row)
    return rows


def append_unique(path: Path, key: str, value: str, payload: dict) -> None:
    rows = load_jsonl(path)
    if any(str(row.get(key, "")) == value for row in rows):
        raise ValueError(f"Duplicate {key}={value!r} in {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")


def validated_time(raw: str | None, label: str) -> str:
    value = raw or now_utc()
    parsed = parse_utc(value)
    if parsed > datetime.now(timezone.utc) + FUTURE_TOLERANCE:
        raise ValueError(f"{label} must not be in the future beyond the five-minute clock tolerance")
    return parsed.replace(microsecond=0).isoformat()


def validate_source_key(value: str) -> None:
    if not SOURCE_KEY_RE.fullmatch(value):
        raise ValueError(
            "source_key must start with a letter or digit and contain only "
            "ASCII letters, digits, dot, dash, or underscore. Case is preserved for BibTeX identity."
        )


def record_verification(args: argparse.Namespace) -> dict:
    root = Path(args.root).expanduser().resolve()
    validate_id(args.event_id, "event_id")
    validate_source_key(args.source_key)
    if args.event_kind not in EVENT_KINDS:
        raise ValueError(f"Unsupported event_kind={args.event_kind!r}")
    if not URL_RE.fullmatch(args.final_url.strip()):
        raise ValueError("final_url must be the resolved HTTPS URL, not a query or redirect placeholder")
    for label in ("platform", "status_or_identifier", "title"):
        if not str(getattr(args, label)).strip():
            raise ValueError(f"{label} is required")
    numeric_critical = bool(args.numeric_critical)
    raw_snapshot = artifact(root, args.raw_snapshot) if args.raw_snapshot else None
    acquired_at = validated_time(args.acquired_at, "acquired_at") if args.acquired_at else ""
    if numeric_critical and (
        raw_snapshot is None or not args.license_or_terms.strip() or not acquired_at
    ):
        raise ValueError(
            "A numeric-critical source requires a non-empty local raw snapshot, "
            "SHA-256, license_or_terms, and timezone-aware acquired_at"
        )
    payload = {
        "schema_version": 1,
        "event_id": args.event_id,
        "event_kind": args.event_kind,
        "recorded_at": validated_time(args.recorded_at, "recorded_at"),
        "source_key": args.source_key,
        "platform": args.platform.strip(),
        "final_url": args.final_url.strip(),
        "status_or_identifier": args.status_or_identifier.strip(),
        "title": args.title.strip(),
        "numeric_critical": numeric_critical,
        "raw_snapshot": raw_snapshot,
        "license_or_terms": args.license_or_terms.strip(),
        "acquired_at": acquired_at,
        "notes": args.notes.strip(),
    }
    payload["event_hash"] = canonical_hash(payload)
    append_unique(
        root / "01-shared" / "literature" / "verification-events.jsonl",
        "event_id",
        args.event_id,
        payload,
    )
    return payload


def record_correction(args: argparse.Namespace) -> dict:
    root = Path(args.root).expanduser().resolve()
    validate_id(args.correction_id, "correction_id")
    validate_id(args.superseded_event_id, "superseded_event_id")
    validate_id(args.replacement_event_id, "replacement_event_id")
    if args.superseded_event_id == args.replacement_event_id:
        raise ValueError("A verification correction must name a distinct replacement event")
    events = {
        str(row.get("event_id", "")): row
        for row in load_jsonl(root / "01-shared" / "literature" / "verification-events.jsonl")
    }
    if args.superseded_event_id not in events or args.replacement_event_id not in events:
        raise ValueError("Both superseded and replacement verification events must already exist")
    if events[args.superseded_event_id].get("source_key") != events[args.replacement_event_id].get("source_key"):
        raise ValueError("A verification correction cannot replace an event with a different source_key")
    if not args.reason.strip():
        raise ValueError("A correction reason is required")
    payload = {
        "schema_version": 1,
        "correction_id": args.correction_id,
        "status": "superseded",
        "superseded_event_id": args.superseded_event_id,
        "replacement_event_id": args.replacement_event_id,
        "reason": args.reason.strip(),
        "recorded_at": validated_time(args.recorded_at, "recorded_at"),
    }
    payload["correction_hash"] = canonical_hash(payload)
    append_unique(
        root / "01-shared" / "literature" / "verification-corrections.jsonl",
        "correction_id",
        args.correction_id,
        payload,
    )
    return payload


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(
        description="Append hash-bound source verification and supersession events."
    )
    sub = main.add_subparsers(dest="command", required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--root", required=True)
    verify.add_argument("--event-id", required=True)
    verify.add_argument("--source-key", required=True)
    verify.add_argument("--event-kind", required=True, choices=sorted(EVENT_KINDS))
    verify.add_argument("--platform", required=True)
    verify.add_argument("--final-url", required=True)
    verify.add_argument("--status-or-identifier", required=True)
    verify.add_argument("--title", required=True)
    verify.add_argument("--recorded-at")
    verify.add_argument("--numeric-critical", action="store_true")
    verify.add_argument("--raw-snapshot")
    verify.add_argument("--license-or-terms", default="")
    verify.add_argument("--acquired-at")
    verify.add_argument("--notes", default="")

    correct = sub.add_parser("correct")
    correct.add_argument("--root", required=True)
    correct.add_argument("--correction-id", required=True)
    correct.add_argument("--superseded-event-id", required=True)
    correct.add_argument("--replacement-event-id", required=True)
    correct.add_argument("--reason", required=True)
    correct.add_argument("--recorded-at")
    return main


def main() -> int:
    args = parser().parse_args()
    try:
        payload = record_verification(args) if args.command == "verify" else record_correction(args)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"error: {error}", file=__import__("sys").stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
