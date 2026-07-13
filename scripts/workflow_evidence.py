from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
from typing import Any


SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def parse_utc(raw: str) -> datetime:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Timestamp is missing.")
    value = raw.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError(f"Timestamp must include a timezone: {raw!r}")
    return parsed.astimezone(timezone.utc)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_hash(payload: dict[str, Any], *, omit: tuple[str, ...] = ()) -> str:
    normalized = {key: value for key, value in payload.items() if key not in omit}
    encoded = json.dumps(
        normalized,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"JSON artifact is missing or empty: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON in {path}: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError(f"JSON artifact must contain an object: {path}")
    return payload


def workspace_path(
    root: Path,
    raw: str | Path,
    *,
    must_exist: bool = True,
    nonempty: bool = True,
) -> tuple[Path, str]:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = root / path
    path = path.resolve()
    try:
        relative = path.relative_to(root)
    except ValueError as error:
        raise ValueError(f"Artifact is outside the workspace: {path}") from error
    if must_exist and not path.is_file():
        raise FileNotFoundError(f"Artifact is missing: {path}")
    if must_exist and nonempty and path.stat().st_size == 0:
        raise FileNotFoundError(f"Artifact is empty: {path}")
    return path, relative.as_posix()


def artifact(root: Path, raw: str | Path, *, include_content: bool = False) -> dict[str, Any]:
    path, relative = workspace_path(root, raw)
    result: dict[str, Any] = {"path": relative, "sha256": sha256(path)}
    if include_content:
        raw_bytes = path.read_bytes()
        try:
            result.update({"content_encoding": "utf-8", "content": raw_bytes.decode("utf-8")})
        except UnicodeDecodeError:
            result.update(
                {
                    "content_encoding": "base64",
                    "content": base64.b64encode(raw_bytes).decode("ascii"),
                }
            )
    return result


def artifact_valid(root: Path, item: object) -> bool:
    if not isinstance(item, dict):
        return False
    relative = str(item.get("path", "")).strip()
    expected = str(item.get("sha256", "")).strip().lower()
    if not relative or not SHA256_RE.fullmatch(expected):
        return False
    try:
        path, _ = workspace_path(root, relative)
    except (OSError, ValueError):
        return False
    return sha256(path) == expected


def embedded_content_valid(item: object) -> bool:
    if not isinstance(item, dict):
        return False
    expected = str(item.get("sha256", "")).strip().lower()
    encoding = item.get("content_encoding")
    content = item.get("content")
    if not SHA256_RE.fullmatch(expected) or not isinstance(content, str):
        return False
    try:
        raw = content.encode("utf-8") if encoding == "utf-8" else base64.b64decode(content, validate=True)
    except (ValueError, UnicodeEncodeError):
        return False
    return encoding in {"utf-8", "base64"} and hashlib.sha256(raw).hexdigest() == expected


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    if path.exists():
        raise FileExistsError(f"Immutable JSON artifact already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    try:
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def atomic_replace_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    try:
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def roster_agents(root: Path) -> dict[str, set[str]]:
    roster = load_json(root / "02-captain" / "collaboration" / "agent-roster.json")
    agents = roster.get("agents")
    if not isinstance(agents, list):
        raise ValueError("Agent roster must contain an agents list.")
    result: dict[str, set[str]] = {}
    for item in agents:
        if not isinstance(item, dict):
            continue
        agent_id = str(item.get("agent_id", "")).strip()
        roles = item.get("roles", [])
        if agent_id and isinstance(roles, list):
            result[agent_id] = {str(role).strip() for role in roles if str(role).strip()}
    return result


def require_registered_agent(root: Path, agent_id: str, role: str) -> None:
    agents = roster_agents(root)
    if agent_id not in agents:
        raise ValueError(f"Agent is not registered: {agent_id!r}")
    if role not in agents[agent_id]:
        raise ValueError(f"Agent {agent_id!r} is not registered for role {role!r}.")


def validate_id(value: str, label: str) -> None:
    if not SAFE_ID.fullmatch(value):
        raise ValueError(
            f"{label} must start with a lowercase letter or digit and contain only "
            "lowercase letters, digits, dot, dash, or underscore."
        )
