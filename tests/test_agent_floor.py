"""Agent floor in the stop hook: off by default, blocks once below the floor, fails open."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "simpli-crew-core" / "hooks"))
sys.path.insert(0, str(ROOT / "tests"))

import stop_check  # noqa: E402
from test_learning_loop import ProjectCase  # noqa: E402


def launched(agent: str) -> str:
    text = f"Async agent launched successfully.\nagentId: {agent} (internal ID)"
    block = {"type": "tool_result", "tool_use_id": "t", "content": [{"type": "text", "text": text}]}
    return json.dumps({"type": "user", "message": {"role": "user", "content": [block]}})


def finished(agent: str) -> str:
    return json.dumps({"type": "user", "message": {"content": (
        f"<task-notification><task-id>{agent}</task-id><status>completed</status>"
        "</task-notification>")}})


class FloorTests(ProjectCase):
    def stop(self, *records: str, active: bool = False, transcript: bool = True) -> dict | None:
        path = self.project / "transcript.jsonl"
        path.write_text("\n".join(records) + "\n", encoding="utf-8")
        event = {"hook_event_name": "Stop", "cwd": str(self.project), "stop_hook_active": active,
                 "last_assistant_message": "Which option do you prefer?"}
        if transcript:
            event["transcript_path"] = str(path)
        return stop_check.decide(event)

    def test_off_by_default_even_with_no_agents(self) -> None:
        self.assertIsNone(self.stop())
        self.write_founder("- agent-floor: off\n")
        self.assertIsNone(self.stop())

    def test_on_and_below_floor_blocks(self) -> None:
        self.write_founder("- agent-floor: on\n")
        result = self.stop(launched("a1b2c3d4e5f6"))
        self.assertEqual(result["decision"], "block")
        self.assertIn("1 background agent(s) running, your floor is 2", result["reason"])
        self.assertIn("agent-floor: off", result["reason"])

    def test_finished_agents_do_not_count(self) -> None:
        self.write_founder("- agent-floor: on\n- agent-floor-count: 1\n")
        self.assertIsNotNone(self.stop(launched("a1b2c3d4e5f6"), finished("a1b2c3d4e5f6")))

    def test_on_and_at_floor_passes(self) -> None:
        self.write_founder("- agent-floor: on\n")
        self.assertIsNone(self.stop(launched("a1b2c3d4e5f6"), launched("a9f8e7d6c5b4")))

    def test_count_setting_is_used(self) -> None:
        self.write_founder("- agent-floor: on\n- agent-floor-count: 3\n")
        result = self.stop(launched("a1b2c3d4e5f6"), launched("a9f8e7d6c5b4"))
        self.assertIn("your floor is 3", result["reason"])

    def test_blocks_once_per_stop(self) -> None:
        self.write_founder("- agent-floor: on\n")
        self.assertIsNotNone(self.stop())
        self.assertIsNone(self.stop(active=True))

    def test_bad_settings_use_default_or_stay_off(self) -> None:
        for bad in ("lots", "0", "-1", "99", "2.5", ""):
            self.write_founder(f"- agent-floor: on\n- agent-floor-count: {bad}\n")
            self.assertIn("your floor is 2", self.stop()["reason"], bad)
        self.write_founder("- agent-floor: maybe\n")
        self.assertIsNone(self.stop())

    def test_fails_open_without_a_readable_transcript(self) -> None:
        self.write_founder("- agent-floor: on\n")
        self.assertIsNone(self.stop(transcript=False))
        event = {"cwd": str(self.project), "transcript_path": str(self.project / "missing.jsonl")}
        self.assertIsNone(stop_check.decide(event))

    def test_done_checks_take_priority(self) -> None:
        self.write_founder("- agent-floor: on\n- check: python -c \"raise SystemExit(1)\"\n")
        path = self.project / "transcript.jsonl"
        path.write_text("", encoding="utf-8")
        result = stop_check.decide({"cwd": str(self.project), "transcript_path": str(path),
                                    "last_assistant_message": "All done."})
        self.assertIn("Stop check failed", result["reason"])


if __name__ == "__main__":
    unittest.main()
