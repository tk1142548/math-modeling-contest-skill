from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import sys
import zipfile


EXCLUDED_DIRS = {".git", "__pycache__", "tmp", "build", "buildcheck", "out"}
EXCLUDED_SUFFIXES = {
    ".aux", ".bbl", ".blg", ".fdb_latexmk", ".fls", ".log", ".out", ".synctex.gz", ".toc", ".xdv", ".pyc"
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def excluded(path: Path) -> bool:
    if any(part in EXCLUDED_DIRS for part in path.parts):
        return True
    name = path.name.lower()
    return any(name.endswith(suffix) for suffix in EXCLUDED_SUFFIXES)


def final_paper(root: Path, explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"Paper not found: {path}")
        return path
    state_path = root / "00-admin/project-state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    project = "english-project" if state.get("language_mode") == "english" else "chinese-project"
    candidates = [path for path in (root / "05-writer" / project).glob("*.pdf") if path.stat().st_size >= 10000]
    if not candidates:
        raise FileNotFoundError("No final paper PDF found; pass --paper explicitly.")
    return max(candidates, key=lambda path: (path.stat().st_mtime, path.stat().st_size))


def reproducibility_files(root: Path, output: Path) -> list[tuple[Path, PurePosixPath]]:
    items = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.resolve() == output.resolve():
            continue
        rel = path.relative_to(root)
        if excluded(rel):
            continue
        items.append((path, PurePosixPath(rel.as_posix())))
    return items


def write_archive(output: Path, items: list[tuple[Path, PurePosixPath]]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest_lines = []
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for source, arcname in items:
            data = source.read_bytes()
            info = zipfile.ZipInfo(str(arcname), date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
            manifest_lines.append(f"{sha256_bytes(data)}  {arcname}")
        manifest = ("\n".join(manifest_lines) + "\n").encode("utf-8")
        info = zipfile.ZipInfo("SHA256SUMS.txt", date_time=(2020, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o100644 << 16
        archive.writestr(info, manifest)


def verify_archive(output: Path) -> None:
    with zipfile.ZipFile(output, "r") as archive:
        lines = archive.read("SHA256SUMS.txt").decode("utf-8").splitlines()
        for line in lines:
            expected, name = line.split("  ", 1)
            actual = sha256_bytes(archive.read(name))
            if actual != expected:
                raise RuntimeError(f"Archive verification failed for {name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build verified contest delivery archives.")
    parser.add_argument("--root", required=True)
    parser.add_argument("--mode", required=True, choices=("submission", "reproducibility"))
    parser.add_argument("--output", required=True)
    parser.add_argument("--paper", help="Explicit final paper PDF.")
    parser.add_argument("--include", action="append", default=[], help="Additional required submission file; repeatable.")
    args = parser.parse_args()
    root = Path(args.root).expanduser().resolve()
    output = Path(args.output).expanduser().resolve()
    try:
        if args.mode == "submission":
            paper = final_paper(root, args.paper)
            items = [(paper, PurePosixPath("final-paper.pdf"))]
            for extra in args.include:
                path = Path(extra).expanduser().resolve()
                if not path.is_file():
                    raise FileNotFoundError(f"Submission include not found: {path}")
                items.append((path, PurePosixPath(path.name)))
        else:
            items = reproducibility_files(root, output)
            if not items:
                raise RuntimeError("No files selected for the reproducibility archive.")
        write_archive(output, items)
        verify_archive(output)
        print(json.dumps({"archive": str(output), "mode": args.mode, "files": len(items), "bytes": output.stat().st_size, "verified": True}, indent=2))
        return 0
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError, zipfile.BadZipFile) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
