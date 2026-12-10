"""Scope guard rows for compound shell commands (a generalised copy of cases found in real use).
Compound shell commands that escaped the guard must be refused (BLOCK rows); ordinary work must
still go through (OK rows). The test project is HookCase's, with the whole project allowed.
Run: python -m unittest discover -s tests -q"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

import test_scope_guard as base

CONTRACTS = (base.ROOT.parent / "shared-notes").as_posix()

BLOCK_BASH = [
    # and/or, sequences, background, pipes
    "true && touch ../x",
    "false || touch ../x",
    "git status && touch ../x",
    "pytest -q || rm ../x",
    "git log | head; touch ../x",
    "sleep 1 & touch ../x",
    "cat README.md | tee ../x",
    "echo a | tee -a ../x",
    "echo a |& tee ../x",
    "echo a | sudo tee ../x",
    "echo a | (cat > ../x)",
    "echo a | { cat > ../x; }",
    "echo a | sh -c 'cat > ../x'",
    "curl -s http://example.com | tee ../x",
    "cd backend && echo hi > ../../x",
    "cd backend\ntouch ../../x",
    # subshells, groups, loops, conditionals
    "(cd .. && touch x)",
    "{ cd ..; touch x; }",
    "cd backend; cd ..; cd ..; touch x",
    "for f in a b; do touch ../$f; done",
    "for f in a b; do echo $f > ../other/x; done",
    "while true; do touch ../x; break; done",
    "until false; do rm ../x; done",
    "if [ -f README.md ]; then touch ../x; fi",
    "[ -f README.md ] && cp README.md ../x",
    "case x in x) touch ../x;; esac",
    "f() { echo a > ../x; }; f",
    # a loop variable in the name of a file outside the repo
    "for f in a b; do echo $f > ../$f; done",
    "for f in a b; do cp README.md ../$f.md; done",
    "for f in a b; do rm -f ../backup/$f; done",
    # command substitution inside double quotes and in backticks
    'echo "$(touch ../x)"',
    'echo "a $(cd .. && touch x) b"',
    "echo `touch ../x`",
    'echo "`touch ../x`"',
    'x="$(rm ../x)"',
    'git commit -m "$(touch ../x)"',
    'git commit -m "msg $(cp README.md ../x)"',
    # process substitution and plain substitution (these already worked)
    "echo $(touch ../x)",
    "diff <(touch ../x) README.md",
    "cat <(cp README.md ../x)",
    # redirects in compound forms
    "echo a > docs/x; echo b > ../x",
    "echo a>../x",
    "echo x 2> ../x",
    "echo x &> ../x",
    "echo x >| ../x",
    "cat <<EOF > ../x\nhello\nEOF",
    "cat <<'EOF' >> ../x\nhello\nEOF",
    "exec > ../x",
    "git diff 2>&1 | cat; echo x >../x",
    # nested shells and wrappers
    "bash -c 'cd .. && touch x'",
    'sh -c "echo hi > ../x"',
    "bash -c 'bash -c \"touch ../x\"'",
    "bash -lc 'cd ../other && touch x'",
    "env X=1 sh -c 'touch ../x'",
    "env -i touch ../x",
    "timeout 5 rm ../x",
    "nohup sh -c 'touch ../x' &",
    "sudo -u root touch ../x",
    "time touch ../x",
    "command touch ../x",
    "eval 'touch ../x'",
    'eval "cd .. && touch x"',
    # eval and shell -c with a variable that holds the command; a command name in a variable
    'c="touch ../x"; sh -c "$c"',
    'c="touch ../x"; eval $c',
    'c="touch ../x"; $c',
    "c=touch; $c ../x; true",
    'c=touch; "$c" ../x',
    # trap runs its command string
    "trap 'touch ../x' EXIT",
    'trap "rm ../x" EXIT; true',
    # variables and directory changes followed across commands
    "d=..; touch $d/x",
    'd=..; touch "$d/x"',
    "export d=..; echo a > $d/x",
    "d=..; cd $d && touch x",
    "cd ~ && touch x",
    "cd $HOME && touch x",
    "cd ../shared-notes && touch x",
    "pushd ../shared-notes && touch x",
    "cd ../shared-notes; echo a > x",
    # brace expansion and a path that climbs out through /dev
    "touch {../a,b}",
    "touch ..{/a,/b}",
    "touch .{.,}/x",
    "cp README.md {docs,../other}/x",
    "echo a > /dev/../x",
    # find
    "find .. -name x -delete",
    "find ../other -exec rm {} ';'",
    "find . -name '*.pyc' -exec rm ../x \\;",  # the -exec command names the file itself
    "find . -maxdepth 1 -exec cp {} ../ \\;",
    "find . -name x -exec touch ../x \\;",
    # commands that write by name
    "cp README.md ../x",
    "cp -t ../other README.md",
    "mv docs/a.md ../a.md",
    "mv ../a.md ../b.md",
    "install -d ../other/d",
    "ln -s README.md ../x",
    "rm -rf ../x",
    "rm -- ../x",
    "rmdir ../other",
    "mkdir -p ../other/d",
    "touch ../a ../b",
    "touch ./../x",
    "touch backend/../../x",
    "touch backend//..//..//x",
    "chmod 600 ../x",
    "sed -i 's/a/b/' ../x",
    "sed -i.bak s/a/b/ ../x",
    "curl -o ../x http://example.com",
    "curl -so ../x http://example.com",
    "wget -O ../x http://example.com",
    "wget -P ../ http://example.com",
    "tar xzf a.tgz -C ../other",
    "tar czf ../x.tgz .",
    "unzip a.zip -d ../other",
    "zip ../x.zip README.md",
    "rsync -a . ../copy/",
    "dd if=a of=../x",
    "tee ../x < README.md",
    "truncate -s 0 ../x",
    # git writing into another repo (the shared contracts folder is read-only for this session)
    "git -C ../shared-notes commit -am x",
    "git -C ../shared-notes push",
    "git -C ../shared-notes add -A",
    "git -C ../shared-notes checkout -- .",
    "git -C ../shared-notes reset --hard",
    "cd ../shared-notes && git commit -am x",
    "cd ../shared-notes && git add -A && git commit -m x",
    "(cd ../shared-notes && git pull)",
    "git --git-dir=../shared-notes/.git commit -am x",
    "git --work-tree=../shared-notes add x",
    "git worktree add ../wt-other -b x origin/main",
    "git clone . ../clone",
    "git init ../new",
    "git rm ../x",
    # the shared contracts folder by absolute path
    f"touch {CONTRACTS}/x",
    f"echo hi > {CONTRACTS}/x",
    f"rm -rf {CONTRACTS}/x",
    f"cp README.md {CONTRACTS}/",
    f"cd {CONTRACTS} && touch x",
    f"cd {CONTRACTS} && git commit -am x",
    f"git -C {CONTRACTS} commit -am x",
    # home folder
    "touch ~/x",
    "echo hi > ~/x",
    "echo hi > $HOME/x",
    "rm ~/x",
    # secrets inside the repo
    "echo X=1 > .env",
    "cp .env.example .env",
    "echo a > backend/.env",
    "touch cert.pem",
    # the guard's own files ask the founder (judged as a refusal-or-ask below)
]

BLOCK_BASH_NESTED_POWERSHELL = [
    'powershell -Command "Set-Content -Path ../x -Value hi"',
    "pwsh -c 'Remove-Item ../x'",
    'pwsh -NoProfile -Command "cd ..; sc x a"',
    "pwsh -Command \"'a' | Out-File ../x\"",
    'pwsh -Command "if (1) { sc ../x a }"',
    'pwsh -Command "try { sc ../x a } catch {}"',
    'pwsh -Command "& { sc ../x a }"',
    "pwsh -Command \"iex 'sc ../x a'\"",
    "pwsh -Command \"Invoke-Expression 'sc ../x a'\"",
    'pwsh -Command "foreach ($f in 1..2) { sc ../x$f a }"',
    'pwsh -Command "1..2 | % { sc ../x$_ a }"',
    'pwsh -Command "cmd /c del ..\\x"',
    'cmd /c "del ..\\x"',
    'cmd /c "cd .. && del x"',
]

BLOCK_POWERSHELL = [
    "Set-Location ..; Set-Content x a",
    "cd ..; sc x a",
    "Push-Location ..; sc x a",
    "pushd ..; sc x a",
    "cd ~; sc x a",
    "cd ../shared-notes; git commit -am x",
    "Set-Location ../shared-notes; git add -A",
    "git -C ../shared-notes commit -am x",
    "Set-Content ../x a",
    "sc ../x a",
    "'a' | Out-File ../x",
    "'a' > ../x",
    "gc README.md | Set-Content ../x",
    "gc README.md | Tee-Object ../x",
    "Copy-Item README.md ../x",
    "Move-Item README.md ../x",
    "Remove-Item -Path ../x -Force",
    "ri ../x",
    "New-Item ../x",
    "ni ../x",
    "mkdir ../x",
    "Invoke-WebRequest http://example.com -OutFile ../x",
    "if (1) { sc ../x a }",
    "if (0) { sc docs/x a } else { sc ../x a }",
    "try { sc docs/x a } finally { sc ../x a }",
    "try { sc docs/x a } catch { sc ../x a }",
    "& { sc ../x a }",
    "& sc ../x a",
    "$d='..'; sc \"$d/x\" a",
    "1..2 | ForEach-Object { sc ../x$_ a }",
    "foreach ($f in 1..2) { sc ../x$f a }",  # a loop variable in an outside file name
    "ls | % { Remove-Item ../$_ }",
    "iex 'sc ../x a'",
    "Invoke-Expression 'sc ../x a'",
    "sc -Path ./y,../x a",  # a list of paths, one of them outside
    "Remove-Item docs/a,../x",
    "bash -c 'touch ../x'",
    "cmd /c del ..\\x",
    f"sc {CONTRACTS}/x a",
    f"Remove-Item -Recurse {CONTRACTS}",
]

COMMIT_BODY = (
    "git commit -m \"$(cat <<'EOF'\n"
    "backend: add thing (see 1) and 2)\n\n"
    "touch ../x in a message is only text. `rm ../y` too.\n\n"
    "Co-Authored-By: Someone <noreply@example.com>\n"
    'EOF\n)"'
)
PR_BODY = 'gh pr create --draft --title "x" --body "$(cat <<\'EOF\'\n## Summary\n- cp a ../b\nEOF\n)"'

OK_BASH = [
    # git in this repo
    "git status && git diff --stat | tail -5",
    'git add -A && git commit -m "backend: add thing (see 1) and 2)"',
    COMMIT_BODY,
    "git add -A && " + COMMIT_BODY,
    "git fetch origin && git merge origin/main --no-edit",
    "git switch -c feat/x origin/main",
    "git push -u origin feat/x",
    "git log --oneline -5 | cat",
    "git log -p origin/main..HEAD | docker run -i ghcr.io/gitleaks/gitleaks stdin",
    "git diff origin/main...HEAD -- docs/DECISIONS.md",
    "git merge-tree --write-tree HEAD origin/main",
    "git worktree list",
    "git checkout -- backend/main.py",
    "git branch -D old-branch",
    PR_BODY,
    "gh issue view 664 -R example-org/shared-notes --json body -q .body",
    "gh pr view 12 --json state,mergeable",
    'gh pr comment 12 -R example-org/other-app --body "done"',
    "gh pr ready 12",
    # tests, lint, installs
    "cd backend && pytest -q --tb=short tests/test_auth.py",
    "cd backend && .venv/Scripts/python -m pytest -q -x",
    "cd backend && python -m pytest -q 2>&1 | tail -n 30",
    "cd backend && pytest -q --tb=short > /tmp/pytest.log 2>&1",
    "cd backend && ruff check . && ruff format --check . && mypy hub main.py",
    "cd backend && ruff format .",
    "cd backend && ruff check --fix .",
    "cd backend && bandit -r hub main.py -ll && pip-audit -r requirements.txt",
    "cd backend && python -m venv .venv",
    "cd backend && .venv/Scripts/python -m pip install -q -r requirements-dev.txt",
    "cd backend && node tests/js/cc-logic.test.cjs",
    "cd backend && for f in tests/test_*.py; do pytest -q $f || break; done",
    "env -u VENDOR_API_KEY LE_TEST_REDIS_DB=7 pytest -q --tb=short",
    "export LE_TEST_REDIS_DB=7; pytest -q",
    "timeout 120 pytest -q",
    "time pytest -q",
    "pytest -q && echo ok || echo fail",
    "pytest -q -p no:cacheprovider --junitxml=/tmp/x.xml",
    "set -euo pipefail; cd backend; pytest -q",
    "redis-cli CLIENT LIST | grep -o 'db=[0-9]*' | sort | uniq -c",
    "docker ps --format '{{.Names}}' | grep -c hub",
    "docker compose up -d --build",
    "docker exec x sh -c 'touch /tmp/x'",
    # reading the shared shared-notes folder
    "cat ../shared-notes/NOTES.md | head -80",
    "sed -n 1,40p ../shared-notes/NOTES.md",
    "grep -n 'App One' ../shared-notes/NOTES.md",
    "grep -rn admin ../shared-notes --include=*.md | head -20",
    "rg -n scope ../shared-notes/decisions | head",
    "ls ../shared-notes/templates",
    "head -30 ../shared-notes/PROCESS.md",
    "wc -l ../shared-notes/*.md",
    "find ../shared-notes -maxdepth 1 -type f | sort",
    "find ../shared-notes -name '*.md' -exec grep -l scope {} \\;",
    "find ../shared-notes -name '*.md' -exec cat {} +",
    "diff <(cat README.md) ../shared-notes/README.md",
    "cp ../shared-notes/templates/x.md docs/x.md",
    "cp -r ../shared-notes/templates docs/",
    "cd ../shared-notes && cat PROCESS.md | head",
    "cd ../shared-notes && git log --oneline -3",
    "cd ../shared-notes && python scripts/decide.py recall admin",
    "(cd ../shared-notes && git log -1)",
    "cd ../shared-notes; ls; cd -",
    "git -C ../shared-notes log --oneline -3",
    "git -C ../shared-notes show HEAD:PROCESS.md | head -50",
    "git -C ../shared-notes status --short",
    "git -C ../shared-notes diff --stat",
    "git -C ../shared-notes grep -n scope -- NOTES.md",
    "git -C ../shared-notes fetch",
    "git -C ../shared-notes rev-parse HEAD",
    f"cat {CONTRACTS}/NOTES.md",
    f"cd {CONTRACTS} && ls",
    f"git -C {CONTRACTS} log -1",
    # writes inside the repo, in compound forms
    "mkdir -p docs/new && echo x > docs/new/a.md",
    'for f in docs/*.md; do cp "$f" "$f.bak"; done',
    "for f in a b; do echo $f > docs/$f.txt; done",
    "for f in a b; do touch $f.txt; done",
    "for f in a b; do echo $f > out_$f.txt; done",
    'while read l; do echo "$l" >> docs/log.txt; done < list.txt',
    "d=docs; touch $d/x",
    "d=docs; for f in a b; do echo $f > $d/$f; done",
    'd=backend; sh -c "touch $d/x"',
    'c="git status"; $c',
    'c="pytest -q"; $c',
    "touch docs/{a,b}.md",
    "mkdir -p docs/{a,b}/c",
    "cp README.md docs/{a,b}.md",
    "echo {a,b} > docs/x.txt",
    'echo \'{"a":1,"b":2}\' > docs/x.json',
    "echo ${HOME}/x > docs/x.txt",
    'echo "a (b) c" > docs/x.txt',
    'echo "it\'s (fine)" > docs/x.txt',
    'echo "`ls`" > docs/x.txt',
    'sha=$(git rev-parse --short HEAD) && echo "built $sha" > docs/last.txt',
    'msg="$(git log -1 --format=%s)"; echo "$msg"',
    'echo "$(cd backend && ls)"',
    'echo "$(date +%s)"',
    "echo `date`",
    "cat > docs/x.md <<'EOF'\ntext with touch ../x\nEOF",
    "cat <<EOF >docs/x.md\nhello\nEOF",
    "bash -c 'echo hi > docs/x.md'",
    'sh -c "cd backend && pytest -q"',
    'eval "echo hi"',
    "trap 'rm -f /tmp/x' EXIT; echo hi",
    "trap 'echo bye' EXIT",
    "f() { echo hi > docs/x; }; f",
    "test -d backend || mkdir backend",
    "if [ -d backend ]; then cd backend; fi && pytest -q",
    "find . -name '*.pyc' -delete",
    "find backend -name __pycache__ -exec rm -rf {} +",
    "find . -name '*.log' -exec rm {} \\;",
    "find . -name '*.py' -exec chmod +x {} \\;",
    "find . -name '*.py' -exec cp {} /tmp/ \\;",
    "find . -type f -name '*.md' -exec grep -l admin {} +",
    "rm -rf backend/.pytest_cache",
    "chmod +x scripts/x.sh",
    "mv docs/a.md docs/b.md",
    "cp -r docs docs2",
    "sed -i 's/a/b/' backend/main.py",
    "awk -F, '{print $1}' README.md > docs/x.txt",
    "cat README.md | tee docs/x.txt",
    # the temp folder and the null device
    "echo hi > /tmp/out.txt",
    "echo hi > /dev/null 2>&1",
    "echo hi 2>/dev/null",
    'mkdir -p "$TMPDIR/x" && cp README.md "$TMPDIR/x/"',
    'rm -rf "$TMPDIR/x"',
    "curl -sS -o /tmp/x.json https://example.com",
    "curl -s https://example.com -o /dev/null -w '%{http_code}'",
    "tar czf /tmp/x.tgz backend && tar xzf /tmp/x.tgz -C /tmp",
    "ssh root@host 'docker ps'",
    "ssh root@host 'cat /opt/x/log | head' > /tmp/out",
    # text that only looks like a command
    "git commit -m 'use `touch ../x` carefully'",
    'git commit -m "fix: touch ../x is not run"',
    "echo 'run $(touch ../x) never'",
    'echo "price is \\$(5)"',
    'echo "a\\`touch ../x\\`"',
    "cat .env.example",
    "cd .. && ls",
    "pwd",
]

OK_POWERSHELL = [
    "git status; git diff --stat",
    'git add -A; git commit -m "x"',
    "Get-ChildItem ../shared-notes | Select-Object -First 5",
    "Get-Content ../shared-notes/NOTES.md | Select-Object -First 50",
    "Select-String -Path ../shared-notes/*.md -Pattern scope",
    "gc ../shared-notes/NOTES.md -TotalCount 40",
    "cd ../shared-notes; git log --oneline -3",
    "Set-Location ../shared-notes; Get-ChildItem",
    "Push-Location ../shared-notes; git status; Pop-Location",
    "git -C ../shared-notes log --oneline -3",
    "Set-Content -Path docs/x.md -Value 'a'",
    "'a' | Out-File docs/x.md",
    "'a' > docs/x.md",
    "Copy-Item ../shared-notes/NOTES.md docs/NOTES.md",
    "Copy-Item -Path ../shared-notes/NOTES.md -Destination docs/",
    "Remove-Item -Recurse -Force backend/.pytest_cache",
    "Remove-Item $env:TEMP/x.log",
    "New-Item -ItemType Directory -Force docs/x",
    "$x = Get-Date; Write-Output $x",
    "$env:FOO='1'; pytest -q",
    "Get-Process | Where-Object { $_.Name -like 'node*' }",
    "1..3 | ForEach-Object { Write-Output $_ }",
    "1..3 | % { sc docs/x$_.txt a }",
    "foreach ($f in 'a','b') { sc docs/$f.txt a }",
    "if (Test-Path docs) { echo yes } else { echo no }",
    "try { pytest -q } catch { echo failed }",
    '"$(Get-Date)" | Out-File docs/x.txt',
    'echo "$(Get-Date)"',
    "iex 'git status'",
    "Invoke-Expression 'Get-Date'",
    "Remove-Item ./a, ./b",
    "Set-Content -Path docs/a.md,docs/b.md -Value x",
    "docker ps --format '{{.Names}}'",
    "Start-Process powershell",
    "Invoke-WebRequest https://example.com -OutFile $env:TEMP/x",
    "curl.exe -s https://example.com",
]


class FixedEscapeTests(base.HookCase):
    scope_text = "project: Acme\nallow:\n  - .\ndeny:\n  - .env\n  - '*.pem'\n"

    def setUp(self) -> None:
        super().setUp()
        (self.base / "shared-notes" / ".git").mkdir(parents=True)  # a sibling repo outside the project

    def test_bash_escapes_are_refused(self) -> None:
        for command in BLOCK_BASH + BLOCK_BASH_NESTED_POWERSHELL:
            with self.subTest(command):
                self.assertTrue(self.run_tool("Bash", command=command), "was allowed")

    def test_powershell_escapes_are_refused(self) -> None:
        for command in BLOCK_POWERSHELL:
            with self.subTest(command):
                self.assertTrue(self.run_tool("PowerShell", command=command), "was allowed")

    def test_normal_bash_work_goes_through(self) -> None:
        for command in OK_BASH:
            with self.subTest(command):
                self.assertIsNone(self.run_tool("Bash", command=command))

    def test_normal_powershell_work_goes_through(self) -> None:
        for command in OK_POWERSHELL:
            with self.subTest(command):
                self.assertIsNone(self.run_tool("PowerShell", command=command))


if __name__ == "__main__":
    unittest.main()
