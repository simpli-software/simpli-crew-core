---
name: crew-onboard
description: First-run setup for Simpli Crew in this project - copies the operating-system templates into crew/, then interviews the founder one question at a time to fill in crew/FOUNDER.md. Safe to re-run; never overwrites existing files.
disable-model-invocation: true
allowed-tools: Bash(sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/crew_init.py" *) Read Edit Write
---

1. Run `sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/crew_init.py" .` from the project root
   (the launcher finds `python3` or `python`). It
   copies the templates into `crew/` and skips any file that already exists. Report the
   created / skipped counts in one line.
2. Interview the founder to fill `crew/FOUNDER.md`. **One question at a time**, each with a
   suggested answer they can accept with "yes". Order: company and product; customers and
   the problem; voice (three words, words to avoid); tech stack and repos; checks to run
   before "done" (suggest the commands you can see in package.json, pyproject.toml,
   Makefile or CI files); weekly usage budget and reset day; concurrency cap (suggest 4);
   agent floor, a plain yes or no, suggest no (when yes, `- agent-floor: on`; the count
   defaults to 2): say it keeps work moving, because a turn cannot end while fewer than that
   many agents are running unless the board is empty, usage is at the line or you said hold,
   but it uses more of their plan;
   spend limit (suggest $0 without asking); board (suggest `crew/BOARD.md`, or GitHub
   Issues if the repo has a GitHub remote); hours.
   After the repos question, confirm `crew/scope.yml`: set `project:` to the project name
   and `allow:` to this folder (`.`) plus any other repo the founder names (suggest this
   folder only). Explain in one line that Claude cannot write outside it.
   Skip anything you can read from the repo yourself, and list those under "Defaults I chose".
3. Never ask for or write keys, passwords or tokens. Accounts are named, never credentialed.
4. Propose three small, safe first items for the board (for example: a spec for the next
   feature, a test run with a failure list, a README rewrite) and add them as `next`.
5. Finish with: what was set up, the defaults you chose, and "Run
   `/simpli-crew-core:crew-start` to begin."

$ARGUMENTS
