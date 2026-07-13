from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys


def count_pages(path: Path) -> tuple[int, str]:
    try:
        from pypdf import PdfReader  # type: ignore

        return len(PdfReader(str(path)).pages), "pypdf"
    except (ImportError, OSError, ValueError):
        pass
    pdfinfo = shutil.which("pdfinfo")
    if pdfinfo:
        result = subprocess.run(
            [pdfinfo, str(path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        match = re.search(r"^Pages:\s*(\d+)\s*$", result.stdout, re.MULTILINE)
        if result.returncode == 0 and match:
            return int(match.group(1)), "pdfinfo"
    data = path.read_bytes()
    matches = re.findall(rb"/Type\s*/Page\b", data)
    if matches:
        return len(matches), "pdf-object-fallback"
    raise RuntimeError("Unable to count PDF pages; install pypdf or Poppler pdfinfo.")


def pdffonts(path: Path) -> list[dict]:
    executable = shutil.which("pdffonts")
    if not executable:
        return []
    result = subprocess.run(
        [executable, str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        return []
    rows = []
    for line in result.stdout.splitlines()[2:]:
        if not line.strip() or line.startswith("-"):
            continue
        parts = line.split()
        if len(parts) >= 6:
            rows.append(
                {
                    "name": parts[0],
                    "type": " ".join(parts[1:-5]),
                    "embedded": parts[-5],
                    "subset": parts[-4],
                    "unicode": parts[-3],
                }
            )
    return rows


def tex_metrics(project: Path) -> dict:
    tex_files = sorted(project.glob("*.tex"))
    bib_files = sorted(project.glob("*.bib"))
    tex = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in tex_files)
    bib = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in bib_files)
    citations: set[str] = set()
    for group in re.findall(r"\\cite\w*\s*\{([^}]+)\}", tex):
        citations.update(key.strip() for key in group.split(",") if key.strip())
    return {
        "tex_files": [path.name for path in tex_files],
        "bib_files": [path.name for path in bib_files],
        "numbered_figures": len(re.findall(r"\\begin\{figure\*?\}", tex)),
        "numbered_tables": len(re.findall(r"\\begin\{table\*?\}", tex)),
        "bibliography_entries": len(re.findall(r"(?m)^\s*@\w+\s*\{", bib)),
        "distinct_citation_keys": len(citations),
        "citation_keys": sorted(citations),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect final contest PDF and paper source metrics.")
    parser.add_argument("--root", required=True)
    parser.add_argument("--paper", required=True)
    parser.add_argument("--project", help="Writer project directory; inferred from state when omitted.")
    parser.add_argument("--output", help="Output JSON path; defaults to 00-admin/final-paper-metrics.json.")
    args = parser.parse_args()
    try:
        root = Path(args.root).expanduser().resolve()
        paper = Path(args.paper).expanduser()
        if not paper.is_absolute():
            paper = root / paper
        paper = paper.resolve()
        if not paper.is_file() or paper.stat().st_size < 10000:
            raise FileNotFoundError(f"Final PDF is missing or too small: {paper}")
        profile = json.loads((root / "00-admin" / "quality-profile.json").read_text(encoding="utf-8"))
        state = json.loads((root / "00-admin" / "project-state.json").read_text(encoding="utf-8"))
        if args.project:
            project = Path(args.project).expanduser()
            if not project.is_absolute():
                project = root / project
        else:
            project_name = "english-project" if state.get("language_mode") == "english" else "chinese-project"
            project = root / "05-writer" / project_name
        physical_pages, counter = count_pages(paper)
        excluded = int(profile["paper"].get("excluded_tail_pages", 0))
        counted_pages = physical_pages - excluded
        if counted_pages < 1:
            raise ValueError("Excluded tail pages consume the entire PDF.")
        fonts = pdffonts(paper)
        forbidden_fragments = profile["visuals"].get("forbidden_font_fragments", [])
        forbidden_fonts = sorted(
            {
                row["name"]
                for row in fonts
                if any(fragment.lower() in row["name"].lower() for fragment in forbidden_fragments)
            }
        )
        payload = {
            "schema_version": 1,
            "paper": paper.relative_to(root).as_posix() if paper.is_relative_to(root) else paper.name,
            "physical_pages": physical_pages,
            "excluded_tail_pages": excluded,
            "counted_pages": counted_pages,
            "page_counter": counter,
            "page_target": profile["paper"],
            "source_metrics": tex_metrics(project.resolve()),
            "embedded_fonts": fonts,
            "forbidden_fonts": forbidden_fonts,
            "font_consistency_pass": bool(fonts) and not forbidden_fonts,
        }
        output = Path(args.output).expanduser() if args.output else root / "00-admin" / "final-paper-metrics.json"
        if not output.is_absolute():
            output = root / output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        minimum = int(profile["paper"]["minimum_counted_pages"])
        maximum = int(profile["paper"]["maximum_counted_pages"])
        return 0 if minimum <= counted_pages <= maximum else 2
    except (OSError, ValueError, KeyError, json.JSONDecodeError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
