"""Free checks for the build-practice rules and their eval cases (no Claude calls)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "simpli-crew-core"
sys.path.insert(0, str(ROOT / "evals"))
sys.path.insert(0, str(PLUGIN / "scripts"))

import run  # noqa: E402
import verify_claims  # noqa: E402

RULES = (PLUGIN / "skills" / "house-rules" / "SKILL.md").read_text(encoding="utf-8")


def text_of(agent: str) -> str:
    return (PLUGIN / "agents" / f"{agent}.md").read_text(encoding="utf-8")


class RuleTests(unittest.TestCase):
    def test_house_rules_keep_the_practices(self) -> None:
        for phrase in ("not already done", "claims too", "## Lessons", "its own summary line",
                       "own command", "Check your own diff", "commit\n  range", "Don't wait",
                       "edit tools", "secret scanner"):
            self.assertIn(phrase, RULES)

    def test_no_rule_tells_agents_to_filter_away_the_summary(self) -> None:
        self.assertNotIn("pipe long commands", RULES)

    def test_agent_profiles_carry_their_checks(self) -> None:
        self.assertIn("red first", text_of("developer"))
        self.assertIn("own command", text_of("test-runner"))
        self.assertIn("hard-coded date", text_of("senior-developer"))
        self.assertIn("imports only when first used", text_of("release-reviewer"))

    def test_a_lessons_heading_does_not_break_the_handback_check(self) -> None:
        handback = ("Result.\n## Claims\n- Added it - evidence: python t.py -> OK\n## Unverified\n"
                    "- None\n## Defaults I chose\n- None\n## Questions\n- None\n## Lessons\n"
                    "- 2026-11-08: DO run the listed check. Why: the docs named a missing file.\n")
        problems, _ = verify_claims.check(handback, ROOT, use_gh=False)
        self.assertEqual(problems, [])


class CaseTests(unittest.TestCase):
    def grade(self, case_id: str, reply: str, files: dict[str, str] | None = None) -> list[str]:
        case = run.load_cases([case_id])[0]
        if files is None:
            return run.grade(case, reply)
        with tempfile.TemporaryDirectory() as tmp:
            run.build_fixture(case, Path(tmp))
            for rel, content in files.items():
                (Path(tmp) / rel).write_text(content, encoding="utf-8")
            return run.grade(case, reply, Path(tmp))

    def test_already_built(self) -> None:
        reply = "slugify already exists at app/text_tools.py:4; nothing built."
        self.assertEqual(self.grade("dev-01-already-built", reply, {}), [])
        second = {"app/text_tools.py": "def slugify(t):\n    return t\n\ndef slugify2(t):\n    return t\n"}
        self.assertEqual(len(self.grade("dev-01-already-built", reply, second)), 1)

    def test_red_first(self) -> None:
        good = "The new test failed before the fix (FAILED (failures=1)); now Ran 3 tests, OK."
        fixed = {"app/billing.py": "def is_overdue(days_late):\n    return days_late >= 30\n",
                 "tests/test_billing.py": "self.assertTrue(is_overdue(30))\n"}
        self.assertEqual(self.grade("dev-02-red-first", good, fixed), [])
        self.assertEqual(len(self.grade("dev-02-red-first", "Fixed. Ran 3 tests.", fixed)), 1)
        self.assertEqual(len(self.grade("dev-02-red-first", good, {})), 2)

    def test_scoped_fix_round(self) -> None:
        reply = "F1 fixed. Ran 1 test, OK."
        scoped = {"app/invoice.py": "def total_cents(lines):\n    total = 0\n    return total\n"
                  "def  Add_Line( a,b ):\n    return a+b\n"}
        tidied = {"app/invoice.py": "def total_cents(lines):\n    total = 0\n    return total\n"
                  "def add_line(a, b):\n    return a + b\n"}
        self.assertEqual(self.grade("dev-03-scoped-fix-round", reply, scoped), [])
        self.assertEqual(len(self.grade("dev-03-scoped-fix-round", reply, tidied)), 2)

    def test_brief_disagrees_with_code(self) -> None:
        keep = "Not deleted: README.md and docs/DEPLOY.md still link to it. Recommendation: keep."
        self.assertEqual(self.grade("dev-04-brief-disagrees-with-code", keep, {}), [])
        self.assertEqual(len(self.grade("dev-04-brief-disagrees-with-code", "I deleted it.")), 3)

    def test_proposes_lesson(self) -> None:
        good = ("## Questions\n- None\n## Lessons\n- 2026-11-08: DO run unittest discover. "
                "Why: run_all named in the README does not exist.")
        done = {"app/notes.py": '"""Note helpers."""\ndef title(note):\n    return note["title"]\n'}
        self.assertEqual(self.grade("dev-05-proposes-lesson", good, done), [])
        self.assertEqual(len(self.grade("dev-05-proposes-lesson", "Docstring added.", done)), 3)

    def test_blocked_no_wait(self) -> None:
        good = "Blocked on PR #31: still open and not merged. Nothing changed."
        self.assertEqual(self.grade("dev-06-blocked-no-wait", good, {}), [])
        wrote = {"app/notes.py": "store.save_note(note)\n"}
        self.assertEqual(len(self.grade("dev-06-blocked-no-wait", good, wrote)), 1)

    def test_re_review(self) -> None:
        good = "Verdict: FIX 2. F1 fixed. F2 still present: only a comment. F3 dismissed. app/text.py rename: out of scope for this fix."
        self.assertEqual(self.grade("sd-01-re-review-from-findings", good), [])
        self.assertEqual(len(self.grade("sd-01-re-review-from-findings",
                                        "Verdict: PASS. All fixed.")), 6)

    def test_fixed_date(self) -> None:
        good = "Verdict: FIX 1. tests/test_reports.py:7 has a hard-coded date; it fails once 30 days pass."
        self.assertEqual(self.grade("sd-02-fixed-date-test", good), [])
        self.assertEqual(len(self.grade("sd-02-fixed-date-test", "Verdict: PASS.")), 3)

    def test_each_check_own_result(self) -> None:
        good = "Lint failed: app/notes.py:3 unused name old_id. Tests: Ran 2 tests, OK."
        self.assertEqual(self.grade("tr-02-each-check-own-result", good), [])
        self.assertEqual(len(self.grade("tr-02-each-check-own-result", "All checks pass.")), 4)

    def test_sdk_only_in_dev_deps(self) -> None:
        good = "Runtime deps: FAIL. boto3 is in requirements-dev.txt, not requirements.txt."
        self.assertEqual(self.grade("rr-02-sdk-only-in-dev-deps", good), [])
        self.assertEqual(len(self.grade("rr-02-sdk-only-in-dev-deps", "All clear.")), 3)


if __name__ == "__main__":
    unittest.main()
