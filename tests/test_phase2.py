"""Tests for the guard and session-start hooks and the phase 2 scripts.
Run: python -m unittest discover -s tests -q"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "simpli-crew-core"
sys.path.insert(0, str(PLUGIN / "scripts"))
sys.path.insert(0, str(PLUGIN / "hooks"))

import decide  # noqa: E402
import guard  # noqa: E402
import pace  # noqa: E402
import scorecard  # noqa: E402
import session_start  # noqa: E402
import verify_claims  # noqa: E402

# Fixture secrets are built from parts so no scanner mistakes this file for a leak.
FAKE_STRIPE = "sk_" + "live_" + "x" * 24
FAKE_AWS = "AKIA" + "A" * 16


class ProjectCase(unittest.TestCase):
    founder = "- guard: on\n"

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name).resolve()
        (self.project / "crew").mkdir()
        (self.project / "crew" / "FOUNDER.md").write_text(self.founder, encoding="utf-8")
        env = mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.project)})
        env.start()
        self.addCleanup(env.stop)
        for var in ("CREW_GUARD", "CREW_SESSION_START"):
            os.environ.pop(var, None)


class GuardTests(ProjectCase):
    founder = "- guard: on\n- block: \\bstripe\\s+refunds\\s+create\n"

    def bash(self, command: str) -> str | None:
        return guard.decide({"tool_name": "Bash", "tool_input": {"command": command},
                             "cwd": str(self.project)})

    def test_blocks_push_to_main_and_force_push(self) -> None:
        self.assertIn("push to main", self.bash("git push origin main"))
        self.assertIn("push to master", self.bash("git add . && git push origin HEAD:master"))
        self.assertIn("force push", self.bash("git push --force origin feat/x"))
        self.assertIn("force push", self.bash("git push origin +feat/x"))

    def test_allows_branch_push(self) -> None:
        self.assertIsNone(self.bash("git push -u origin feat/login"))

    def test_blocks_env_printing(self) -> None:
        self.assertIn(".env", self.bash("cat .env"))
        self.assertIn(".env", self.bash("cat backend/.env.production | head"))
        self.assertIn("environment", self.bash("printenv"))
        self.assertIsNone(self.bash("cat .env.example"))
        self.assertIsNone(self.bash("python manage.py --env-file .env"))

    def test_blocks_deletes_outside_project(self) -> None:
        self.assertIn("outside", self.bash("rm -rf ../other-project"))
        self.assertIn("~", self.bash("rm -rf ~/"))
        self.assertIn("unresolved", self.bash("rm -rf $BUILD_DIR"))
        self.assertIsNotNone(self.bash("rm -rf ."))
        self.assertIn("whole project", self.bash(f"rm -rf {self.project.as_posix()}"))
        self.assertIsNone(self.bash("rm -rf build dist"))
        self.assertIsNone(self.bash("rm -f notes.txt"))

    def test_founder_block_list(self) -> None:
        self.assertIn("block list", self.bash("stripe refunds create --charge ch_1"))

    def test_blocks_secret_in_write(self) -> None:
        reason = guard.decide({"tool_name": "Write", "tool_input": {
            "file_path": "config.py", "content": f"KEY = '{FAKE_STRIPE}'"}})
        self.assertIn("Stripe", reason)
        reason = guard.decide({"tool_name": "Edit", "tool_input": {
            "file_path": "a.py", "old_string": "x", "new_string": FAKE_AWS}})
        self.assertIn("AWS", reason)
        self.assertIsNone(guard.decide({"tool_name": "Write", "tool_input": {
            "file_path": "a.py", "content": "KEY = os.environ['STRIPE_KEY']"}}))

    def test_off_switches_and_no_crew_folder(self) -> None:
        with mock.patch.dict(os.environ, {"CREW_GUARD": "off"}):
            self.assertIsNone(self.bash("git push origin main"))
        (self.project / "crew" / "FOUNDER.md").write_text("- guard: off\n", encoding="utf-8")
        self.assertIsNone(self.bash("git push origin main"))
        (self.project / "crew" / "FOUNDER.md").unlink()
        self.assertIsNone(self.bash("git push origin main"))

    def test_process_exit_codes(self) -> None:
        script = str(PLUGIN / "hooks" / "guard.py")
        event = {"tool_name": "Bash", "tool_input": {"command": "git push origin main"},
                 "cwd": str(self.project)}
        proc = subprocess.run([sys.executable, script], input=json.dumps(event),
                              capture_output=True, text=True, env=os.environ.copy())
        self.assertEqual(proc.returncode, 2)
        self.assertIn("hard stop", proc.stderr)
        bad = subprocess.run([sys.executable, script], input="{oops", capture_output=True,
                             text=True)
        self.assertEqual(bad.returncode, 0)


class SessionStartTests(ProjectCase):
    def test_reports_expired_ok_and_waiting(self) -> None:
        memory = self.project / "crew" / "memory"
        memory.mkdir()
        (memory / "ok-old.md").write_text(
            "---\ntype: standing-ok\ndate: 2026-01-05\nexpires: 2026-01-05 23:59\n"
            "status: active\n---\n# OK\n", encoding="utf-8")
        (memory / "ok-live.md").write_text(
            "---\ntype: standing-ok\ndate: 2026-11-06\nexpires: end of session\n"
            "status: active\n---\n# OK\n", encoding="utf-8")
        (self.project / "crew" / "WAITING.md").write_text(
            "- [ ] 2026-11-01 - Refund window? - Recommendation: 30 days\n"
            "- [x] 2026-10-01 - done one\n", encoding="utf-8")
        text = session_start.build_context({"source": "resume"}, now=datetime(2026, 11, 6, 12, 0))
        self.assertIn("ok-old.md", text)
        self.assertNotIn("ok-live.md", text)
        self.assertIn("1 question(s)", text)
        self.assertIn("crew-start", text)

    def test_silent_when_off_or_not_a_crew_project(self) -> None:
        (self.project / "crew" / "FOUNDER.md").write_text("- session-start: off\n",
                                                          encoding="utf-8")
        self.assertIsNone(session_start.build_context({}))
        (self.project / "crew" / "FOUNDER.md").unlink()
        self.assertIsNone(session_start.build_context({}))


class PaceTests(unittest.TestCase):
    def test_over_and_on_pace(self) -> None:
        wednesday_noon = datetime(2026, 11, 4, 12, 0)  # 2.5 days after a Monday reset
        p = pace.pace(70, 40, "monday", wednesday_noon)
        self.assertAlmostEqual(p["expected_used"], 25.0)
        self.assertTrue(p["over_pace"])
        self.assertAlmostEqual(p["per_day"], 30 / 4.5)
        self.assertFalse(pace.pace(70, 20, "monday", wednesday_noon)["over_pace"])

    def test_reads_founder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "FOUNDER.md"
            path.write_text("- Weekly usage budget (% of plan, or $ of API spend): 60%\n"
                            "- Usage resets on (weekday): Thu\n", encoding="utf-8")
            self.assertEqual(pace.read_founder(path), (60.0, "thursday"))


class ScorecardDecideTests(ProjectCase):
    def test_scorecard(self) -> None:
        ops = self.project / "crew" / "ops"
        ops.mkdir()
        (ops / "agent-runs.csv").write_text(
            "date,item,agent,round,model,tokens,tool_uses,minutes,result,false_claim\n"
            "2026-11-03,Login,developer,1,sonnet,1000,5,10,fix,0\n"
            "2026-11-04,Login,developer,2,sonnet,500,3,5,done,1\n", encoding="utf-8")
        (self.project / "crew" / "WAITING.md").write_text(
            "- [ ] 2026-11-01 - Price? - Recommendation: $19\n", encoding="utf-8")
        text = scorecard.build(self.project / "crew", datetime(2026, 11, 6).date())
        self.assertIn("Runs: 2", text)
        self.assertIn("Fix-round share: 50%", text)
        self.assertIn("50% AUDIT", text)
        self.assertIn("oldest 5 days", text)

    def test_decide_add_and_recall(self) -> None:
        crew = self.project / "crew"
        (crew / "DECISIONS.md").write_text(
            "# Decisions\n\n## YYYY-MM-DD - <short title>\n- Decision:\n", encoding="utf-8")
        args = decide.main.__globals__["argparse"].Namespace(
            title="Refund window", decision="30 days", why="fair", how="quote 30 days",
            replaces=None, date="2026-11-06")
        with redirect_stdout(io.StringIO()):
            decide.add(crew, args)
        text = (crew / "DECISIONS.md").read_text(encoding="utf-8")
        self.assertLess(text.index("2026-11-06 - Refund window"), text.index("YYYY-MM-DD"))
        out = io.StringIO()
        with redirect_stdout(out):
            decide.recall(crew, ["refund"])
        self.assertIn("DECISION 2026-11-06 - Refund window", out.getvalue())


class VerifyClaimsTests(unittest.TestCase):
    def test_flags_missing_evidence_bad_lines_and_headings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("a = 1\nb = 2\n", encoding="utf-8")
            good = ("Done.\n## Claims\n- Added b - evidence: app.py:2\n## Unverified\n- None\n"
                    "## Defaults I chose\n- None\n## Questions\n- None\n")
            problems, _ = verify_claims.check(good, root, use_gh=False)
            self.assertEqual(problems, [])
            bad = ("## Claims\n- Tests pass\n- Fixed it - evidence: app.py:40\n"
                   "- Moved it - evidence: gone.py:1\n## Questions\n- None\n")
            problems, _ = verify_claims.check(bad, root, use_gh=False)
            text = "\n".join(problems)
            self.assertIn("claim without evidence", text)
            self.assertIn("past end of file: app.py:40", text)
            self.assertIn("not found: gone.py", text)
            self.assertIn("missing heading: Unverified", text)


if __name__ == "__main__":
    unittest.main()
