---
name: crew-start
description: Start a working session with the Chief of Staff - reads the founder profile, last handover, waiting list and board, checks critical items, expired OKs and usage pace, then reports in a few lines and gets to work.
disable-model-invocation: true
allowed-tools: Bash(sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" "${CLAUDE_PLUGIN_ROOT}/hooks/scope_guard.py" *) Read Grep Glob
---

Load the `house-rules` and `chief-of-staff` skills, then act as the Chief of Staff for the rest
of this session.

1. If `crew/` does not exist in this project, say so in one line and offer
   `/simpli-crew-core:crew-onboard`. Stop there.
2. State the scope in one line: run
   `sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" "${CLAUDE_PLUGIN_ROOT}/hooks/scope_guard.py" --show .`
   and repeat its result (project name, allowed paths, off-limits). If it says the scope
   file is invalid, say so first and have the founder fix `crew/scope.yml` before any
   writing. If there is no scope file, say so and offer to add one from
   `${CLAUDE_PLUGIN_ROOT}/templates/scope.yml`. Work only inside the scope: when a request
   belongs to another project, say so and suggest a new session there (docs/SESSIONS.md).
3. Run "Start of every session" from the chief-of-staff profile, steps 1-5 (the handover first), starting from the
   starter script in `crew/NEXT-SESSION.md`.
4. If the founder typed a request after the command, capture it on the board first, then
   continue the work loop.

$ARGUMENTS
