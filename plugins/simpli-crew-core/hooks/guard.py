"""Simpli Crew guard: a PreToolUse hook that stops risky commands and secret-looking writes.

Active only in projects with crew/FOUNDER.md (set up by /simpli-crew-core:crew-onboard).
Blocks, with a reason, and tells the agent to stop and ask the founder:
  - git push to main or master (including a bare `git push` while on main), and force pushes
  - deleting a branch that has an open pull request (git branch -d/-D, git push --delete or
    :branch, gh api -X DELETE .../git/refs/heads/...), looked up with gh; if gh is missing,
    signed out or slow (5 s), it warns on stderr and lets the command through
  - printing .env or credential files, or dumping the whole environment
  - recursive deletes outside the project, of the home folder or root, or of unresolved paths
  - secret-looking text (live API keys, private keys, tokens) written into files
  - any command matching a `- block: <regex>` line in crew/FOUNDER.md (spend or send CLIs)

Changes to crew/FOUNDER.md or crew/memory/ok-* ask the founder to confirm. Each block is also
logged to crew/lessons/_pending.md (see lesson_capture.py).

Switch off with `- guard: off` in crew/FOUNDER.md or CREW_GUARD=off. `- main-branch: trunk`
names another protected branch. Errors inside the hook let the call through (fail open).
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

from crewlib import SECRET_PATTERNS, find_project, founder_lines, setting, switched_off
from lesson_capture import record

SHELL_TOOLS = ("Bash", "PowerShell")
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")

ENV_FILE = r"(^|[\s/\\'\"])\.env(\.[A-Za-z0-9_-]+)?(?=$|[\s'\";|&])"
READERS = r"\b(cat|type|less|more|head|tail|bat|nl|strings|xxd|od|Get-Content|gc)\b"


def protected_branches(lines: list[str]) -> set[str]:
    return {"main", "master", *setting(lines, "main-branch")}


def current_branch(cwd: Path) -> str:
    try:
        out = subprocess.run(["git", "symbolic-ref", "--short", "HEAD"], cwd=cwd,
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


GIT_PUSH = re.compile(r"\bgit((?:\s+-[Cc]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*)\s+push\b")


def check_push(segment: str, cwd: Path, protected: set[str]) -> str | None:
    match = GIT_PUSH.search(segment)
    if not match:
        return None
    if re.search(r"(\s--force(-with-lease)?\b|\s-f\b|\s\+\S+)", segment[match.end():]):
        return "force push"
    if c_dir := re.search(r"-C\s+(\S+)", match.group(1)):
        target_dir = Path(c_dir.group(1).strip("'\""))
        cwd = target_dir if target_dir.is_absolute() else cwd / target_dir
    args = [a for a in segment[match.end():].split() if not a.startswith("-")]
    refspecs = args[1:]  # args[0] is the remote
    for ref in refspecs:
        target = ref.split(":")[-1].removeprefix("refs/heads/")
        if target == "HEAD":
            target = current_branch(cwd)
        if target in protected:
            return f"push to {target}"
    if not refspecs and current_branch(cwd) in protected:
        return f"push while on {current_branch(cwd)}"
    return None


GIT_BRANCH = re.compile(r"\bgit((?:\s+-[Cc]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*)\s+branch\b")
GH_REF_DELETE = re.compile(r"git/refs/heads/([^\s'\"?]+)")


def has_open_pr(branch: str, cwd: Path, repo: str = "") -> bool:
    """True when gh finds an open PR for the branch. If gh is missing, signed out or slow, warn
    on stderr and return False (fail open): a guard that cannot look must not trap the session."""
    cmd = ["gh", "pr", "list", "--head", branch, "--state", "open", "--json", "number"]
    if repo:
        cmd += ["-R", repo]
    try:
        out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=5)
        if out.returncode == 0:
            return bool(json.loads(out.stdout or "[]"))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    print("simpli-crew guard: could not check for an open pull request (gh missing, signed "
          "out or slow); allowing the branch delete", file=sys.stderr)
    return False


def deleted_branches(segment: str, cwd: Path) -> tuple[list[str], Path, str]:
    """The branches a command deletes, the folder to look them up in, and the repo for gh api."""
    for pattern, kind in ((GIT_BRANCH, "branch"), (GIT_PUSH, "push")):
        match = pattern.search(segment)
        if not match:
            continue
        if c_dir := re.search(r"-C\s+(\S+)", match.group(1)):
            target_dir = Path(c_dir.group(1).strip("'\""))
            cwd = target_dir if target_dir.is_absolute() else cwd / target_dir
        rest = segment[match.end():].split()
        args = [a for a in rest if not a.startswith("-")]
        if kind == "branch":
            delete = any(re.fullmatch(r"-[a-zA-Z]*[dD][a-zA-Z]*|--delete", a) for a in rest)
            remote = any(re.fullmatch(r"-[a-zA-Z]*r[a-zA-Z]*|--remotes", a) for a in rest)
            return (args if delete and not remote else []), cwd, ""
        if any(a in ("--delete", "-d") for a in rest):
            return args[1:], cwd, ""  # args[0] is the remote
        return [a[1:] for a in args[1:] if a.startswith(":")], cwd, ""
    if re.search(r"\bgh\s+api\b", segment) and re.search(
            r"(-X|--method)[\s=]*DELETE\b", segment, re.IGNORECASE):
        if ref := GH_REF_DELETE.search(segment):
            repo = re.search(r"repos/([^/\s]+/[^/\s]+)/git/refs", segment)
            return [ref.group(1)], cwd, repo.group(1) if repo else ""
    return [], cwd, ""


def check_branch_delete(segment: str, cwd: Path) -> str | None:
    """Refuse deleting a branch that has an open PR: `git branch -d/-D`, `git push --delete`
    or `:<branch>`, and `gh api -X DELETE .../git/refs/heads/<branch>`."""
    branches, folder, repo = deleted_branches(segment, cwd)
    for name in branches:
        name = name.strip("'\"").removeprefix("refs/heads/")
        if name and has_open_pr(name, folder, repo):
            return (f"deleting branch {name}, which has an open pull request (deleting it "
                    "would close the PR; wait until it is merged)")
    return None


def check_env_print(segment: str) -> str | None:
    if re.search(READERS, segment, re.IGNORECASE) and re.search(ENV_FILE, segment):
        if not re.search(r"\.env\.(example|sample|template)\b", segment):
            return "printing a .env file"
    if re.search(r"(^|[;&|]\s*)(printenv|env|set|Get-ChildItem\s+env:|gci\s+env:)\s*$",
                 segment.strip(), re.IGNORECASE):
        return "dumping the whole environment"
    if re.search(READERS + r".*(credentials|\.npmrc|\.netrc|id_rsa|id_ed25519|\.pem\b)",
                 segment, re.IGNORECASE):
        return "printing a credentials file"
    return None


def check_delete(segment: str, project: Path) -> str | None:
    recursive = re.search(r"\brm\b.*\s(-\w*[rR]\w*|--recursive)\b", segment) or re.search(
        r"\bRemove-Item\b.*-Recurse", segment, re.IGNORECASE)
    if not recursive:
        return None
    try:
        tokens = [t.strip("'\"") for t in shlex.split(segment, posix=False)]
    except ValueError:
        return "recursive delete that could not be parsed"
    start = next((i for i, t in enumerate(tokens) if t in ("rm", "Remove-Item")), 0)
    targets = [t for t in tokens[start + 1:] if not t.startswith("-")]
    root = project.resolve()
    for target in targets:
        if "$" in target or "%" in target or "`" in target:
            return f"recursive delete of an unresolved path ({target}); use a literal path"
        if target in ("/", "~", "*", ".", "..") or target.startswith("~"):
            return f"recursive delete of {target}"
        if os.name == "nt" and re.match(r"^/[a-zA-Z]/", target):
            target = f"{target[1]}:{target[2:]}"  # Git Bash /c/... path
        path = Path(target)
        resolved = (path if path.is_absolute() else project / path).resolve()
        if resolved != root and root not in resolved.parents:
            return f"recursive delete outside the project ({target})"
        if resolved == root:
            return "recursive delete of the whole project"
    return None


def check_blocklist(command: str, lines: list[str]) -> str | None:
    for pattern in setting(lines, "block"):
        try:
            if re.search(pattern, command):
                return f"command matches the founder's block list ({pattern})"
        except re.error:
            continue
    return None


def check_shell(command: str, project: Path, lines: list[str]) -> str | None:
    if found := check_blocklist(command, lines):
        return found
    protected = protected_branches(lines)
    for segment in re.split(r"&&|\|\||;|\n|\|", command):
        for check in (lambda s: check_push(s, project, protected),
                      lambda s: check_branch_delete(s, project), check_env_print,
                      lambda s: check_delete(s, project)):
            if found := check(segment):
                return found
    return None


def written_text(tool_input: dict) -> str:
    parts = [tool_input.get("content"), tool_input.get("new_string"),
             tool_input.get("new_source")]
    parts += [e.get("new_string") for e in tool_input.get("edits", []) if isinstance(e, dict)]
    return "\n".join(p for p in parts if isinstance(p, str))


def check_write(tool_input: dict) -> str | None:
    text = written_text(tool_input)
    for name, pattern in SECRET_PATTERNS.items():
        if re.search(pattern, text):
            return f"secret-looking text ({name}) in a file write"
    return None


FOUNDER_FILES = re.compile(r"(^|[\s/\\'\"=>])crew[/\\](FOUNDER\.md|memory[/\\]ok-[^/\\\s'\"]*)",
                           re.IGNORECASE)
SHELL_WRITES = re.compile(r"(>|\btee\b|\bsed\s+-i|\bmv\b|\bcp\b|\brm\b|\bSet-Content\b|"
                          r"\bAdd-Content\b|\bOut-File\b|\bNew-Item\b|\bpython\b|\bperl\b)",
                          re.IGNORECASE)


def founder_file_change(event: dict) -> str | None:
    """A change to crew/FOUNDER.md (approvals, checks, guard switches) or a standing OK in
    crew/memory/ok-*: only the founder may approve these, so Claude Code asks them."""
    tool = event.get("tool_name", "")
    tool_input = event.get("tool_input") or {}
    if tool in WRITE_TOOLS:
        path = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
        if FOUNDER_FILES.search(path.replace("\\", "/")):
            return f"change to {path}"
    if tool in SHELL_TOOLS:
        command = str(tool_input.get("command", ""))
        if FOUNDER_FILES.search(command) and SHELL_WRITES.search(command):
            return "shell command that may change crew/FOUNDER.md or a standing OK"
    return None


def ask(event: dict) -> str | None:
    """Return a reason to ask the founder, or None."""
    project = find_project(event)
    lines = founder_lines(project)
    if lines is None or switched_off(lines, "guard", "CREW_GUARD"):
        return None
    return founder_file_change(event)


def decide(event: dict) -> str | None:
    """Return a reason to block, or None to allow."""
    project = find_project(event)
    lines = founder_lines(project)
    if lines is None or switched_off(lines, "guard", "CREW_GUARD"):
        return None
    tool = event.get("tool_name", "")
    tool_input = event.get("tool_input") or {}
    if tool in SHELL_TOOLS:
        return check_shell(str(tool_input.get("command", "")), project, lines)
    if tool in WRITE_TOOLS:
        return check_write(tool_input)
    return None


def main() -> int:
    try:
        raw = sys.stdin.read()
        event = json.loads(raw) if raw.strip() else {}
        reason = decide(event)
        confirm = None if reason else ask(event)
    except Exception as exc:  # fail open: a broken guard must never trap a session
        print(f"simpli-crew guard skipped: {type(exc).__name__}", file=sys.stderr)
        return 0
    if reason:
        try:
            record(event, f"blocked by guard: {reason}")
        except OSError:
            pass  # the block matters more than the log line
        print(f"Simpli Crew guard blocked this: {reason}. This is a hard stop: do not work "
              "around it. Report it and ask the founder. (Founder: switch the guard off with "
              "'- guard: off' in crew/FOUNDER.md.)", file=sys.stderr)
        return 2
    if confirm:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "ask",
            "permissionDecisionReason": f"Simpli Crew: {confirm}. Founder-only file (approvals, "
                                        "checks, guard switches, standing OKs): confirm only if "
                                        "you asked for this change."}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
