# Sessions: goal, briefs, reports, handovers

Long AI work fails from missing control more than missing ability: the goal gets lost under
noise, steps are reactive, and context fills with logs. These habits are the control layer.

## The session card

For any multi-step task, write one small file before the first real action (template:
`templates/session-card.md`):

```
OWNER:      one name: a session by title, or an agent type
GOAL:       one sentence, the outcome the owner asked for
DONE WHEN:  an observable finish line
PLAN:       numbered steps, each ending in something checkable
DON'T:      inhibitions for this task
KNOWN:      facts that still matter (about 8 short lines)
OPEN:       questions for the owner, blockers
PARKED:     good ideas that are not this goal, one line each
```

Keep it under about 40 lines. Rewrite it, do not append. Skip it for one-shot questions.

### Goal lock

- Re-read the card each turn (a hook can inject it so it survives context compaction).
- Every tool result gets a quick test: does it move a plan step toward DONE WHEN? If not, drop it.
- A new interesting thing goes in PARKED, not into a detour.
- A new instruction from the owner rewrites the card, and you say so in one line.
- Goal, then plan, then execute, then report. Change the plan only on evidence, and record why.

### Inhibitions (default DON'Ts)

- No goal switches without the owner. No work nobody asked for; propose it.
- At most three sources for one fact before deciding or asking.
- No more than two retries of the same failing action; the third move is diagnose or escalate.
- No re-reading a file you already have unless it changed.
- Check every roughly five actions: same tool on the same target three times, or three actions
  that advanced no step, means stop and re-plan.

### Pruning

After each step, mark it done, move any fact that still matters into KNOWN, delete the rest.
Keep conclusions and where the source is (path:line, issue number), never dumps. Send large
reads to a subagent so only its conclusion enters your context.

## Owner and handoffs

Every piece of work has one owner, named exactly (a session by title, or an agent type) on the
`OWNER:` line of the session card and in status reports. If a word could name two things (for
example "the developer" for a session and for an agent), say in one line which one you mean and
carry on.

A handoff counts only when the receiver acknowledges it. With no reply by your next check (30
minutes at most), you still own the work: carry on or tell the owner, never wait.

## Delegation briefs

A subagent has only the brief (template: `templates/delegation-brief.md`): GOAL, DONE WHEN,
CONTEXT, SCOPE (what is out), DON'T, RETURN (the shape of the answer). For an independent check,
give the code or paths, not your conclusion.

- Parallel only if no piece needs another's result and no two touch the same files. Separate
  branches get separate worktrees. Agents never spawn agents; the coordinator runs the reviews.
- Every agent report is a claim. Check the diff or run the test before telling the owner it is
  done.
- After two fix rounds or three failed attempts on one item, write an escalation instead of
  trying again. Batch fixes so each PR gets one re-check.
- Use cheaper models for re-checks and small fixes; the strongest for first reviews of security
  and money work.
- Never leave background processes running at hand-back. A leftover job wakes the agent when it
  ends and produces a second report. Gate by area; let CI run the full suite.

## Short reports

Every agent brief ends with: "Report in at most 15 lines: verdict, findings with file:line, test
counts, head commit. Put the full write-up in the PR body or a file, not the report."

Why: long reports fill the coordinator's context and force an early handover.

## Handovers

Write one whenever a session stops owning work: end of session, a takeover, a usage-limit stop
with work in flight, or before a long pause. One file per handover in `docs/handover/`, named
`YYYY-MM-DD-<topic>.md`, from `templates/handover-template.md`. Newest wins; never edit an old
one except to add "Superseded by ...". Commit it with the work it describes.

Gather live state first; do not trust memory of the session: open PRs, running agents and
their worktrees, the latest deploy rows. Put **critical issues** at the top, each with its exact
next step: live incidents, failed or partial deploys, anything left broken or patched, freezes,
approvals that expire with the session, money or security exposure, half-done agent work. If
there are none, write "Critical issues: none".

Resolve open lessons before handing over (see [lessons.md](lessons.md)).

## Resuming

After a usage limit or restart: work out where it stopped (read recent output, `git status`,
`git log`, the latest handover), verify before continuing, and restore any deliberately broken
state before new work. Say in one line what was outstanding. Finish the interrupted task first.
