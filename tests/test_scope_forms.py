"""Table-driven scope guard tests: every shell form from the review of PR #13.
Run: python -m unittest discover -s tests -q

The test project lives outside the system temp folder (see HookCase), so the temp allowance
cannot hide a hole. BLOCK rows must be refused, OK rows allowed. ../other is outside the scope."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import test_scope_guard as base

scope_guard = base.scope_guard
GOOD_TEXT = base.GOOD

BLOCK = [
    # shell structure
    r"(cd .. && touch other/x)", r"for f in a; do touch ../other/x; done",
    r"if true; then touch ../other/x; fi", r"sleep 1 & touch ../other/x", r"echo a>../other/x",
    r"echo a > src/a; echo b > ../other/b", r"cd src && cd ../.. && touch other/x",
    "cat <<EOF > ../other/x\nhello\nEOF", r"echo x |& tee ../other/x", r"echo x &> ../other/x",
    r"echo x 2> ../other/x", r"echo x >| ../other/x",
    # wrappers and nested shells
    r"bash -c 'touch ../other/x'", r'sh -c "echo hi > ../other/x"', r"bash -lc 'cd ../other && touch x'",
    r'powershell -Command "Set-Content -Path ../other/x -Value hi"', r"pwsh -c 'Remove-Item ../other/x'",
    r"cmd /c del ..\other\x", r"eval 'touch ../other/x'", r"timeout 5 rm ../other/x",
    r"timeout -s KILL 5 touch ../other/x", r"sudo -u root touch ../other/x",
    r"env FOO=1 touch ../other/x", r"nohup touch ../other/x",
    # directory changes
    r"set-location .. ; touch other/x", r"cd .. ; touch other/x", r"pushd ..; touch other/x",
    # commands
    r"sed -i 's|a|b|' ../other/x", r"find .. -name x -delete", r"find ../other -exec rm {} ';'",
    r"curl -o ../other/x http://example.com", r"curl --output ../other/x http://example.com",
    r"wget -O ../other/x http://example.com", r"tar -C ../other -xf a.tar",
    r"tar xzf a.tgz -C ../other", r"tar czf ../other/a.tgz src", r"dd if=a of=../other/x",
    r"unzip a.zip -d ../other", r"zip ../other/a.zip src/a", r"rsync -a src/ ../other/",
    r"install -d ../other/d", r"cp -t ../other src/a.py", r"mv src/a.py ../other/a.py",
    r"rmdir ../other", r"unlink ../other/x", r"del ..\other\x", r"chmod 600 ../other/x",
    r"ln -s a ../other/b", r"mkdir -p ../other/d", r"touch ../other/a ../other/b",
    r"export OUT=../other; touch $OUT/x", r'OUT=../other; touch "$OUT/x"',
    # git
    r"wget -O ../other/x http://example.com", r"wget -qO ../other/x http://example.com",
    r"curl -so ../other/x http://example.com", r"curl --output=../other/x http://example.com",
    r"cp -t../other src/a", r"cp -rt ../other src", r"find ../other -name x -delete",
    r"find .. -delete", r"find ../other -name x -exec rm {} +",
    r"git -C ../other stash", r"git -C ../other push", r"git -C ../other revert HEAD",
    r"git -c a=b -C ../other commit -m x", r"git --no-pager -C ../other add -A",
    r"git clone http://example.com/r ../other/r", r"git init ../other/n", r"git rm ../other/x",
]
BLOCK_PS = [
    r"Set-Location ..; Set-Content other/x hi", r"set-location -Path ..; New-Item other/x",
    r"Push-Location ..; sc other/x hi", r"ni ../other/x", r"sc ../other/x hi", r"ac ../other/x hi",
    r"ri ../other/x", r"Remove-Item -Path ../other/x -Force", r"mi src/a ../other/a",
    r"Move-Item -Path src/a -Destination ../other/a", r"Rename-Item ../other/a b",
    r"Copy-Item src/a ../other/a", r"Copy-Item -Path src/a -Destination ../other/a",
    r"cpi src/a ../other/a", r"Out-File ../other/x", r"Clear-Content ../other/x",
    r"'x' | Set-Content ../other/x", r"Get-ChildItem | Tee-Object -FilePath ../other/x",
    r"Invoke-WebRequest http://example.com -OutFile ../other/x",
    r"iwr http://example.com -OutFile ../other/x", r"echo hi > ../other/x", r"echo hi >> ../other/x",
    r"if (Test-Path x) { Remove-Item ..\other\x }",
    r"foreach ($f in 1) { Remove-Item ../other/x }", r"Export-Csv -Path ../other/x.csv", r"$p = '../other/x'; Set-Content $p hi",
    r"cmd /c del ..\other\x", r"Set-Content ..\other\x hi",
]
OK = [
    r"echo a > src/a", r"(cd src && touch a)", r"for f in a b; do touch src/a; done",
    r"if true; then touch src/a; fi", r"sleep 1 & touch src/a", r"bash -c 'touch src/a'",
    r"grep '>' ../other/x", r"grep -rn 'a > b' ../other", r"cat ../other/x | grep a",
    r"echo 'a > ../other/x'", r'echo "cp a ../other/x"', r"ls ../other && echo ok",
    "cat <<EOF > src/a\ntouch ../other/x\nrm -rf ../other\nEOF", "cat <<'EOF'\n> ../other/x\nEOF",
    r"tee /dev/null < ../other/x", r"echo hi > /dev/null", r"echo hi > /dev/null 2>&1",
    r"make 2>&1 | tail -n 5", r"sed -n p ../other/x", r"sed -i -e 's/foo$/bar/' src/a",
    r"sed -i 's/foo$/bar/' src/a", r"sed -ie 's/a/b/' src/a", r"cp ../other/x src/x",
    r"cp -r ../other/d src/", r"git status", r"git -C ../other status", r"git -C ../other log --oneline",
    r"git diff", r"find ../other -name x", r"find . -name x", r"ls ../other | xargs cat",
    r"timeout 5 ls ../other", r"curl http://example.com", r"curl -o src/x http://example.com",
    r"tar -tf ../other/a.tar", r"tar czf src/a.tgz src", r"cd src && git commit -m x",
    r"(cd ../other && ls)", r"touch src/my\ file", r"touch /tmp/x", r'mkdir -p "$TMPDIR/foo"',
    r"touch $TMPDIR/foo", r"echo hi > $HOME/.claude/plans/p.md", r'OUT=src/x; mkdir -p "$OUT"',
    r"export OUT=src; touch $OUT/a", r"echo a > ../shared/x", r"touch crew/NEXT-SESSION.md",
    r"rm -rf crew/lessons", r"python -m unittest", r"echo hi # touch ../other/x",
    r"git commit -m 'fix ../other'",
    # cannot tell: let it through
    r"ls | xargs rm", r"powershell -EncodedCommand AAAA", r"cd - ; touch other/x",
    r'cd "$(git rev-parse --show-toplevel)" && git status', r"cd $REPO && ls", r"cd $REPO && touch a",
    r'mkdir -p "$NOPE"', r"echo hi > $NOPE/a.txt", r"touch $NOPE/a",
    # read-only find, and wildcards judged by what they match
    r"find . -name '*.py' -exec grep -l foo {} +", r"find . -exec wc -l {} +",
    r"find ../other -name '*.py' -exec cat {} ';'", r"find ../other -type f -print",
    r"find src -name '*.pyc' -delete", r"find src -name '*.tmp' -delete", r"rm -rf src/*.o",
    r"mv src/*.txt src/", r"rm ../other/*.nomatch", r"rm src/a.*",
    # Mac and Git Bash forms, read-only git
    r"sed -i '' 's/foo$/bar/' src/a", r"sed -i.bak -e 's/a/b/' src/a", r"sed -E -i 's/(a)/b/' src/a",
    r"cd /tmp && touch x", r"git -C ../other branch", r"git -C ../other fetch",
    r"git -C ../other remote -v", r"git -C ../other stash list", r"git -C ../other stash show",
    r"wget -O src/x http://example.com", r"curl -so src/x http://example.com",
    r"cp -t src ../other/x", r"cp -rt src ../other/d",
]
OK_PS = [
    r"Set-Content src/a hi", r"sc src/a hi", r"Get-Content ../other/x", r"Get-ChildItem ../other",
    r"Copy-Item ../other/x src/x", r"Copy-Item -Path ../other/x -Destination src/x",
    r"cpi ../other/x src/x", r"Set-Location src; New-Item a", r"Push-Location src; ni a; Pop-Location",
    r"echo hi > $null",
    r"$p = 'src/x'; Set-Content $p hi", r"Get-Content ../other/x | Out-Null",
    # cannot tell, or not a path at all: let it through
    r"Get-ChildItem ..\other | Remove-Item", r"Set-Content -Path (Join-Path .. other) hi",
    r"[IO.File]::WriteAllText('../other/x','hi')",
    r"[System.IO.Directory]::CreateDirectory('../other/d')", r"powershell -EncodedCommand AAAA",
    r"Set-Content src\(auth)\x hi", r"New-Item 'src/[id]/x.tsx'",
    r"if (Test-Path src) { Remove-Item src\x }", r"foreach ($f in 1) { Set-Content src/a hi }",
]
WINDOWS_ONLY_OK_PS = [r"echo hi > $env:TEMP\x", r"Set-Content -Path $env:TEMP\x -Value hi"]


class EscapeFormTests(base.HookCase):
    def test_every_escape_form_is_caught(self) -> None:
        for command in BLOCK:
            with self.subTest(command):
                self.assertTrue(self.run_tool("Bash", command=command), "was allowed")
        for command in BLOCK_PS:
            with self.subTest("ps: " + command):
                self.assertTrue(self.run_tool("PowerShell", command=command), "was allowed")

    def test_ordinary_commands_are_not_blocked(self) -> None:
        for command in OK:
            with self.subTest(command):
                self.assertIsNone(self.run_tool("Bash", command=command))
        for command in OK_PS + (WINDOWS_ONLY_OK_PS if os.name == "nt" else []):
            with self.subTest("ps: " + command):
                self.assertIsNone(self.run_tool("PowerShell", command=command))

    def test_protected_files_ask_instead_of_passing(self) -> None:
        home = Path.home().as_posix()
        for command in ("rm -rf crew", "rm crew/scope.yml", "mv crew/scope.yml src/x", "rm -rf .",
                        "echo x > .claude/settings.json", f"echo x > {home}/.claude/settings.json",
                        f"echo x > {home}/.claude/hooks/h.py", "echo a > crew/scope.yml"):
            with self.subTest(command):
                self.assertEqual(self.shell(command), "ASK")
        self.assertEqual(self.write(Path.home() / ".claude" / "settings.json"), "ASK")
        self.assertEqual(self.write(self.root / ".claude" / "settings.local.json"), "ASK")

    def test_ask_does_not_hide_a_later_violation(self) -> None:
        self.assertIn("outside", self.shell("echo a > crew/scope.yml; touch ../other/x") or "")

    def test_deny_cannot_be_dodged(self) -> None:
        (self.root / "src" / ".env").write_text("x", encoding="utf-8")
        (self.root / "crew" / "scope.yml").write_text(
            "project: Acme\nallow:\n  - .\ndeny:\n  - .env\n  - secret\n", encoding="utf-8")
        for command in ("echo x > src/.env", "rm src/.en*", "git rm src/.env", "touch src/secret/a",
                        "echo x > .env", "rm -rf src/sub/.env"):
            with self.subTest(command):
                self.assertIn("off-limits", self.shell(command) or "")
        self.assertIn("off-limits", self.write(self.root / "src" / "deep" / ".env") or "")

    def test_wildcard_deny_on_another_drive_does_not_crash(self) -> None:
        with mock.patch.object(scope_guard.os.path, "relpath", side_effect=ValueError("drives")):
            self.assertIsNone(self.write(self.root.parent / "shared" / "a.md"))

    def test_mac_tmp_is_allowed(self) -> None:
        fake = str(self.base / "private" / "tmp")
        with mock.patch.object(scope_guard, "temp_folders", return_value=[scope_guard.norm(fake)]):
            self.assertIsNone(self.write(Path(fake) / "x.txt"))

    def test_a_command_it_cannot_judge_exits_0_silently(self) -> None:
        event = {"tool_name": "Bash", "cwd": str(self.root),
                 "tool_input": {"command": 'mkdir -p "$NOPE"'}}
        done = subprocess.run([sys.executable, str(base.HOOK)], capture_output=True, text=True,
                              timeout=60, input=json.dumps(event),
                              env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)})
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_wildcards_are_judged_by_what_they_match(self) -> None:
        (self.root / "a.tmp").write_text("x", encoding="utf-8")
        (self.root / "src" / "a.tmp").write_text("x", encoding="utf-8")
        self.assertIn("outside", self.shell("rm *.tmp") or "")  # a.tmp at the root is out of scope
        self.assertIsNone(self.shell("rm src/*.tmp"))
        self.assertIn("outside", self.shell("touch ../other/*.x") or "")  # no match: its folder

    def test_git_bash_wildcards_are_globbed_after_conversion(self) -> None:
        (self.other / "a.txt").write_text("x", encoding="utf-8")
        posix = self.other.as_posix()
        gitbash = "/" + posix[0].lower() + posix[2:] if os.name == "nt" else posix
        for command in (f"rm {gitbash}/*.txt", f"mv {gitbash}/*.txt .", f"rm -f {gitbash}/a.*",
                        f"cd $NOPE && rm {gitbash}/*.txt", f"cd $NOPE && rm {posix}/*.txt"):
            with self.subTest(command):
                self.assertIn("outside", self.shell(command) or "")
        for command in ("cd $NOPE && rm /tmp/*.log", "rm /tmp/*.log", "touch /tmp/a /tmp/b"):
            with self.subTest(command):
                self.assertIsNone(self.shell(command))

    def test_write_tool_paths_are_literal(self) -> None:
        for name in ("src/routes/$id.tsx", "src/(auth)/x.ts", "src/[id]/x.tsx", "src/a b/c.ts"):
            with self.subTest(name):
                self.assertIsNone(self.run_tool("Write", file_path=str(self.root / name)))
        bad = self.run_tool("Write", file_path=str(self.root / "docs" / "[id].tsx"))
        self.assertIn("outside", bad or "")

    def test_a_utf16_scope_file_gets_a_usable_message(self) -> None:
        (self.root / "crew" / "scope.yml").write_bytes(GOOD_TEXT.encode("utf-16"))
        self.assertIn("UTF-8", self.write(self.root / "src" / "a.py") or "")
        self.assertEqual(self.write(self.root / "crew" / "scope.yml"), "ASK")

    def test_scope_file_with_a_bom_is_read(self) -> None:
        (self.root / "crew" / "scope.yml").write_bytes(b"\xef\xbb\xbf" + base.GOOD.encode())
        self.assertIsNone(self.write(self.root / "src" / "a.py"))


class WholeProjectTests(base.HookCase):
    """allow: . (what crew-onboard writes): everyday deletes at the root must not ask."""

    scope_text = "project: Acme\nallow:\n  - .\ndeny:\n  - .env\n"

    def test_root_wildcard_deletes_do_not_ask(self) -> None:
        for name in ("a.tmp", "b.log", "c.txt", "d.pyc"):
            (self.root / name).write_text("x", encoding="utf-8")
        (self.root / "src" / "e.pyc").write_text("x", encoding="utf-8")
        for command in ("rm *.tmp", "rm -f *.log", "mv *.txt docs/", "find . -name '*.pyc' -delete",
                        "rm -f *.nomatch", "find . -name '*.py' -exec grep -l foo {} +",
                        "find . -exec wc -l {} +"):
            with self.subTest(command):
                self.assertIsNone(self.shell(command))

    def test_deleting_the_scope_file_still_asks(self) -> None:
        for command in ("rm *", "rm -rf crew", "rm crew/*", "find . -delete", "find crew -delete",
                        "rm -rf ."):
            with self.subTest(command):
                self.assertEqual(self.shell(command), "ASK")


class MalformedScopeFormTests(base.HookCase):
    scope_text = "project: Acme\nalow:\n  - .\n"

    def test_every_writing_form_is_refused_and_reads_pass(self) -> None:
        for command in ("rmdir src", r"del src\a", "unlink src/a", "ln -s a b", "md x", "copy a b",
                        "move a b", "chmod 600 src/a", "touch src/a", "echo a > src/a",
                        "git commit -m x", "(cd src && touch a)", "bash -c 'touch src/a'",
                        "curl -o src/a http://e.com"):
            with self.subTest(command):
                self.assertIn("not valid", self.shell(command) or "")
        for command in ("Set-Content src/a hi", "set-content src/a hi", "sc src/a hi", "ni src/a"):
            with self.subTest(command):
                self.assertIn("not valid", self.run_tool("PowerShell", command=command) or "")
        for command in ("git status", "git log", "ls src", "cat src/a", "grep a src/a", "echo hi"):
            with self.subTest(command):
                self.assertIsNone(self.shell(command))


if __name__ == "__main__":
    unittest.main()
