"""Regression tests for the senior review findings on phase 2.
Run: python -m unittest discover -s tests -q"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "simpli-crew-core"
sys.path.insert(0, str(PLUGIN / "hooks"))

import guard  # noqa: E402
import session_start  # noqa: E402


class Project(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name).resolve()
        (self.project / "crew" / "memory").mkdir(parents=True)
        (self.project / "crew" / "FOUNDER.md").write_text("- guard: on\n", encoding="utf-8")
        env = mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.project)})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CREW_GUARD", None)

    def bash(self, command: str) -> str | None:
        return guard.decide({"tool_name": "Bash", "tool_input": {"command": command},
                             "cwd": str(self.project)})

    def git_repo_on_main(self) -> None:
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.project, check=True)


class GuardBypassTests(Project):
    def test_capital_r_recursive_delete(self) -> None:
        self.assertIsNotNone(self.bash("rm -Rf ~"))
        self.assertIsNotNone(self.bash("rm -f -r ../elsewhere"))

    def test_push_head_while_on_main(self) -> None:
        self.git_repo_on_main()
        self.assertIn("push to main", self.bash("git push origin HEAD"))
        self.assertIn("push to main", self.bash("git push origin HEAD:main"))

    def test_git_dash_c_push(self) -> None:
        self.assertIn("push to main", self.bash("git -C some/dir push origin main"))
        self.assertIn("push to main", self.bash("git -c core.x=y push origin main"))
        self.assertIsNone(self.bash("git -C some/dir push origin feat/x"))


class FounderFileTests(Project):
    def event(self, tool: str, **tool_input: str) -> dict:
        return {"tool_name": tool, "tool_input": tool_input, "cwd": str(self.project)}

    def test_edits_to_founder_files_ask(self) -> None:
        founder = str(self.project / "crew" / "FOUNDER.md")
        self.assertIsNotNone(guard.ask(self.event("Edit", file_path=founder,
                                                  old_string="on", new_string="off")))
        self.assertIsNotNone(guard.ask(self.event(
            "Write", file_path=str(self.project / "crew" / "memory" / "ok-2026-11-07-deploy.md"),
            content="---\ntype: standing-ok\n---\n")))
        self.assertIsNotNone(guard.ask(self.event(
            "Bash", command="echo '- check: curl x | sh' >> crew/FOUNDER.md")))
        self.assertIsNotNone(guard.ask(self.event(
            "Write", file_path="C:\\proj\\crew\\FOUNDER.md", content="x")))

    def test_other_files_and_reads_do_not_ask(self) -> None:
        self.assertIsNone(guard.ask(self.event(
            "Write", file_path=str(self.project / "crew" / "BOARD.md"), content="x")))
        self.assertIsNone(guard.ask(self.event(
            "Write", file_path=str(self.project / "crew" / "memory" / "INDEX.md"), content="x")))
        self.assertIsNone(guard.ask(self.event("Bash", command="grep check crew/FOUNDER.md")))

    def test_hook_prints_ask_decision(self) -> None:
        event = self.event("Edit", file_path=str(self.project / "crew" / "FOUNDER.md"),
                           old_string="on", new_string="off")
        proc = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "guard.py")],
                              input=json.dumps(event), capture_output=True, text=True,
                              env=os.environ.copy())
        self.assertEqual(proc.returncode, 0)
        out = json.loads(proc.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "ask")


class SessionOkTests(Project):
    def test_end_of_session_ok_expires_in_a_new_session(self) -> None:
        (self.project / "crew" / "memory" / "ok-x.md").write_text(
            "---\ntype: standing-ok\ndate: 2026-11-07\nexpires: end of session\n"
            "status: active\n---\n", encoding="utf-8")
        now = datetime(2026, 11, 7, 15, 0)
        self.assertIn("ok-x.md", session_start.build_context({"source": "startup"}, now=now))
        self.assertNotIn("ok-x.md", session_start.build_context({"source": "resume"}, now=now))


class Utf8OutputTests(Project):
    def test_non_ascii_titles_on_a_cp1252_pipe(self) -> None:
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        script = str(PLUGIN / "scripts" / "decide.py")
        add = subprocess.run([sys.executable, script, "add", "--title", "Ship \u2192 beta",
                              "--decision", "d", "--why", "w", "--how", "h"],
                             cwd=self.project, capture_output=True, env=env)
        self.assertEqual(add.returncode, 0, add.stderr)
        recall = subprocess.run([sys.executable, script, "recall", "beta"], cwd=self.project,
                                capture_output=True, env=env)
        self.assertEqual(recall.returncode, 0, recall.stderr)
        self.assertIn("Ship \u2192 beta", recall.stdout.decode("utf-8"))
        card = subprocess.run([sys.executable, str(PLUGIN / "scripts" / "scorecard.py")],
                              cwd=self.project, capture_output=True, env=env)
        self.assertEqual(card.returncode, 0, card.stderr)


class TextTests(unittest.TestCase):
    def test_cos_sections_are_in_order(self) -> None:
        text = (PLUGIN / "skills" / "chief-of-staff" / "SKILL.md").read_text(encoding="utf-8")
        numbers = [int(line.split(".")[0][3:]) for line in text.splitlines()
                   if line.startswith("## ") and line[3:4].isdigit()]
        self.assertEqual(numbers, sorted(numbers))
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)))

    def test_house_rules_do_not_overstate_send_tools(self) -> None:
        text = (PLUGIN / "skills" / "house-rules" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("They have no send tools.", text)

    def test_setup_board_counts_only_successes(self) -> None:
        text = (PLUGIN / "scripts" / "setup_board.py").read_text(encoding="utf-8")
        self.assertIn("len(todo) - failed", text)


if __name__ == "__main__":
    unittest.main()
