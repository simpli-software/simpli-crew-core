# Simpli Crew Core

A Claude Code plugin: a Chief of Staff agent and seven specialist agents for a solo founder,
plus hooks and templates that keep the work written down and inside limits you set. It also
ships a general engineering process you can copy (see [process/](process/README.md)).

Version 0.2.0 (beta). MIT licence.

## Have your AI agent set it up

Give your AI coding agent this repository and say "set this up for me". It follows
[INSTALL-FOR-AI-AGENTS.md](INSTALL-FOR-AI-AGENTS.md): it asks you a few questions, installs the
plugin with your OK, and copies the agent templates and pull-request template into your project.
It also works for agents that are not Claude Code (templates and process only, no plugin).

## What it is

- **Agents:** chief-of-staff, product-manager, developer, test-runner, senior-developer,
  release-reviewer, copywriter, support-agent. You talk to the Chief of Staff; it writes briefs,
  runs the others and checks their claims before reporting.
- **Skills:** `house-rules` plus the commands `crew-onboard`, `crew-start`, `crew-handover` and
  `crew-audit`.
- **Hooks:** a guard (blocks pushes to main, force pushes, printing `.env`, secret-looking
  writes and any command patterns you list), a scope guard (keeps a session's writes inside
  paths you allow), a session-start reminder, a lesson log for failed tool calls and a stop check.
- **Templates:** the `crew/` folder that `crew-onboard` creates in your project: board, decisions,
  lessons, waiting list, next-session file, scope file.
- **Evals:** scenario cases and a runner (`evals/`). Listing them is free; `--live` uses your
  own Claude usage.
- **Process:** [process/](process/README.md), a reusable pull-request, review, deploy, handover
  and lessons process with agent templates.
- **Roster:** [process/agents.md](process/agents.md), every agent role, where it lives in this
  repo and how work moves through them.

## Requirements

- Claude Code 2.1 or later, signed in with your own plan or API key.
- Python 3.9 or later (the hooks and scripts use only the standard library).
- Git. On Windows, Git for Windows, because the hooks run through its `sh`.

## Install

Option 1, straight from GitHub (no clone; installs what is on the default branch):

```
claude plugin marketplace add simpli-software/simpli-crew-core
claude plugin install simpli-crew-core@simpli-crew
```

Option 2, from a clone of this repository:

```
claude plugin marketplace add <path to your clone>
claude plugin install simpli-crew-core@simpli-crew
```

Restart Claude Code, then run `claude plugin list`; you should see `simpli-crew-core` enabled.

## Use

1. Open Claude Code in your project folder.
2. `/simpli-crew-core:crew-onboard` creates a `crew/` folder from the templates and asks about
   your business. Review what it wrote.
3. `/simpli-crew-core:crew-start` begins a session: it states the scope, reads the last handover
   and the waiting list.
4. Ask the Chief of Staff for work. Or run it as the main agent:
   `claude --agent simpli-crew-core:chief-of-staff`.
5. `/simpli-crew-core:crew-handover` ends a session and writes the next-session file.
6. `/simpli-crew-core:crew-audit` every couple of weeks looks for repeated mistakes.

More: [How it works](docs/HOW-IT-WORKS.md), [Sessions](docs/SESSIONS.md),
[Code map](docs/CODEMAP.md).

## Limits

- **What is enforced, and what is instructed.** The agents' approval and honesty rules are instructions to the model. They are followed
  reliably but they are not locks. Only the hooks enforce anything.
- The scope guard keeps a session on task; it is not a sandbox. It does not see what a script
  run by `python`, `node` or `perl` writes, paths that come from `xargs` or `find -exec`,
  encoded PowerShell, or text built at run time. When it cannot tell where a command writes, it
  lets the command through.
- Add the commands that spend or send money to the block list in `crew/FOUNDER.md`; the hooks
  cannot know every tool you use.
- The agents draft and flag. Finance, legal and security output is not professional advice.
- Beta software. Expect rough edges and read what an agent proposes before you approve it.

## Development

```
python -m unittest discover -s tests -q
python evals/run.py        # lists cases; never adds --live without your OK
claude plugin validate .
claude plugin validate ./plugins/simpli-crew-core
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
