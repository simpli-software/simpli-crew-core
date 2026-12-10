# Sessions: start, stop and stay on task

## Every session

| When | Type | What it does |
|---|---|---|
| Start | `/simpli-crew-core:crew-start` | States the project scope, reads `crew/NEXT-SESSION.md`, the waiting list and the board, checks critical items, expired standing OKs and your usage pace, then reports in 5-8 lines and gets to work. Add a request after it (`/simpli-crew-core:crew-start fix the signup email`) and it goes on the board first. |
| End | `/simpli-crew-core:crew-handover` | Re-checks what it calls done, writes the lessons, rewrites `crew/NEXT-SESSION.md` (critical issues first, then in-flight work, your open questions, what is on the board) and gives you the one line to start the next session. |

Use both every session, even short ones. At about 70% of the context window the crew stops new
work and runs the handover instead of letting the session compact. If you see the session
getting slow or forgetful, run `/simpli-crew-core:crew-handover` yourself, then start a fresh
session and run `/simpli-crew-core:crew-start`. Claude Code may also accept the short names
`/crew-start` and `/crew-handover` when no other plugin uses them.

## Keeping sessions on task

**One session per project.** A session carries everything it has read and decided. Mix two
projects and it blurs them: the wrong conventions, the wrong repo, the wrong customer. Open one
Claude Code session in each project folder, each with its own `crew/` folder.

**Start a new session when:**
- the work belongs to a different project or repo;
- the goal changed, not just the next step;
- the handover has run (always start fresh after one);
- the session is long, slow, or repeating itself.

**The scope file** keeps a session honest. `crew/scope.yml` names the project and the paths
Claude may change:

```
project: Acme Notes
allow:
  - .                   # the whole project folder
  - ../shared-library   # a second repo this project needs
deny:
  - .env                # off-limits; beats allow. A bare name matches anywhere in the project
  - "*.pem"             # * works in a name; a path like src/keys/ matches that folder
```

- `crew-onboard` creates it with the whole project folder allowed. Tighten it to a sub-folder
  (`src/`) when you want a session to stay in one part.
- `/crew-start` states it at the top of every session, and so does the session-start reminder.
- A hook checks every file write (Write, Edit, MultiEdit, notebooks) and every shell command
  that writes (redirects, `tee`, `rm`, `cp`, `mv`, `touch`, `mkdir`, `sed -i`, `git commit` and
  friends, PowerShell `Set-Content` and similar). A write outside `allow`, or inside `deny`, is
  refused with a message naming the path and how to change scope. Reading is never restricted.
  `crew/`, the temp folder and `~/.claude` are always allowed. It understands subshells, loops,
  heredocs, `cd`, `bash -c`, `powershell -Command`, `cmd /c`, `find -delete`, `curl -o`,
  `tar -C`, `dd of=` and `git -C`, and fills in `$TMPDIR`, `$HOME`, `$env:TEMP` and variables
  set earlier in the same command.
- Changing `crew/scope.yml`, deleting it or a folder above it, a `.claude/settings*.json` file
  or `~/.claude/hooks` asks you to confirm instead of passing silently: these decide what a
  session may do.
- **It keeps sessions on task; it is not a sandbox.** Not checked: what a script run by
  `python`, `node`, `perl`, `awk` or a shell script file writes, `perl -i`, `xargs` and a pipe
  into `Remove-Item`, PowerShell encoded commands and .NET file calls, text built at run
  time, and any alias or function you defined. When the hook cannot tell where a command
  writes (a loop variable, `$OUT` set elsewhere, `cd $X`, a PowerShell expression) it lets
  the command through: it never asks or refuses on a guess.
- It fails safe. If `scope.yml` is malformed (a typo in a key, an empty `allow:`) all writes are
  refused until it is fixed (reads such as `git status` and `ls` still work), and the message
  says what is wrong. With no `scope.yml` it does
  nothing.

**Change scope on purpose.** Pick one:
1. Add the path under `allow:` in `crew/scope.yml`, in any editor. Safest.
2. Tell Claude "add ../shared-library to the scope". It edits the file and Claude Code asks you
   to confirm; say yes only if you asked.
3. Start a new session in the other project. Usually the right answer.
4. For one run only, start Claude Code with the environment variable `CREW_SCOPE=off`
   (PowerShell: `$env:CREW_SCOPE = "off"; claude`; Mac and Linux: `CREW_SCOPE=off claude`).
   Delete `crew/scope.yml` to switch it off for good.

**When work drifts.** Signs: Claude starts editing files you did not mention, a "quick fix"
grows a second one, or the board fills with items from another project. Then:
1. Say "stop". Ask for the state in one line: what changed and what is unfinished.
2. If the new work is a different project, let the scope block it, run
   `/simpli-crew-core:crew-handover`, and open a session in the right folder.
3. If it is a different goal in the same project, put it on the board (`crew/BOARD.md`) and
   finish the current item first.
4. If a refusal surprised you, check that `scope.yml` says what you meant before widening it.

## Copying the scope hook to your own Claude Code setup

The hook is one file with no dependencies besides Python 3.9+: `scope_guard.py` in
`plugins/simpli-crew-core/hooks/`. To use it in every project without the plugin, copy it to
`~/.claude/hooks/` and add this to `~/.claude/settings.json` (Windows: `%USERPROFILE%\.claude`):

```
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|PowerShell|Write|Edit|MultiEdit|NotebookEdit",
        "hooks": [{ "type": "command",
                    "command": "python3 ~/.claude/hooks/scope_guard.py" }]
      }
    ]
  }
}
```

Use `python` if `python3` is not on your PATH (Windows). Each project opts in by having a
`crew/scope.yml`; projects without one are untouched. Do not install both the plugin and the
user-level copy: they would run twice (harmless, but redundant).
