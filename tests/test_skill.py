from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile


REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
LEGACY_NOTE_SHA256 = "919627a9a071ec469be2ce7391d7aa3076e0f2a49051a44e5336903268f5f121"
sys.path.insert(0, str(SCRIPTS))

from translation_contract import section_fidelity
from migrate_workspace import apply_transaction, source_contract
from audit_quality_contracts import valid_parameter_registry, verification_event_valid


def run_script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *map(str, args)],
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def workspace_tree_hash(root: Path) -> tuple[str, tuple[str, ...]]:
    digest = hashlib.sha256()
    entries: list[str] = []
    for path in sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix()
        marker = f"D:{relative}" if path.is_dir() else f"F:{relative}:{sha256(path)}"
        entries.append(marker)
        digest.update((marker + "\n").encode("utf-8"))
    return digest.hexdigest(), tuple(entries)


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def canonical_hash(payload: dict, omit: tuple[str, ...] = ()) -> str:
    body = {key: value for key, value in payload.items() if key not in omit}
    return hashlib.sha256(
        json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def artifact(root: Path, path: Path) -> dict[str, str]:
    return {"path": path.relative_to(root).as_posix(), "sha256": sha256(path)}


def register_agents(root: Path) -> None:
    write_json(
        root / "02-captain/collaboration/agent-roster.json",
        {
            "schema_version": 1,
            "collaboration_mode": "multi-agent-required",
            "agents": [
                {"agent_id": "captain-a", "roles": ["captain"]},
                {"agent_id": "agent-modeler", "roles": ["modeler"]},
                {"agent_id": "writer-a", "roles": ["writer"]},
                {"agent_id": "translator-a", "roles": ["translator"]},
                {"agent_id": "reviewer-a", "roles": ["reviewer"]},
            ],
        },
    )


def source_commit_for_test() -> str:
    result = subprocess.run(
        ["git", "-C", str(REPO), "rev-parse", "HEAD"],
        text=True,
        capture_output=True,
        check=False,
    )
    value = result.stdout.strip().lower()
    return value if result.returncode == 0 and len(value) == 40 else "1" * 40


def make_legacy_workspace(root: Path, *, english: bool = True, questions: int = 1) -> None:
    arguments = ["--root", root, "--questions", str(questions)]
    if english:
        arguments.append("--english")
    initialized = run_script("init_workspace.py", *arguments)
    if initialized.returncode != 0:
        raise AssertionError(initialized.stderr)
    prompt_dir = root / "05-writer/prompts"
    shutil.copyfile(
        REPO / "tests/fixtures/legacy-canonical-adaptation-v2.txt",
        prompt_dir / "canonical-adaptation.txt",
    )
    legacy_manifest = {
        "schema_version": 2,
        "original": artifact(root, prompt_dir / "original-ai-writing-prompts.txt"),
        "canonical": artifact(root, prompt_dir / "ai-writing-prompts.txt"),
        "difference": artifact(root, prompt_dir / "original-to-canonical.diff"),
        "machine_enforcement_note": artifact(root, prompt_dir / "canonical-adaptation.txt"),
        "approval_status": "approved",
        "approved_by_role": "captain",
        "approved_at": "2026-01-01T00:00:00+00:00",
        "privacy_scan": {
            "identity_markers": 0,
            "email_addresses": 0,
            "absolute_local_paths": 0,
            "status": "passed",
        },
    }
    write_json(prompt_dir / "prompt-adaptation-manifest.json", legacy_manifest)
    write_json(
        root / "05-writer/requests/section-request-template.json",
        {"schema_version": 1, "section": "", "request_status": "draft", "request_text": ""},
    )
    write_json(
        root / "05-writer/requests/accepted-input-manifest-template.json",
        {
            "schema_version": 1,
            "section": "",
            "request_status": "draft",
            "accepted_inputs": [],
            "acceptance_records": [],
        },
    )
    write_json(
        root / "05-writer/requests/q1.request.json",
        {"schema_version": 1, "section": "q1", "request_status": "legacy-frozen"},
    )
    write_json(
        root / "05-writer/requests/q1.accepted-inputs.json",
        {"schema_version": 1, "section": "q1", "request_status": "legacy-frozen"},
    )
    profile_path = root / "00-admin/quality-profile.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    profile["literature"].pop("minimum_critical_numeric_lineages", None)
    profile["literature"].pop("require_append_only_verification_events", None)
    profile["literature"].pop("require_raw_snapshots_for_numeric_critical_sources", None)
    profile["paper"].pop("minimum_body_font_pt", None)
    profile["paper"].pop("minimum_table_font_pt", None)
    profile["paper"].pop("minimum_caption_font_pt", None)
    profile["visuals"]["minimum_numbered_figures"] = 14
    write_json(profile_path, profile)
    for index in range(1, questions + 1):
        depth_path = root / f"03-modeler/questions/q{index}/q{index}-depth-contract.json"
        depth = json.loads(depth_path.read_text(encoding="utf-8"))
        depth.pop("core_methods", None)
        depth.pop("critical_inputs", None)
        write_json(depth_path, depth)
    shutil.rmtree(prompt_dir / "request-schemas")
    shutil.rmtree(prompt_dir / "requests")
    (prompt_dir / "request-registry.json").unlink()
    shutil.rmtree(root / "09-reproducibility")
    if english:
        shutil.rmtree(root / "06-translator/receipts")
        shutil.rmtree(root / "06-translator/section-drafts")
        write_json(root / "06-translator/requests/translation-request-schema.json", {"schema_version": 1})
        write_json(root / "06-translator/requests/translation-receipt-schema.json", {"schema_version": 1})


def approve_prompt_provenance(root: Path) -> None:
    manifest_path = root / "05-writer/prompts/prompt-adaptation-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("approval_status") == "approved":
        return
    reviewed = run_script(
        "record_prompt_run.py", "review-provenance", "--root", root,
        "--review-id", "prompt-review-01", "--reviewer-agent-id", "reviewer-a",
    )
    if reviewed.returncode != 0:
        raise AssertionError(reviewed.stderr)
    approved = run_script(
        "record_prompt_run.py", "approve-provenance", "--root", root,
        "--approval-id", "prompt-approval-01", "--captain-agent-id", "captain-a",
    )
    if approved.returncode != 0:
        raise AssertionError(approved.stderr)


def materialize_required_input(root: Path, relative: str) -> Path:
    path = root / relative
    if path.is_file() and path.stat().st_size > 0:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()
    if suffix == ".json":
        write_json(path, {"schema_version": 1, "status": "accepted", "evidence": "test fixture"})
    elif suffix == ".csv":
        path.write_text("field,status\nfixture,accepted\n", encoding="utf-8", newline="\n")
    elif suffix == ".bib":
        path.write_text("@article{fixture, title={Fixture}, author={A}, year={2026}}\n", encoding="utf-8", newline="\n")
    elif suffix == ".pdf":
        path.write_bytes(b"%PDF-1.4\n1 0 obj << /Type /Page >> endobj\n%%EOF\n")
    elif suffix == ".py":
        path.write_text("print('fixture')\n", encoding="utf-8", newline="\n")
    else:
        path.write_text("accepted fixture evidence\n", encoding="utf-8", newline="\n")
    return path


def prepare_prompt_inputs(root: Path, section: str = "q1", *, approve: bool = True) -> dict[str, Path]:
    register_agents(root)
    if approve:
        approve_prompt_provenance(root)
    schema_path = root / f"05-writer/prompts/request-schemas/{section}.schema.json"
    contract = json.loads(schema_path.read_text(encoding="utf-8"))
    required_files = [materialize_required_input(root, row["path"]) for row in contract["required_inputs"]]
    record_rows = []
    record_ids = []
    for index, row in enumerate(contract["required_acceptance_records"], start=1):
        record_file = root / row["path"]
        record_file.parent.mkdir(parents=True, exist_ok=True)
        write_json(record_file, {"schema_version": 1, "status": "accepted", "category": row["category"]})
        record_id = f"{section}-record-{index}"
        record_ids.append(record_id)
        role = "captain" if row["category"] == "captain-input-acceptance" else "reviewer"
        record_rows.append(
            {
                "record_id": record_id,
                "category": row["category"],
                "path": row["path"],
                "sha256": sha256(record_file),
                "accepted_by_agent_id": "captain-a" if role == "captain" else "reviewer-a",
                "accepted_by_role": role,
                "status": "accepted",
            }
        )
    compiled = run_script("record_prompt_run.py", "compile-request", "--root", root, "--section", section)
    if compiled.returncode != 0:
        raise AssertionError(compiled.stderr)
    request = root / f"05-writer/requests/{section}.request.json"
    manifest = root / f"05-writer/requests/{section}.accepted-inputs.json"
    write_json(
        manifest,
        {
            "schema_version": 2,
            "section": section,
            "request_status": "frozen-for-invocation",
            "accepted_inputs": [
                {
                    "category": row["category"],
                    "path": row["path"],
                    "sha256": sha256(root / row["path"]),
                    "acceptance_record_ids": record_ids,
                }
                for row in contract["required_inputs"]
            ],
            "acceptance_records": record_rows,
        },
    )
    return {
        "source": required_files[-1],
        "acceptance": root / contract["required_acceptance_records"][0]["path"],
        "request": request,
        "manifest": manifest,
        "template": root / contract["page_budget"]["template_path"],
        "output": root / f"05-writer/section-drafts/{section}/{section}-draft-01.tex",
    }


def freeze_prompt(
    root: Path,
    files: dict[str, Path],
    section: str = "q1",
    run_id: str = "q1-draft-01",
    supersedes_run_id: str | None = None,
) -> dict:
    files["output"] = root / f"05-writer/section-drafts/{section}/{run_id}.tex"
    arguments = [
        "record_prompt_run.py",
        "freeze",
        "--root", root,
        "--run-id", run_id,
        "--section", section,
        "--writer-agent-id", "writer-a",
        "--request-file", files["request"],
        "--accepted-input-manifest", files["manifest"],
        "--output-file", files["output"],
        "--nonce", "0123456789abcdef0123456789abcdef",
    ]
    if supersedes_run_id:
        arguments.extend(["--supersedes-run-id", supersedes_run_id])
    result = run_script(*arguments)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


def complete_prompt(
    root: Path,
    files: dict[str, Path],
    bundle: dict,
    section: str = "q1",
    run_id: str = "q1-draft-01",
    accepted_inputs: list[dict] | None = None,
    output_text: str = "\\subsection{Question One} Accepted text with 10 kg.\n",
    page_count: int = 1,
    body_font_pt: float = 12.0,
    table_font_pt: float = 12.0,
    caption_font_pt: float = 12.0,
    font_warning_lines: list[str] | None = None,
    font_rows: list[str] | None = None,
    effective_pages: float | None = None,
) -> subprocess.CompletedProcess[str]:
    time.sleep(0.02)
    files["output"].parent.mkdir(parents=True, exist_ok=True)
    files["output"].write_text(output_text, encoding="utf-8", newline="\n")
    output_artifact = {"path": files["output"].relative_to(root).as_posix(), "sha256": sha256(files["output"])}
    invocation = root / f"05-writer/call-packages/{run_id}/invocation-record.json"
    write_json(
        invocation,
        {
            "schema_version": 1,
            "invocation_id": f"invoke-{run_id}",
            "status": "completed",
            "bundle_hash": bundle["bundle_hash"],
            "bundle_nonce": bundle["nonce"],
            "writer_agent_id": "writer-a",
            "section": section,
            "accepted_inputs": accepted_inputs if accepted_inputs is not None else [
                {"path": item["path"], "sha256": item["sha256"]} for item in bundle["accepted_inputs"]
            ],
            "draft_output": output_artifact,
            "started_at": bundle["created_at"],
            "completed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        },
    )
    rendered_pdf = root / f"05-writer/call-packages/{run_id}/rendered-section.pdf"
    compiled_source = root / f"05-writer/call-packages/{run_id}/compiled-section.tex"
    marker_suffix = re.sub(r"[^A-Za-z0-9]", "", run_id).upper()
    start_marker = f"SECTIONSTART{marker_suffix}"
    end_marker = f"SECTIONEND{marker_suffix}"
    compiled_source.write_text(
        "\\documentclass{mcmthesis}\n"
        f"% template-sha256={sha256(files['template'])}\n"
        f"% section-sha256={sha256(files['output'])}\n"
        f"\\texttt{{{start_marker}}}\n"
        f"\\texttt{{{end_marker}}}\n",
        encoding="utf-8",
        newline="\n",
    )
    class_file = files["template"].with_name("mcmthesis.cls")
    document_class = {"name": "mcmthesis", "options": []}
    observed_fonts = {
        "body": body_font_pt,
        "table": table_font_pt,
        "caption": caption_font_pt,
    }
    locked_faces = ["regular", "bold", "italic", "bold_italic", "math"]
    font_source_dir = root / f"05-writer/call-packages/{run_id}/font-sources"
    font_source_dir.mkdir(parents=True, exist_ok=True)
    registered_source_fonts = []
    for face in locked_faces:
        source_font = font_source_dir / f"texgyretermes-{face}.otf"
        source_font.write_bytes(f"fixture TeX Gyre Termes source face: {face}\n".encode("utf-8"))
        registered_source_fonts.append({"face": face, **artifact(root, source_font)})
    warning_text = "Syntax Warning: Mismatch between font type and embedded font file"
    warning_lines = list(font_warning_lines or [])
    inventory_rows = list(font_rows or [
        "ABCDEE+TeXGyreTermes-Regular CID Type 0C (OT) Identity-H yes yes yes 10 0"
    ])
    cff_count = sum("CID Type 0C (OT)" in row for row in inventory_rows)
    font_audit_path = root / f"05-writer/call-packages/{run_id}/font-settings-audit.json"
    font_audit = {
        "schema_version": 2,
        "status": "pass",
        "run_id": run_id,
        "section": section,
        "compiled_source": artifact(root, compiled_source),
        "template": artifact(root, files["template"]),
        "class_file": artifact(root, class_file),
        "document_class": document_class,
        "minimum_observed_font_pt": observed_fonts,
        "measurement_method": "fixture compile-log and rendered-font metrics inspection",
        "font_tool_audit": {
            "tool": "pdffonts",
            "exit_code": 0,
            "stderr_lines": warning_lines,
            "warning_policy": {
                "status": "strict-exact-allowlist" if warning_lines else "no-warning",
                "allowed_exact_text": warning_text,
                "allowed_exact_text_sha256": hashlib.sha256(warning_text.encode("utf-8")).hexdigest(),
                "accepted_warning_count": len(warning_lines),
                "policy_source": artifact(root, root / "01-shared/style/contest_plot_style.py"),
            },
            "font_rows": inventory_rows,
            "all_embedded": True,
            "type3_present": False,
            "unicode_mapped": True,
            "cff_font_object_count": cff_count,
            "registered_source_fonts": registered_source_fonts,
            "observed_source_font_sha256": [item["sha256"] for item in registered_source_fonts],
        },
        "audited_by_agent_id": "captain-a",
        "audited_by_role": "captain",
        "audited_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    font_audit["record_hash"] = canonical_hash(font_audit)
    write_json(font_audit_path, font_audit)
    page_objects = b"\n".join(
        f"{index + 1} 0 obj << /Type /Page >> endobj".encode("ascii") for index in range(page_count)
    )
    rendered_pdf.write_bytes(b"%PDF-1.4\n" + page_objects + b"\n%%EOF\n")
    measured_pages = float(page_count if effective_pages is None else effective_pages)
    whole_pages = int(measured_pages)
    if measured_pages == whole_pages:
        end_page = whole_pages
        end_y = 1.0
    else:
        end_page = whole_pages + 1
        end_y = measured_pages - whole_pages
    span_start = {"page": 1, "y_from_top_normalized": 0.0}
    span_end = {"page": end_page, "y_from_top_normalized": end_y}
    span_receipt_path = root / f"05-writer/call-packages/{run_id}/section-span-measurement.json"
    span_receipt = {
        "schema_version": 1,
        "status": "pass",
        "rendered_pdf": artifact(root, rendered_pdf),
        "compiled_source": artifact(root, compiled_source),
        "measurement_script": artifact(root, root / "09-reproducibility/scripts/measure_section_span.py"),
        "coordinate_system": "page-top-normalized-0-to-1",
        "start_marker": start_marker,
        "end_marker": end_marker,
        "start": span_start,
        "end": span_end,
        "effective_pages": measured_pages,
        "measurement_command": "pdftotext -bbox-layout rendered-section.pdf section-span-bbox.html",
        "exit_code": 0,
        "measured_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    span_receipt["record_hash"] = canonical_hash(span_receipt)
    write_json(span_receipt_path, span_receipt)
    page_evidence = root / f"05-writer/call-packages/{run_id}/page-count-evidence.json"
    contract = bundle["section_contract"]
    evidence_payload = {
        "schema_version": 2,
        "status": "pass",
        "run_id": run_id,
        "section": section,
        "source": output_artifact,
        "template": artifact(root, files["template"]),
        "compiled_source": artifact(root, compiled_source),
        "class_file": artifact(root, class_file),
        "document_class": document_class,
        "minimum_observed_font_pt": observed_fonts,
        "font_settings_audit": artifact(root, font_audit_path),
        "rendered_pdf": artifact(root, rendered_pdf),
        "rendered_pages": page_count,
        "section_span": {
            "coordinate_system": "page-top-normalized-0-to-1",
            "start_marker": start_marker,
            "end_marker": end_marker,
            "start": span_start,
            "end": span_end,
            "effective_pages": measured_pages,
            "measurement_receipt": artifact(root, span_receipt_path),
        },
        "maximum_pages": contract["page_budget"]["maximum_pages"],
        "render_command": "fixture-render --registered-template",
        "exit_code": 0,
        "verified_by_agent_id": "captain-a",
        "verified_by_role": "captain",
        "rendered_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    evidence_payload["record_hash"] = canonical_hash(evidence_payload)
    write_json(page_evidence, evidence_payload)
    return run_script(
        "record_prompt_run.py",
        "complete",
        "--root", root,
        "--run-id", run_id,
        "--writer-agent-id", "writer-a",
        "--output-file", files["output"],
        "--invocation-record", invocation,
        "--page-count-evidence", page_evidence,
    )


def complete_translation(root: Path, translated_text: str, section: str = "q1") -> subprocess.CompletedProcess[str]:
    writer_receipt = root / f"05-writer/prompt-runs/{section}-draft-01.json"
    writer_payload = json.loads(writer_receipt.read_text(encoding="utf-8"))
    source = root / writer_payload["output"]["path"]
    output = root / f"06-translator/section-drafts/{section}.tex"
    glossary = root / "06-translator/glossary/bilingual-glossary.csv"
    glossary.parent.mkdir(parents=True, exist_ok=True)
    glossary.write_text("chinese,english\n质量,mass\n方法,Method\n", encoding="utf-8", newline="\n")
    source_artifact = artifact(root, source)
    review = root / f"07-reviewer/verifications/{section}-translation-source-review.json"
    review_payload = {
        "schema_version": 1,
        "status": "pass",
        "section": section,
        "reviewer_agent_id": "reviewer-a",
        "source": source_artifact,
        "reviewed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    review_payload["record_hash"] = canonical_hash(review_payload)
    write_json(review, review_payload)
    context = root / f"06-translator/requests/{section}.context-manifest.json"
    context_payload = {
        "schema_version": 1,
        "status": "accepted",
        "section": section,
        "accepted_context": [
            artifact(root, root / "01-shared/terminology-ledger.csv"),
            artifact(root, root / "01-shared/literature/refs.bib"),
        ],
    }
    context_payload["manifest_hash"] = canonical_hash(context_payload)
    write_json(context, context_payload)
    frozen = run_script(
        "record_translation_run.py", "freeze", "--root", root, "--section", section,
        "--translator-agent-id", "translator-a", "--source-file", source,
        "--output-file", output, "--glossary", glossary,
        "--writer-prompt-receipt", writer_receipt,
        "--source-review-record", review,
        "--context-manifest", context,
        "--nonce", "abcdef0123456789abcdef0123456789",
    )
    if frozen.returncode != 0:
        raise AssertionError(frozen.stderr)
    request = json.loads(frozen.stdout)
    time.sleep(0.02)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(translated_text, encoding="utf-8", newline="\n")
    invocation = root / f"06-translator/requests/{section}.invocation.json"
    write_json(
        invocation,
        {
            "schema_version": 1,
            "invocation_id": f"translate-{section}-01",
            "status": "completed",
            "request_hash": request["request_hash"],
            "request_nonce": request["nonce"],
            "translator_agent_id": "translator-a",
            "section": section,
            "source": request["source"],
            "output": {"path": output.relative_to(root).as_posix(), "sha256": sha256(output)},
            "started_at": request["created_at"],
            "completed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        },
    )
    return run_script(
        "record_translation_run.py", "complete", "--root", root, "--section", section,
        "--translator-agent-id", "translator-a", "--output-file", output,
        "--invocation-record", invocation,
    )


class SkillTests(unittest.TestCase):
    def test_frontmatter_and_required_resources(self) -> None:
        text = (REPO / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: math-modeling-contest\n"))
        for relative in (
            "references/artifact-contracts.md",
            "references/contest-rubric.md",
            "references/evidence-provenance.md",
            "references/quality-gates.md",
            "references/workspace-migration.md",
            "references/collaboration-and-review.md",
            "references/literature-workflow.md",
            "references/model-depth-and-page-budget.md",
            "references/visual-storytelling.md",
            "scripts/workflow.py",
            "scripts/migrate_workspace.py",
            "scripts/audit_workspace.py",
            "scripts/audit_quality_contracts.py",
            "scripts/record_prompt_run.py",
            "scripts/writer_request_contract.py",
            "scripts/workflow_evidence.py",
            "scripts/record_translation_run.py",
            "scripts/verify_translation_fidelity.py",
            "scripts/translation_contract.py",
            "scripts/record_collaboration_event.py",
            "scripts/record_literature_event.py",
            "scripts/inspect_pdf.py",
            "scripts/build_archive.py",
            "assets/plotting/contest_plot_style.py",
            "references/writer-prompts/adaptation-manifest.json",
            "references/writer-prompts/canonical-adaptation.txt",
            "references/writer-prompts/original-ai-writing-prompts.txt",
            "references/writer-prompts/original-to-canonical.diff",
            "references/invocation-and-translation-protocol.md",
            "references/translation-request-schema.json",
            "references/translation-receipt-schema.json",
            "references/literature-verification-event-schema.json",
            "references/literature-verification-correction-schema.json",
            "references/bibliography-compile-receipt-schema.json",
            "references/page-count-evidence-schema.json",
            "references/font-settings-audit-schema.json",
            "tests/fixtures/legacy-canonical-adaptation-v2.txt",
        ):
            self.assertTrue((REPO / relative).is_file(), relative)

    def test_prompt_provenance_files_disable_checkout_rewriting(self) -> None:
        attributes = (REPO / ".gitattributes").read_text(encoding="utf-8").splitlines()
        protected = {
            "references/ai-writing-prompts.txt",
            "references/writer-prompts/original-ai-writing-prompts.txt",
            "references/writer-prompts/original-to-canonical.diff",
            "references/writer-prompts/canonical-adaptation.txt",
            "tests/fixtures/legacy-canonical-adaptation-v2.txt",
        }
        registered = {
            line.split()[0]
            for line in attributes
            if line.strip() and not line.lstrip().startswith("#") and "-text" in line and "-diff" in line
        }
        self.assertEqual(registered, protected)
        manifest = json.loads(
            (REPO / "references/writer-prompts/adaptation-manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(
            sha256(REPO / manifest["original"]["path"]),
            manifest["original"]["sha256"],
        )
        self.assertEqual(
            sha256(REPO / manifest["canonical"]["source_path"]),
            manifest["canonical"]["sha256"],
        )

    def test_plotting_asset_enforces_the_binding_visual_contract(self) -> None:
        path = REPO / "assets/plotting/contest_plot_style.py"
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        literals: dict[str, object] = {}
        for node in tree.body:
            target = None
            value = None
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target, value = node.targets[0], node.value
            elif isinstance(node, ast.AnnAssign):
                target, value = node.target, node.value
            if isinstance(target, ast.Name) and value is not None:
                try:
                    literals[target.id] = ast.literal_eval(value)
                except (ValueError, TypeError):
                    pass
        self.assertEqual(literals["PNG_DPI"], 320)
        self.assertEqual(literals["PAPER_FONT"], "TeX Gyre Termes")
        self.assertEqual(literals["MATH_FONT"], "TeX Gyre Termes Math")
        self.assertEqual(literals["SIZE_CLASSES"]["full-standard"], (6.45, 3.25))
        self.assertEqual(
            {key: literals["PALETTE"][key] for key in ("ses", "rockets", "integrated")},
            {"ses": "#0072B2", "rockets": "#D55E00", "integrated": "#009E73"},
        )
        savefig_calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "savefig"
        ]
        self.assertGreaterEqual(len(savefig_calls), 3)
        self.assertTrue(all(all(keyword.arg != "bbox_inches" for keyword in call.keywords) for call in savefig_calls))
        strict_findfont = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "findfont"
            and any(keyword.arg == "fallback_to_default" and isinstance(keyword.value, ast.Constant) and keyword.value.value is False for keyword in node.keywords)
        ]
        self.assertTrue(strict_findfont)
        for required in ("_gray.png", "pdffonts", "fixed-pdf-media-box", "font-embedding"):
            self.assertIn(required, source)

    def test_init_is_nondestructive_and_creates_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            result = run_script(
                "init_workspace.py",
                "--root", root,
                "--questions", "2",
                "--english",
                "--execution-mode", "continuous",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads((root / "00-admin/project-state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["question_count"], 2)
            self.assertEqual(state["language_mode"], "english")
            self.assertEqual(state["execution_mode"], "continuous")
            self.assertEqual(state["schema_version"], 2)
            profile = json.loads((root / "00-admin/quality-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(profile["paper"]["minimum_counted_pages"], 20)
            self.assertEqual(profile["paper"]["maximum_counted_pages"], 25)
            self.assertEqual(profile["paper"]["minimum_body_font_pt"], 12.0)
            self.assertEqual(profile["paper"]["minimum_table_font_pt"], 12.0)
            self.assertEqual(profile["paper"]["minimum_caption_font_pt"], 12.0)
            self.assertEqual(profile["collaboration"]["mode"], "multi-agent-required")
            self.assertIn("assumptions-architecture", profile["writer"]["required_sections"])
            self.assertEqual(profile["visuals"]["per_question_minimum"], {"q1": 2, "q2": 2})
            self.assertTrue((root / "01-shared/style/contest_plot_style.py").is_file())
            self.assertTrue((root / "07-reviewer/review-rounds.jsonl").is_file())
            self.assertTrue((root / "02-captain/collaboration/evidence-corrections.jsonl").is_file())
            self.assertTrue((root / "01-shared/literature/verification-event.schema.json").is_file())
            self.assertTrue((root / "01-shared/literature/verification-correction.schema.json").is_file())
            self.assertTrue((root / "02-captain/reviews/bibliography-template-compile.schema.json").is_file())
            self.assertTrue((root / "00-admin/contracts/page-count-evidence.schema.json").is_file())
            self.assertTrue((root / "00-admin/contracts/font-settings-audit.schema.json").is_file())
            self.assertTrue((root / "05-writer/prompts/original-ai-writing-prompts.txt").is_file())
            self.assertTrue((root / "05-writer/prompts/ai-writing-prompts.txt").is_file())
            self.assertTrue((root / "05-writer/prompts/prompt-adaptation-manifest.json").is_file())
            self.assertEqual(
                sha256(root / "05-writer/prompts/original-ai-writing-prompts.txt"),
                "c62a88bc8ecb19ab2818ebe5924802b5615e24e5919f5862f95c595867ecb299",
            )
            self.assertEqual(
                sha256(root / "05-writer/prompts/ai-writing-prompts.txt"),
                "4e5c24297fae1b545319f884920dcd55242b1411d99deb5b32040c4450c8633e",
            )
            provenance = json.loads(
                (root / "05-writer/prompts/prompt-adaptation-manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(provenance["approval_status"], "pending")
            self.assertIsNone(provenance["independent_review"])
            self.assertIsNone(provenance["captain_approval"])
            self.assertEqual(provenance["privacy_scan"]["status"], "passed")
            self.assertTrue((root / "06-translator/receipts").is_dir())
            self.assertTrue((root / "06-translator/section-drafts").is_dir())
            self.assertTrue((root / "05-writer/prompts/request-registry.json").is_file())
            self.assertTrue((root / "05-writer/prompts/requests/q1.request.md").is_file())
            self.assertTrue((root / "05-writer/prompts/request-schemas/q1.schema.json").is_file())
            sentinel = root / "sentinel.txt"
            sentinel.write_text("preserve", encoding="utf-8")
            refused = run_script("init_workspace.py", "--root", root)
            self.assertNotEqual(refused.returncode, 0)
            resumed = run_script("init_workspace.py", "--root", root, "--questions", "2", "--english", "--resume")
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "preserve")

    def test_resume_legacy_prompt_contract_fails_before_any_workspace_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            make_legacy_workspace(root)
            before_hash, before_entries = workspace_tree_hash(root)
            resumed = run_script(
                "init_workspace.py", "--root", root, "--questions", "1", "--english", "--resume"
            )
            self.assertNotEqual(resumed.returncode, 0)
            self.assertIn("migrate_workspace.py", resumed.stderr)
            after_hash, after_entries = workspace_tree_hash(root)
            self.assertEqual(after_hash, before_hash)
            self.assertEqual(after_entries, before_entries)
            self.assertFalse((root / "09-reproducibility").exists())

    def test_verified_legacy_workspace_migrates_pending_and_reruns_idempotently(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            make_legacy_workspace(root)
            source_commit = source_commit_for_test()
            before_hash, before_entries = workspace_tree_hash(root)
            dry_run = run_script(
                "migrate_workspace.py", "--root", root, "--dry-run", "--source-commit", source_commit
            )
            self.assertEqual(dry_run.returncode, 0, dry_run.stderr)
            self.assertEqual(json.loads(dry_run.stdout)["status"], "planned")
            self.assertEqual(workspace_tree_hash(root), (before_hash, before_entries))
            migrated = run_script(
                "migrate_workspace.py", "--root", root, "--source-commit", source_commit
            )
            self.assertEqual(migrated.returncode, 0, migrated.stderr)
            result = json.loads(migrated.stdout)
            self.assertEqual(result["status"], "complete")
            manifest = json.loads(
                (root / "05-writer/prompts/prompt-adaptation-manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["schema_version"], 3)
            self.assertEqual(manifest["approval_status"], "pending")
            self.assertIsNone(manifest["independent_review"])
            self.assertIsNone(manifest["captain_approval"])
            self.assertEqual(
                sha256(root / "05-writer/prompts/canonical-adaptation.txt"),
                sha256(REPO / "references/writer-prompts/canonical-adaptation.txt"),
            )
            self.assertFalse((root / "05-writer/requests/q1.request.json").exists())
            self.assertFalse((root / "05-writer/requests/q1.accepted-inputs.json").exists())
            self.assertTrue((root / "05-writer/prompts/request-registry.json").is_file())
            self.assertTrue((root / "05-writer/prompts/request-schemas/q1.schema.json").is_file())
            self.assertTrue((root / "06-translator/receipts").is_dir())
            self.assertTrue((root / "06-translator/section-drafts").is_dir())
            self.assertTrue((root / "09-reproducibility/toolchain-manifest.json").is_file())
            profile = json.loads((root / "00-admin/quality-profile.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(profile["visuals"]["minimum_numbered_figures"], 15)
            self.assertTrue(profile["literature"]["require_append_only_verification_events"])
            self.assertEqual(profile["paper"]["minimum_body_font_pt"], 12.0)
            depth = json.loads(
                (root / "03-modeler/questions/q1/q1-depth-contract.json").read_text(encoding="utf-8")
            )
            self.assertIn("core_methods", depth)
            self.assertIn("critical_inputs", depth)
            receipt = json.loads((root / result["receipt"]).read_text(encoding="utf-8"))
            self.assertEqual(receipt["source_commit"], source_commit)
            self.assertEqual(receipt["exit_code"], 0)
            self.assertTrue(receipt["changes"])
            self.assertTrue(all("before_sha256" in item and "after_sha256" in item for item in receipt["changes"]))
            backup_manifest = json.loads(
                (root / receipt["backup_manifest"]["path"]).read_text(encoding="utf-8")
            )
            backed_up = {item["path"] for item in backup_manifest["entries"]}
            self.assertIn("05-writer/prompts/canonical-adaptation.txt", backed_up)
            self.assertIn("05-writer/prompts/prompt-adaptation-manifest.json", backed_up)
            self.assertIn("00-admin/quality-profile.json", backed_up)
            self.assertIn("05-writer/requests/section-request-template.json", backed_up)
            self.assertIn("05-writer/requests/q1.request.json", backed_up)
            migrated_tree = workspace_tree_hash(root)
            rerun = run_script(
                "migrate_workspace.py", "--root", root, "--source-commit", source_commit
            )
            self.assertEqual(rerun.returncode, 0, rerun.stderr)
            self.assertEqual(json.loads(rerun.stdout)["status"], "already-applied")
            self.assertEqual(workspace_tree_hash(root), migrated_tree)
            register_agents(root)
            frozen = run_script(
                "record_prompt_run.py", "freeze", "--root", root,
                "--run-id", "pending-run", "--section", "q1", "--writer-agent-id", "writer-a",
                "--request-file", "05-writer/requests/q1.request.json",
                "--accepted-input-manifest", "05-writer/requests/q1.accepted-inputs.json",
                "--output-file", "05-writer/section-drafts/q1/pending-run.tex",
            )
            self.assertNotEqual(frozen.returncode, 0)
            self.assertIn("not approved", frozen.stderr)

    def test_migration_preserves_problem_profile_model_evidence_and_depth_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            make_legacy_workspace(root, questions=5)
            profile_path = root / "00-admin/quality-profile.json"
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
            profile["paper"].update(
                {
                    "minimum_body_font_pt": 13.0,
                    "minimum_table_font_pt": 13.0,
                    "minimum_caption_font_pt": 12.5,
                    "problem_specific_typography": {"math_font": "Cambria Math"},
                }
            )
            profile["literature"].update(
                {
                    "minimum_bibliography_entries": 32,
                    "minimum_primary_sources": 18,
                    "minimum_distinct_citation_keys": 24,
                    "minimum_query_log_rows": 32,
                    "minimum_coverage_modules": 11,
                    "source_identity_is_case_sensitive": True,
                }
            )
            profile["collaboration"]["minimum_question_review_rounds"] = 4
            profile["model_depth"]["minimum_core_equations"] = 6
            visuals = profile["visuals"]
            visuals.update(
                {
                    "minimum_numbered_figures": 17,
                    "minimum_numbered_tables": 10,
                    "minimum_figure_types": 7,
                    "minimum_figures_per_question_applies_to": ["q1", "q2", "q3", "q4"],
                    "question_figure_minimums": {"q1": 3, "q2": 3, "q3": 2, "q4": 3, "q5": 0},
                    "q5_letter_visual_exception": {
                        "enabled": True,
                        "reason": "Official Q5 is a one-page agency letter.",
                        "required_evidence_manifest": True,
                        "whole_paper_minimums_unchanged": True,
                    },
                    "problem_palette_contract": {
                        "route_colors": ["#1B365D", "#D97706"],
                        "legend_overlap_forbidden": True,
                    },
                }
            )
            visuals.pop("per_question_minimum", None)
            visuals.pop("zero_figure_exemptions", None)
            profile["writer"].update(
                {
                    "required_system_prompt": "05-writer/prompts/ai-writing-prompts.txt",
                    "integration_after_independent_review_only": True,
                    "minimum_prompt_review_rounds": 3,
                    "strict_runtime": {"post_hoc_receipt_forbidden": True},
                }
            )
            profile["translator"] = {
                "independent_registered_translator_required": True,
                "translation_draft_prefix": "06-translator/section-drafts/",
                "integration_after_independent_review_only": True,
                "frozen_call_package_required_before_draft": True,
                "actual_invocation_identifier_required": True,
                "post_hoc_receipt_forbidden": True,
                "required_receipt_sections": [f"translation-q{index}" for index in range(1, 6)],
                "required_machine_checks": [
                    "formula-token-equality",
                    "numeric-token-equality",
                    "citation-key-equality",
                    "residual-chinese-scan",
                ],
            }
            profile["problem_specific_contract"] = {
                "official_problem": "2026-MCM-B",
                "unknown_strict_gate": {"enabled": True, "minimum_evidence_rows": 143},
            }
            write_json(profile_path, profile)

            preserved_paths = [
                "01-shared/official-ambiguity-register.csv",
                "01-shared/numerical-evidence-lineage.csv",
                "03-modeler/phase-1/parameter-registry.csv",
                "03-modeler/phase-1/model-method-literature-coverage.csv",
                "03-modeler/phase-1/model-input-coverage.csv",
            ]
            appended_rows = {
                preserved_paths[0]: "A1,statement a,statement b,high,q1-q5,resolved,multi-scenario,T2|T4,reviewer-a,2026-01-01T00:00:00+00:00,preserved\n",
                preserved_paths[1]: "L1,rocket factor,critical,raw.csv,aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa,public,2026-01-01T00:00:00+00:00,event-1,derive.py,bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb,derived.csv,cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc,P001,verified,preserved\n",
                preserved_paths[2]: "P001,transport.capacity,Capacity,C,t/year,179000,150000,200000,E1,,yes,L1,active-high-impact,preserved\n",
                preserved_paths[3]: "M1,q1,Network flow,yes,ford1956,yes,event-1,verified,preserved\n",
                preserved_paths[4]: "q1,I1,state,inventory,parameter,P001,,verified,preserved\n",
            }
            for relative, row in appended_rows.items():
                path = root / relative
                path.write_bytes(path.read_bytes() + row.encode("utf-8"))

            depth_paths = []
            for index in range(1, 6):
                depth_path = root / f"03-modeler/questions/q{index}/q{index}-depth-contract.json"
                depth = json.loads(depth_path.read_text(encoding="utf-8"))
                depth["core_methods"] = [
                    {"method_id": f"M{index}", "name": f"Method {index}", "strict": True}
                ]
                depth["critical_inputs"] = [
                    {"input_id": f"Q{index}-STATE", "kind": "state", "description": "state"},
                    {"input_id": f"Q{index}-CAP", "kind": "constraint", "description": "capacity"},
                    {"input_id": f"Q{index}-OBJ", "kind": "objective", "description": "objective"},
                ]
                depth["problem_specific_depth_gate"] = {"minimum_scenarios": index + 2}
                write_json(depth_path, depth)
                depth_paths.append(depth_path.relative_to(root).as_posix())

            byte_locked = {
                relative: (root / relative).read_bytes()
                for relative in [*preserved_paths, *depth_paths]
            }
            source_commit = source_commit_for_test()
            migrated = run_script(
                "migrate_workspace.py", "--root", root, "--source-commit", source_commit
            )
            self.assertEqual(migrated.returncode, 0, migrated.stderr)
            for relative, expected_bytes in byte_locked.items():
                self.assertEqual((root / relative).read_bytes(), expected_bytes, relative)

            migrated_profile = json.loads(profile_path.read_text(encoding="utf-8"))
            migrated_visuals = migrated_profile["visuals"]
            self.assertEqual(
                migrated_visuals["per_question_minimum"],
                {"q1": 3, "q2": 3, "q3": 2, "q4": 3, "q5": 0},
            )
            self.assertEqual(
                migrated_visuals["zero_figure_exemptions"],
                {"q5": "Official Q5 is a one-page agency letter."},
            )
            self.assertTrue(
                migrated_visuals["zero_figure_exemption_contracts"]["q5"]["required_evidence_manifest"]
            )
            self.assertTrue(
                migrated_visuals["zero_figure_exemption_contracts"]["q5"]["whole_paper_minimums_unchanged"]
            )
            self.assertFalse(
                {"minimum_figures_per_question_applies_to", "question_figure_minimums", "q5_letter_visual_exception"}
                & set(migrated_visuals)
            )
            self.assertEqual(migrated_visuals["minimum_numbered_figures"], 17)
            self.assertEqual(migrated_visuals["minimum_numbered_tables"], 10)
            self.assertEqual(migrated_visuals["minimum_figure_types"], 7)
            self.assertEqual(
                migrated_visuals["problem_palette_contract"],
                profile["visuals"]["problem_palette_contract"],
            )
            self.assertEqual(migrated_profile["paper"]["minimum_body_font_pt"], 13.0)
            self.assertEqual(migrated_profile["paper"]["minimum_table_font_pt"], 13.0)
            self.assertEqual(migrated_profile["paper"]["minimum_caption_font_pt"], 12.5)
            self.assertEqual(migrated_profile["literature"]["minimum_bibliography_entries"], 32)
            self.assertEqual(migrated_profile["collaboration"]["minimum_question_review_rounds"], 4)
            self.assertEqual(migrated_profile["model_depth"]["minimum_core_equations"], 6)
            self.assertTrue(migrated_profile["literature"]["require_append_only_verification_events"])
            self.assertEqual(migrated_profile["writer"]["minimum_prompt_review_rounds"], 3)
            self.assertEqual(migrated_profile["writer"]["strict_runtime"], profile["writer"]["strict_runtime"])
            self.assertEqual(migrated_profile["problem_specific_contract"], profile["problem_specific_contract"])
            self.assertEqual(migrated_profile["translator"], profile["translator"])
            canonical_translation = migrated_profile["translation"]
            for key, value in profile["translator"].items():
                self.assertEqual(canonical_translation[key], value, key)
            self.assertTrue(canonical_translation["require_independent_translator"])
            self.assertIn("q5", canonical_translation["required_sections"])

            workspace_audit = subprocess.run(
                [
                    sys.executable,
                    str(root / "09-reproducibility/scripts/audit_quality_contracts.py"),
                    "--root", str(root), "--stage", "phase-0",
                ],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                check=False,
            )
            self.assertEqual(workspace_audit.returncode, 0, workspace_audit.stderr + workspace_audit.stdout)
            audit_checks = {item["name"]: item for item in json.loads(workspace_audit.stdout)["checks"]}
            self.assertTrue(audit_checks["visual quality-profile schema canonical"]["passed"])
            self.assertTrue(audit_checks["per-question visual minimum registered"]["passed"])

            migrated_tree = workspace_tree_hash(root)
            rerun = run_script(
                "migrate_workspace.py", "--root", root, "--source-commit", source_commit
            )
            self.assertEqual(rerun.returncode, 0, rerun.stderr)
            self.assertEqual(json.loads(rerun.stdout)["status"], "already-applied")
            self.assertEqual(workspace_tree_hash(root), migrated_tree)

    def test_chained_migration_recovers_verified_strict_profile_and_stays_pending(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            root = temp_root / "workspace"
            make_legacy_workspace(root, questions=5)
            profile_path = root / "00-admin/quality-profile.json"
            strict_profile = json.loads(profile_path.read_text(encoding="utf-8"))
            visuals = strict_profile["visuals"]
            visuals["minimum_numbered_figures"] = 15
            visuals["minimum_numbered_tables"] = 9
            visuals["minimum_figure_types"] = 6
            visuals["minimum_figures_per_question_applies_to"] = ["q1", "q2", "q3", "q4"]
            visuals["question_figure_minimums"] = {"q1": 3, "q2": 3, "q3": 2, "q4": 3, "q5": 0}
            visuals["q5_letter_visual_exception"] = {
                "enabled": True,
                "reason": "Official Q5 is a one-page agency letter.",
                "required_evidence_manifest": True,
                "whole_paper_minimums_unchanged": True,
            }
            visuals.pop("per_question_minimum", None)
            visuals.pop("zero_figure_exemptions", None)
            strict_profile["writer"].update(
                {
                    "required_system_prompt": "05-writer/prompts/ai-writing-prompts.txt",
                    "integration_after_independent_review_only": True,
                    "frozen_call_package_required_before_draft": True,
                    "actual_invocation_identifier_required": True,
                    "post_hoc_receipt_forbidden": True,
                }
            )
            strict_profile.pop("translation", None)
            strict_profile["translator"] = {
                "independent_registered_translator_required": True,
                "translation_draft_prefix": "06-translator/section-drafts/",
                "integration_after_independent_review_only": True,
                "frozen_call_package_required_before_draft": True,
                "actual_invocation_identifier_required": True,
                "post_hoc_receipt_forbidden": True,
                "required_machine_checks": ["numeric-token-equality", "citation-key-equality"],
            }
            strict_profile["verified_strict_marker"] = "recover-only-from-verified-receipt"
            write_json(profile_path, strict_profile)

            protected_contracts = [
                "01-shared/official-ambiguity-register.csv",
                "01-shared/numerical-evidence-lineage.csv",
                "03-modeler/phase-1/parameter-registry.csv",
                "03-modeler/phase-1/model-method-literature-coverage.csv",
                "03-modeler/phase-1/model-input-coverage.csv",
            ]
            for index, relative in enumerate(protected_contracts, start=1):
                path = root / relative
                path.write_bytes(path.read_bytes() + f"fixture-{index},preserved-chain-row\n".encode("utf-8"))
            depth_paths = []
            for index in range(1, 6):
                depth_path = root / f"03-modeler/questions/q{index}/q{index}-depth-contract.json"
                depth = json.loads(depth_path.read_text(encoding="utf-8"))
                depth["core_methods"] = [{"method_id": f"M{index}", "name": f"Method {index}"}]
                depth["critical_inputs"] = [
                    {"input_id": f"Q{index}-S", "kind": "state", "description": "state"},
                    {"input_id": f"Q{index}-C", "kind": "constraint", "description": "constraint"},
                    {"input_id": f"Q{index}-O", "kind": "objective", "description": "objective"},
                ]
                write_json(depth_path, depth)
                depth_paths.append(depth_path.relative_to(root).as_posix())
            byte_locked = {
                relative: (root / relative).read_bytes()
                for relative in [*protected_contracts, *depth_paths]
            }

            prior_source = temp_root / "prior-source"
            shutil.copytree(
                REPO,
                prior_source,
                ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
            )
            prior_migrator = prior_source / "scripts/migrate_workspace.py"
            prior_text = prior_migrator.read_text(encoding="utf-8")
            normalization_line = (
                'normalized_profile = normalize_legacy_quality_profile(profile, int(state["question_count"]))'
            )
            self.assertEqual(prior_text.count(normalization_line), 1)
            prior_text = prior_text.replace(normalization_line, "normalized_profile = profile", 1)
            merge_block = (
                "current_profile = merged_quality_profile(\n"
                "        legacy_profile,\n"
                "        load_json(baseline / \"00-admin/quality-profile.json\"),\n"
                "        question_count,\n"
                "    )"
            )
            self.assertEqual(prior_text.count(merge_block), 1)
            prior_text = prior_text.replace(
                merge_block,
                'current_profile = load_json(baseline / "00-admin/quality-profile.json")',
                1,
            )
            prior_migrator.write_text(prior_text, encoding="utf-8", newline="\n")
            first = subprocess.run(
                [
                    sys.executable,
                    str(prior_migrator),
                    "--root", str(root),
                    "--source-commit", "1" * 40,
                ],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                check=False,
            )
            self.assertEqual(first.returncode, 0, first.stderr)
            first_result = json.loads(first.stdout)
            lossy_profile = json.loads(profile_path.read_text(encoding="utf-8"))
            self.assertEqual(
                lossy_profile["visuals"]["per_question_minimum"],
                {"q1": 2, "q2": 2, "q3": 2, "q4": 2, "q5": 2},
            )
            self.assertEqual(lossy_profile["visuals"]["zero_figure_exemptions"], {})
            self.assertNotIn("integration_after_independent_review_only", lossy_profile["writer"])
            self.assertNotIn("translator", lossy_profile)
            for relative, expected in byte_locked.items():
                self.assertEqual((root / relative).read_bytes(), expected, relative)

            prompt_paths = [
                "05-writer/prompts/original-ai-writing-prompts.txt",
                "05-writer/prompts/ai-writing-prompts.txt",
                "05-writer/prompts/original-to-canonical.diff",
                "05-writer/prompts/canonical-adaptation.txt",
            ]
            protected_prompt_hashes = {relative: sha256(root / relative) for relative in prompt_paths}
            first_receipt = root / first_result["receipt"]
            first_receipt_bytes = first_receipt.read_bytes()
            manifest_path = root / "05-writer/prompts/prompt-adaptation-manifest.json"
            pending_manifest_bytes = manifest_path.read_bytes()
            tampered = json.loads(pending_manifest_bytes.decode("utf-8"))
            tampered["independent_review"] = {"forged": True}
            tampered["state_hash"] = canonical_hash(tampered, omit=("state_hash",))
            write_json(manifest_path, tampered)
            before_rejection = workspace_tree_hash(root)
            rejected = run_script(
                "migrate_workspace.py", "--root", root, "--source-commit", source_commit_for_test()
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("Pending prompt provenance", rejected.stderr)
            self.assertEqual(workspace_tree_hash(root), before_rejection)
            manifest_path.write_bytes(pending_manifest_bytes)

            unverified_profile = root / "00-admin/migrations/unverified/before/00-admin/quality-profile.json"
            write_json(
                unverified_profile,
                {"schema_version": 2, "visuals": {"minimum_numbered_figures": 999}, "untrusted": True},
            )
            second = run_script(
                "migrate_workspace.py", "--root", root, "--source-commit", source_commit_for_test()
            )
            self.assertEqual(second.returncode, 0, second.stderr)
            second_result = json.loads(second.stdout)
            self.assertNotEqual(second_result["migration_id"], first_result["migration_id"])
            recovered = json.loads(profile_path.read_text(encoding="utf-8"))
            self.assertEqual(
                recovered["visuals"]["per_question_minimum"],
                {"q1": 3, "q2": 3, "q3": 2, "q4": 3, "q5": 0},
            )
            self.assertEqual(
                recovered["visuals"]["zero_figure_exemptions"],
                {"q5": "Official Q5 is a one-page agency letter."},
            )
            self.assertTrue(recovered["writer"]["integration_after_independent_review_only"])
            self.assertTrue(recovered["translation"]["independent_registered_translator_required"])
            self.assertTrue(recovered["translation"]["post_hoc_receipt_forbidden"])
            self.assertEqual(recovered["verified_strict_marker"], "recover-only-from-verified-receipt")
            self.assertNotIn("untrusted", recovered)
            self.assertNotEqual(recovered["visuals"]["minimum_numbered_figures"], 999)
            for relative, expected in byte_locked.items():
                self.assertEqual((root / relative).read_bytes(), expected, relative)
            self.assertEqual(first_receipt.read_bytes(), first_receipt_bytes)
            self.assertEqual(
                {relative: sha256(root / relative) for relative in prompt_paths},
                protected_prompt_hashes,
            )
            final_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(final_manifest["schema_version"], 3)
            self.assertEqual(final_manifest["approval_status"], "pending")
            self.assertIsNone(final_manifest["independent_review"])
            self.assertIsNone(final_manifest["captain_approval"])
            self.assertEqual(final_manifest["state_hash"], canonical_hash(final_manifest, omit=("state_hash",)))
            final_tree = workspace_tree_hash(root)
            rerun = run_script(
                "migrate_workspace.py", "--root", root, "--source-commit", source_commit_for_test()
            )
            self.assertEqual(rerun.returncode, 0, rerun.stderr)
            self.assertEqual(json.loads(rerun.stdout)["status"], "already-applied")
            self.assertEqual(workspace_tree_hash(root), final_tree)

    def test_migration_source_contract_covers_toolchain_and_controlled_assets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source_copy = Path(tmp) / "source"
            for directory in ("scripts", "references", "assets"):
                shutil.copytree(REPO / directory, source_copy / directory)
            original_hash, original_files = source_contract(source_copy)
            self.assertIn("scripts/record_literature_event.py", original_files)
            self.assertIn("assets/plotting/contest_plot_style.py", original_files)
            literature_script = source_copy / "scripts/record_literature_event.py"
            original_script = literature_script.read_bytes()
            literature_script.write_bytes(original_script + b"\n# contract mutation\n")
            script_hash, _ = source_contract(source_copy)
            self.assertNotEqual(script_hash, original_hash)
            literature_script.write_bytes(original_script)
            plotting_asset = source_copy / "assets/plotting/contest_plot_style.py"
            plotting_asset.write_bytes(plotting_asset.read_bytes() + b"\n# contract mutation\n")
            asset_hash, _ = source_contract(source_copy)
            self.assertNotEqual(asset_hash, original_hash)

    def test_git_archive_preserves_verified_legacy_fixture_and_migration(self) -> None:
        if os.environ.get("MCM_ARCHIVE_REPLAY") == "1":
            expected_root = os.environ.get("MCM_ARCHIVE_REPLAY_ROOT", "")
            self.assertTrue(expected_root, "Archive replay sentinel requires an explicit extracted root.")
            self.assertEqual(REPO.resolve(), Path(expected_root).resolve())
            self.assertFalse((REPO / ".git").exists())
            archive_contract, archive_files = source_contract(REPO)
            self.assertTrue(archive_contract)
            self.assertIn("scripts/migrate_workspace.py", archive_files)
            self.assertEqual(
                sha256(REPO / "tests/fixtures/legacy-canonical-adaptation-v2.txt"),
                LEGACY_NOTE_SHA256,
            )
            return
        git_probe = subprocess.run(
            ["git", "-C", str(REPO), "rev-parse", "--show-toplevel"],
            text=True,
            capture_output=True,
            check=False,
        )
        if git_probe.returncode != 0 or Path(git_probe.stdout.strip()).resolve() != REPO.resolve():
            self.assertEqual(
                sha256(REPO / "tests/fixtures/legacy-canonical-adaptation-v2.txt"),
                LEGACY_NOTE_SHA256,
            )
            return
        with tempfile.TemporaryDirectory() as tmp:
            temp_root = Path(tmp)
            archive_path = temp_root / "repository.zip"
            archived = subprocess.run(
                [
                    "git", "-c", "core.autocrlf=true", "-C", str(REPO), "archive",
                    "--format=zip", "--output", str(archive_path), "HEAD",
                ],
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                check=False,
            )
            self.assertEqual(archived.returncode, 0, archived.stderr)
            extracted = temp_root / "extracted"
            with zipfile.ZipFile(archive_path) as archive:
                archive.extractall(extracted)
            legacy_fixture = extracted / "tests/fixtures/legacy-canonical-adaptation-v2.txt"
            self.assertEqual(sha256(legacy_fixture), LEGACY_NOTE_SHA256)
            worktree_contract, worktree_files = source_contract(REPO)
            archive_contract, archive_files = source_contract(extracted)
            self.assertEqual(archive_contract, worktree_contract)
            self.assertEqual(archive_files, worktree_files)
            replay = subprocess.run(
                [
                    sys.executable,
                    "-m", "unittest",
                    "discover", "-s", "tests", "-p", "test_skill.py", "-v",
                ],
                cwd=extracted,
                env={
                    **os.environ,
                    "MCM_ARCHIVE_REPLAY": "1",
                    "MCM_ARCHIVE_REPLAY_ROOT": str(extracted.resolve()),
                },
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                check=False,
            )
            self.assertEqual(replay.returncode, 0, replay.stdout + replay.stderr)

    def test_migration_rejects_tamper_without_partial_writes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            make_legacy_workspace(root)
            canonical = root / "05-writer/prompts/ai-writing-prompts.txt"
            canonical.write_bytes(canonical.read_bytes() + b"\ntampered\n")
            before = workspace_tree_hash(root)
            migrated = run_script(
                "migrate_workspace.py", "--root", root,
                "--source-commit", source_commit_for_test(),
            )
            self.assertNotEqual(migrated.returncode, 0)
            self.assertIn("tampered", migrated.stderr)
            self.assertEqual(workspace_tree_hash(root), before)
            self.assertFalse((root / "00-admin/migrations").exists())
            self.assertFalse((root / "09-reproducibility").exists())

    def test_migration_transaction_restores_replacements_deletions_and_directories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            (root / "existing-a.txt").write_text("old-a", encoding="utf-8")
            (root / "existing-b.txt").write_text("old-b", encoding="utf-8")
            (root / "retire.txt").write_text("preserve-on-rollback", encoding="utf-8")
            before = workspace_tree_hash(root)

            def reject_post_validation() -> None:
                raise ValueError("injected post-validation failure")

            with self.assertRaisesRegex(ValueError, "injected post-validation failure"):
                apply_transaction(
                    root,
                    {
                        "existing-a.txt": b"new-a",
                        "nested/new.txt": b"new-file",
                        "existing-b.txt": b"new-b",
                    },
                    {"retire.txt"},
                    {"nested", "new-empty-directory"},
                    "existing-b.txt",
                    reject_post_validation,
                )
            self.assertEqual(workspace_tree_hash(root), before)

    def test_workflow_enforces_phase_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            failed = run_script("workflow.py", "check", "--root", root, "--gate", "phase-0")
            self.assertEqual(failed.returncode, 2)
            self.assertIn("[FAIL] contest profile complete", failed.stdout)
            (root / "00-admin/contest-profile.md").write_text(
                "# Contest Profile\n\n"
                "- Contest name: Test Contest\n- Problem identifier: A\n"
                "- Submission language: English\n- Question count: 1\n"
                "- Deadline and timezone: 2030-01-01 UTC\n"
                "- Page limit and counting rule: 20 pages\n"
                "- Official template rule: required\n- Template source and version: official v1\n"
                "- AI-use rule: report required\n- Required deliverables: PDF\n"
                "- Execution mode: interactive\n",
                encoding="utf-8",
            )
            (root / "00-admin/rules-evidence.md").write_text("official evidence\n" * 30, encoding="utf-8")
            (root / "00-admin/global-paper-skeleton.md").write_text("section contract\n" * 30, encoding="utf-8")
            official = root / "01-shared/problem/official"
            official.mkdir(parents=True, exist_ok=True)
            (official / "problem.pdf").write_bytes(b"P" * 1000)
            review = root / "02-captain/reviews/phase0-template-compile.md"
            review.write_text("compile passed\n" * 30, encoding="utf-8")
            passed = run_script("workflow.py", "advance", "--root", root, "--gate", "phase-0")
            self.assertEqual(passed.returncode, 0, passed.stderr)
            state = json.loads((root / "00-admin/project-state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["current_gate"], "phase-1")
            out_of_order = run_script("workflow.py", "advance", "--root", root, "--gate", "q1")
            self.assertNotEqual(out_of_order.returncode, 0)

    def test_audit_detects_final_source_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1", "--english").returncode, 0)
            tex = root / "05-writer/english-project/mcmthesis-english.tex"
            tex.write_text("\\documentclass{article}\n\\begin{document}TODO 中文 0000000\\end{document}\n", encoding="utf-8")
            (root / "05-writer/english-project/final.pdf").write_bytes(b"P" * 12000)
            result = run_script("audit_workspace.py", "--root", root, "--write-report")
            self.assertEqual(result.returncode, 2)
            report = json.loads((root / "00-admin/workspace-audit.json").read_text(encoding="utf-8"))
            self.assertEqual(report["workspace"], "workspace")
            self.assertNotIn(str(root.parent), json.dumps(report))
            codes = {item["code"] for item in report["findings"]}
            self.assertIn("placeholder", codes)
            self.assertIn("untranslated-cjk", codes)

    def test_submission_archive_has_verified_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            paper = root / "05-writer/chinese-project/final.pdf"
            paper.write_bytes(b"PDF" * 5000)
            output = Path(tmp) / "submission.zip"
            result = run_script("build_archive.py", "--root", root, "--mode", "submission", "--output", output, "--paper", paper)
            self.assertEqual(result.returncode, 0, result.stderr)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(set(archive.namelist()), {"final-paper.pdf", "SHA256SUMS.txt"})
                self.assertIn("final-paper.pdf", archive.read("SHA256SUMS.txt").decode("utf-8"))

    def test_quality_phase1_rejects_missing_literature_and_agents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "2", "--english").returncode, 0)
            result = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-1")
            self.assertEqual(result.returncode, 2)
            report = json.loads(result.stdout)
            checks = {item["name"]: item for item in report["checks"]}
            self.assertFalse(checks["verified selected sources reach target"]["passed"])
            self.assertFalse(checks["distinct agents registered"]["passed"])

    def test_bulk_fake_literature_rows_do_not_satisfy_unique_verified_sources(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            header = (
                "query_id,module_id,database_or_site,query,searched_at,result_url,source_key,"
                "source_tier,source_type,selection_status,reason,verification_event_id,"
                "numeric_critical,verified_at,notes\n"
            )
            rows = [
                f"q{i},m1,site,query,2026-01-01T00:00:00+00:00,https://example.com,"
                "same-source,T1,official,selected,fixture,,no,2026-01-01T00:00:00+00:00,fake\n"
                for i in range(25)
            ]
            (root / "01-shared/literature/literature-query-log.csv").write_text(
                header + "".join(rows), encoding="utf-8", newline="\n"
            )
            audit = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-1")
            checks = {item["name"]: item for item in json.loads(audit.stdout)["checks"]}
            self.assertFalse(checks["verified selected sources reach target"]["passed"])
            self.assertIn("unique_selected=1", checks["verified selected sources reach target"]["detail"])
            self.assertFalse(checks["every selected source binds an active verification event"]["passed"])

    def test_literature_source_key_preserves_bibtex_case_and_rejects_illegal_characters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            accepted = run_script(
                "record_literature_event.py", "verify", "--root", root,
                "--event-id", "faa-source-01", "--source-key", "faa2020falconEA",
                "--event-kind", "official-document", "--platform", "FAA",
                "--final-url", "https://example.com/faa-document",
                "--status-or-identifier", "Report 2020", "--title", "Falcon Environmental Assessment",
            )
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            payload = json.loads(accepted.stdout)
            self.assertEqual(payload["source_key"], "faa2020falconEA")
            self.assertTrue(verification_event_valid(root, payload))
            schema = json.loads(
                (REPO / "references/literature-verification-event-schema.json").read_text(encoding="utf-8")
            )
            source_pattern = schema["properties"]["source_key"]["pattern"]
            self.assertIsNotNone(re.fullmatch(source_pattern, "faa2020falconEA"))
            invalid_payload = {**payload, "source_key": "faa:2020"}
            invalid_payload["event_hash"] = canonical_hash(invalid_payload, omit=("event_hash",))
            self.assertFalse(verification_event_valid(root, invalid_payload))
            for index, bad_key in enumerate(("faa:2020", "faa key", "faa/2020", "-faa2020"), start=1):
                rejected = run_script(
                    "record_literature_event.py", "verify", "--root", root,
                    "--event-id", f"bad-key-{index}", "--source-key", bad_key,
                    "--event-kind", "official-page", "--platform", "FAA",
                    "--final-url", "https://example.com/bad",
                    "--status-or-identifier", "HTTP 200", "--title", "Invalid key fixture",
                )
                self.assertNotEqual(rejected.returncode, 0, bad_key)
            uppercase_event = run_script(
                "record_literature_event.py", "verify", "--root", root,
                "--event-id", "FAA-event", "--source-key", "faa2020falconEA",
                "--event-kind", "official-page", "--platform", "FAA",
                "--final-url", "https://example.com/uppercase-event",
                "--status-or-identifier", "HTTP 200", "--title", "Uppercase event identifier",
            )
            self.assertNotEqual(uppercase_event.returncode, 0)
            second_event = run_script(
                "record_literature_event.py", "verify", "--root", root,
                "--event-id", "faa-source-02", "--source-key", "faa2020falconEA",
                "--event-kind", "official-page", "--platform", "FAA",
                "--final-url", "https://example.com/faa-document-v2",
                "--status-or-identifier", "HTTP 200", "--title", "Falcon document metadata",
            )
            self.assertEqual(second_event.returncode, 0, second_event.stderr)
            uppercase_correction = run_script(
                "record_literature_event.py", "correct", "--root", root,
                "--correction-id", "FAA-correction", "--superseded-event-id", "faa-source-01",
                "--replacement-event-id", "faa-source-02", "--reason", "Identifier case must remain strict.",
            )
            self.assertNotEqual(uppercase_correction.returncode, 0)

    def test_literature_events_require_numeric_snapshot_and_support_supersession(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            rejected = run_script(
                "record_literature_event.py", "verify", "--root", root,
                "--event-id", "numeric-01", "--source-key", "source-a",
                "--event-kind", "official-document", "--platform", "Agency",
                "--final-url", "https://example.com/document", "--status-or-identifier", "200",
                "--title", "Official numeric source", "--numeric-critical",
            )
            self.assertNotEqual(rejected.returncode, 0)
            for event_id, title in (("source-a-v1", "Version One"), ("source-a-v2", "Version Two")):
                recorded = run_script(
                    "record_literature_event.py", "verify", "--root", root,
                    "--event-id", event_id, "--source-key", "source-a",
                    "--event-kind", "official-page", "--platform", "Agency",
                    "--final-url", f"https://example.com/{event_id}",
                    "--status-or-identifier", "HTTP 200", "--title", title,
                )
                self.assertEqual(recorded.returncode, 0, recorded.stderr)
            other_source = run_script(
                "record_literature_event.py", "verify", "--root", root,
                "--event-id", "source-b-v1", "--source-key", "source-b",
                "--event-kind", "official-page", "--platform", "Agency",
                "--final-url", "https://example.com/source-b-v1",
                "--status-or-identifier", "HTTP 200", "--title", "Different Source",
            )
            self.assertEqual(other_source.returncode, 0, other_source.stderr)
            cross_source = run_script(
                "record_literature_event.py", "correct", "--root", root,
                "--correction-id", "invalid-cross-source",
                "--superseded-event-id", "source-a-v1",
                "--replacement-event-id", "source-b-v1",
                "--reason", "This must be rejected because the source key differs.",
            )
            self.assertNotEqual(cross_source.returncode, 0)
            corrected = run_script(
                "record_literature_event.py", "correct", "--root", root,
                "--correction-id", "source-a-correction-01",
                "--superseded-event-id", "source-a-v1",
                "--replacement-event-id", "source-a-v2",
                "--reason", "The final publisher URL was updated and independently reverified.",
            )
            self.assertEqual(corrected.returncode, 0, corrected.stderr)
            correction = json.loads(
                (root / "01-shared/literature/verification-corrections.jsonl").read_text(encoding="utf-8")
            )
            self.assertEqual(correction["replacement_event_id"], "source-a-v2")
            self.assertEqual(len(correction["correction_hash"]), 64)

    def test_unresolved_high_impact_official_ambiguity_blocks_phase1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            register = root / "01-shared/official-ambiguity-register.csv"
            register.write_text(
                "ambiguity_id,official_statement_a,official_statement_b,impact,affected_questions,"
                "status,resolution_mode,evidence_or_scenario_ids,resolved_by,resolved_at,notes\n"
                "amb-01,capacity is total,capacity is per site,high,q1,open,,,,,\n",
                encoding="utf-8", newline="\n",
            )
            audit = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-1")
            check_row = {item["name"]: item for item in json.loads(audit.stdout)["checks"]}[
                "high-impact official ambiguities resolved"
            ]
            self.assertFalse(check_row["passed"])
            self.assertIn("amb-01", check_row["detail"])

    def test_missing_core_method_source_and_input_parameter_coverage_block_phase1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            depth_path = root / "03-modeler/questions/q1/q1-depth-contract.json"
            depth = json.loads(depth_path.read_text(encoding="utf-8"))
            depth["core_methods"] = [{"method_id": "method-q1", "name": "Network flow"}]
            depth["critical_inputs"] = [
                {"input_id": "state-1", "kind": "state", "description": "inventory"},
                {"input_id": "constraint-1", "kind": "constraint", "description": "capacity"},
                {"input_id": "objective-1", "kind": "objective", "description": "cost"},
            ]
            write_json(depth_path, depth)
            audit = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-1")
            checks = {item["name"]: item for item in json.loads(audit.stdout)["checks"]}
            self.assertFalse(checks["core model methods have direct literature support"]["passed"])
            self.assertIn("method-q1", checks["core model methods have direct literature support"]["detail"])
            self.assertFalse(checks["critical model inputs bind parameters or assumptions"]["passed"])
            self.assertIn("state-1", checks["critical model inputs bind parameters or assumptions"]["detail"])

    def test_complete_source_method_input_and_numeric_lineage_contracts_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            initialized = run_script(
                "init_workspace.py", "--root", root, "--questions", "1",
                "--min-literature", "1", "--min-primary-literature", "1",
            )
            self.assertEqual(initialized.returncode, 0, initialized.stderr)
            raw = root / "01-shared/data/raw/factor.csv"
            processor = root / "04-coder/questions/q1/data-prep/derive_factor.py"
            derived = root / "04-coder/questions/q1/results/factor.csv"
            raw.write_text("factor\n1.2\n", encoding="utf-8", newline="\n")
            processor.write_text("print('derive factor')\n", encoding="utf-8", newline="\n")
            derived.write_text("parameter_id,value\nP001,1.2\n", encoding="utf-8", newline="\n")
            recorded_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
            event = run_script(
                "record_literature_event.py", "verify", "--root", root,
                "--event-id", "factor-event", "--source-key", "factor-source",
                "--event-kind", "official-document", "--platform", "Agency",
                "--final-url", "https://example.com/factor", "--status-or-identifier", "Report 1",
                "--title", "Verified Activity Factor", "--numeric-critical", "--raw-snapshot", raw,
                "--license-or-terms", "Public domain", "--acquired-at", recorded_at,
            )
            self.assertEqual(event.returncode, 0, event.stderr)
            (root / "01-shared/literature/literature-query-log.csv").write_text(
                "query_id,module_id,database_or_site,query,searched_at,result_url,source_key,"
                "source_tier,source_type,selection_status,reason,verification_event_id,"
                "numeric_critical,verified_at,notes\n"
                f"q1,m1,Agency,factor,{recorded_at},https://example.com/factor,factor-source,"
                f"T1,official,selected,direct support,factor-event,yes,{recorded_at},\n",
                encoding="utf-8", newline="\n",
            )
            coverage_header = (
                "module_id,module,required_claim_or_parameter,source_key,source_tier,source_type,"
                "question,usage,verified,status,notes\n"
            )
            coverage_rows = "".join(
                f"m{i},Module {i},claim,factor-source,T1,official,q1,method,yes,selected,\n"
                for i in range(1, 9)
            )
            (root / "01-shared/literature/literature-coverage-matrix.csv").write_text(
                coverage_header + coverage_rows, encoding="utf-8", newline="\n"
            )
            (root / "01-shared/literature/refs.bib").write_text(
                "@techreport{factor-source,title={Verified Activity Factor},institution={Agency},year={2026}}\n",
                encoding="utf-8", newline="\n",
            )
            (root / "01-shared/official-ambiguity-register.csv").write_text(
                "ambiguity_id,official_statement_a,official_statement_b,impact,affected_questions,"
                "status,resolution_mode,evidence_or_scenario_ids,resolved_by,resolved_at,notes\n"
                f"ambiguity-review,reviewed official task,none found,none,q1,reviewed-no-conflict,,,reviewer-a,{recorded_at},full statement compared\n",
                encoding="utf-8", newline="\n",
            )
            depth_path = root / "03-modeler/questions/q1/q1-depth-contract.json"
            depth = json.loads(depth_path.read_text(encoding="utf-8"))
            depth["core_methods"] = [{"method_id": "method-q1", "name": "Network flow"}]
            depth["critical_inputs"] = [
                {"input_id": "state-1", "kind": "state", "description": "inventory"},
                {"input_id": "constraint-1", "kind": "constraint", "description": "capacity"},
                {"input_id": "objective-1", "kind": "objective", "description": "cost"},
            ]
            write_json(depth_path, depth)
            (root / "03-modeler/phase-1/model-method-literature-coverage.csv").write_text(
                "method_id,question,method_name,core_method,source_key,direct_support,verification_event_id,status,notes\n"
                "method-q1,q1,Network flow,yes,factor-source,yes,factor-event,verified,\n",
                encoding="utf-8", newline="\n",
            )
            (root / "03-modeler/phase-1/parameter-registry.csv").write_text(
                "parameter_id,config_key,name,symbol,unit,central,low,high,evidence_id,assumption_id,"
                "numeric_critical,lineage_id,status,notes\n"
                "P001,factor.value,Factor,f,kg,1.2,1.0,1.4,E001,,yes,L001,active,\n",
                encoding="utf-8", newline="\n",
            )
            (root / "03-modeler/phase-1/model-input-coverage.csv").write_text(
                "question,input_id,input_kind,input_description,coverage_kind,parameter_id,assumption_id,status,notes\n"
                "q1,state-1,state,inventory,parameter,P001,,verified,\n"
                "q1,constraint-1,constraint,capacity,parameter,P001,,verified,\n"
                "q1,objective-1,objective,cost,parameter,P001,,verified,\n",
                encoding="utf-8", newline="\n",
            )
            (root / "01-shared/numerical-evidence-lineage.csv").write_text(
                "lineage_id,activity_factor,criticality,raw_snapshot,raw_sha256,license_or_terms,"
                "acquired_at,verification_event_id,processing_script,processing_script_sha256,"
                "derived_table,derived_table_sha256,parameter_id,status,notes\n"
                f"L001,Factor,critical,{raw.relative_to(root).as_posix()},{sha256(raw)},Public domain,"
                f"{recorded_at},factor-event,{processor.relative_to(root).as_posix()},{sha256(processor)},"
                f"{derived.relative_to(root).as_posix()},{sha256(derived)},P001,verified,\n",
                encoding="utf-8", newline="\n",
            )
            audit = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-1")
            checks = {item["name"]: item for item in json.loads(audit.stdout)["checks"]}
            for name in (
                "verified selected sources reach target",
                "append-only literature verification events valid",
                "every selected source binds an active verification event",
                "numeric-critical selected sources bind raw snapshots",
                "high-impact official ambiguities resolved",
                "core model methods have direct literature support",
                "critical model inputs bind parameters or assumptions",
                "numeric evidence lineage is complete",
            ):
                self.assertTrue(checks[name]["passed"], f"{name}: {checks[name]['detail']}")

    def test_broken_numeric_lineage_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            raw = root / "01-shared/data/raw/factor.csv"
            raw.write_text("factor\n1.2\n", encoding="utf-8", newline="\n")
            event = run_script(
                "record_literature_event.py", "verify", "--root", root,
                "--event-id", "factor-event", "--source-key", "factor-source",
                "--event-kind", "dataset-download", "--platform", "Agency",
                "--final-url", "https://example.com/factor.csv", "--status-or-identifier", "HTTP 200",
                "--title", "Activity factor", "--numeric-critical", "--raw-snapshot", raw,
                "--license-or-terms", "Public domain", "--acquired-at", datetime.now(timezone.utc).isoformat(),
            )
            self.assertEqual(event.returncode, 0, event.stderr)
            (root / "03-modeler/phase-1/parameter-registry.csv").write_text(
                "parameter_id,config_key,name,symbol,unit,central,low,high,evidence_id,assumption_id,"
                "numeric_critical,lineage_id,status,notes\n"
                "P001,factor.value,Factor,f,kg,1.2,1.0,1.4,E001,,yes,L001,active,\n",
                encoding="utf-8", newline="\n",
            )
            (root / "01-shared/numerical-evidence-lineage.csv").write_text(
                "lineage_id,activity_factor,criticality,raw_snapshot,raw_sha256,license_or_terms,"
                "acquired_at,verification_event_id,processing_script,processing_script_sha256,"
                "derived_table,derived_table_sha256,parameter_id,status,notes\n"
                f"L001,Factor,critical,{raw.relative_to(root).as_posix()},{sha256(raw)},Public domain,"
                f"{datetime.now(timezone.utc).isoformat()},factor-event,missing.py,{'0' * 64},"
                f"missing.csv,{'0' * 64},P001,verified,broken processing chain\n",
                encoding="utf-8", newline="\n",
            )
            audit = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-1")
            lineage = {item["name"]: item for item in json.loads(audit.stdout)["checks"]}[
                "numeric evidence lineage is complete"
            ]
            self.assertFalse(lineage["passed"])
            self.assertIn("L001", lineage["detail"])

    def test_parameter_registry_accepts_exact_high_impact_status_only(self) -> None:
        base = {
            "parameter_id": "P001",
            "config_key": "transport.capacity",
            "name": "Capacity",
            "symbol": "C",
            "unit": "t/year",
            "central": "179000",
            "low": "150000",
            "high": "200000",
            "evidence_id": "E001",
            "assumption_id": "",
            "numeric_critical": "yes",
            "lineage_id": "L001",
            "status": "active-high-impact",
            "notes": "strict status",
        }
        accepted, invalid = valid_parameter_registry([base])
        self.assertEqual(set(accepted), {"P001"})
        self.assertEqual(invalid, [])
        for illegal in ("active-critical", "high-impact", "active-high-impact-extra", "active high impact"):
            row = {**base, "status": illegal}
            accepted, invalid = valid_parameter_registry([row])
            self.assertEqual(accepted, {}, illegal)
            self.assertEqual(invalid, ["P001"], illegal)

    def test_uncaptured_bibliography_warning_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            entry = root / "05-writer/chinese-project/main.tex"
            bib = root / "05-writer/chinese-project/refs.bib"
            log = root / "05-writer/chinese-project/main.log"
            pdf = root / "05-writer/chinese-project/main.pdf"
            entry.write_text("\\documentclass{article}\n", encoding="utf-8")
            bib.write_text("@article{x,title={X},year={2026}}\n", encoding="utf-8")
            log.write_text("LaTeX Warning: Citation `missing' undefined.\n", encoding="utf-8")
            pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
            write_json(
                root / "02-captain/reviews/bibliography-template-compile.json",
                {
                    "schema_version": 1,
                    "status": "pass",
                    "command": "latexmk -pdf main.tex",
                    "entrypoint": artifact(root, entry),
                    "source_bib": artifact(root, bib),
                    "log": artifact(root, log),
                    "output_pdf": artifact(root, pdf),
                    "exit_code": 0,
                    "warnings": [],
                    "recorded_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            audit = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-3")
            warning_check = {item["name"]: item for item in json.loads(audit.stdout)["checks"]}[
                "bibliography and template compile warnings explained"
            ]
            self.assertFalse(warning_check["passed"])
            self.assertIn("uncaptured", warning_check["detail"])

    def test_workspace_toolchain_snapshot_replays_after_isolated_copy_and_detects_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            original = Path(tmp) / "original"
            isolated = Path(tmp) / "isolated"
            self.assertEqual(run_script("init_workspace.py", "--root", original, "--questions", "1").returncode, 0)
            shutil.copytree(original, isolated)
            local_audit = isolated / "09-reproducibility/scripts/audit_quality_contracts.py"
            replay = subprocess.run(
                [sys.executable, str(local_audit), "--root", str(isolated), "--stage", "phase-0", "--write-report"],
                text=True, encoding="utf-8", errors="replace", capture_output=True, check=False,
            )
            self.assertEqual(replay.returncode, 0, replay.stderr)
            checks = {item["name"]: item for item in json.loads(replay.stdout)["checks"]}
            self.assertTrue(checks["workspace-local immutable toolchain snapshot valid"]["passed"])
            receipt = json.loads((isolated / "00-admin/quality-audits/phase-0-execution.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["entrypoint"]["path"], "09-reproducibility/scripts/audit_quality_contracts.py")
            refused_archive = subprocess.run(
                [
                    sys.executable,
                    str(isolated / "09-reproducibility/scripts/build_archive.py"),
                    "--root", str(isolated), "--mode", "reproducibility",
                    "--output", str(Path(tmp) / "premature.zip"),
                ],
                text=True, encoding="utf-8", errors="replace", capture_output=True, check=False,
            )
            self.assertEqual(refused_archive.returncode, 2)
            self.assertIn("phase-4-execution.json", refused_archive.stderr)
            (isolated / "09-reproducibility/scripts/workflow.py").write_text("# tampered\n", encoding="utf-8")
            tampered = subprocess.run(
                [sys.executable, str(local_audit), "--root", str(isolated), "--stage", "phase-0"],
                text=True, encoding="utf-8", errors="replace", capture_output=True, check=False,
            )
            self.assertEqual(tampered.returncode, 2)
            tampered_checks = {item["name"]: item for item in json.loads(tampered.stdout)["checks"]}
            self.assertFalse(tampered_checks["workspace-local immutable toolchain snapshot valid"]["passed"])

    def test_prompt_freeze_and_complete_success_is_hash_verified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            files = prepare_prompt_inputs(root)
            bundle = freeze_prompt(root, files)
            bundle_path = root / "05-writer/call-packages/q1-draft-01/frozen-call-package.json"
            self.assertTrue(bundle_path.is_file())
            self.assertEqual(bundle["request_status"], "frozen-for-invocation")
            self.assertIn("content", bundle["approved_system_prompt"])
            self.assertIn("content", bundle["accepted_inputs"][0])
            completed = complete_prompt(root, files, bundle)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            first = run_script("audit_quality_contracts.py", "--root", root, "--stage", "q1")
            first_checks = {item["name"]: item for item in json.loads(first.stdout)["checks"]}
            self.assertTrue(first_checks["writer prompt receipt valid"]["passed"])
            files["output"].write_text("tampered", encoding="utf-8")
            second = run_script("audit_quality_contracts.py", "--root", root, "--stage", "q1")
            second_checks = {item["name"]: item for item in json.loads(second.stdout)["checks"]}
            self.assertFalse(second_checks["writer prompt receipt valid"]["passed"])

    def test_prompt_freeze_rejects_unregistered_agent_status_hash_and_existing_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            files = prepare_prompt_inputs(root)
            roster = root / "02-captain/collaboration/agent-roster.json"
            original_roster = roster.read_text(encoding="utf-8")
            write_json(roster, {"schema_version": 1, "agents": []})
            unregistered = run_script(
                "record_prompt_run.py", "freeze", "--root", root, "--run-id", "reject-agent",
                "--section", "q1", "--writer-agent-id", "writer-a", "--request-file", files["request"],
                "--accepted-input-manifest", files["manifest"], "--output-file", files["output"],
            )
            self.assertNotEqual(unregistered.returncode, 0)
            roster.write_text(original_roster, encoding="utf-8")

            request_payload = json.loads(files["request"].read_text(encoding="utf-8"))
            request_payload["request_status"] = "draft"
            write_json(files["request"], request_payload)
            bad_status = run_script(
                "record_prompt_run.py", "freeze", "--root", root, "--run-id", "reject-status",
                "--section", "q1", "--writer-agent-id", "writer-a", "--request-file", files["request"],
                "--accepted-input-manifest", files["manifest"], "--output-file", files["output"],
            )
            self.assertNotEqual(bad_status.returncode, 0)
            request_payload["request_status"] = "frozen-for-invocation"
            write_json(files["request"], request_payload)

            manifest_payload = json.loads(files["manifest"].read_text(encoding="utf-8"))
            original_input_hash = manifest_payload["accepted_inputs"][0]["sha256"]
            manifest_payload["accepted_inputs"][0]["sha256"] = "0" * 64
            write_json(files["manifest"], manifest_payload)
            bad_hash = run_script(
                "record_prompt_run.py", "freeze", "--root", root, "--run-id", "reject-hash",
                "--section", "q1", "--writer-agent-id", "writer-a", "--request-file", files["request"],
                "--accepted-input-manifest", files["manifest"], "--output-file", files["output"],
            )
            self.assertNotEqual(bad_hash.returncode, 0)
            manifest_payload["accepted_inputs"][0]["sha256"] = original_input_hash
            write_json(files["manifest"], manifest_payload)

            files["output"].parent.mkdir(parents=True, exist_ok=True)
            files["output"].write_text("pre-existing draft", encoding="utf-8")
            existing = run_script(
                "record_prompt_run.py", "freeze", "--root", root, "--run-id", "reject-existing",
                "--section", "q1", "--writer-agent-id", "writer-a", "--request-file", files["request"],
                "--accepted-input-manifest", files["manifest"], "--output-file", files["output"],
            )
            self.assertNotEqual(existing.returncode, 0)

    def test_prompt_complete_rejects_input_set_mismatch_and_output_predating_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            files = prepare_prompt_inputs(root)
            bundle = freeze_prompt(root, files, run_id="mismatch-run")
            mismatch = complete_prompt(root, files, bundle, run_id="mismatch-run", accepted_inputs=[])
            self.assertNotEqual(mismatch.returncode, 0)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            files = prepare_prompt_inputs(root)
            bundle = freeze_prompt(root, files, run_id="early-output-run")
            time.sleep(0.02)
            files["output"].parent.mkdir(parents=True, exist_ok=True)
            files["output"].write_text("draft", encoding="utf-8")
            bundle_file = root / "05-writer/call-packages/early-output-run/frozen-call-package.json"
            early_ns = bundle_file.stat().st_mtime_ns - 1_000_000_000
            os.utime(files["output"], ns=(early_ns, early_ns))
            invocation = root / "05-writer/call-packages/early-output-run/invocation-record.json"
            write_json(
                invocation,
                {
                    "schema_version": 1,
                    "invocation_id": "invoke-early-output-run",
                    "status": "completed",
                    "bundle_hash": bundle["bundle_hash"],
                    "bundle_nonce": bundle["nonce"],
                    "writer_agent_id": "writer-a",
                    "section": "q1",
                    "accepted_inputs": [{"path": item["path"], "sha256": item["sha256"]} for item in bundle["accepted_inputs"]],
                    "draft_output": {"path": files["output"].relative_to(root).as_posix(), "sha256": sha256(files["output"])},
                    "started_at": bundle["created_at"],
                    "completed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                },
            )
            early = run_script(
                "record_prompt_run.py", "complete", "--root", root, "--run-id", "early-output-run",
                "--writer-agent-id", "writer-a", "--output-file", files["output"],
                "--invocation-record", invocation,
            )
            self.assertNotEqual(early.returncode, 0)

    def test_prompt_gate_rejects_wrong_writer_illegal_path_and_bundle_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            files = prepare_prompt_inputs(root)
            illegal = run_script(
                "record_prompt_run.py", "freeze", "--root", root, "--run-id", "illegal-path",
                "--section", "q1", "--writer-agent-id", "writer-a", "--request-file", files["request"],
                "--accepted-input-manifest", files["manifest"],
                "--output-file", root / "05-writer/section-drafts/not-q1.tex",
            )
            self.assertNotEqual(illegal.returncode, 0)

            bundle = freeze_prompt(root, files, run_id="identity-run")
            wrong_writer = run_script(
                "record_prompt_run.py", "complete", "--root", root, "--run-id", "identity-run",
                "--writer-agent-id", "reviewer-a", "--output-file", files["output"],
                "--invocation-record", root / "05-writer/call-packages/identity-run/invocation-record.json",
            )
            self.assertNotEqual(wrong_writer.returncode, 0)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            files = prepare_prompt_inputs(root)
            freeze_prompt(root, files, run_id="tamper-run")
            bundle_path = root / "05-writer/call-packages/tamper-run/frozen-call-package.json"
            tampered = json.loads(bundle_path.read_text(encoding="utf-8"))
            tampered["nonce"] = "fedcba9876543210fedcba9876543210"
            write_json(bundle_path, tampered)
            rejected = run_script(
                "record_prompt_run.py", "complete", "--root", root, "--run-id", "tamper-run",
                "--writer-agent-id", "writer-a", "--output-file", files["output"],
                "--invocation-record", root / "05-writer/call-packages/tamper-run/invocation-record.json",
            )
            self.assertNotEqual(rejected.returncode, 0)

    def test_prompt_pending_weak_request_and_incomplete_contract_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            files = prepare_prompt_inputs(root, approve=False)
            pending = run_script(
                "record_prompt_run.py", "freeze", "--root", root, "--run-id", "pending-run",
                "--section", "q1", "--writer-agent-id", "writer-a",
                "--request-file", files["request"], "--accepted-input-manifest", files["manifest"],
                "--output-file", root / "05-writer/section-drafts/q1/pending-run.tex",
            )
            self.assertNotEqual(pending.returncode, 0)
            self.assertIn("not approved", pending.stderr)

            approve_prompt_provenance(root)
            canonical_request = json.loads(files["request"].read_text(encoding="utf-8"))
            weak = dict(canonical_request)
            weak["request_text"] = "weakened alternate request"
            weak["request_hash"] = canonical_hash(weak, omit=("request_hash",))
            write_json(files["request"], weak)
            weak_result = run_script(
                "record_prompt_run.py", "freeze", "--root", root, "--run-id", "weak-run",
                "--section", "q1", "--writer-agent-id", "writer-a",
                "--request-file", files["request"], "--accepted-input-manifest", files["manifest"],
                "--output-file", root / "05-writer/section-drafts/q1/weak-run.tex",
            )
            self.assertNotEqual(weak_result.returncode, 0)
            self.assertIn("exact compiled canonical Markdown", weak_result.stderr)
            write_json(files["request"], canonical_request)

            manifest = json.loads(files["manifest"].read_text(encoding="utf-8"))
            manifest["accepted_inputs"].pop()
            write_json(files["manifest"], manifest)
            incomplete = run_script(
                "record_prompt_run.py", "freeze", "--root", root, "--run-id", "incomplete-run",
                "--section", "q1", "--writer-agent-id", "writer-a",
                "--request-file", files["request"], "--accepted-input-manifest", files["manifest"],
                "--output-file", root / "05-writer/section-drafts/q1/incomplete-run.tex",
            )
            self.assertNotEqual(incomplete.returncode, 0)
            self.assertIn("exact registered section contract", incomplete.stderr)

    def test_prompt_provenance_conflict_and_same_agent_approval_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            register_agents(root)
            reviewed = run_script(
                "record_prompt_run.py", "review-provenance", "--root", root,
                "--review-id", "review-01", "--reviewer-agent-id", "reviewer-a",
            )
            self.assertEqual(reviewed.returncode, 0, reviewed.stderr)
            roster_path = root / "02-captain/collaboration/agent-roster.json"
            roster = json.loads(roster_path.read_text(encoding="utf-8"))
            next(item for item in roster["agents"] if item["agent_id"] == "reviewer-a")["roles"].append("captain")
            write_json(roster_path, roster)
            same_agent = run_script(
                "record_prompt_run.py", "approve-provenance", "--root", root,
                "--approval-id", "approval-bad", "--captain-agent-id", "reviewer-a",
            )
            self.assertNotEqual(same_agent.returncode, 0)
            approved = run_script(
                "record_prompt_run.py", "approve-provenance", "--root", root,
                "--approval-id", "approval-01", "--captain-agent-id", "captain-a",
            )
            self.assertEqual(approved.returncode, 0, approved.stderr)
            manifest_path = root / "05-writer/prompts/prompt-adaptation-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["approval_status"] = "pending"
            manifest["state_hash"] = canonical_hash(manifest, omit=("state_hash",))
            write_json(manifest_path, manifest)
            conflicted = run_script(
                "record_prompt_run.py", "compile-request", "--root", root, "--section", "q1"
            )
            self.assertEqual(conflicted.returncode, 0)
            files = prepare_prompt_inputs(root, approve=False)
            rejected = run_script(
                "record_prompt_run.py", "freeze", "--root", root, "--run-id", "conflict-run",
                "--section", "q1", "--writer-agent-id", "writer-a",
                "--request-file", files["request"], "--accepted-input-manifest", files["manifest"],
                "--output-file", root / "05-writer/section-drafts/q1/conflict-run.tex",
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("Pending prompt provenance cannot contain", rejected.stderr)

    def test_writer_supersession_preserves_actual01_and_binds_actual02(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            files = prepare_prompt_inputs(root)
            first = freeze_prompt(root, files, run_id="actual-01")
            self.assertEqual(complete_prompt(root, files, first, run_id="actual-01", output_text="first immutable draft").returncode, 0)
            first_output = root / "05-writer/section-drafts/q1/actual-01.tex"
            first_receipt = root / "05-writer/prompt-runs/actual-01.json"
            frozen_hashes = (sha256(first_output), sha256(first_receipt))
            second = freeze_prompt(root, files, run_id="actual-02", supersedes_run_id="actual-01")
            self.assertEqual(second["supersedes"]["run_id"], "actual-01")
            self.assertEqual(complete_prompt(root, files, second, run_id="actual-02", output_text="second immutable draft").returncode, 0)
            second_output = root / "05-writer/section-drafts/q1/actual-02.tex"
            second_receipt = json.loads((root / "05-writer/prompt-runs/actual-02.json").read_text(encoding="utf-8"))
            self.assertEqual((sha256(first_output), sha256(first_receipt)), frozen_hashes)
            self.assertNotEqual(first_output, second_output)
            self.assertEqual(second_receipt["supersedes"]["preserved_output"]["sha256"], frozen_hashes[0])

    def test_section_page_budget_rejects_rendered_overflow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            files = prepare_prompt_inputs(root, section="problem-analysis")
            bundle = freeze_prompt(root, files, section="problem-analysis", run_id="problem-analysis-01")
            overflow = complete_prompt(
                root,
                files,
                bundle,
                section="problem-analysis",
                run_id="problem-analysis-01",
                page_count=2,
            )
            self.assertNotEqual(overflow.returncode, 0)
            self.assertIn("exceeds its 1-page budget", overflow.stderr)

    def test_section_span_allows_two_physical_pages_at_one_point_five_and_rejects_one_point_five_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            files = prepare_prompt_inputs(root, section="assumptions-architecture")
            accepted_bundle = freeze_prompt(
                root,
                files,
                section="assumptions-architecture",
                run_id="architecture-span-150",
            )
            accepted = complete_prompt(
                root,
                files,
                accepted_bundle,
                section="assumptions-architecture",
                run_id="architecture-span-150",
                page_count=2,
                effective_pages=1.5,
            )
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            page_evidence = json.loads(
                (root / "05-writer/call-packages/architecture-span-150/page-count-evidence.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(page_evidence["rendered_pages"], 2)
            self.assertEqual(page_evidence["section_span"]["effective_pages"], 1.5)
            rejected_bundle = freeze_prompt(
                root,
                files,
                section="assumptions-architecture",
                run_id="architecture-span-151",
            )
            rejected = complete_prompt(
                root,
                files,
                rejected_bundle,
                section="assumptions-architecture",
                run_id="architecture-span-151",
                page_count=2,
                effective_pages=1.51,
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("1.51 effective pages", rejected.stderr)

    def test_render_evidence_rejects_ten_point_and_accepts_registered_twelve_point(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            initialized = run_script(
                "init_workspace.py", "--root", root, "--questions", "1",
                "--minimum-body-font-pt", "12",
                "--minimum-table-font-pt", "12",
                "--minimum-caption-font-pt", "12",
            )
            self.assertEqual(initialized.returncode, 0, initialized.stderr)
            profile = json.loads((root / "00-admin/quality-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(profile["paper"]["minimum_body_font_pt"], 12.0)
            files = prepare_prompt_inputs(root)
            ten_point_bundle = freeze_prompt(root, files, run_id="font-10pt")
            self.assertEqual(
                ten_point_bundle["section_contract"]["page_budget"]["typography"]["minimum_body_font_pt"],
                12.0,
            )
            rejected = complete_prompt(
                root,
                files,
                ten_point_bundle,
                run_id="font-10pt",
                body_font_pt=10.0,
                table_font_pt=10.0,
                caption_font_pt=10.0,
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("below the registered minimum", rejected.stderr)
            twelve_point_bundle = freeze_prompt(root, files, run_id="font-12pt")
            accepted = complete_prompt(
                root,
                files,
                twelve_point_bundle,
                run_id="font-12pt",
                body_font_pt=12.0,
                table_font_pt=12.0,
                caption_font_pt=12.0,
            )
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            page_evidence = json.loads(
                (root / "05-writer/call-packages/font-12pt/page-count-evidence.json").read_text(encoding="utf-8")
            )
            self.assertEqual(page_evidence["schema_version"], 2)
            self.assertEqual(page_evidence["document_class"], {"name": "mcmthesis", "options": []})
            self.assertTrue(page_evidence["compiled_source"]["sha256"])
            self.assertTrue(page_evidence["font_settings_audit"]["sha256"])

    def test_font_warning_requires_exact_cff_allowlist_and_rejects_any_extra_warning(self) -> None:
        warning = "Syntax Warning: Mismatch between font type and embedded font file"
        rows = [
            "ABCDEE+TeXGyreTermes-Regular CID Type 0C (OT) Identity-H yes yes yes 10 0",
            "FGHIJJ+TeXGyreTermes-Bold CID Type 0C (OT) Identity-H yes yes yes 11 0",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            files = prepare_prompt_inputs(root)
            accepted_bundle = freeze_prompt(root, files, run_id="font-warning-exact")
            accepted = complete_prompt(
                root,
                files,
                accepted_bundle,
                run_id="font-warning-exact",
                font_warning_lines=[warning, warning],
                font_rows=rows,
            )
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            rejected_bundle = freeze_prompt(root, files, run_id="font-warning-extra")
            rejected = complete_prompt(
                root,
                files,
                rejected_bundle,
                run_id="font-warning-extra",
                font_warning_lines=[warning, "Syntax Warning: unrelated extra diagnostic"],
                font_rows=rows,
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("unregistered warning", rejected.stderr)

    def test_final_page_target_is_machine_checked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            metrics = {
                "counted_pages": 13,
                "source_metrics": {"numbered_figures": 3, "numbered_tables": 5},
                "embedded_fonts": [],
            }
            (root / "00-admin/final-paper-metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
            result = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-4")
            report = json.loads(result.stdout)
            checks = {item["name"]: item for item in report["checks"]}
            self.assertFalse(checks["final counted pages within target"]["passed"])
            self.assertIn("target=20--25", checks["final counted pages within target"]["detail"])

    def test_letter_question_has_zero_local_figure_minimum_without_lowering_total(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            result = run_script(
                "init_workspace.py",
                "--root", root,
                "--questions", "5",
                "--english",
                "--letter-question", "q5",
                "--min-numbered-figures", "15",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            profile = json.loads((root / "00-admin/quality-profile.json").read_text(encoding="utf-8"))
            self.assertEqual(profile["visuals"]["minimum_numbered_figures"], 15)
            self.assertEqual(profile["visuals"]["per_question_minimum"], {"q1": 2, "q2": 2, "q3": 2, "q4": 2, "q5": 0})
            self.assertIn("letter-only", profile["visuals"]["zero_figure_exemptions"]["q5"].lower())
            audit = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-0")
            checks = {item["name"]: item for item in json.loads(audit.stdout)["checks"]}
            self.assertTrue(checks["per-question visual minimum registered"]["passed"])

            too_low = Path(tmp) / "too-low"
            refused = run_script(
                "init_workspace.py", "--root", too_low, "--questions", "5", "--letter-question", "q5",
                "--min-numbered-figures", "7",
            )
            self.assertNotEqual(refused.returncode, 0)

    def test_later_stage_inherits_phase0_visual_schema_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            result = run_script(
                "init_workspace.py", "--root", root, "--questions", "5",
                "--letter-question", "q5", "--min-numbered-figures", "15",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            profile_path = root / "00-admin/quality-profile.json"
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
            visuals = profile["visuals"]
            visuals["question_figure_minimums"] = visuals.pop("per_question_minimum")
            visuals["q5_letter_visual_exception"] = visuals.pop("zero_figure_exemptions")
            write_json(profile_path, profile)
            for stage in ("phase-0", "phase-1", "q5"):
                audit = run_script("audit_quality_contracts.py", "--root", root, "--stage", stage)
                self.assertEqual(audit.returncode, 2, stage)
                checks = {item["name"]: item for item in json.loads(audit.stdout)["checks"]}
                self.assertFalse(checks["visual quality-profile schema canonical"]["passed"], stage)
                self.assertFalse(checks["per-question visual minimum registered"]["passed"], stage)

    def test_translation_receipts_and_fidelity_success_are_phase4_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1", "--english").returncode, 0)
            profile_path = root / "00-admin/quality-profile.json"
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
            profile["writer"]["required_sections"] = ["q1"]
            profile["translation"]["required_sections"] = ["q1"]
            write_json(profile_path, profile)
            files = prepare_prompt_inputs(root)
            source_text = (
                "\\section{问题一}\n"
                "质量为 10 kg，距离为 20 km。\\label{sec:q1}\n"
                "见式 \\eqref{eq:mass}，引用 \\cite{sourceA,sourceB}。\n"
                "\\begin{equation}\n"
                "m = 10\\label{eq:mass}\n"
                "\\end{equation}\n"
            )
            bundle = freeze_prompt(root, files)
            completed_writer = complete_prompt(root, files, bundle, output_text=source_text)
            self.assertEqual(completed_writer.returncode, 0, completed_writer.stderr)
            translated_text = (
                "\\section{Question One}\n"
                "The mass is 10 kg and the distance is 20 km.\\label{sec:q1}\n"
                "See \\eqref{eq:mass} and \\cite{sourceA,sourceB}.\n"
                "\\begin{equation}\n"
                "m = 10\\label{eq:mass}\n"
                "\\end{equation}\n"
            )
            completed_translation = complete_translation(root, translated_text)
            self.assertEqual(completed_translation.returncode, 0, completed_translation.stderr)
            verified = run_script("verify_translation_fidelity.py", "--root", root, "--write-report")
            self.assertEqual(verified.returncode, 0, verified.stderr)
            report = json.loads(verified.stdout)
            self.assertTrue(report["passed"])
            self.assertTrue(report["sections"]["q1"]["checks"]["formula_structure_ordered"]["passed"])
            phase4 = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-4")
            checks = {item["name"]: item for item in json.loads(phase4.stdout)["checks"]}
            self.assertTrue(checks["translation receipt set complete"]["passed"])
            self.assertTrue(checks["translation machine fidelity passed"]["passed"])
            self.assertTrue(checks["translation fidelity report current"]["passed"])

    def test_translation_fidelity_rejects_number_unit_command_label_citation_and_formula_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1", "--english").returncode, 0)
            profile_path = root / "00-admin/quality-profile.json"
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
            profile["translation"]["required_sections"] = ["q1"]
            write_json(profile_path, profile)
            files = prepare_prompt_inputs(root)
            source_text = (
                "\\section{问题一}\n质量为 10 kg。\\label{sec:q1}\n"
                "见 \\eqref{eq:mass} 与 \\cite{sourceA}。\n"
                "\\begin{equation}m=10\\label{eq:mass}\\end{equation}\n"
            )
            bundle = freeze_prompt(root, files)
            self.assertEqual(complete_prompt(root, files, bundle, output_text=source_text).returncode, 0)
            drifted = (
                "\\subsection{Question One}\nThe mass is 11 lb.\\label{sec:changed}\n"
                "See \\eqref{eq:changed} and \\cite{sourceB}.\n"
                "\\begin{equation}m=11\\label{eq:changed}\\end{equation}\n"
            )
            self.assertEqual(complete_translation(root, drifted).returncode, 0)
            verified = run_script("verify_translation_fidelity.py", "--root", root)
            self.assertEqual(verified.returncode, 2)
            checks = json.loads(verified.stdout)["sections"]["q1"]["checks"]
            for name in ("numbers_and_significant_digits_ordered", "units_ordered", "latex_commands_ordered", "labels_ordered", "references_ordered", "citation_keys_ordered", "formula_structure_ordered"):
                self.assertFalse(checks[name]["passed"], name)

    def test_translation_contract_rejects_chinese_order_precision_path_glossary_and_environment_drift(self) -> None:
        source = (
            "\\section{方法}\n"
            "质量依次为 1.00 kg 与 2 kg。\n"
            "\\includegraphics{figures/a.pdf}\n"
            "\\begin{equation}x=1.00\\label{eq:x}\\end{equation}\n"
        )
        translated = (
            "\\section{Method}\n"
            "The mass values are 1.00 kg and 2 kg, respectively.\n"
            "\\includegraphics{figures/a.pdf}\n"
            "\\begin{equation}x=1.00\\label{eq:x}\\end{equation}\n"
        )
        glossary = "chinese,english\n方法,Method\n质量,mass\n"
        self.assertTrue(section_fidelity(source, translated, glossary)["passed"])

        variants = {
            "residual_chinese": translated + "残留中文。\n",
            "numbers_and_significant_digits_ordered": translated.replace(
                "1.00 kg and 2 kg", "2 kg and 1.00 kg"
            ),
            "significant_digits": translated.replace("1.00 kg", "1.0 kg", 1),
            "file_paths_ordered": translated.replace("figures/a.pdf", "figures/b.pdf"),
            "glossary": translated.replace("The mass values", "The weight values"),
            "latex_environments_ordered": translated.replace(
                "\\begin{equation}", "\\begin{align}"
            ).replace("\\end{equation}", "\\end{align}"),
        }
        expected_checks = {
            "residual_chinese": "residual_chinese",
            "numbers_and_significant_digits_ordered": "numbers_and_significant_digits_ordered",
            "significant_digits": "numbers_and_significant_digits_ordered",
            "file_paths_ordered": "file_paths_ordered",
            "glossary": "glossary",
            "latex_environments_ordered": "latex_environments_ordered",
        }
        for case, variant in variants.items():
            with self.subTest(case=case):
                result = section_fidelity(source, variant, glossary)
                self.assertFalse(result["passed"])
                self.assertFalse(result["checks"][expected_checks[case]]["passed"])

    def test_translation_freeze_rejects_non_independent_translator(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1", "--english").returncode, 0)
            files = prepare_prompt_inputs(root)
            roster_path = root / "02-captain/collaboration/agent-roster.json"
            roster = json.loads(roster_path.read_text(encoding="utf-8"))
            for agent in roster["agents"]:
                if agent["agent_id"] == "writer-a":
                    agent["roles"].append("translator")
            write_json(roster_path, roster)
            bundle = freeze_prompt(root, files)
            self.assertEqual(complete_prompt(root, files, bundle).returncode, 0)
            glossary = root / "06-translator/glossary/bilingual-glossary.csv"
            glossary.parent.mkdir(parents=True, exist_ok=True)
            glossary.write_text("chinese,english\n质量,mass\n", encoding="utf-8")
            rejected = run_script(
                "record_translation_run.py", "freeze", "--root", root, "--section", "q1",
                "--translator-agent-id", "writer-a", "--source-file", files["output"],
                "--output-file", root / "06-translator/section-drafts/q1.tex",
                "--glossary", glossary,
                "--writer-prompt-receipt", root / "05-writer/prompt-runs/q1-draft-01.json",
            )
            self.assertNotEqual(rejected.returncode, 0)

    def test_collaboration_events_hash_artifacts_and_reject_self_review(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            register_agents(root)
            source = root / "input.md"
            output = root / "output.md"
            source.write_text("input", encoding="utf-8")
            output.write_text("output", encoding="utf-8")
            recorded = run_script(
                "record_collaboration_event.py", "run",
                "--root", root,
                "--run-id", "modeler-q1",
                "--agent-id", "agent-modeler",
                "--role", "modeler",
                "--task", "build q1 contract",
                "--started-at", (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
                "--input", source,
                "--output", output,
            )
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
            row = json.loads((root / "02-captain/collaboration/agent-runs.jsonl").read_text(encoding="utf-8"))
            self.assertEqual(len(row["inputs"][0]["sha256"]), 64)
            duplicate = run_script(
                "record_collaboration_event.py", "run",
                "--root", root,
                "--run-id", "modeler-q1",
                "--agent-id", "agent-modeler",
                "--role", "modeler",
                "--task", "duplicate",
                "--started-at", (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
                "--output", output,
            )
            self.assertNotEqual(duplicate.returncode, 0)
            self_review = run_script(
                "record_collaboration_event.py", "review",
                "--root", root,
                "--round-id", "q1-r1",
                "--scope", "q1",
                "--author", "same-agent",
                "--reviewer", "same-agent",
                "--artifact-snapshot", output,
                "--review-file", output,
                "--response-file", output,
                "--verification-file", output,
                "--verdict", "pass",
                "--open-blockers", "0",
                "--open-majors", "0",
            )
            self.assertNotEqual(self_review.returncode, 0)

    def test_collaboration_rejects_future_time_and_applies_append_only_run_correction(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            register_agents(root)
            source = root / "input.md"
            bad_output = root / "bad-output.md"
            replacement_output = root / "replacement-output.md"
            source.write_text("input", encoding="utf-8")
            bad_output.write_text("bad", encoding="utf-8")
            replacement_output.write_text("replacement", encoding="utf-8")
            future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
            rejected = run_script(
                "record_collaboration_event.py", "run", "--root", root,
                "--run-id", "future-run", "--agent-id", "writer-a", "--role", "writer",
                "--task", "future timestamp", "--started-at", future, "--output", bad_output,
            )
            self.assertNotEqual(rejected.returncode, 0)

            started = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
            completed = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
            for run_id, output in (("bad-run", bad_output), ("replacement-run", replacement_output)):
                recorded = run_script(
                    "record_collaboration_event.py", "run", "--root", root,
                    "--run-id", run_id, "--agent-id", "writer-a", "--role", "writer",
                    "--task", run_id, "--started-at", started, "--completed-at", completed,
                    "--input", source, "--output", output,
                )
                self.assertEqual(recorded.returncode, 0, recorded.stderr)
            before = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-1")
            before_check = {item["name"]: item for item in json.loads(before.stdout)["checks"]}["hashed agent runs recorded"]
            self.assertIn("active_valid_runs=2", before_check["detail"])
            corrected = run_script(
                "record_collaboration_event.py", "correct-run", "--root", root,
                "--bad-run-id", "bad-run", "--replacement-run-id", "replacement-run",
                "--reason", "The original evidence timestamp was recorded incorrectly.",
            )
            self.assertEqual(corrected.returncode, 0, corrected.stderr)
            after = run_script("audit_quality_contracts.py", "--root", root, "--stage", "phase-1")
            after_check = {item["name"]: item for item in json.loads(after.stdout)["checks"]}["hashed agent runs recorded"]
            self.assertIn("active_valid_runs=1", after_check["detail"])
            correction_log = root / "02-captain/collaboration/evidence-corrections.jsonl"
            self.assertIn("replacement-run", correction_log.read_text(encoding="utf-8"))
            duplicate = run_script(
                "record_collaboration_event.py", "correct-run", "--root", root,
                "--bad-run-id", "bad-run", "--replacement-run-id", "replacement-run",
                "--reason", "duplicate",
            )
            self.assertNotEqual(duplicate.returncode, 0)


if __name__ == "__main__":
    unittest.main()
