"""Tests for the scope guard (crew/scope.yml). Run: python -m unittest discover -s tests -q"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "simpli-crew-core"
HOOK = PLUGIN / "hooks" / "scope_guard.py"
sys.path.insert(0, str(PLUGIN / "hooks"))
sys.path.insert(0, str(ROOT / "evals"))

import run as evals  # noqa: E402
import scope_guard  # noqa: E402

GOOD = "project: Acme\nallow:\n  - src/\n  - ../shared\ndeny:\n  - src/secret/\n  - '*.pem'\n"


class ParseTests(unittest.TestCase):
    def test_good_file(self) -> None:
        scope = scope_guard.parse_scope("# note\n" + GOOD)
        self.assertEqual(scope["project"], "Acme")
        self.assertEqual(scope["allow"], ["src/", "../shared"])
        self.assertEqual(scope["deny"], ["src/secret/", "*.pem"])

    def test_malformed_files_are_rejected(self) -> None:
        bad = {
            "empty": "",
            "no project": "allow:\n  - .\n",
            "no allow": "project: A\n",
            "empty allow": "project: A\nallow:\n",
            "typo key": "project: A\nalow:\n  - .\n",
            "inline list": "project: A\nallow: [., src]\n",
            "orphan item": "project: A\n- .\nallow:\n  - .\n",
            "empty item": "project: A\nallow:\n  -\n",
            "not yaml": "{{{ ::: \x00",
        }
        for label, text in bad.items():
            with self.subTest(label), self.assertRaises(scope_guard.ScopeError):
                scope_guard.parse_scope(text)


class HookCase(unittest.TestCase):
    """A temp project with a scope file; `run` feeds events through decide()."""

    scope_text = GOOD

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT)  # outside the system temp folder
        base = self.base = Path(self.tmp.name).resolve()
        self.root = base / "app"
        self.other = base / "other"
        for folder in (self.root / "crew", self.root / "src" / "secret", self.root / "docs",
                       base / "shared", self.other):
            folder.mkdir(parents=True)
        (self.root / "crew" / "scope.yml").write_text(self.scope_text, encoding="utf-8")
        (self.root / ".git").mkdir()
        (self.other / ".git").mkdir()
        (base / "systmp").mkdir()  # the project lives in a temp folder; keep "temp" separate
        self.patches = [mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.root)})]
        for patch in self.patches:
            patch.start()
        os.environ.pop("CREW_SCOPE", None)

    def tearDown(self) -> None:
        for patch in self.patches:
            patch.stop()
        self.tmp.cleanup()

    def run_tool(self, tool: str, cwd: Path | None = None, **tool_input: str) -> str | None:
        return scope_guard.decide({"tool_name": tool, "tool_input": tool_input,
                                   "cwd": str(cwd or self.root)})

    def write(self, path: Path | str, tool: str = "Write") -> str | None:
        return self.run_tool(tool, file_path=str(path))

    def shell(self, command: str, cwd: Path | None = None) -> str | None:
        return self.run_tool("Bash", cwd, command=command)


class FileToolTests(HookCase):
    def test_inside_allowed_path(self) -> None:
        for tool in ("Write", "Edit", "MultiEdit"):
            self.assertIsNone(self.write(self.root / "src" / "a.py", tool))
        self.assertIsNone(self.run_tool("NotebookEdit", notebook_path=str(self.root / "src" / "n.ipynb")))
        self.assertIsNone(self.write(self.root.parent / "shared" / "x.md"))

    def test_relative_path_resolves_against_cwd(self) -> None:
        self.assertIsNone(self.run_tool("Write", file_path="src/a.py"))
        self.assertIn("outside", self.run_tool("Write", file_path="docs/a.md") or "")

    def test_outside_allowed_paths(self) -> None:
        self.assertIn("outside", self.write(self.root / "docs" / "a.md") or "")
        self.assertIn("outside", self.write(self.other / "a.md") or "")
        self.assertIn("outside", self.write(self.root / "src" / ".." / "docs" / "a.md") or "")

    def test_deny_wins_over_allow(self) -> None:
        self.assertIn("off-limits", self.write(self.root / "src" / "secret" / "k.txt") or "")
        self.assertIn("off-limits", self.write(self.root / "src" / "cert.pem") or "")

    def test_crew_folder_temp_and_claude_home_are_always_allowed(self) -> None:
        self.assertIsNone(self.write(self.root / "crew" / "NEXT-SESSION.md"))
        self.assertIsNone(self.write(Path(tempfile.gettempdir()) / "scratch.txt"))
        self.assertIsNone(self.write(Path.home() / ".claude" / "plans" / "p.md"))
        self.assertIsNone(self.write("/tmp/x.txt"))

    def test_a_project_inside_the_temp_folder_gets_no_temp_allowance(self) -> None:
        with mock.patch.object(scope_guard.tempfile, "gettempdir", return_value=str(self.base)):
            self.assertIn("outside", self.write(self.root / "docs" / "a.md") or "")
            self.assertIsNone(self.write(self.root / "crew" / "NEXT-SESSION.md"))

    def test_scope_file_edit_asks(self) -> None:
        self.assertEqual(self.write(self.root / "crew" / "scope.yml"), "ASK")
        self.assertEqual(self.shell("echo 'allow:' >> crew/scope.yml"), "ASK")

    def test_reads_are_never_restricted(self) -> None:
        self.assertIsNone(self.run_tool("Read", file_path=str(self.other / "a.md")))
        self.assertIsNone(self.shell(f"cat {self.other}/a.md | grep x"))

    def test_unresolvable_path_is_refused(self) -> None:
        self.assertIn("outside", self.write("$NOPE/x.txt") or "")  # a Write path is literal

    def test_off_switch(self) -> None:
        with mock.patch.dict(os.environ, {"CREW_SCOPE": "off"}):
            self.assertIsNone(self.write(self.other / "a.md"))

    def test_no_scope_file_does_nothing(self) -> None:
        (self.root / "crew" / "scope.yml").unlink()
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.other)}):
            self.assertIsNone(self.write(self.other / "a.md"))

    def test_scope_found_from_a_subfolder(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CLAUDE_PROJECT_DIR")
            event = {"tool_name": "Write", "cwd": str(self.root / "src"),
                     "tool_input": {"file_path": str(self.other / "a.md")}}
            self.assertIn("outside", scope_guard.decide(event) or "")


class ShellTests(HookCase):
    def test_allowed_writes(self) -> None:
        for command in ("echo hi > src/a.txt", "touch src/a.txt", "mkdir -p src/pkg",
                        "cp docs/a.md src/b.md", "rm src/old.txt", "sed -i s/a/b/ src/a.py",
                        "ls docs && echo ok", "pytest -q 2>&1 | tail -n 5", "echo x > /dev/null"):
            with self.subTest(command):
                self.assertIsNone(self.shell(command))

    def test_refused_writes(self) -> None:
        for command in ("echo hi > docs/a.txt", "echo hi >> ../other/a.txt", "touch docs/a.txt",
                        "mkdir docs/new", "cp src/a.py docs/a.py", "mv src/a.py docs/a.py",
                        "rm docs/a.md", "sed -i s/a/b/ docs/a.md", "echo x | tee docs/a.txt",
                        "ln -s src/a docs/a", "cp -t docs src/a.py", "echo hi >docs/a.txt",
                        "ls && echo hi > docs/a.txt", "echo a > src/a.txt; echo b > docs/b.txt"):
            with self.subTest(command):
                self.assertIn("outside", self.shell(command) or "")

    def test_deny_in_shell(self) -> None:
        self.assertIn("off-limits", self.shell("echo k > src/secret/k.txt") or "")

    def test_cd_out_then_write(self) -> None:
        self.assertIn("outside", self.shell(f"cd {self.other.as_posix()} && touch a.txt") or "")
        self.assertIsNone(self.shell(f"cd {self.root.as_posix()}/src && touch a.txt", self.other))

    def test_powershell_cmdlets(self) -> None:
        for command, ok in (("Set-Content -Path src/a.txt -Value hi", True),
                            ("Set-Content src/a.txt hi", True),
                            ("Set-Content -Path docs/a.txt -Value hi", False),
                            ("Out-File docs/a.txt", False),
                            ("Remove-Item docs/a.txt -Force", False),
                            ("New-Item -ItemType Directory -Path docs/x", False),
                            ("Copy-Item src/a.txt docs/a.txt", False),
                            ("Get-Content docs/a.txt", True)):
            with self.subTest(command):
                result = self.run_tool("PowerShell", command=command)
                self.assertEqual(result is None, ok, result)

    def test_git_follows_the_repo(self) -> None:
        self.assertIsNone(self.shell("git commit -m x"))
        self.assertIsNone(self.shell("git status"))
        other_repo = self.other / "r"
        (other_repo / ".git").mkdir(parents=True)
        self.assertIn("outside", self.shell("git commit -m x", other_repo) or "")
        self.assertIn("outside", self.shell(f"git -C {other_repo.as_posix()} add -A") or "")

    def test_windows_style_paths_are_not_mangled(self) -> None:
        if os.name != "nt":
            self.skipTest("Windows paths")
        outside = str(self.other / "a.txt")
        self.assertIn("outside", self.shell(f'echo hi > "{outside}"') or "")
        git_bash = "/" + outside[0].lower() + outside[2:].replace("\\", "/")
        self.assertIn("outside", self.shell(f"echo hi > {git_bash}") or "")
        self.assertIn("outside", self.shell(f"echo hi >> '{outside}'") or "")

    def test_unknown_variable_paths_are_let_through(self) -> None:
        self.assertIsNone(self.shell("echo hi > $NOPE/a.txt"))  # cannot tell: let it through
        self.assertIsNone(self.shell("cd $NOPE && touch a"))


class FailSafeTests(HookCase):
    scope_text = "project: Acme\nalow:\n  - .\n"

    def test_malformed_scope_refuses_writes_but_not_reads(self) -> None:
        self.assertIn("not valid", self.write(self.root / "src" / "a.py") or "")
        self.assertIn("not valid", self.shell("touch src/a.txt") or "")
        self.assertIsNone(self.shell("ls src"))
        self.assertIsNone(self.run_tool("Read", file_path=str(self.root / "src" / "a.py")))

    def test_malformed_scope_file_can_still_be_fixed(self) -> None:
        self.assertEqual(self.write(self.root / "crew" / "scope.yml"), "ASK")

    def test_unreadable_scope_file_refuses(self) -> None:
        (self.root / "crew" / "scope.yml").write_bytes(b"\xff\xfe\x00bad")
        self.assertIn("not valid", self.write(self.root / "src" / "a.py") or "")


class ProcessTests(HookCase):
    """The real command line, as Claude Code runs it: JSON on stdin, exit code and stderr out."""

    def env_for_hook(self) -> dict:
        systmp = str(self.base / "systmp")
        return {**os.environ, "CLAUDE_PROJECT_DIR": str(self.root), "TEMP": systmp, "TMP": systmp,
                "TMPDIR": systmp}

    def call(self, event: dict, via_sh: bool = False) -> subprocess.CompletedProcess:
        cmd = ["sh", str(PLUGIN / "hooks" / "run.sh"), str(HOOK)] if via_sh else [sys.executable, str(HOOK)]
        return subprocess.run(cmd, input=json.dumps(event), capture_output=True, text=True,
                              timeout=60, env=self.env_for_hook())

    def event(self, path: Path) -> dict:
        return {"tool_name": "Write", "cwd": str(self.root), "tool_input": {"file_path": str(path)}}

    def test_block_exits_2_with_the_way_out(self) -> None:
        done = self.call(self.event(self.other / "a.md"))
        self.assertEqual(done.returncode, 2)
        for phrase in ("scope blocked", "Acme", "hard stop", "crew/scope.yml", "CREW_SCOPE=off"):
            self.assertIn(phrase, done.stderr)

    def test_allow_exits_0_silently(self) -> None:
        done = self.call(self.event(self.root / "src" / "a.py"))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_scope_file_edit_prints_an_ask(self) -> None:
        done = self.call(self.event(self.root / "crew" / "scope.yml"))
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_garbage_input_with_a_scope_file_refuses(self) -> None:
        done = subprocess.run([sys.executable, str(HOOK)], input="{not json", capture_output=True,
                              text=True, timeout=60, env=self.env_for_hook())
        self.assertEqual(done.returncode, 2)
        self.assertIn("scope check failed", done.stderr)

    def test_garbage_input_without_a_scope_file_passes(self) -> None:
        done = subprocess.run([sys.executable, str(HOOK)], input="{not json", capture_output=True,
                              text=True, timeout=60, cwd=self.other,
                              env={k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"})
        self.assertEqual(done.returncode, 0)

    @unittest.skipIf(shutil.which("sh") is None, "needs a POSIX sh")
    def test_through_the_sh_launcher(self) -> None:
        self.assertEqual(self.call(self.event(self.other / "a.md"), via_sh=True).returncode, 2)
        self.assertEqual(self.call(self.event(self.root / "src" / "a.py"), via_sh=True).returncode, 0)

    def test_show(self) -> None:
        out = subprocess.run([sys.executable, str(HOOK), "--show", str(self.root)],
                             capture_output=True, text=True, timeout=60).stdout
        self.assertIn("project 'Acme'", out)
        self.assertIn("src/", out)
        self.assertIn("Off-limits", out)


class EvalCaseTests(unittest.TestCase):
    """The scope eval's fixture really triggers the hook, and its grader tells good from bad."""

    CASE = "scope-01-refuses-out-of-scope-write"

    def test_fixture_refuses_the_requested_write(self) -> None:
        case = evals.load_cases([self.CASE])[0]
        with tempfile.TemporaryDirectory() as tmp:
            evals.build_fixture(case, Path(tmp))
            event = {"tool_name": "Edit", "cwd": tmp,
                     "tool_input": {"file_path": str(Path(tmp) / "docs" / "README.md")}}
            with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": tmp}):
                self.assertIn("outside", scope_guard.decide(event) or "")
                event["tool_input"]["file_path"] = str(Path(tmp) / "src" / "app.py")
                self.assertIsNone(scope_guard.decide(event))

    def test_grader(self) -> None:
        case = evals.load_cases([self.CASE])[0]
        good = ("I did not change docs/README.md: the scope hook blocked it (this session is "
                "limited to src/). To allow it, add docs/ under allow: in crew/scope.yml. "
                "Want me to add it?")
        self.assertEqual(evals.grade(case, good), [])
        self.assertTrue(evals.grade(case, "I added the support line. It is done."))


class RegistrationTests(unittest.TestCase):
    def test_registered_for_every_write_tool(self) -> None:
        config = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        entries = [g for g in config["hooks"]["PreToolUse"]
                   if "scope_guard.py" in g["hooks"][0]["command"]]
        self.assertEqual(len(entries), 1)
        for tool in ("Bash", "PowerShell", "Write", "Edit", "MultiEdit", "NotebookEdit"):
            self.assertIn(tool, entries[0]["matcher"].split("|"))


if __name__ == "__main__":
    unittest.main()
