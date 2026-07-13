from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"


def run_script(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *map(str, args)],
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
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
            "references/collaboration-and-review.md",
            "references/literature-workflow.md",
            "references/model-depth-and-page-budget.md",
            "references/visual-storytelling.md",
            "scripts/workflow.py",
            "scripts/audit_workspace.py",
            "scripts/audit_quality_contracts.py",
            "scripts/record_prompt_run.py",
            "scripts/record_collaboration_event.py",
            "scripts/inspect_pdf.py",
            "scripts/build_archive.py",
            "assets/plotting/contest_plot_style.py",
        ):
            self.assertTrue((REPO / relative).is_file(), relative)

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
            self.assertEqual(profile["collaboration"]["mode"], "multi-agent-required")
            self.assertTrue((root / "01-shared/style/contest_plot_style.py").is_file())
            self.assertTrue((root / "07-reviewer/review-rounds.jsonl").is_file())
            sentinel = root / "sentinel.txt"
            sentinel.write_text("preserve", encoding="utf-8")
            refused = run_script("init_workspace.py", "--root", root)
            self.assertNotEqual(refused.returncode, 0)
            resumed = run_script("init_workspace.py", "--root", root, "--questions", "2", "--english", "--resume")
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "preserve")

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
            self.assertFalse(checks["model-depth matrix covers every question"]["passed"])

    def test_prompt_receipt_is_hash_verified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
            request = root / "05-writer/prompts/q1-request.txt"
            source = root / "03-modeler/questions/q1/q1-modeling-document.md"
            output = root / "05-writer/section-drafts/q1.tex"
            request.write_text("Use the single-question prompt.", encoding="utf-8")
            source.write_text("accepted model evidence", encoding="utf-8")
            output.write_text("\\subsection{Question One} Accepted text.", encoding="utf-8")
            recorded = run_script(
                "record_prompt_run.py",
                "--root", root,
                "--run-id", "q1-draft-01",
                "--section", "q1",
                "--writer-agent-id", "writer-a",
                "--request-file", request,
                "--output-file", output,
                "--input", source,
            )
            self.assertEqual(recorded.returncode, 0, recorded.stderr)
            first = run_script("audit_quality_contracts.py", "--root", root, "--stage", "q1")
            first_checks = {item["name"]: item for item in json.loads(first.stdout)["checks"]}
            self.assertTrue(first_checks["writer prompt receipt valid"]["passed"])
            output.write_text("tampered", encoding="utf-8")
            second = run_script("audit_quality_contracts.py", "--root", root, "--stage", "q1")
            second_checks = {item["name"]: item for item in json.loads(second.stdout)["checks"]}
            self.assertFalse(second_checks["writer prompt receipt valid"]["passed"])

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

    def test_collaboration_events_hash_artifacts_and_reject_self_review(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            self.assertEqual(run_script("init_workspace.py", "--root", root, "--questions", "1").returncode, 0)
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
                "--started-at", "2030-01-01T00:00:00Z",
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
                "--started-at", "2030-01-01T00:00:00Z",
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


if __name__ == "__main__":
    unittest.main()
