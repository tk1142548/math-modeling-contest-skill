from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from workflow_evidence import artifact, atomic_write_json, canonical_hash, workspace_path


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def locate_marker_pages(bbox_html: Path, start_marker: str, end_marker: str) -> tuple[dict, dict]:
    tree = ET.parse(bbox_html)
    matches: dict[str, list[dict]] = {start_marker: [], end_marker: []}
    page_number = 0
    for page in tree.iter():
        if page.tag.rsplit("}", 1)[-1] != "page":
            continue
        page_number += 1
        height = float(page.attrib["height"])
        if height <= 0:
            raise ValueError("pdftotext reported a nonpositive page height.")
        for word in page.iter():
            if word.tag.rsplit("}", 1)[-1] != "word" or word.text not in matches:
                continue
            matches[word.text].append(
                {
                    "page": page_number,
                    "y_from_top_normalized": float(word.attrib["yMin"]) / height,
                }
            )
    if any(len(rows) != 1 for rows in matches.values()):
        counts = {marker: len(rows) for marker, rows in matches.items()}
        raise ValueError(f"Each section boundary marker must occur exactly once in rendered PDF: {counts}")
    return matches[start_marker][0], matches[end_marker][0]


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure an exact rendered section span from PDF locator markers.")
    parser.add_argument("--root", required=True)
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--compiled-source", required=True)
    parser.add_argument("--start-marker", required=True)
    parser.add_argument("--end-marker", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root = Path(args.root).expanduser().resolve()
    pdf, pdf_relative = workspace_path(root, args.pdf)
    source, source_relative = workspace_path(root, args.compiled_source)
    output, _ = workspace_path(root, args.output)
    if not pdf.is_file() or not source.is_file():
        raise ValueError("Rendered PDF and compiled source must exist inside the workspace.")
    if args.start_marker == args.end_marker or any(c.isspace() for c in args.start_marker + args.end_marker):
        raise ValueError("Boundary markers must be distinct, nonempty, single tokens.")
    source_text = source.read_text(encoding="utf-8")
    if source_text.count(args.start_marker) != 1 or source_text.count(args.end_marker) != 1:
        raise ValueError("Each boundary marker must occur exactly once in compiled source.")
    executable = shutil.which("pdftotext")
    if not executable:
        raise RuntimeError("pdftotext is required for section-span measurement.")
    with tempfile.TemporaryDirectory(prefix="section-span-") as temporary:
        bbox_html = Path(temporary) / "bbox.html"
        command = [executable, "-bbox-layout", str(pdf), str(bbox_html)]
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        if result.returncode != 0 or result.stderr.strip():
            raise RuntimeError(f"pdftotext bbox measurement failed or warned: {result.stderr.strip()}")
        start, end = locate_marker_pages(bbox_html, args.start_marker, args.end_marker)
    effective_pages = (end["page"] - start["page"]) + end["y_from_top_normalized"] - start["y_from_top_normalized"]
    if effective_pages <= 0:
        raise ValueError("End marker must occur after the start marker.")
    script = Path(__file__).resolve()
    payload = {
        "schema_version": 1,
        "status": "pass",
        "rendered_pdf": artifact(root, pdf_relative),
        "compiled_source": artifact(root, source_relative),
        "measurement_script": artifact(root, script.relative_to(root).as_posix()),
        "coordinate_system": "page-top-normalized-0-to-1",
        "start_marker": args.start_marker,
        "end_marker": args.end_marker,
        "start": start,
        "end": end,
        "effective_pages": effective_pages,
        "measurement_command": subprocess.list2cmdline(command),
        "exit_code": 0,
        "measured_at": now_utc(),
    }
    payload["record_hash"] = canonical_hash(payload)
    output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(output, payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
