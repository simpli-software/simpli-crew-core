# The lessons loop

Every error and every correction becomes a rule, written so the next agent avoids it.

## Format

Write the solution first, as the rule to follow. The error comes after "Why:".

```
- 2026-01-15: DO run the CI command exactly (`lint src tests`), not a narrower local one.
  Why: a PR passed a narrower local gate and failed CI.
```

One line, dated, starting `DO`. Keep rules short and specific enough to act on.

## The loop

1. Capture. A hook or the agent itself notes each failed tool call or correction in a pending
   file (one line each).
2. Resolve. Each pending line gets either a lesson in the standards file, ending
   ` | lesson: <where>`, or ` | no lesson: <reason>`. Do not hand over with unresolved lines.
3. Agents end their final report with a "Lessons:" block in the same format. The coordinator
   adds them at once.
4. Recurring wrong review findings: add a rule to the reviewer's configuration. A right finding
   that recurs across repos goes into the shared standards.
5. Prune. Lessons that only one repo hits move to that repo's own section; the general file stays
   short enough to be read at the start of every session.

## Why

Without the loop the same mistake is made by each new session. With it, a fix made once is
carried to every agent that reads the standards.
