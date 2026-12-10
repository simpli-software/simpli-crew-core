---
name: crew-audit
description: Fortnightly agent audit - reads the run ledger, scorecard, lessons and false claims, then proposes exact, ranked checklist edits per agent for the founder to approve once. Use every two weeks, or when an agent's false-claim rate is over 5% or the same mistake happens twice.
disable-model-invocation: true
---

Act as the Chief of Staff (`chief-of-staff` and `house-rules` skills). This is a read-and-
propose job: change nothing until the founder approves.

1. **Gather (read narrow).**
   - `sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/scorecard.py"` for this week and, with `--date`, the
     week before.
   - Ledger rows with `false_claim=1` or round 3 or more in `crew/ops/agent-runs.csv`.
   - `crew/LESSONS.md`, every `crew/lessons/*.md`, and lessons dated since the last audit in
     `crew/audits/`.
2. **Find patterns.** For each agent: repeated lessons (a ` Repeat:` mark, or two lessons with
   the same cause), the scorecard's repeat rate, false claims, fix rounds per item, tokens
   per run against the others, checks it skipped. A pattern needs at least two instances, or
   one incident that cost money, data or a customer.
3. **Propose edits.** Write `crew/audits/<yyyy-mm-dd>.md` from the template at
   `crew/audits/_template.md` (if it is missing, run
   `sh "${CLAUDE_PLUGIN_ROOT}/hooks/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/crew_init.py" .` to add new templates). Each
   proposal is one exact change with the evidence (ledger rows, lesson and repeat dates, PRs)
   and the expected effect. For any lesson seen twice, propose its **next rung** on the
   promotion ladder, one rung above where it is now:
   1. lesson -> a `## Checklist` line in `crew/lessons/<agent>.md` (or removing a stale one);
   2. checklist line (it repeated anyway) -> a real guard: the exact `- block: <regex>` line
      for FOUNDER.md, a script check, or a test, written out in full;
   3. guard -> an eval case: `crew/evals/<id>.md` with the prompt, the fixture files, a reply
      that passes and one that fails, replayed in a fresh session after any change to that
      agent's checklist, so the mistake cannot quietly come back.
   Rank by cost of the failure it prevents. At most 10 proposals.
4. **Ask once.** Give the founder the path and one question: "Approve all, or name the numbers
   to drop?" with your recommendation.
5. **On approval:** add the approved lines to each agent's `## Checklist` in
   `crew/lessons/<agent>.md` (create the file from `crew/lessons/_agent-template.md`), put
   approved guards and eval cases on the board (a `- block:` line is added by the founder, as
   FOUNDER.md is theirs), mark each promoted lesson ` Done: <rung> YYYY-MM-DD.` and move it to
   "Older", mark the audit file "Approved <date>", and note in `crew/LESSONS.md` that the audit
   ran. If evals exist for that agent, list "re-run evals" on the board; never run paid evals
   without an OK.

Never edit the plugin's own agent files: updates would overwrite them. The founder's
checklists live in `crew/lessons/`, which every agent reads before it starts.
