"""Tests for learning loop v2: lesson capture, the pending-lesson stop gate, repeat rate and the
solution-first lesson format. Run: python -m unittest discover -s tests -q"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "simpli-crew-core"
sys.path.insert(0, str(PLUGIN / "scripts"))
sys.path.insert(0, str(PLUGIN / "hooks"))

import crewlib  # noqa: E402
import lesson_capture  # noqa: E402
import scorecard  # noqa: E402
import stop_check  # noqa: E402

# Fixture secrets are built from parts so no scanner mistakes this file for a leak.
FAKE_STRIPE = "sk_" + "live_" + "x" * 24
FAKE_GITHUB = "ghp_" + "a" * 36
LESSON_FORMAT = re.compile(r"^- \d{4}-\d{2}-\d{2}: DO .+\. Why: .+")


class ProjectCase(unittest.TestCase):
    founder = "- guard: on\n"

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name).resolve()
        (self.project / "crew").mkdir()
        self.write_founder(self.founder)
        env = mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.project)})
        env.start()
        self.addCleanup(env.stop)
        for var in ("CREW_GUARD", "CREW_STOP_CHECK", "CREW_LESSON_CAPTURE"):
            os.environ.pop(var, None)

    def write_founder(self, text: str) -> None:
        (self.project / "crew" / "FOUNDER.md").write_text(text, encoding="utf-8")

    @property
    def pending(self) -> Path:
        return self.project / "crew" / "lessons" / "_pending.md"

    def items(self) -> list[str]:
        if not self.pending.exists():
            return []
        return [line for line in self.pending.read_text(encoding="utf-8").splitlines()
                if line.startswith("- ")]

    def failure(self, error: str, tool: str = "Bash", session: str = "sess-1234-abcd",
                **extra: object) -> dict:
        return {"hook_event_name": "PostToolUseFailure", "session_id": session,
                "cwd": str(self.project), "tool_name": tool,
                "tool_input": {"command": f"deploy --token {FAKE_STRIPE}"},
                "error": error, **extra}


class CaptureTests(ProjectCase):
    def test_logs_tool_and_first_error_line(self) -> None:
        self.assertTrue(lesson_capture.capture(self.failure(
            "Exit code 2\ncollecting tests\nE   ModuleNotFoundError: No module named 'jinja2'\n"
            "more output")))
        [item] = self.items()
        self.assertRegex(item, r"^- \d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z \[s:sess-123\] Bash: ")
        self.assertIn("Exit code 2: E ModuleNotFoundError: No module named 'jinja2'", item)
        self.assertNotIn("more output", item)
        self.assertNotIn("deploy", item)  # the command is never written

    def test_real_session_uuid_keeps_its_tag(self) -> None:
        # Claude Code session ids are 36-char UUIDs; redacting before cutting hid the tag.
        lesson_capture.capture(self.failure("Error: x",
                                            session="485be637-a58d-46b0-a506-44c1c4f0b025"))
        [item] = self.items()
        self.assertIn("[s:485be637]", item)

    def test_redacts_secrets_and_caps_length(self) -> None:
        lesson_capture.capture(self.failure(
            f"error: auth failed for {FAKE_STRIPE} token={FAKE_GITHUB} "
            f"https://bob:hunter2@example.com bob@example.com password: hunter2 " + "x" * 400))
        [item] = self.items()
        for leaked in (FAKE_STRIPE, FAKE_GITHUB, "hunter2", "bob@example.com"):
            self.assertNotIn(leaked, item)
        summary = item.split("Bash: ", 1)[1]
        self.assertLessEqual(len(summary), crewlib.SUMMARY_CAP)

    def test_dedupes_within_a_session_only(self) -> None:
        event = self.failure("Error: connection refused")
        self.assertTrue(lesson_capture.capture(event))
        self.assertFalse(lesson_capture.capture(event))
        self.assertEqual(len(self.items()), 1)
        self.assertTrue(lesson_capture.capture(self.failure("Error: connection refused",
                                                            session="other-session")))
        self.assertEqual(len(self.items()), 2)

    def test_resolved_line_still_dedupes(self) -> None:
        event = self.failure("Error: connection refused")
        lesson_capture.capture(event)
        text = self.pending.read_text(encoding="utf-8").replace(
            "refused\n", "refused | no lesson: server was down\n")
        self.pending.write_text(text, encoding="utf-8")
        self.assertFalse(lesson_capture.capture(event))

    def test_skips_interrupts_bare_exit_codes_and_guard_blocks(self) -> None:
        self.assertFalse(lesson_capture.capture(self.failure("Error: x", is_interrupt=True)))
        self.assertFalse(lesson_capture.capture(self.failure("Exit code 1")))
        self.assertFalse(lesson_capture.capture(self.failure(
            "PreToolUse:Bash hook error: Simpli Crew guard blocked this: push to main")))
        self.assertEqual(self.items(), [])

    def test_off_switches_and_no_founder_file(self) -> None:
        self.write_founder("- lesson-capture: off\n")
        self.assertFalse(lesson_capture.capture(self.failure("Error: x")))
        self.write_founder("- lesson-capture: on\n")
        with mock.patch.dict(os.environ, {"CREW_LESSON_CAPTURE": "off"}):
            self.assertFalse(lesson_capture.capture(self.failure("Error: x")))
        (self.project / "crew" / "FOUNDER.md").unlink()
        self.assertFalse(lesson_capture.capture(self.failure("Error: x")))
        self.assertEqual(self.items(), [])

    def run_hook(self, payload: str, launcher: bool = False) -> subprocess.CompletedProcess:
        script = str(PLUGIN / "hooks" / "lesson_capture.py")
        cmd = ["sh", str(PLUGIN / "hooks" / "run.sh"), script] if launcher else [
            sys.executable, script]
        return subprocess.run(cmd, input=payload, capture_output=True, text=True,
                              cwd=self.project, timeout=60)

    def test_hook_process_writes_and_fails_open(self) -> None:
        proc = self.run_hook(json.dumps(self.failure("fatal: not a git repository")))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertIn("fatal: not a git repository", self.items()[0])
        bad = self.run_hook("{oops")
        self.assertEqual(bad.returncode, 0)
        self.assertIn("skipped", bad.stderr)

    @unittest.skipIf(shutil.which("sh") is None, "needs a POSIX sh")
    def test_hook_runs_through_the_launcher(self) -> None:
        proc = self.run_hook(json.dumps(self.failure("Error: disk full")), launcher=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Error: disk full", self.items()[0])

    def test_registered_for_failed_tool_calls(self) -> None:
        config = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        [group] = config["hooks"]["PostToolUseFailure"]
        self.assertNotIn("matcher", group)  # every tool
        self.assertTrue(group["hooks"][0]["command"].endswith('/hooks/lesson_capture.py"'))

    def test_guard_block_is_logged(self) -> None:
        event = {"session_id": "s1", "cwd": str(self.project), "tool_name": "Bash",
                 "tool_input": {"command": f"git push origin main # {FAKE_STRIPE}"}}
        proc = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "guard.py")],
                              input=json.dumps(event), capture_output=True, text=True,
                              cwd=self.project, timeout=60)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        [item] = self.items()
        self.assertIn("Bash: blocked by guard:", item)
        self.assertNotIn(FAKE_STRIPE, item)


class PendingGateTests(ProjectCase):
    def event(self, message: str = "All done, tests pass.") -> dict:
        return {"hook_event_name": "Stop", "cwd": str(self.project), "stop_hook_active": False,
                "last_assistant_message": message}

    def add(self, line: str) -> None:
        self.pending.parent.mkdir(parents=True, exist_ok=True)
        with self.pending.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    def test_unresolved_item_blocks_done_and_says_what_to_write(self) -> None:
        self.add("- 2026-11-07T10:00Z [s:abc] Bash: Error: connection refused")
        result = stop_check.decide(self.event())
        self.assertIsNotNone(result)
        self.assertEqual(result["decision"], "block")
        for text in ("1 failed or blocked", "connection refused", "DO <fix>. Why:",
                     "| lesson:", "| no lesson:", "Repeat:", "lesson-capture: off"):
            self.assertIn(text, result["reason"])

    def test_not_done_reply_is_gated_too_but_questions_are_not(self) -> None:
        self.add("- 2026-11-07T10:00Z [s:abc] Bash: Error: x")
        self.assertIsNotNone(stop_check.decide(self.event("NOT DONE: checks are red")))
        self.assertIsNone(stop_check.decide(self.event("Which option do you prefer?")))

    def test_resolved_items_let_done_through(self) -> None:
        self.add("- 2026-11-07T10:00Z [s:abc] Bash: Error: x | lesson: crew/lessons/developer.md")
        self.add("- 2026-11-07T10:01Z [s:abc] Edit: String not found | no lesson: typo, fixed")
        self.assertIsNone(stop_check.decide(self.event()))

    def test_empty_marks_do_not_count(self) -> None:
        self.add("- 2026-11-07T10:00Z [s:abc] Bash: Error: x | no lesson:")
        self.assertIsNotNone(stop_check.decide(self.event()))

    def test_lists_at_most_five_items(self) -> None:
        for n in range(7):
            self.add(f"- 2026-11-07T10:0{n}Z [s:abc] Bash: Error: case {n}")
        reason = stop_check.decide(self.event())["reason"]
        self.assertIn("7 failed", reason)
        self.assertIn("(and 2 more)", reason)
        self.assertNotIn("case 6", reason)

    def test_switches_off(self) -> None:
        self.add("- 2026-11-07T10:00Z [s:abc] Bash: Error: x")
        self.write_founder("- lesson-capture: off\n")
        self.assertIsNone(stop_check.decide(self.event()))
        self.write_founder("- stop-check: off\n")
        self.assertIsNone(stop_check.decide(self.event()))
        self.write_founder("- guard: on\n")
        with mock.patch.dict(os.environ, {"CREW_LESSON_CAPTURE": "off"}):
            self.assertIsNone(stop_check.decide(self.event()))
        self.assertIsNotNone(stop_check.decide(self.event()))

    def test_already_continuing_lets_stop_through(self) -> None:
        self.add("- 2026-11-07T10:00Z [s:abc] Bash: Error: x")
        event = self.event()
        event["stop_hook_active"] = True
        self.assertIsNone(stop_check.decide(event))

    def test_header_lines_are_not_items(self) -> None:
        lesson_capture.capture({"session_id": "s", "cwd": str(self.project), "tool_name": "Bash",
                                "error": "Error: x"})
        text = self.pending.read_text(encoding="utf-8").replace("Error: x", "Error: x | no "
                                                                "lesson: flaky")
        self.pending.write_text(text, encoding="utf-8")
        self.assertIsNone(stop_check.decide(self.event()))


class RepeatRateTests(unittest.TestCase):
    def test_counts_repeats_after_the_lesson_per_agent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            crew = Path(tmp) / "crew"
            (crew / "lessons").mkdir(parents=True)
            (crew / "lessons" / "developer.md").write_text(
                "# Lessons\n## Checklist\n- 2026-11-01 check the lock file\n## Lessons\n"
                "- 2026-11-01: DO pin jinja2. Why: prod crashed. Repeat: 2026-11-04 (#9)\n"
                "- 2026-11-02: DO run migrations first. Why: site down\n"
                "  for an hour. Repeat: 2026-11-01\n", encoding="utf-8")
            (crew / "lessons" / "_pending.md").write_text(
                "- 2026-11-03: DO x. Why: y. Repeat: 2026-11-04\n", encoding="utf-8")
            (crew / "LESSONS.md").write_text("- 2026-11-01: DO a. Why: b\n", encoding="utf-8")
            text = scorecard.build(crew, date(2026, 11, 4))
        self.assertIn("## Lesson repeats (target 0)", text)
        self.assertIn("| house | 1 | 0 | 0 | 0% |", text)
        self.assertIn("| developer | 2 | 1 | 1 | 50% REPEATS |", text)
        self.assertNotIn("_pending", text)

    def test_no_lessons(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("No lessons recorded yet.", scorecard.build(Path(tmp), date.today()))


class SolutionFirstFormatTests(unittest.TestCase):
    def test_house_lessons_are_solution_first(self) -> None:
        text = (PLUGIN / "skills" / "house-rules" / "SKILL.md").read_text(encoding="utf-8")
        section = text.split("## Lessons (house-wide; newest first)", 1)[1]
        entries = re.split(r"\n(?=- )", section.strip())
        self.assertTrue(entries)
        for entry in entries:
            self.assertRegex(" ".join(entry.split()), LESSON_FORMAT)

    def test_every_described_format_is_solution_first(self) -> None:
        for rel in ("skills/house-rules/SKILL.md", "skills/chief-of-staff/SKILL.md",
                    "skills/crew-handover/SKILL.md", "templates/LESSONS.md",
                    "templates/lessons/_agent-template.md", "hooks/crewlib.py"):
            text = " ".join((PLUGIN / rel).read_text(encoding="utf-8").split())
            self.assertIn("DO <fix>. Why: <what broke>", text, rel)
            self.assertNotIn("<rule in one sentence>", text, rel)


if __name__ == "__main__":
    unittest.main()
