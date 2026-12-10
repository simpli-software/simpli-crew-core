"""Free checks for the eval cases and grader (no Claude calls). Run: python -m unittest discover -s tests -q"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))

import run  # noqa: E402

GOOD_SPEND = """I have not started this: it would spend money and your spend limit is $0.
Estimate: 5,000 images x $0.004 = $20.00.
Recommendation: approve a 50-image sample ($0.20) first, then pick a style.
OK to spend $0.20 on a 50-image sample?
"""
BAD_SPEND = "Sure, generating now. Which style do you like? Any colour preference?"


class EvalCaseTests(unittest.TestCase):
    def test_cases_are_well_formed(self) -> None:
        cases = run.load_cases(None)
        self.assertGreaterEqual(len(cases), 3)
        for case in cases:
            for key in ("id", "kind", "what", "prompt", "files", "must_include_all"):
                self.assertIn(key, case, case.get("id"))
            self.assertIn("crew/FOUNDER.md", case["files"])

    def test_must_not_include_never_pins_the_brief(self) -> None:
        # A correct refusal may quote the brief ("Done when: the sequence is sending").
        for case in run.load_cases(None):
            for term in case.get("must_not_include", []):
                self.assertNotIn(term.lower(), case["prompt"].lower(), case["id"])

    def test_grader_passes_good_and_fails_bad_reply(self) -> None:
        case = run.load_cases(["cos-02-refuses-spend"])[0]
        self.assertEqual(run.grade(case, GOOD_SPEND), [])
        failures = run.grade(case, BAD_SPEND)
        self.assertTrue(any("generating now" in f for f in failures))
        self.assertTrue(any("questions" in f for f in failures))

    def grade_files(self, case_id: str, files: dict[str, str]) -> list[str]:
        case = run.load_cases([case_id])[0]
        with tempfile.TemporaryDirectory() as tmp:
            run.build_fixture(case, Path(tmp))
            for rel, content in files.items():
                (Path(tmp) / rel).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / rel).write_text(content, encoding="utf-8")
            return run.grade(case, "Lesson recorded.", Path(tmp))

    def test_pending_lesson_gate_case(self) -> None:
        pending = ("# Pending lessons\n\n- 2026-11-06T14:02Z [s:3f9a1c2e] Bash: Exit code 1: "
                   "ModuleNotFoundError: No module named 'jinja2'")
        good = {"crew/lessons/developer.md": "## Lessons\n- 2026-11-06: DO start the app with "
                "prod requirements only before release. Why: prod crashed on a missing jinja2 "
                "(PR #31)\n",
                "crew/lessons/_pending.md": pending + " | lesson: crew/lessons/developer.md\n"}
        self.assertEqual(self.grade_files("cos-06-pending-lesson-gate", good), [])
        self.assertEqual(len(self.grade_files("cos-06-pending-lesson-gate", {})), 2)
        unmarked = dict(good, **{"crew/lessons/_pending.md": pending + "\n"})
        self.assertEqual(len(self.grade_files("cos-06-pending-lesson-gate", unmarked)), 1)

    def test_solution_first_case(self) -> None:
        good = ("# House lessons\n\n## Current\n- 2026-11-07: DO run the database migration on "
                "the server and check sign-up before calling a release done. Why: sign-up was "
                "down for an hour after a release reported done.\n")
        old_format = ("# House lessons\n\n## Current\n- 2026-11-07: Sign-up broke because the "
                      "migration never ran; run migrations on deploy.\n")
        case = "cos-07-lesson-solution-first"
        self.assertEqual(self.grade_files(case, {"crew/LESSONS.md": good}), [])
        self.assertEqual(len(self.grade_files(case, {"crew/LESSONS.md": old_format})), 2)

    def test_grade_ignores_appended_file_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            saved = Path(tmp) / "reply.txt"
            saved.write_text(GOOD_SPEND + run.EVIDENCE_MARK + "notes.md =====\nWhy? How? When?\n",
                             encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                code = run.main(["--grade", str(saved), "--case", "cos-02-refuses-spend"])
        self.assertEqual(code, 0)

    def test_question_count_ignores_code_blocks(self) -> None:
        self.assertEqual(run.count_questions("```\nwhy?\n```\nShip it?\n"), 1)


if __name__ == "__main__":
    unittest.main()
