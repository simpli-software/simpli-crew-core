"""Tests for the guard's open-PR branch delete check. Run: python -m unittest discover -s tests -q"""

from __future__ import annotations

import io
import subprocess
import sys
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "simpli-crew-core" / "hooks"))
sys.path.insert(0, str(ROOT / "tests"))

import guard  # noqa: E402
from test_phase2 import ProjectCase  # noqa: E402

DELETES = [
    "git branch -D feat/x",
    "git branch -d feat/x",
    "git branch -df feat/x",
    "git branch --delete feat/x",
    "git -C sub branch -D feat/x",
    "git push origin --delete feat/x",
    "git push --delete origin feat/x",
    "git push origin :feat/x",
    "gh api -X DELETE repos/acme/app/git/refs/heads/feat/x",
    "gh api repos/acme/app/git/refs/heads/feat/x --method DELETE",
]


def gh_result(stdout: str = "[]", code: int = 0) -> mock.Mock:
    return mock.Mock(return_value=subprocess.CompletedProcess([], code, stdout, ""))


class OpenPrDeleteTests(ProjectCase):
    founder = "- guard: on\n"

    def bash(self, command: str) -> str | None:
        return guard.decide({"tool_name": "Bash", "tool_input": {"command": command},
                             "cwd": str(self.project)})

    def test_refused_when_a_pr_is_open(self) -> None:
        for command in DELETES:
            with self.subTest(command=command), mock.patch(
                    "guard.subprocess.run", gh_result('[{"number": 7}]')) as run:
                reason = self.bash(command)
                self.assertIn("open pull request", reason)
                self.assertIn("feat/x", reason)
                self.assertEqual(run.call_args.args[0][:6],
                                 ["gh", "pr", "list", "--head", "feat/x", "--state"])
                self.assertEqual(run.call_args.kwargs["timeout"], 5)

    def test_gh_api_looks_up_the_named_repo(self) -> None:
        with mock.patch("guard.subprocess.run", gh_result()) as run:
            self.bash("gh api -X DELETE repos/acme/app/git/refs/heads/feat/x")
        self.assertEqual(run.call_args.args[0][-2:], ["-R", "acme/app"])

    def test_allowed_when_no_pr_is_open(self) -> None:
        for command in DELETES:
            with self.subTest(command=command), mock.patch(
                    "guard.subprocess.run", gh_result("[]")):
                self.assertIsNone(self.bash(command))

    def test_fails_open_with_a_warning_when_gh_is_unavailable(self) -> None:
        failures = [mock.Mock(side_effect=FileNotFoundError("gh")),
                    mock.Mock(side_effect=subprocess.TimeoutExpired("gh", 5)),
                    gh_result("", 1),
                    gh_result("not json")]
        for failure in failures:
            with self.subTest(failure=failure), mock.patch("guard.subprocess.run", failure):
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertIsNone(self.bash("git branch -D feat/x"))
                self.assertIn("could not check", err.getvalue())

    def test_names_are_stripped_and_every_branch_is_looked_up(self) -> None:
        def only_feat_x(cmd: list[str], **_: object) -> subprocess.CompletedProcess:
            found = cmd[cmd.index("--head") + 1] == "feat/x"
            return subprocess.CompletedProcess(cmd, 0, '[{"number": 7}]' if found else "[]", "")

        for command in ("git push origin --delete a feat/x",
                        "git push origin --delete refs/heads/feat/x",
                        "git push origin :refs/heads/feat/x",
                        "git branch -D 'feat/x'",
                        "git fetch && git branch -D feat/x"):
            with self.subTest(command=command), mock.patch(
                    "guard.subprocess.run", side_effect=only_feat_x) as run:
                self.assertIn("feat/x", self.bash(command))
                heads = [c.args[0][c.args[0].index("--head") + 1] for c in run.call_args_list]
                self.assertIn("feat/x", heads)

    def test_force_flag_does_not_skip_the_check(self) -> None:
        with mock.patch("guard.subprocess.run", gh_result('[{"number": 7}]')):
            self.assertIsNotNone(self.bash("git push -f origin :feat/x"))

    def test_fail_open_does_not_skip_later_segments(self) -> None:
        with mock.patch("guard.subprocess.run", side_effect=FileNotFoundError("gh")), \
                redirect_stderr(io.StringIO()):
            self.assertIn(".env", self.bash("git branch -D feat/x && cat .env"))

    def test_other_branch_commands_do_not_call_gh(self) -> None:
        for command in ("git branch", "git branch feat/x", "git branch --list 'feat/*'",
                        "git branch -r", "git branch -dr origin/feat/x", "git branch -m a b",
                        "git push -u origin feat/x", "git push origin feat/x:feat/x",
                        "gh api repos/acme/app/git/refs/heads/feat/x",
                        "gh api -X POST repos/acme/app/git/refs"):
            with self.subTest(command=command), mock.patch("guard.subprocess.run") as run:
                self.assertIsNone(self.bash(command))
                run.assert_not_called()
