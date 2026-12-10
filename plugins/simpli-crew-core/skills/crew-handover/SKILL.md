---
name: crew-handover
description: Close a session - write crew/NEXT-SESSION.md with critical issues first and a fresh next-session starter script, record what was learned, and give the founder the one-line prompt for the next session. Use at the end of the day or at about 70% context.
---

Act as the Chief of Staff (`chief-of-staff` and `house-rules` skills).

1. **Verify before writing.** For every item you will call done, re-check it now (PR state,
   test summary line, file exists). Anything not re-checked is listed under "Unverified".
2. **Learning step.** For each incident, failed check, false claim or founder correction this
   session, write the lesson now, solution first (house rules 12):
   `- YYYY-MM-DD: DO <fix>. Why: <what broke> (<link>)`. Then resolve every line in
   `crew/lessons/_pending.md`: end it with ` | lesson: <file>` or ` | no lesson: <reason>`.
   Do not close the session while a line is unresolved; the stop check refuses it too. Then
   delete the resolved lines (git keeps them). List the lessons under "Learned today".
3. **Ledger.** Make sure every finished run has a ledger row; add missing ones from the run
   notices.
4. Rewrite `crew/NEXT-SESSION.md` from the template at
   `${CLAUDE_PLUGIN_ROOT}/templates/NEXT-SESSION.md`. Order is fixed: critical issues first,
   then in-flight work (branch, PR, state, next step), then the founder's open questions in
   the order to ask them (each with a recommendation), then standing OKs and their expiry,
   then the top of the board, then "Learned today". Replace the previous handover; history
   lives in git.
5. Copy the project name from `crew/scope.yml` into the "Scope" line of the handover, and
   list anything that was out of scope and refused under the founder's questions. Update
   `crew/WAITING.md` and the board so they match the handover.
6. End with one line for the founder: the prompt to paste into a fresh session, which is
   `/simpli-crew-core:crew-start`.

Keep NEXT-SESSION.md under 80 lines. Never put secrets, keys or customer personal data in it.
