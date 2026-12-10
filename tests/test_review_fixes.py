"""Regression tests for the senior review findings on the phase-1 foundation.
Run: python -m unittest discover -s tests -q"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "simpli-crew-core"
sys.path.insert(0, str(PLUGIN / "hooks"))

import stop_check  # noqa: E402

FAIL_CMD = f'"{sys.executable}" -c "import sys; sys.exit(1)"'


def text(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


class StopHookActiveTests(unittest.TestCase):
    def test_lets_stop_through_when_already_continuing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "crew").mkdir()
            (project / "crew" / "FOUNDER.md").write_text(f"- check: {FAIL_CMD}\n",
                                                         encoding="utf-8")
            with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": tmp}):
                event = {"cwd": tmp, "last_assistant_message": "All done.",
                         "stop_hook_active": False}
                self.assertIsNotNone(stop_check.decide(event))
                event["stop_hook_active"] = True
                self.assertIsNone(stop_check.decide(event))


@unittest.skipIf(shutil.which("sh") is None, "needs a POSIX sh")
class LauncherTests(unittest.TestCase):
    def test_hooks_use_the_launcher(self) -> None:
        config = json.loads(text("plugins/simpli-crew-core/hooks/hooks.json"))
        commands = [h["command"] for groups in config["hooks"].values()
                    for group in groups for h in group["hooks"]]
        self.assertTrue(commands)
        for command in commands:
            self.assertTrue(command.startswith('sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh"'),
                            command)

    def test_launcher_passes_stdin_and_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "probe.py"
            script.write_text("import sys\nsys.exit(2 if sys.stdin.read() == 'block' else 0)\n",
                              encoding="utf-8")
            launcher = str(PLUGIN / "hooks" / "run.sh")
            blocked = subprocess.run(["sh", launcher, str(script)], input="block", text=True,
                                     capture_output=True)
            self.assertEqual(blocked.returncode, 2)
            allowed = subprocess.run(["sh", launcher, str(script)], input="ok", text=True,
                                     capture_output=True)
            self.assertEqual(allowed.returncode, 0)

    def test_launcher_without_python_does_nothing(self) -> None:
        launcher = str(PLUGIN / "hooks" / "run.sh")
        env = {"PATH": str(Path(tempfile.gettempdir()) / "no-such-dir")}
        sh = shutil.which("sh")
        proc = subprocess.run([sh, launcher, "x.py"], input="", text=True,
                              capture_output=True, env=env)
        self.assertEqual(proc.returncode, 0)


class TextFixTests(unittest.TestCase):
    def frontmatter(self, rel: str) -> str:
        return text(rel).split("---")[1]

    def test_crew_handover_is_model_invocable(self) -> None:
        fm = self.frontmatter("plugins/simpli-crew-core/skills/crew-handover/SKILL.md")
        self.assertNotIn("disable-model-invocation", fm)

    def test_lessons_never_edit_plugin_files(self) -> None:
        for path in (PLUGIN / "agents").glob("*.md"):
            self.assertNotIn("adds them here", path.read_text(encoding="utf-8"), path.name)
        self.assertNotIn("checklist line in that agent's profile",
                         text("plugins/simpli-crew-core/skills/house-rules/SKILL.md"))

    def test_standing_ok_template_status_is_active(self) -> None:
        tpl = text("plugins/simpli-crew-core/templates/memory/_standing-ok-template.md")
        self.assertRegex(tpl, r"(?m)^status: active$")

    def test_readme_does_not_promise_enforcement(self) -> None:
        readme = text("README.md")
        self.assertNotRegex(readme, r"never spends,\s+sends")
        self.assertNotRegex(readme, r"deletes happens\s+without your OK")
        self.assertIn("What is enforced, and what is instructed", readme)
        self.assertIsNone(re.search(r"2\.1\.275", readme))


if __name__ == "__main__":
    unittest.main()
