from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys


SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def relative_file(root: Path, raw: str) -> tuple[Path, str]:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = root / path
    path = path.resolve()
    try:
        relative = path.relative_to(root)
    except ValueError as error:
        raise ValueError(f"Prompt-run artifact is outside the workspace: {path}") from error
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"Prompt-run artifact is missing or empty: {path}")
    return path, relative.as_posix()


def main() -> int:
    parser = argparse.ArgumentParser(description="Record a verifiable writer prompt invocation.")
    parser.add_argument("--root", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--section", required=True)
    parser.add_argument("--writer-agent-id", required=True)
    parser.add_argument("--request-file", required=True)
    parser.add_argument("--output-file", required=True)
    parser.add_argument("--input", action="append", default=[])
    parser.add_argument(
        "--system-prompt",
        default="05-writer/prompts/ai-writing-prompts.txt",
    )
    args = parser.parse_args()
    try:
        if not SAFE_ID.fullmatch(args.run_id):
            raise ValueError("--run-id must contain only lowercase letters, digits, dot, dash, or underscore.")
        if not SAFE_ID.fullmatch(args.section):
            raise ValueError("--section must be a stable lowercase identifier.")
        root = Path(args.root).expanduser().resolve()
        system_path, system_rel = relative_file(root, args.system_prompt)
        request_path, request_rel = relative_file(root, args.request_file)
        output_path, output_rel = relative_file(root, args.output_file)
        inputs = []
        for raw in args.input:
            path, relative = relative_file(root, raw)
            inputs.append({"path": relative, "sha256": sha256(path)})
        payload = {
            "schema_version": 1,
            "run_id": args.run_id,
            "section": args.section,
            "writer_agent_id": args.writer_agent_id,
            "recorded_at": now_utc(),
            "system_prompt": {"path": system_rel, "sha256": sha256(system_path)},
            "request": {"path": request_rel, "sha256": sha256(request_path)},
            "inputs": inputs,
            "output": {"path": output_rel, "sha256": sha256(output_path)},
            "status": "complete",
        }
        receipt_dir = root / "05-writer" / "prompt-runs"
        receipt_dir.mkdir(parents=True, exist_ok=True)
        receipt = receipt_dir / f"{args.run_id}.json"
        if receipt.exists():
            raise FileExistsError(f"Prompt receipt already exists: {receipt}")
        receipt.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
