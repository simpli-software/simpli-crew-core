"""Tests for the shipped scripts and the stop hook. Run: python -m unittest discover -s tests -q"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "simpli-crew-core"
sys.path.insert(0, str(PLUGIN / "scripts"))
sys.path.insert(0, str(PLUGIN / "hooks"))

import crew_init  # noqa: E402
import runs  # noqa: E402
import stop_check  # noqa: E402

PASS_CMD = f'"{sys.executable}" -c "print(1)"'
FAIL_CMD = f'"{sys.executable}" -c "import sys; print(\'3 failed\'); sys.exit(1)"'


def write_founder(project: Path, body: str) -> None:
    (project / "crew").mkdir(parents=True, exist_ok=True)
    (project / "crew" / "FOUNDER.md").write_text(body, encoding="utf-8")


class CrewInitTests(unittest.TestCase):
    def test_copies_templates_and_never_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            created, skipped = crew_init.init(project)
            self.assertTrue((project / "crew" / "FOUNDER.md").exists())
            self.assertTrue((project / "crew" / "ops" / "agent-runs.csv").exists())
            self.assertEqual(skipped, [])
            (project / "crew" / "FOUNDER.md").write_text("mine", encoding="utf-8")
            created2, skipped2 = crew_init.init(project)
            self.assertEqual(created2, [])
            self.assertEqual(len(skipped2), len(created))
            self.assertEqual((project / "crew" / "FOUNDER.md").read_text(encoding="utf-8"), "mine")


class RunsTests(unittest.TestCase):
    def test_add_then_week_totals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = str(Path(tmp) / "crew" / "ops" / "agent-runs.csv")
            base = ["--ledger", ledger, "add", "--item", "x", "--agent", "developer"]
            with redirect_stdout(io.StringIO()):
                runs.main(base + ["--tokens", "1000", "--date", "2026-11-02"])
                runs.main(base + ["--tokens", "500", "--round", "2", "--false-claim",
                                  "--date", "2026-11-04"])
                runs.main(base + ["--tokens", "9999", "--date", "2026-11-09"])  # next week
            out = io.StringIO()
            with redirect_stdout(out):
                runs.main(["--ledger", ledger, "week", "--date", "2026-11-06"])
            text = out.getvalue()
            self.assertIn("Week 2026-11-02 to 2026-11-08", text)
            self.assertIn("runs 2", text)
            self.assertIn("tokens 1,500", text)
            self.assertIn("fix-round share 50%", text)
            self.assertIn("false claims 1 (50%)", text)
            self.assertIn("audit", text)

    def test_week_without_ledger(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            runs.main(["--ledger", str(Path(tempfile.gettempdir()) / "nope.csv"), "week"])
        self.assertIn("No ledger yet", out.getvalue())


class StopCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        patcher = mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.project)})
        patcher.start()
        os.environ.pop("CREW_STOP_CHECK", None)
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def event(self, message: str = "All done, tests pass.") -> dict:
        return {"hook_event_name": "Stop", "cwd": str(self.project),
                "stop_hook_active": False, "last_assistant_message": message}

    def test_no_founder_file_lets_stop_through(self) -> None:
        self.assertIsNone(stop_check.decide(self.event()))

    def test_no_checks_lets_stop_through(self) -> None:
        write_founder(self.project, "- stop-check: on\n")
        self.assertIsNone(stop_check.decide(self.event()))

    def test_commented_examples_are_ignored(self) -> None:
        write_founder(self.project, f"<!--\n- check: {FAIL_CMD}\n-->\n")
        self.assertIsNone(stop_check.decide(self.event()))

    def test_red_check_blocks_done_claim(self) -> None:
        write_founder(self.project, f"- check: {PASS_CMD}\n- check: {FAIL_CMD}\n")
        result = stop_check.decide(self.event())
        self.assertIsNotNone(result)
        self.assertEqual(result["decision"], "block")
        self.assertIn("3 failed", result["reason"])

    def test_green_checks_let_stop_through(self) -> None:
        write_founder(self.project, f"- check: {PASS_CMD}\n")
        self.assertIsNone(stop_check.decide(self.event()))

    def test_message_without_done_claim_is_not_checked(self) -> None:
        write_founder(self.project, f"- check: {FAIL_CMD}\n")
        self.assertIsNone(stop_check.decide(self.event("Which option do you prefer?")))

    def test_missing_message_lets_stop_through(self) -> None:
        write_founder(self.project, f"- check: {FAIL_CMD}\n")
        event = self.event()
        del event["last_assistant_message"]
        self.assertIsNone(stop_check.decide(event))

    def test_admitting_red_lets_stop_through(self) -> None:
        write_founder(self.project, f"- check: {FAIL_CMD}\n")
        self.assertIsNone(stop_check.decide(self.event("NOT DONE: checks are red, fixed 2 of 3")))

    def test_switches_off(self) -> None:
        write_founder(self.project, f"- stop-check: off\n- check: {FAIL_CMD}\n")
        self.assertIsNone(stop_check.decide(self.event()))
        write_founder(self.project, f"- check: {FAIL_CMD}\n")
        with mock.patch.dict(os.environ, {"CREW_STOP_CHECK": "off"}):
            self.assertIsNone(stop_check.decide(self.event()))

    def test_hook_process_outputs_block_json_and_fails_open(self) -> None:
        write_founder(self.project, f"- check: {FAIL_CMD}\n")
        script = str(PLUGIN / "hooks" / "stop_check.py")
        proc = subprocess.run([sys.executable, script], input=json.dumps(self.event()),
                              capture_output=True, text=True, env=os.environ.copy())
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(json.loads(proc.stdout)["decision"], "block")
        bad = subprocess.run([sys.executable, script], input="{not json",
                             capture_output=True, text=True)
        self.assertEqual(bad.returncode, 0)
        self.assertEqual(bad.stdout, "")


if __name__ == "__main__":
    unittest.main()
