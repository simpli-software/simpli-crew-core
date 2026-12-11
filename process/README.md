# Engineering process

A small, reusable way to run software work with AI agents and keep a human in charge. It is the
process the Crew plugin was built around, written so you can adopt it without the plugin. Copy
what helps, change what does not fit.

Words used here: **the owner** is the person who is accountable for the product and says yes to
anything that costs money, is hard to undo, or reaches customers. **An agent** is any AI session
or subagent doing a task. **The builder** is the one session (or person) that merges and
coordinates; agents hand work back to it.

## The pipeline

```
brief -> draft PR -> local gate -> test analyzer -> senior review -> (DB review)
      -> one batched fix round + re-check -> CI green -> merge -> predeploy review
      -> preflight only -> owner's OK where required -> live deploy with rollback
```

1. **Draft PR.** All work reaches the main branch through a pull request, opened as a draft.
2. **Local gate.** The author runs the repo's own tests, lint, format and type checks on the
   touched area and writes the counts in the PR body. Only then is the PR marked ready.
3. **Test analyzer.** A separate agent reverts the non-test changes in a scratch checkout and
   runs the new tests. A test that still passes proves nothing.
4. **Independent senior review.** A new reviewer, given the diff and not the author's
   conclusions, for anything touching auth, tenancy, migrations, payments, money display or
   public endpoints.
5. **Database review** for migrations and SQL.
6. **One batched fix round, then a re-check.** Findings are fixed together in one push. The
   re-check starts from the earlier findings: fixed, still present, or dismissed.
7. **CI green, then merge.** Agents never merge or deploy; one coordinator does, after every
   required check is green.
8. **Deploy.** Predeploy review, preflight only, then the live run with a backup and a
   rollback line.

## Why it looks like this

- **Draft until green** because each push to a ready PR re-runs CI, which costs time and money.
  Aim for one or two CI runs per PR.
- **A separate reviewer** because an author's own summary is a claim, not evidence.
- **Agents never merge or deploy** because a mistaken agent should be able to waste an hour,
  never ship to customers.
- **Short reports** because long ones fill the coordinator's context and force early handovers.
- **Hard stops for the owner** because some mistakes cannot be undone with a revert.
- **Proved on the real thing** because passing unit tests says the code matches the tests, not
  that the feature works. Every behaviour change says where it ran end to end.
- **One named owner** because work with two owners, or none, is dropped. A handoff counts only
  when the receiver acknowledges it.
- **Checks sized to the change** so the full routine goes where a mistake is costly, and docs-only
  changes do not wait on it.
- **Public repos get an identity check** before the first push, because a commit cannot be quietly
  taken back once it is public.

## Contents

| File | What it covers |
|---|---|
| [agents.md](agents.md) | The full roster of agent roles, where each one lives, who does each step |
| [pull-requests.md](pull-requests.md) | Branches, commits, PR body, gates, proof on the real thing, scoped fixes, merging, public repos |
| [review.md](review.md) | The review sequence, right-sized checks, and what each reviewer checks |
| [deploy.md](deploy.md) | Predeploy review, preflight, live run, rollback, hard stops |
| [sessions.md](sessions.md) | Session card and goal lock, delegation briefs, short reports, handovers |
| [lessons.md](lessons.md) | The lessons loop: every error becomes a rule |
| [templates/](templates/) | PR template, handover, session card, brief, deploy script, merge script |
| [templates/agents/](templates/agents/) | Agent definitions with `{{placeholders}}` to fill in |

## Adopting it

1. Copy `templates/pull_request_template.md` to `.github/pull_request_template.md`.
2. Copy the agent files you want into `.claude/agents/` and replace every `{{placeholder}}`.
   [agents.md](agents.md) lists the roles; an AI agent can do this for you, see
   [INSTALL-FOR-AI-AGENTS.md](../INSTALL-FOR-AI-AGENTS.md).
3. Write down your hard stops (see [deploy.md](deploy.md)) in the file your agents read first.
4. Start a lessons file (see [lessons.md](lessons.md)).

None of this replaces judgment. It makes the common failures cheap to catch.
