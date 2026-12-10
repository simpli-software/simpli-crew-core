"""Simpli Crew scope guard: a PreToolUse hook that keeps a session inside one project.

Active only when crew/scope.yml exists (found from CLAUDE_PROJECT_DIR, the event cwd or the
process cwd, or any folder above them). Refuses Write, Edit, MultiEdit, NotebookEdit and shell
commands that write outside the allowed paths or inside an off-limits path, with a message that
says how to change scope on purpose. Reading is never restricted.

crew/scope.yml (plain lines, no YAML library needed):

    project: Acme Notes
    allow:
      - .                # the whole project; or src/, ../shared-repo
    deny:
      - .env             # off-limits, wins over allow. A bare name (.env, secrets, *.pem)
      - "*.pem"          # matches anywhere in the project; a path (src/keys/) matches that folder

Always allowed: crew/ in the project (handover, board), the system temp folder and ~/.claude.
Asks the founder to confirm a change to crew/scope.yml (or deleting it or a folder above it),
to a .claude/settings*.json file, or to ~/.claude/hooks and ~/.claude/plugins: these control
what a session may do.

Shell commands are split with quotes, subshells, loops, heredocs and redirects respected, and
`cd`, `pushd`, assignments and known variables ($TMPDIR, $env:TEMP, $HOME) are followed. Writes
are found by command name (redirects, tee, rm, cp, mv, touch, mkdir, sed -i, tar, curl -o, dd,
find -delete, git commit and friends, PowerShell cmdlets and aliases) and inside `bash -c`,
`powershell -Command`, `cmd /c` and `eval`. This keeps a session on task; it is not a sandbox.
Not inspected: what a script run by python, node, perl, awk or a shell script file writes,
`perl -i`, `awk -i inplace`, `xargs` and a pipe into `Remove-Item` (their paths come from
input), PowerShell encoded commands and .NET file calls, strings built at run time, aliases or
functions you defined. When the hook cannot tell where a command writes (a variable it does
not know, a path after `cd $X`, a PowerShell expression) it lets the command through: it
never asks or refuses on a guess.

Fail safe: a malformed scope.yml, or any error while checking, refuses every write (reads, and
the scope file itself, still work so it can be fixed). With no scope.yml the hook does nothing.
Switch off for one run with CREW_SCOPE=off. `python scope_guard.py --show [dir]` prints the
scope for /crew-start.
"""

from __future__ import annotations

import fnmatch
import glob
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Iterator, NamedTuple

SHELL_TOOLS = ("Bash", "PowerShell")
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")
SCOPE_FILE = Path("crew") / "scope.yml"
KEYS = ("project", "allow", "deny")
OFF_VALUES = ("off", "no", "false", "0")
EXEC_FLAGS = {"-exec", "-execdir", "-ok", "-okdir"}
FIND_FILTERS = {"-name", "-iname", "-path", "-ipath", "-regex", "-iregex", "-type", "-newer", "-mtime",
                "-mmin", "-size", "-user", "-perm", "-empty", "-wholename"}

DELETERS = {"rm", "rmdir", "unlink", "del", "erase", "rd", "remove-item", "ri"}
CREATORS = {"touch", "mkdir", "tee", "md", "truncate", "shred"}
SKIP_FIRST = {"chmod", "chown", "chgrp"}
COPY_LIKE = {"cp", "ln", "install", "copy", "rsync", "copy-item", "cpi", "zip"}
MOVE_LIKE = {"mv", "move", "ren", "rename", "move-item", "mi", "rename-item", "rni"}
PS_WRITERS = {"set-content": "sc", "add-content": "ac", "clear-content": "clc", "out-file": "",
              "tee-object": "", "new-item": "ni", "export-csv": "", "export-clixml": "",
              "invoke-webrequest": "iwr", "invoke-restmethod": "irm", "set-itemproperty": ""}
PS_ALIASES = {alias: name for name, alias in PS_WRITERS.items() if alias}
PS_PATH_FLAGS = {"-path", "-filepath", "-literalpath", "-destination", "-outfile"}
PS_VALUE_FLAGS = {"-value", "-encoding", "-itemtype", "-name", "-filter", "-include", "-exclude",
                  "-stream", "-width", "-newname", "-uri", "-method", "-body", "-headers"}
KNOWN_WRITERS = (DELETERS | CREATORS | SKIP_FIRST | COPY_LIKE | MOVE_LIKE | set(PS_WRITERS)
                 | {"sed", "git", "tar", "dd", "curl", "wget", "unzip", "find"})
GIT_READ_ONLY = {"status", "log", "diff", "show", "ls-files", "ls-tree", "rev-parse", "blame",
                 "grep", "describe", "rev-list", "cat-file", "shortlog", "for-each-ref", "help",
                 "version", "show-ref", "diff-tree", "merge-base", "name-rev", "branch", "fetch",
                 "remote"}
WRAPPERS = {"sudo", "doas", "command", "builtin", "exec", "nohup", "time", "nice", "stdbuf"}
FLAG_VALUE = {"sudo": {"-u", "-g", "-h", "-p", "-C"}, "nice": {"-n"}, "env": {"-u", "-C", "-S"},
              "timeout": {"-s", "-k"}}
KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}", "done", "fi",
            "esac", "for", "case", "select"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
POWERSHELLS = {"powershell", "pwsh"}
ASSIGN = re.compile(r"^[A-Za-z_]\w*=")


class ScopeError(Exception):
    """The scope file is not usable; the message says why, for the founder."""


def parse_scope(text: str) -> dict:
    """Parse crew/scope.yml: `project:`, `allow:` and `deny:` with `- item` lines."""
    scope: dict = {"project": "", "allow": [], "deny": []}
    current = None
    for number, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"(^|\s)#.*$", "", raw).rstrip()
        if not line.strip():
            continue
        if line[:1] not in " \t-":
            key, colon, value = line.partition(":")
            key, value = key.strip().lower(), value.strip().strip("'\"")
            if not colon or key not in KEYS:
                raise ScopeError(f"line {number}: expected one of {', '.join(KEYS)} followed by ':'")
            if key == "project":
                scope["project"], current = value, None
            elif value:
                raise ScopeError(f"line {number}: write {key}: on its own line, then '- path' lines")
            else:
                current = key
        elif line.strip().startswith("-") and current:
            item = line.strip()[1:].strip().strip("'\"")
            if not item:
                raise ScopeError(f"line {number}: empty list item")
            scope[current].append(item)
        else:
            raise ScopeError(f"line {number}: a '- path' line must sit under allow: or deny:")
    if not scope["project"]:
        raise ScopeError("missing 'project: <name>'")
    if not scope["allow"]:
        raise ScopeError("'allow:' needs at least one path (use '- .' for the whole project)")
    return scope


def load_scope(root: Path) -> dict:
    data = (root / SCOPE_FILE).read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in data:
        raise ScopeError("the file is not saved as UTF-8 (PowerShell's > and Out-File write "
                         "UTF-16): open it in an editor and save it as UTF-8")
    try:
        return parse_scope(data.decode("utf-8-sig"))
    except UnicodeDecodeError:
        raise ScopeError("the file is not saved as UTF-8: save it as UTF-8 in an editor") from None


def find_root(event: dict) -> Path | None:
    for candidate in (os.environ.get("CLAUDE_PROJECT_DIR"), event.get("cwd"), os.getcwd()):
        if not candidate:
            continue
        here = Path(candidate)
        for folder in (here, *here.parents):
            if (folder / SCOPE_FILE).is_file():
                return folder
    return None


# ---- paths -------------------------------------------------------------------------------

def norm(path: Path | str) -> str:
    return os.path.normcase(os.path.realpath(path))


def inside(path: str, folder: str) -> bool:
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:  # another drive, or an empty folder
        return False


def temp_folders() -> list[str]:
    folders = [norm(tempfile.gettempdir())]
    if os.name != "nt":
        folders.append(norm("/tmp"))  # on a Mac /tmp is /private/tmp, not the temp folder
    return folders


def known_variable(name: str, cwd: Path | None, assigned: dict) -> str | None:
    if name in assigned:
        return assigned[name]
    if name.upper() in ("TMPDIR", "TEMP", "TMP"):
        return os.environ.get(name) or tempfile.gettempdir()
    if name.upper() in ("HOME", "USERPROFILE"):
        return str(Path.home())
    if name == "CLAUDE_PROJECT_DIR":
        return os.environ.get(name)
    if name == "PWD" and cwd:
        return str(cwd)
    return None


def expand(raw: str, cwd: Path | None, assigned: dict) -> str | None:
    """The text with known variables filled in, or None when one cannot be resolved."""
    missing = []

    def fill(match: re.Match) -> str:
        name = next(g for g in match.groups() if g)
        value = known_variable(name, cwd, assigned)
        if value is None:
            missing.append(name)
        return value or ""

    text = re.sub(r"\$\{(\w+)\}|\$env:(\w+)|\$(\w+)|%(\w+)%", fill, raw, flags=re.IGNORECASE)
    return None if missing or re.search(r"[$`]", text) else text


def native(raw: str) -> str:
    """A Git Bash path (/c/x, /tmp/x) as a Windows path; anything else unchanged."""
    raw = raw.strip()
    if os.name == "nt" and (raw == "/tmp" or raw.startswith("/tmp/")):
        raw = tempfile.gettempdir() + raw[4:]
    if os.name == "nt" and re.match(r"^/[a-zA-Z](/|$)", raw):
        raw = f"{raw[1]}:{raw[2:] or '/'}"
    return raw


def resolve(raw: str, base: Path | None, wild: bool = True) -> str | None:
    """Absolute normalised path (cut at the first wildcard unless wild is False), or None when
    it cannot be told."""
    raw = native(raw)
    parts = re.split(r"([/\\])", os.path.expanduser(raw))
    for i in range(0, len(parts), 2):  # cut at the first wildcard: check its folder
        if wild and re.search(r"[*?\[]", parts[i]):
            parts = parts[:i]
            break
    path = Path("".join("/" if p == "\\" else p for p in parts) or ".")  # a Windows-style path on Linux too
    if not path.is_absolute() and base is None:
        return None
    return norm(path if path.is_absolute() else base / path)


def resolve_all(raw: str, base: Path | None, deleting: bool = False) -> list[str]:
    """The path; for a wildcard, the files it matches (so `rm .en*` sees .env and `rm *.tmp`
    does not look like deleting the folder). A delete that matches nothing deletes nothing."""
    first = resolve(raw, base)
    if first is None or not re.search(r"[*?\[]", raw):
        return [first] if first else []
    full = Path(os.path.expanduser(native(raw)))
    full = full if full.is_absolute() else base / full
    matches = [norm(m) for m in glob.glob(str(full))[:500]]
    return matches or ([] if deleting else [first])


# ---- the rules ---------------------------------------------------------------------------

def protected(target: str, deleting: bool, root: Path) -> bool:
    """Files that control what a session may do: changing them asks the founder."""
    scope_file = norm(root / SCOPE_FILE)
    home = Path.home() / ".claude"
    name = os.path.basename(target)
    return (target == scope_file or (deleting and inside(scope_file, target))
            or (os.path.basename(os.path.dirname(target)).lower() == ".claude"
                and re.match(r"settings.*\.json$", name, re.IGNORECASE) is not None)
            or any(inside(target, norm(home / sub)) for sub in ("hooks", "plugins")))


def deny_hit(target: str, entry: str, root: Path) -> bool:
    spec = entry.replace("\\", "/").rstrip("/")
    root_n = norm(root)
    try:
        rel = os.path.relpath(target, root_n).replace("\\", "/")
    except ValueError:  # another drive
        rel = None
    in_project = rel is not None and not rel.startswith("..")
    if "/" not in spec and spec not in (".", ".."):  # a bare name matches anywhere
        names = rel.split("/") if in_project else [os.path.basename(target)]
        return any(fnmatch.fnmatch(part, spec) for part in names)
    if re.search(r"[*?\[]", spec):
        return in_project and fnmatch.fnmatch(rel, spec)
    return inside(target, resolve(entry, root) or "")


def always_allowed(target: str, root: Path) -> bool:
    """crew/, ~/.claude and the temp folder; not temp when the project itself lives in it."""
    folders = [norm(root / "crew"), norm(Path.home() / ".claude")]
    if not any(inside(norm(root), temp) for temp in temp_folders()):
        folders += temp_folders()
    return any(inside(target, folder) for folder in folders)


def refusal(target: str, scope: dict, root: Path) -> str | None:
    """Why a write to this resolved path is refused, or None when it is allowed."""
    for entry in scope["deny"]:
        if deny_hit(target, entry, root):
            return f"{target} is off-limits (deny: {entry})"
    if always_allowed(target, root):
        return None
    if any(inside(target, resolve(entry, root) or "\0") for entry in scope["allow"]):
        return None
    return f"{target} is outside the allowed paths"


def repo_root(folder: str) -> str:
    here = Path(folder)
    for candidate in (here, *here.parents):
        if (candidate / ".git").exists():
            return norm(candidate)
    return folder


def git_refusal(folder: str, scope: dict, root: Path) -> str | None:
    """A git command writes into its repo: allowed when the repo holds, or sits in, an allowed path."""
    repo = repo_root(folder)
    if always_allowed(repo, root):
        return None
    for entry in scope["deny"]:
        if "/" in entry.replace("\\", "/").strip("/") and not re.search(r"[*?\[]", entry) \
                and inside(repo, resolve(entry, root) or ""):
            return f"git repo {repo} is off-limits (deny: {entry})"
    for entry in scope["allow"]:
        allowed = resolve(entry, root)
        if allowed and (inside(repo, allowed) or inside(allowed, repo)):
            return None
    return f"git repo {repo} is outside the allowed paths"


# ---- reading a shell command -------------------------------------------------------------

class Cmd(NamedTuple):
    words: list
    redirects: list


def lex(text: str, powershell: bool = False) -> list:
    """Commands (words and redirect targets) and '(' / ')' markers, with quotes, escapes,
    comments, heredocs, `&`, `|`, `;` and newlines respected."""
    items: list = []
    state: dict = {"words": [], "reds": [], "cur": [], "have": False, "pending": None, "subs": []}
    heredocs: list = []
    esc = "`" if powershell else "\\"

    def end_word() -> None:
        if state["have"]:
            word = "".join(state["cur"])
            if state["pending"] == ">":
                state["reds"].append(word)
            elif state["pending"] is None:
                state["words"].append(word)
            state["pending"] = None
        state["cur"], state["have"] = [], False

    def end_cmd(marker: str | None = None) -> None:
        end_word()
        state["pending"] = None
        for body in state["subs"]:  # substitutions run before the command that holds them
            items.extend(["(", *lex(body, powershell), ")"])
        state["subs"] = []
        if state["words"] or state["reds"]:
            items.append(Cmd(state["words"], state["reds"]))
        state["words"], state["reds"] = [], []
        if marker:
            items.append(marker)

    def add(chars: str) -> None:
        state["cur"].append(chars)
        state["have"] = True

    def take_sub(at: int) -> int | None:
        """a command substitution at `at` ($( ) or, in a shell, backticks): queue its
        body to be checked as a command of its own and return where it ends."""
        if text.startswith("$(", at):
            depth, j, docs = 1, at + 2, []
            while j < n and depth:
                here = re.match(r"<<(-?)\s*(['\"]?)([^\s'\";|&()<>]+)\2", text[j:]) \
                    if text.startswith("<<", j) and not text.startswith("<<<", j) else None
                if here:  # a heredoc body is text: its parentheses and backticks do not count
                    docs.append((here.group(3), bool(here.group(1))))
                    j += here.end()
                elif text[j] == "\n" and docs:
                    j += 1
                    for delim, strip in docs:
                        while j < n:
                            end = text.find("\n", j)
                            line = text[j:n if end < 0 else end]
                            j = n if end < 0 else end + 1
                            if (line.strip() if strip else line.rstrip("\r")) == delim:
                                break
                    docs = []
                else:
                    depth += (text[j] == "(") - (text[j] == ")")
                    j += 1
            if depth:
                return None
            state["subs"].append(text[at + 2:j - 1])
            return j
        if text[at] == "`" and not powershell:
            j = text.find("`", at + 1)
            if j < 0:
                return None
            state["subs"].append(text[at + 1:j])
            return j + 1
        return None

    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if (c == "`" and not powershell) or (c == "$" and powershell and text[i + 1:i + 2] == "("):
            end = take_sub(i)
            if end:
                add(text[i:end])
                i = end
                continue
        if c == "'":
            j = text.find("'", i + 1)
            j = n if j < 0 else j
            add(text[i + 1:j])
            i = j + 1
        elif c == '"':
            i += 1
            state["have"] = True
            while i < n and text[i] != '"':
                if text[i] == esc and i + 1 < n and (powershell or text[i + 1] in '$`"\\\n'):
                    i += 1
                elif text[i] in "$`" and (end := take_sub(i)):  # "$(cmd)" and "`cmd`" run
                    state["cur"].append(text[i:end])
                    i = end
                    continue
                state["cur"].append(text[i])
                i += 1
            i += 1
        elif c == esc and i + 1 < n:
            if text[i + 1] != "\n":
                add(text[i + 1])
            i += 2
        elif c == "#" and not state["have"]:
            i = text.find("\n", i)
            i = n if i < 0 else i
        elif c in " \t\r":
            end_word()
            i += 1
        elif c == "\n":
            end_cmd()
            i += 1
            for delim, strip in heredocs:  # drop heredoc bodies: they are text, not commands
                while i < n:
                    j = text.find("\n", i)
                    line = text[i:n if j < 0 else j]
                    i = n if j < 0 else j + 1
                    if (line.strip() if strip else line.rstrip("\r")) == delim:
                        break
            heredocs.clear()
        elif c == ";" or (c in "()" and not powershell) or (c in "{}" and powershell):
            end_cmd(c if c in "()" else None)
            i += 1
        elif c == "&" and text[i:i + 2] == "&>":
            end_word()
            state["pending"] = ">"
            i += 3 if text[i:i + 3] == "&>>" else 2
        elif c in "&|":
            end_cmd()
            i += 2 if text[i:i + 2] in ("&&", "||", "|&") else 1
        elif c == ">":
            if state["have"] and "".join(state["cur"]).isdigit():
                state["cur"], state["have"] = [], False  # the 2 of 2>file
            end_word()
            i += 2 if text[i:i + 2] == ">>" else 1
            if text[i:i + 1] == "&" and re.match(r"&(\d+|-)", text[i:]):  # 2>&1 duplicates
                i += len(re.match(r"&(\d+|-)", text[i:]).group(0))
            else:
                if text[i:i + 1] in ("|", "&"):
                    i += 1
                state["pending"] = ">"
        elif c == "<":
            end_word()
            if text[i:i + 3] == "<<<":
                state["pending"], i = "<", i + 3
            elif text[i:i + 2] == "<<":
                m = re.match(r"<<(-?)\s*(['\"]?)([^\s'\";|&()<>]+)\2", text[i:])
                if m:
                    heredocs.append((m.group(3), bool(m.group(1))))
                    i += m.end()
                else:
                    i += 2
            else:
                state["pending"], i = "<", i + 1
        else:
            add(c)
            i += 1
    end_cmd()
    return items


def rejoin(words: list) -> str:
    return " ".join(f'"{w}"' if re.search(r"\s", w) else w for w in words)


def script_of(words: list) -> str:
    return words[0] if len(words) == 1 else rejoin(words)


def basename(word: str) -> str:
    return re.sub(r"\.(exe|cmd|bat)$", "", os.path.basename(word.replace("\\", "/")).lower())


def positional(args: list, value_flags: set | None = None, ci: bool = False) -> list:
    """Arguments that are not flags, skipping the value that follows a value flag."""
    found, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif value_flags and (arg.lower() if ci else arg) in value_flags:
            skip = True
        elif not arg.startswith("-"):
            found.append(arg)
    return found


def flag_value(args: list, *flags: str, ci: bool = False) -> list:
    """Values after a flag. Case matters (-O is not -o) unless ci; -so also counts as -o."""
    found = []
    for i, arg in enumerate(args[:-1]):
        key = arg.lower() if ci else arg
        combined = not ci and re.fullmatch(r"-[A-Za-z]{2,}", arg) and f"-{arg[-1]}" in flags
        if key in flags or combined:
            found.append(args[i + 1])
    return found


def dest_flags(args: list) -> list:
    """cp -t DIR, -tDIR, -rt DIR, --target-directory DIR and PowerShell -Destination."""
    attached = [a[2:] for a in args if re.match(r"^-t.", a) and not a.startswith("--")]
    return (flag_value(args, "-t", "--target-directory") + attached
            + flag_value(args, "-destination", "-newname", ci=True))


class Finding(NamedTuple):
    kind: str  # file | del | git | exact (a Write-tool path, taken literally)
    value: str
    base: Path | None


def is_discard(value: str) -> bool:
    return value.lower() in ("nul", "$null") or (value.startswith("/dev/") and ".." not in value)  # /dev/../x


def git_findings(args: list, cwd: Path | None, assigned: dict) -> Iterator[Finding]:
    repo, rest, elsewhere = "", list(args), []
    while rest and rest[0].startswith("-"):
        takes = rest[0] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path")
        if rest[0] in ("--git-dir", "--work-tree") and len(rest) > 1:
            elsewhere.append(rest[1])  # the command writes in that repo, not this one
        if rest[0] == "-C" and len(rest) > 1:
            repo = os.path.join(repo, rest[1]) if repo else rest[1]
        rest = rest[2:] if takes and len(rest) > 1 else rest[1:]
    if not rest or rest[0] in GIT_READ_ONLY:
        return
    sub, more = rest[0], rest[1:]
    if sub == "stash" and more[:1] in (["list"], ["show"]):
        return
    value = expand(repo, cwd, assigned) if repo else ""
    if value is None:
        return  # cannot tell: let it through
    yield Finding("git", value, cwd)
    yield from (Finding("git", e, cwd) for e in elsewhere)
    base = (cwd / value) if cwd else None  # pathspecs are relative to the -C folder
    paths = positional(more)
    if sub == "clone":
        yield Finding("file", paths[1] if len(paths) > 1 else ".", base)
    elif sub == "init" and paths:
        yield Finding("file", paths[0], base)
    elif sub == "worktree" and len(paths) > 1 and paths[0] == "add":
        yield Finding("file", paths[1], base)
    elif sub in ("rm", "mv", "restore"):
        yield from (Finding("del" if sub == "rm" else "file", p, base) for p in paths)
    elif sub in ("checkout", "switch") and "--" in more:
        yield from (Finding("file", p, base) for p in more[more.index("--") + 1:])


def tar_targets(args: list) -> list:
    bundle = args[0] if args and re.match(r"^-?[A-Za-z]+$", args[0]) else ""
    extract = "x" in bundle or any(a in ("--extract", "--get") for a in args) \
        or any(re.match(r"^-[A-Za-z]*x", a) for a in args)
    create = "c" in bundle or "--create" in args or any(re.match(r"^-[A-Za-z]*c", a) for a in args)
    out = [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-C", "--directory")]
    out += [a.split("=", 1)[1] for a in args if a.startswith("--directory=")]
    files = flag_value(args, "-f", "--file")
    if "f" in bundle and len(args) > 1:
        files.append(args[1])
    if create:
        out += files
    return out or (["."] if extract else [])


def command_findings(words: list, cwd: Path | None, assigned: dict, ps: bool,
                     depth: int) -> Iterator[Finding]:
    """Findings for one command, after wrappers and assignments are peeled off."""
    while words:
        name = basename(words[0])
        if ASSIGN.match(words[0]):
            words = words[1:]
        elif name in WRAPPERS or name == "env" or name == "timeout":
            takes = FLAG_VALUE.get(name, set())
            rest, skip = words[1:], False
            kept = []
            for word in rest:
                if skip:
                    skip = False
                elif word in takes:
                    skip = True
                elif not kept and (word.startswith("-") or (name == "env" and ASSIGN.match(word))):
                    continue
                else:
                    kept.append(word)
            if name == "timeout" and kept:
                kept = kept[1:]  # the duration
            words = kept
        else:
            break
    if not words:
        return
    name, args = basename(words[0]), words[1:]
    args = [x for a in args for x in (a.split("=", 1) if a.startswith("--") and "=" in a else [a])]
    lower = [a.lower() for a in args]
    name = PS_ALIASES.get(name, name)
    if name in SHELLS or name in POWERSHELLS or name in ("cmd", "eval", "trap", "iex", "invoke-expression"):
        script = None
        if name == "eval":
            script, inner_ps = script_of(args), False
        elif name == "trap":  # trap 'command' SIGNAL runs the command string
            script, inner_ps = (args[0] if args else None), False
        elif name in ("iex", "invoke-expression"):
            script, inner_ps = script_of(args), True
        elif name in SHELLS:
            hit = [i for i, a in enumerate(args[:-1]) if re.match(r"^-[a-z]*c[a-z]*$", a)]
            script, inner_ps = (args[hit[0] + 1] if hit else None), False
        elif name == "cmd":
            hit = [i for i, a in enumerate(lower) if a in ("/c", "/k", "/r")]
            script, inner_ps = (script_of(args[hit[0] + 1:]) if hit else None), True
        else:
            if any(a in ("-encodedcommand", "-enc", "-e", "-ec") for a in lower):
                return  # cannot tell: let it through
            hit = [i for i, a in enumerate(lower) if a in ("-command", "-c", "-commandwithargs")]
            script, inner_ps = (script_of(args[hit[0] + 1:]) if hit else None), True
        if script:
            filled = expand(script, cwd, assigned)  # c="touch ../x"; sh -c "$c"
            yield from walk(script if filled is None else filled, cwd, inner_ps, assigned, depth + 1)
        return
    if name == "xargs":
        return  # its paths come from input: cannot tell, let it through
    if name == "find":
        starts = []
        for arg in args:
            if arg.startswith("-") or arg in ("(", "!"):
                break
            starts.append(arg)
        execs = [basename(args[i + 1]) for i, a in enumerate(args[:-1]) if a in EXEC_FLAGS]
        for i, a in enumerate(args[:-1]):  # the paths the -exec command names itself
            if a in EXEC_FLAGS:
                run = args[i + 1:]
                run = run[:next((k for k, w in enumerate(run) if w in (";", "+")), len(run))]
                yield from command_findings([w for w in run if w != "{}"], cwd, assigned, ps, depth)
        if "-delete" in args or any(c in KNOWN_WRITERS - {"find"} for c in execs):
            # a find with a filter only touches what matches, so it is not a delete of the folder
            kind = "file" if any(a in FIND_FILTERS for a in args) else "del"
            yield from (Finding(kind, s, cwd) for s in (starts or ["."]))
        yield from (Finding("file", f, cwd) for f in flag_value(args, "-fprint", "-fprint0", "-fls"))
        return
    if name in DELETERS:
        yield from (Finding("del", p, cwd) for a in positional([a for a in args
                                                                if not re.match(r"^/[a-z]$", a, re.I)])
                    for p in (a.split(",") if ps else [a]) if p)  # Remove-Item a,../b
    elif name in CREATORS:
        yield from (Finding("file", a, cwd) for a in positional(args))
    elif name in SKIP_FIRST:
        yield from (Finding("file", a, cwd) for a in positional(args)[1:])
    elif name in COPY_LIKE:
        if name == "install" and "-d" in args:
            yield from (Finding("file", a, cwd) for a in positional(args))
            return
        dest = dest_flags(args)
        pos = positional(args, PS_VALUE_FLAGS | {"-path", "-literalpath", "-destination"} if ps else None,
                         ci=ps)
        if name in ("copy-item", "cpi") and not dest and len(pos) > 1:
            dest = pos[1:2]
        elif name == "zip":
            dest = pos[:1]
        yield from (Finding("file", a, cwd) for a in (dest or pos[-1:]))
    elif name in MOVE_LIKE:
        pos = positional(args, PS_VALUE_FLAGS | PS_PATH_FLAGS, ci=True) if ps else positional(args)
        dest = dest_flags(args)
        sources = flag_value(args, "-path", "-literalpath", ci=True) or pos[:-1] or pos[:1]
        if name in ("rename-item", "rni"):
            yield from (Finding("del", a, cwd) for a in (flag_value(args, "-path", ci=True) or pos[:1]))
            return
        yield from (Finding("del", a, cwd) for a in sources)
        yield from (Finding("file", a, cwd) for a in (dest or pos[-1:]))
    elif name in PS_WRITERS:
        named = flag_value(args, *PS_PATH_FLAGS, ci=True)
        pos = positional(args, PS_VALUE_FLAGS | PS_PATH_FLAGS, ci=True)
        if name in ("invoke-webrequest", "invoke-restmethod"):
            pos = []
        yield from (Finding("file", p, cwd) for a in (named or pos[:1])
                    for p in (a.split(",") if ps else [a]) if p)  # Set-Content -Path a,../b
    elif name == "sed" and any(re.match(r"^-[A-Za-z]*i", a) or a.startswith("--in-place")
                               for a in args):
        script_given = any(a in ("-e", "-f") or a.startswith(("--expression", "--file"))
                           for a in args)
        pos = [a for a in positional(args, {"-e", "-f", "--expression", "--file"}) if a]  # '' is -i's suffix on a Mac
        yield from (Finding("file", a, cwd) for a in (pos if script_given else pos[1:]))
    elif name == "dd":
        yield from (Finding("file", a[3:], cwd) for a in args if a.startswith("of="))
    elif name == "tar":
        yield from (Finding("file", a, cwd) for a in tar_targets(args))
    elif name == "unzip":
        yield from (Finding("file", a, cwd) for a in (flag_value(args, "-d") or ["."]))
    elif name == "curl" and not ps or name in ("curl", "wget", "iwr", "irm") and ps:
        out = flag_value(args, "-o", "--output", "--output-dir") + flag_value(args, "-outfile", ci=True)
        yield from (Finding("file", a, cwd) for a in out)
        if any(re.fullmatch(r"-[A-Za-z]*[OJ]|--remote-name", a) for a in args) and not out:
            yield Finding("file", ".", cwd)
    elif name == "wget":
        yield from (Finding("file", a, cwd) for a in flag_value(args, "-O", "-P", "--output-document",
                                                                 "--directory-prefix") or ["."])
    elif name == "git":
        yield from git_findings(args, cwd, assigned)


def braces(word: str, limit: int = 64) -> list:
    """the words a shell makes of a{b,c}d (one level at a time, at most `limit`)."""
    found = re.search(r"\{([^{}]*,[^{}]*)\}", word)
    if not found:
        return [word]
    out: list = []
    for alt in found.group(1).split(","):
        out += braces(word[:found.start()] + alt + word[found.end():], limit)
        if len(out) >= limit:
            break
    return out[:limit]


def finish(findings, assigned: dict, ps: bool) -> Iterator[Finding]:
    """Fill in known variables. A path that still has one, or a PowerShell expression, cannot
    be told, so it is dropped (let through) rather than refused."""
    for finding in findings:
        if is_discard(finding.value) or (ps and re.match(r"^[(@]|\$\(", finding.value)):
            continue
        for raw in ([finding.value] if ps else braces(finding.value)):  # touch {../a,b}
            value = expand(raw, finding.base, assigned)
            if value is not None and not is_discard(value):
                yield Finding(finding.kind, value, finding.base)
            elif value is None and (folder := re.match(r"^[^$`%]*[/\\]", raw)):
                # ../$f is outside however $f turns out; only a folder we know is judged
                yield Finding("file", folder.group(0), finding.base)


def walk(command: str, cwd: Path | None, ps: bool = False, assigned: dict | None = None,
         depth: int = 0) -> Iterator[Finding]:
    """Everything a shell command would write: (kind, path text, folder it is relative to)."""
    assigned = {} if assigned is None else assigned
    if depth > 4:
        return
    stack: list = []
    dirs: list = []
    for item in lex(command, ps):
        if item == "(":
            stack.append(cwd)
            continue
        if item == ")":
            cwd = stack.pop() if stack else cwd
            continue
        yield from finish([Finding("file", d, cwd) for d in item.redirects], assigned, ps)
        words = list(item.words)
        while words and words[0] in KEYWORDS:
            words.pop(0)
        if not words:
            continue
        head = words[0].lower()
        if head in ("export", "declare", "local", "readonly", "set") and any(
                ASSIGN.match(w) for w in words[1:]):
            words = [w for w in words[1:] if ASSIGN.match(w)]
        if all(ASSIGN.match(w) for w in words):  # NAME=value only: remember it
            for word in words:
                name, _, value = word.partition("=")
                assigned[name] = expand(value, cwd, assigned)
            continue
        if re.match(r"^\$\w+$", words[0]) and len(words) > 2 and words[1] == "=":  # PowerShell
            assigned[words[0][1:]] = expand(" ".join(words[2:]), cwd, assigned)
            continue
        if ps and (spaceless := re.match(r"^\$(\w+)=(.*)$", words[0])):  # $d='..' with no spaces
            assigned[spaceless.group(1)] = expand(" ".join([spaceless.group(2), *words[1:]]), cwd, assigned)
            continue
        if head in ("cd", "chdir", "pushd", "set-location", "sl", "push-location", "popd",
                    "pop-location"):
            if head in ("popd", "pop-location"):
                cwd = dirs.pop() if dirs else None
                continue
            if head in ("pushd", "push-location"):
                dirs.append(cwd)
            if words[1:] == ["-"]:
                cwd = None  # the previous folder is not tracked
                continue
            arg = (flag_value(words[1:], "-path", "-literalpath") or positional(words[1:]) or [None])[0]
            if arg is None:
                cwd = Path.home() if head in ("cd", "chdir", "pushd") else cwd
            else:
                text = expand(arg, cwd, assigned) if arg != "-" else None
                moved = resolve(text, cwd) if text is not None else None
                cwd = Path(moved) if moved else None  # unknown folder: later relative paths pass
            continue
        if re.fullmatch(r"\$\{?\w+\}?", words[0]) and (named := expand(words[0], cwd, assigned)):
            words = named.split() + words[1:]  # c="touch ../x"; $c
        yield from finish(command_findings(words, cwd, assigned, ps, depth), assigned, ps)


# ---- deciding ----------------------------------------------------------------------------

def file_target(tool_input: dict) -> str:
    return str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")


def judge(findings: list, scope: dict | None, error: Exception | None, root: Path) -> str | None:
    """None to allow, 'ASK' to ask the founder, or the reason to refuse. A path that cannot be
    worked out is not in the findings at all: when in doubt the command goes through."""
    violation = None
    ask = False
    invalid = f"crew/scope.yml is not valid ({error}); writes are refused until it is fixed"
    for kind, value, base in findings:
        if kind == "git":
            folder = resolve(value, base) if value else (norm(base) if base else None)
            if folder is not None:
                violation = violation or (git_refusal(folder, scope, root) if scope else invalid)
            continue
        if kind == "exact":  # a Write-tool path: literal, no wildcards or variables
            exact = resolve(value, base, wild=False)
            paths = [exact] if exact else []
        else:
            paths = resolve_all(value, base, kind == "del")
        for target in paths:
            if protected(target, kind == "del", root):
                ask = True
            elif scope is None:
                violation = violation or invalid
            else:
                violation = violation or refusal(target, scope, root)
    return violation or ("ASK" if ask else None)


def decide(event: dict) -> str | None:
    """None to allow, 'ASK' to ask the founder, else the reason to refuse."""
    if os.environ.get("CREW_SCOPE", "").lower() in OFF_VALUES:
        return None
    tool = event.get("tool_name", "")
    if tool not in SHELL_TOOLS + WRITE_TOOLS:
        return None
    root = find_root(event)
    if root is None:
        return None
    tool_input = event.get("tool_input") or {}
    cwd = Path(event.get("cwd") or os.getcwd())
    try:
        scope, error = load_scope(root), None
    except (ScopeError, OSError) as exc:
        scope, error = None, exc
    if tool in WRITE_TOOLS:
        raw = file_target(tool_input)
        findings = [Finding("exact", raw, cwd)] if raw else []
    else:
        findings = list(walk(str(tool_input.get("command", "")), cwd, tool == "PowerShell"))
    return judge(findings, scope, error, root)


def describe(scope: dict) -> str:
    deny = f" Off-limits: {', '.join(scope['deny'])}." if scope["deny"] else ""
    return f"project '{scope['project']}'. Allowed: {', '.join(scope['allow'])}.{deny}"


def how_to_change(root: Path | None) -> str:
    where = f"crew/scope.yml in {root}" if root else "crew/scope.yml"
    return (f"To change scope on purpose: add the path under allow: in {where} (edit it yourself, "
            "or tell Claude to and confirm the prompt), or start a new session in the right "
            "project. For one run only, start Claude Code with CREW_SCOPE=off. See "
            "'Keeping sessions on task' in docs/SESSIONS.md of the Simpli Crew folder.")


def show(folder: Path) -> str:
    root = find_root({"cwd": str(folder)})
    if root is None:
        return "No scope file (crew/scope.yml): this session is not limited to one project."
    try:
        scope = load_scope(root)
    except (ScopeError, OSError, UnicodeDecodeError) as exc:
        return f"SCOPE FILE INVALID ({exc}). Writes are refused until {root / SCOPE_FILE} is fixed."
    return f"Scope: {describe(scope)} Writes anywhere else are refused."


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--show":
        print(show(Path(sys.argv[2] if len(sys.argv) > 2 else os.getcwd())))
        return 0
    event: dict = {}
    try:
        raw = sys.stdin.read()
        event = json.loads(raw) if raw.strip() else {}
        reason = decide(event)
    except Exception as exc:  # scope exists but could not be checked: refuse, never allow blindly
        try:
            exists = find_root(event) is not None
        except Exception:
            exists = False
        if not exists:
            print(f"simpli-crew scope guard skipped: {type(exc).__name__}", file=sys.stderr)
            return 0
        reason = f"the scope check failed ({type(exc).__name__})"
    if reason == "ASK":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "ask",
            "permissionDecisionReason": "Simpli Crew: change to crew/scope.yml or to a Claude Code "
                                        "settings or hook file: these control what this session "
                                        "may do. Confirm only if you asked for this change."}}))
        return 0
    if reason:
        root = find_root(event)
        try:
            name = load_scope(root)["project"]
        except Exception:
            name = "this project"
        print(f"Simpli Crew scope blocked this (session scope: {name}): {reason}. This is a hard "
              "stop: do not work around it (no other tool, no other path). Tell the founder what "
              f"you wanted to change and why. {how_to_change(root)}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
