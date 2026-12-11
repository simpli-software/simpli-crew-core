# Install this for your human (instructions for AI coding agents)

You are an AI coding agent. Your human asked you to "set this up". This file tells you how, step
by step. Follow the steps in order. Each step says how to check it worked and what to do if it did
not. If a check fails and the fix does not work, stop and tell your human what failed; do not carry
on.

## 0. What you are installing

This repository, Simpli Crew Core, has three parts. You can install any of them.

| Part | What it is | What it changes in the project |
|---|---|---|
| The plugin | `plugins/simpli-crew-core/`: eight ready agents, a few commands, and hooks that block pushes to main, force pushes, printing `.env` files and secret-looking writes. Claude Code only. | Adds a plugin to the Claude Code settings of the scope you choose (project or user). Nothing else until your human runs the commands. |
| Agent templates | `process/templates/agents/**/*.md` (the top folder plus `design/`, `marketing/` and `media/`): generic agent definitions with `{{PLACEHOLDER}}` values. Plain Markdown. | Copies chosen files into the project's `.claude/agents/`, with every placeholder filled in. |
| The process | `process/`: pull-request, review, deploy, session and lessons guides, a PR template and a session card. Plain Markdown. | Copies the PR template to `.github/pull_request_template.md`, the session card to a docs folder, and optionally adds a rules block to the project's `CLAUDE.md` or `AGENTS.md`. |

The roster of roles is in `process/agents.md`. If you are not Claude Code, skip to
[section 9](#9-if-you-are-not-claude-code): you install the templates and process only, with no
plugin and no hooks.

## 1. Ask your human first

Do not change anything until you have these answers. Ask one question at a time, with your
recommended answer, and write the answers down.

1. **Which project folder?** The absolute path of the project to set up. Recommended: the folder
   you are in now. Everything below happens inside it, except the clone of this repository.
2. **OK to install the plugin?** Say what it does (section 0). Offer two scopes: `project` (only
   this project; recommended) or `user` (all their projects; this changes their user-level Claude
   Code settings). Wait for a clear yes.
3. **Which templates?** List the files in `process/templates/agents/` and its `design/`,
   `marketing/` and `media/` subfolders, and say what each is for (`process/agents.md`). Recommended to start: `test-analyzer`, `senior-reviewer`,
   `plan-reviewer`, `build-error-fixer`. Add the others when a real need shows up.
4. **The project's commands:** the test command for one area or file, the full lint command, the
   type-check command, the build command, and the file names for the project's README or code map,
   decisions file and CLAUDE.md. Look in the project's `package.json`, `pyproject.toml`,
   `Makefile` or CI files first and propose what you find; ask only for what you cannot find.
5. **OK to add a rules block to `CLAUDE.md` or `AGENTS.md`?** (section 7). Default: no.

Check: you have five answers. If your human says no to the plugin, skip sections 3 to 5 and do the
rest.

## 2. Prerequisites

Run each command and compare with the requirement. These are the requirements from `README.md`.

```
claude --version
```

Needs Claude Code 2.1 or later, signed in with your human's own plan or API key.

```
python3 --version
```

Needs Python 3.9 or later. On Windows use `python --version`. The hooks and scripts use only the
standard library.

```
git --version
```

Needs Git. On Windows it must be Git for Windows, because the hooks run through its `sh`.

If a check fails: tell your human which one and what version you found. Do not install system
software yourself.

## 3. Get this repository

Pick an empty folder outside the project (for example next to it). Clone, then confirm.

```
git clone https://github.com/simpli-software/simpli-crew-core.git
```

```
git -C simpli-crew-core log -1 --format=%h
```

Check: the second command prints a short commit id. If the clone fails (no network, no access), ask
your human for a local copy of the repository and use its path as `<clone>` below.

## 4. Validate and install the plugin

Skip this section if your human said no to the plugin.

Validate the plugin files first (these are the commands from `CONTRIBUTING.md`). Run them from
inside `<clone>`.

```
claude plugin validate .
```

```
claude plugin validate ./plugins/simpli-crew-core
```

Check: both report that validation passed. If one fails, stop and show your human the message.

Then install, exactly as `README.md` gives it. Run these from your project folder. Both options
default to scope `user`, which changes your human's user-level settings; if they chose `project`,
add `--scope project` to both commands of the option you use (the flag is listed by
`claude plugin install --help` and `claude plugin marketplace add --help`).

Option 1 (first choice), straight from GitHub. This installs what is on the repository's default
branch, which may be newer or older than your clone.

```
claude plugin marketplace add simpli-software/simpli-crew-core
```

```
claude plugin install simpli-crew-core@simpli-crew
```

For project scope instead:

```
claude plugin marketplace add simpli-software/simpli-crew-core --scope project
```

```
claude plugin install simpli-crew-core@simpli-crew --scope project
```

Option 2, from your clone (use it if Option 1 fails, or your human wants exactly the commit you
cloned):

```
claude plugin marketplace add <path to your clone>
```

```
claude plugin install simpli-crew-core@simpli-crew
```

For project scope instead:

```
claude plugin marketplace add <path to your clone> --scope project
```

```
claude plugin install simpli-crew-core@simpli-crew --scope project
```

Verify:

```
claude plugin list
```

Check: the output lists `simpli-crew-core` as enabled. A project-scope install writes the
marketplace source into the project's `.claude/settings.json`: with Option 1 that is the GitHub
name (safe to share with the team), with Option 2 it is the clone's local path, which is specific to
this machine, so tell your human not to commit that file as it stands. If the plugin is missing: run
`claude plugin marketplace list` and check the marketplace `simpli-crew` is there; if not, re-run
`marketplace add`. If Option 1 fails (for example the clone step cannot reach GitHub), report the
error line to your human and use Option 2. If the install is refused or asks for
confirmation you cannot give, stop and tell your human.

## 5. Steps only your human can run

The plugin's commands are interactive slash commands inside Claude Code. You cannot run them for
your human. After the install, say exactly this, then wait:

> I have installed the plugin. Please restart Claude Code in this project folder. Then type
> `/simpli-crew-core:crew-onboard` and answer its questions. It creates a `crew/` folder. After
> that, `/simpli-crew-core:crew-start` begins a session, and `/simpli-crew-core:crew-handover` ends
> one. Tell me when you are done.

Optional, for the Chief of Staff as the main agent, your human can start Claude Code with:

```
claude --agent simpli-crew-core:chief-of-staff
```

Check: your human confirms a `crew/` folder now exists in the project. If they say a command is not
found, have them restart Claude Code and run `claude plugin list` again.

## 6. Copy the templates and fill every placeholder

Work inside the project folder. Do not edit the clone's files.

1. Create the destination if it does not exist:

```
mkdir -p .claude/agents
```

2. Copy only the agent files your human chose, each straight into `.claude/agents/` (no
   subfolders; every template name is unique). Examples (repeat per file):

```
cp <clone>/process/templates/agents/test-analyzer.md .claude/agents/test-analyzer.md
```

```
cp <clone>/process/templates/agents/design/ui-ux-designer.md .claude/agents/ui-ux-designer.md
```

3. Replace every `{{PLACEHOLDER}}` in each copied file with a real value, using your file editor.
   Use this table. Use the answers from section 1. A value that is a command goes in as the exact
   command; a value that is a file name goes in as a path relative to the project root. If the
   project has nothing for a placeholder (for example no deploy log), ask your human; do not guess,
   and do not leave it blank.

| Placeholder | What goes in it |
|---|---|
| `{{PROJECT}}` | The project's name, as your human writes it |
| `{{BASE}}` | The main branch name that PRs merge into (for example `origin/main`) |
| `{{CLAUDE_OR_README}}` | The file agents should read first: `CLAUDE.md`, `AGENTS.md` or `README.md` |
| `{{CODEMAP_OR_README}}` | The file that maps the code (for example `docs/CODEMAP.md`), or `README.md` |
| `{{README_OR_CODEMAP}}` | Same as above, whichever file the project has |
| `{{README_AND_DEPLOY_DOC}}` | The README and the deploy document, for example `README.md and docs/DEPLOY.md` |
| `{{DECISIONS_FILE}}` | The file that records deliberate choices (for example `docs/DECISIONS.md`); create an empty one if your human wants it |
| `{{DEPLOY_DOC}}` | The document describing how deploys are done |
| `{{DEPLOY_LOG}}` | The file where every deploy is logged |
| `{{ROLES_OR_GRANTS_FILE}}` | The file that defines database roles and grants, or the migration folder that does |
| `{{TARGETED_TEST_COMMAND}}` | The command that runs one test file or area, quietly |
| `{{LINT_COMMAND}}` | The project's lint (and format check) command |
| `{{TYPE_COMMAND}}` | The project's type-check command |
| `{{BUILD_COMMAND}}` | The project's build command |
| `{{E2E_TEST_COMMAND}}` | The command that runs the browser end-to-end tests |
| `{{A11Y_COMMAND}}` | The project's accessibility test command, or the one-off checker your human approves |
| `{{BUNDLE_COMMAND}}` | The project's bundle-size check command |
| `{{LIGHTHOUSE_TARGET}}` | The page-speed score the project aims for (for example `90 or higher`) |
| `{{DEVICE_WIDTHS}}` | The screen widths to test, in CSS pixels (for example `390, 768 and 1280`) |
| `{{LANGUAGES}}` | The languages and frameworks the project uses |
| `{{BLOAT_TOOLS}}` | The dead-code and unused-dependency tools to run for those languages |
| `{{DOCS_TO_CHECK}}` | The docs to compare with the code, as a list of paths |
| `{{REPORT_DIR}}` | A folder outside the repo, or ignored by git, where audit reports are written |
| `{{PLANS_DIR}}` | The folder for the architect's plans (for example `docs/plans`) |
| `{{REVIEWS_DIR}}` | The folder for the architect's readiness reviews (for example `docs/reviews`) |
| `{{IN_SCOPE_TARGETS}}` | The systems and domains your human owns and authorises security testing on |
| `{{DAILY_PROBE_BUDGET}}` | The most the vendor prober may spend per day, in plain money, set by your human |
| `{{PROBE_LOG}}` | The file that records each vendor probe and its cost |
| `{{DESIGN_SPEC}}` | The written design rules the design reviewer judges against (a file path) |
| `{{BRAND_GUIDE}}` | The brand guidelines file or folder |
| `{{REFERENCE_DOC}}` | The file listing the practice sources and standards agents should cite |
| `{{INSPIRATION_LIST}}` | Where the owner's design inspiration sources are listed (a file path or list) |
| `{{REVIEW_LESSONS}}` | The running log of review findings and patterns (create an empty file if there is none) |
| `{{IMAGE_TOOL}}` | The image generator the owner approves, or `none`; any paid use needs the owner's approval each time |
| `{{VIDEO_TOOL}}` | The video or motion-graphics tool the owner approves, or `none` |
| `{{VOICE_TOOL}}` | The narration or voice tool the owner approves, or `none` |
| `{{SCHEDULER}}` | The social scheduling tool, used for drafts only, or `none` |
| `{{PLAYBOOK}}` | The marketing playbook file (hard rules and channel standards) |
| `{{VOICE_GUIDE}}` | The file describing the product's or client's voice |
| `{{EXAMPLES_DOC}}` | A file of good examples for the copy type |
| `{{REVIEW_STANDARDS}}` | The checklist file the marketing reviewer uses per piece type |
| `{{LIVE_SITE}}` | The address of the live site facts must be checked against |
| `{{WORK_DIR}}` | The folder where drafts and batches are saved |
| `{{CALENDAR_DIR}}` | The folder holding the content calendar files |
| `{{FUNNEL_GUIDE}}` | The file with funnel structure, real-scarcity rules and the pre-launch checklist |
| `{{RECORD_SOURCES}}` | The places the story historian may read: repos, logs, notes, transcripts (paths) |
| `{{EDITING_STANDARDS}}` | The file with loudness, delivery and caption standards for video |
| `{{LOCAL_TRANSCRIBE_COMMAND}}` | The local speech-to-text command |
| `{{TRACKER_FILE}}` | The admin assistant's follow-up tracker file |
| `{{LOCAL_MODEL_COMMAND}}` | The command that hands a brief to the locally hosted model |
| `{{LOCAL_MODEL_STATUS_COMMAND}}` | The command that says whether the local model machine is idle |

Some templates also have a `model:` line. It must stay one of `opus`, `sonnet` or `haiku`. For
`architect`, use the largest model you have, and your human must approve each use.

4. Prove no placeholder is left, across everything you copied:

```
grep -rn '{{[A-Za-z0-9_]*}}' .claude/agents/
```

Check: the command prints nothing and exits with status 1 (no matches). If it prints any line, open
that file, fill the placeholder and run the grep again. Do not move on until it prints nothing.

5. Copy the PR template and the session card:

```
mkdir -p .github docs
```

```
cp <clone>/process/templates/pull_request_template.md .github/pull_request_template.md
```

```
cp <clone>/process/templates/session-card.md docs/session-card.md
```

Check: both files exist in the project. If the project already has a PR template, do not overwrite
it: show your human the differences and ask.

Optionally, if your human wants the guides in the project too, copy them to a folder they choose
(for example `docs/process/`) with `cp -r <clone>/process/*.md <that folder>/`, and skip
`process/templates/agents/` since you already placed those.

## 7. Rules block for CLAUDE.md or AGENTS.md (only with your human's OK)

If your human said yes in section 1, append this block to the project's `CLAUDE.md` (Claude Code)
or `AGENTS.md` (other tools). Create the file if it does not exist. Show your human the block
before you write it.

```
## How we work with agents
- Every change reaches the main branch through a pull request, opened as a draft. Agents never
  merge or deploy.
- Run the project's local gate before every push. Mark a PR ready only when it passes, with a
  `Local gate:` line in the body.
- Every PR that changes behaviour has a `Proved on:` line: where it ran end to end, or `not yet`
  with what is missing and who owns it.
- Every piece of work has one named owner, on an `OWNER:` line.
- Checks scale with the change: auth, tenancy, migrations, payments, money display and public
  endpoints get the full review; docs-only changes get the gate and CI.
- One batched fix round and one re-check per PR. Fix only what a finding asked for.
- Reports are at most 15 lines. Put detail in the PR body or a file.
- Never put secrets in files, commits or chat.
```

Check: the file contains the block once. If it already has a similar section, merge by hand and
show your human the result.

## 8. First run

Take one small change all the way through, to prove the setup works. Your human picks the change;
a typo fix or a small README edit is enough.

1. Start from the main branch and create a branch named as in `process/pull-requests.md`
   (`docs/<topic>` for a docs change).
2. Make the change. Run the project's local gate on the touched area and note the counts.
3. Open the pull request as a draft, using the PR template. Fill every heading; write `None` where
   empty. Add the `Local gate:` and `Proved on:` lines.
4. Run the test analyzer on the branch (for a behaviour change): in Claude Code, ask for the
   `test-analyzer` agent to review the branch, giving it the branch name and nothing else. It should
   answer PASS or GAPS.
5. Report to your human in at most 15 lines: the PR link, the head commit, the gate counts and the
   analyzer verdict. Do not mark it ready, merge it or deploy it. Your human decides.

Check: a draft PR exists with the template headings filled. If the project has no remote or no PR
tool, stop at step 2 and say so.

## 9. If you are not Claude Code

The process guides and agent templates are plain Markdown and work in any tool that takes written
rules or agent prompts. There is no plugin and there are no hooks for you; nothing in this section
needs Claude Code.

1. Do sections 1 and 3 (ask your human, get the repository). Skip 4 and 5.
2. Fill the templates exactly as in section 6, but copy them to where your tool keeps agent or
   subagent definitions, or paste each file's body as the prompt for a custom agent, mode or role.
   If your tool has no such place, keep them in `docs/agents/` and tell your human to name the file
   when they want that role.
3. The front matter (`name`, `description`, `tools`, `model`) is for Claude Code. Map it to your
   tool's own settings: `description` becomes the role's description, `tools` becomes its allowed
   tools, and `model` becomes your tool's small, medium or large model. If your tool has no such
   fields, delete the front matter.
4. Put the rules block from section 7 in the file your tool reads on every run (`AGENTS.md`, or its
   own rules file).
5. Copy the PR template and session card as in section 6, step 5.
6. Run the grep from section 6, step 4, over the folder you used, and do the first run.

Check: the grep prints nothing. The hooks that block pushes to main and secret writes do not exist
for you: you must follow those rules yourself (section 10).

## 10. Never do

- Never merge a pull request or deploy anything. Your human or their coordinator does that.
- Never push to the main branch, force-push a shared branch, or skip the draft PR.
- Never run `evals/run.py --live`. It uses real Claude usage and needs your human's OK each time.
- Never change settings outside the project folder without your human's OK for that exact change.
  The user-scope plugin install is the only exception, and only after a clear yes.
- Never put secrets, keys, tokens, passwords, real email addresses or personal data in any file,
  commit, PR or chat.
- Never invent a command or flag. If you are unsure, run the command's `--help` and read it.
- Never continue past a failed step. Stop, say which step failed and what the output said, and wait.
- Never edit this repository's files in the clone. Copy, then edit your copy.

## 11. Uninstall

Tell your human what you will remove, then:

```
claude plugin uninstall simpli-crew-core@simpli-crew
```

If it was installed at project scope, add `--scope project` (listed by
`claude plugin uninstall --help`). Then remove the marketplace:

```
claude plugin marketplace remove simpli-crew
```

```
claude plugin list
```

Check: `simpli-crew-core` is no longer listed. Then delete the files you copied, only after your
human agrees: the agent files you placed in `.claude/agents/`, `.github/pull_request_template.md`,
`docs/session-card.md`, any process folder you copied, the rules block in `CLAUDE.md` or
`AGENTS.md`, and the `crew/` folder if your human no longer wants it. The clone can be deleted at
any time; nothing depends on it once the marketplace is removed.
