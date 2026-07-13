from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

from audit_quality_contracts import stage_checks as quality_stage_checks


PLACEHOLDERS = {
    "placeholder team number": re.compile(r"\b0{7}\b"),
    "placeholder problem identifier": re.compile(r"problem\s*=\s*X\b", re.IGNORECASE),
    "placeholder title": re.compile(r"Replace with the Final Paper Title|在 Phase 0 后替换为正式论文标题", re.IGNORECASE),
    "placeholder abstract": re.compile(r"Write the abstract after the models|摘要在全文模型、结果和结论稳定后撰写", re.IGNORECASE),
    "placeholder keywords": re.compile(r"keyword one|关键词一", re.IGNORECASE),
    "TODO marker": re.compile(r"\b(?:TODO|TBD)\b", re.IGNORECASE),
    "angle-bracket placeholder": re.compile(r"<[^>\n]{2,80}>")
}
ABSOLUTE_PATH = re.compile(r"(?:[A-Za-z]:\\|/Users/|/home/[^/]+/)")
CJK = re.compile(r"[\u3400-\u9fff]")


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def clean_tex(text: str) -> str:
    lines = []
    for raw in text.splitlines():
        escaped = False
        kept = []
        for char in raw:
            if char == "%" and not escaped:
                break
            kept.append(char)
            escaped = char == "\\" and not escaped
            if char != "\\":
                escaped = False
        lines.append("".join(kept))
    return "\n".join(lines)


def finding(severity: str, code: str, message: str, path: Path | None = None) -> dict:
    item = {"severity": severity, "code": code, "message": message}
    if path is not None:
        item["path"] = path.as_posix()
    return item


def audit(root: Path) -> dict:
    findings: list[dict] = []
    state_path = root / "00-admin/project-state.json"
    if not state_path.exists():
        findings.append(finding("error", "state-missing", "project-state.json is missing", state_path))
        state = {}
    else:
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            findings.append(finding("error", "state-invalid", str(error), state_path))
            state = {}

    language = state.get("language_mode", "english" if (root / "05-writer/english-project").exists() else "chinese")
    project = root / "05-writer" / ("english-project" if language == "english" else "chinese-project")
    tex_files = sorted(project.glob("*.tex"))
    bib_files = sorted(project.glob("*.bib"))
    if not tex_files:
        findings.append(finding("error", "paper-source-missing", "No final LaTeX source found", project))
    for path in [*tex_files, *bib_files]:
        text = clean_tex(path.read_text(encoding="utf-8", errors="replace")) if path.suffix == ".tex" else path.read_text(encoding="utf-8", errors="replace")
        for label, pattern in PLACEHOLDERS.items():
            if pattern.search(text):
                findings.append(finding("error", "placeholder", label, path.relative_to(root)))
        if ABSOLUTE_PATH.search(text):
            findings.append(finding("error", "absolute-path", "Local absolute path appears in deliverable source", path.relative_to(root)))
        if language == "english" and path.suffix == ".tex" and CJK.search(text):
            findings.append(finding("error", "untranslated-cjk", "Chinese text remains in the English LaTeX source", path.relative_to(root)))

    log_files = sorted(project.glob("*.log"))
    for path in log_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        patterns = {
            "latex-error": r"(?:^|\n)! LaTeX Error:",
            "undefined-reference": r"There were undefined references|Reference `[^']+' .* undefined",
            "undefined-citation": r"Citation `[^']+' .* undefined",
            "fatal-compile": r"Emergency stop|Fatal error occurred",
        }
        for code, pattern in patterns.items():
            if re.search(pattern, text, re.IGNORECASE):
                findings.append(finding("error", code, f"Compilation log contains {code.replace('-', ' ')}", path.relative_to(root)))

    manifest = root / "01-shared/data-manifest.csv"
    if manifest.exists():
        with manifest.open("r", encoding="utf-8-sig", newline="") as handle:
            for row_number, row in enumerate(csv.DictReader(handle), start=2):
                rel = (row.get("file_path") or "").strip()
                expected = (row.get("sha256") or "").strip().lower()
                if not rel:
                    continue
                data_path = (root / rel).resolve()
                try:
                    data_path.relative_to(root)
                except ValueError:
                    findings.append(finding("error", "manifest-path", f"Manifest row {row_number} points outside workspace"))
                    continue
                if not data_path.exists():
                    findings.append(finding("error", "manifest-missing-file", f"Manifest row {row_number} file is missing", Path(rel)))
                elif expected and sha256(data_path) != expected:
                    findings.append(finding("error", "manifest-hash-mismatch", f"Manifest row {row_number} SHA-256 mismatch", Path(rel)))
                elif not expected:
                    findings.append(finding("warning", "manifest-hash-empty", f"Manifest row {row_number} has no SHA-256", Path(rel)))
    else:
        findings.append(finding("error", "manifest-missing", "data-manifest.csv is missing", manifest.relative_to(root)))

    figure_manifest = root / "01-shared/style/figure-manifest.csv"
    if figure_manifest.exists():
        with figure_manifest.open("r", encoding="utf-8-sig", newline="") as handle:
            for row_number, row in enumerate(csv.DictReader(handle), start=2):
                if not any((value or "").strip() for value in row.values()):
                    continue
                for field in ("figure_id", "core_conclusion", "source_data", "generation_script", "outputs", "qa_status"):
                    if not (row.get(field) or "").strip():
                        findings.append(finding("error", "figure-manifest-incomplete", f"Figure manifest row {row_number} lacks {field}", figure_manifest.relative_to(root)))
                for field in ("source_data", "generation_script", "outputs"):
                    for raw_reference in (row.get(field) or "").split(";"):
                        reference = raw_reference.strip()
                        if not reference or re.match(r"https?://", reference):
                            continue
                        referenced_path = (root / reference).resolve()
                        try:
                            referenced_path.relative_to(root)
                        except ValueError:
                            findings.append(finding("error", "figure-path", f"Figure manifest row {row_number} {field} points outside workspace"))
                            continue
                        if not referenced_path.exists():
                            findings.append(finding("error", "figure-file-missing", f"Figure manifest row {row_number} {field} is missing", Path(reference)))
    else:
        findings.append(finding("error", "figure-manifest-missing", "figure-manifest.csv is missing", figure_manifest.relative_to(root)))

    pdf_files = sorted(project.glob("*.pdf"))
    if not any(path.stat().st_size >= 10000 for path in pdf_files):
        findings.append(finding("error", "final-pdf-missing", "No non-trivial final PDF found", project.relative_to(root)))

    if state:
        for item in quality_stage_checks(root, state, "phase-4"):
            if not item["passed"]:
                findings.append(
                    finding(
                        "error",
                        "quality-contract",
                        f"{item['name']}: {item.get('detail', '')}".rstrip(),
                    )
                )

    errors = sum(item["severity"] == "error" for item in findings)
    warnings = sum(item["severity"] == "warning" for item in findings)
    return {
        "generated_at": now_utc(),
        # Keep reports portable and avoid leaking a machine-local absolute path
        # into reproducibility archives.
        "workspace": root.name,
        "language_mode": language,
        "errors": errors,
        "warnings": warnings,
        "passed": errors == 0,
        "findings": findings,
    }


def write_reports(root: Path, report: dict) -> None:
    admin = root / "00-admin"
    admin.mkdir(parents=True, exist_ok=True)
    (admin / "workspace-audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# Workspace Audit",
        "",
        f"- Generated: {report['generated_at']}",
        f"- Passed: {'yes' if report['passed'] else 'no'}",
        f"- Errors: {report['errors']}",
        f"- Warnings: {report['warnings']}",
        "",
        "## Findings",
        "",
    ]
    if report["findings"]:
        for item in report["findings"]:
            where = f" (`{item['path']}`)" if item.get("path") else ""
            lines.append(f"- [{item['severity'].upper()}] {item['code']}: {item['message']}{where}")
    else:
        lines.append("- No findings.")
    (admin / "workspace-audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit a contest workspace before final delivery.")
    parser.add_argument("--root", required=True)
    parser.add_argument("--write-report", action="store_true")
    args = parser.parse_args()
    root = Path(args.root).expanduser().resolve()
    try:
        report = audit(root)
        if args.write_report:
            write_reports(root, report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["passed"] else 2
    except (OSError, csv.Error, UnicodeError, ValueError, KeyError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
