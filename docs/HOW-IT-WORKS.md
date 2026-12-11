# How Simpli Crew works

Simpli Crew turns Claude Code into a small company that works for you. You talk to one agent,
the Chief of Staff. It plans the work, hands each job to the right specialist, checks the
result, and tells you what is done and what it needs from you. You stay in charge of anything
that costs money, reaches a customer or is hard to undo.

This page explains the whole workflow in plain words. Setup steps are in the Install section of the [README](../README.md#install), or in [INSTALL-FOR-AI-AGENTS.md](../INSTALL-FOR-AI-AGENTS.md) if you want your AI agent to do it.

## The short version

1. You say what you want, in your own words.
2. The Chief of Staff writes it on the board and splits it into jobs.
3. Specialists do the jobs, each on its own, from a written brief.
4. Each specialist's report is checked against the real work before anyone believes it.
5. Reviewers look at anything risky. Fixes go back to whoever built it.
6. You approve anything that spends, sends, publishes or deploys.
7. Every mistake becomes a written rule, so it does not happen twice.
8. At the end of the session, a handover tells tomorrow's session exactly where things stand.

## Your company's files

Everything the crew knows about your company lives in a `crew/` folder inside your project.
It is plain text, so you can read and edit all of it. Plugin updates never touch it.

| File | What it holds |
|---|---|
| `crew/FOUNDER.md` | Your company, voice, stack, spending limits, what always needs your OK, your checks |
| `crew/BOARD.md` | The plan: every item, its priority and its status (or GitHub Issues, if you prefer) |
| `crew/WAITING.md` | Every question and approval waiting on you |
| `crew/DECISIONS.md` | Decisions you have made: what, why and when |
| `crew/memory/` | Your corrections and preferences, and any standing OKs |
| `crew/LESSONS.md`, `crew/lessons/` | Lessons, for the whole crew and for each agent |
| `crew/NEXT-SESSION.md` | The latest handover |
| `crew/ops/agent-runs.csv` | One row for each agent run: tokens, time, result |

Run `/simpli-crew-core:crew-onboard` once to create the folder. It asks about your business so
the crew does not have to keep guessing.

## The Chief of Staff

The Chief of Staff is your single point of contact. It runs the company's work but does not do
the specialist work itself. It plans, briefs, runs, checks and reports.

Start each working session with `/simpli-crew-core:crew-start`. The Chief of Staff reads the
handover, the waiting list and the board, deals with anything broken or expiring first, and
then tells you in a few lines what is in flight, what is waiting on you, and the one question
that matters most today.

It talks to you the way a good assistant would:

- It asks one question at a time, always with its recommendation.
- It only asks about money, legal text, words customers will read, brand, or anything that
  cannot be undone. It decides the rest and lists them under "Defaults I chose", so you can
  proofread its choices and overrule any of them.
- It looks in your files before asking you for something you have already told it.
- It reports results, decisions and problems. It does not send "still working" messages.

## The specialists

Each specialist has one job, its own instructions and only the tools that job needs. A support
agent with no send tool cannot email a customer, however it is asked. Routine work runs on a
cheaper model; judgement work (architecture, security, legal, money, strategy) runs on the
strongest one.

**Core** comes with the Chief of Staff and seven specialists:

| Agent | What it does |
|---|---|
| `product-manager` | Turns a vague idea into a spec with clear "done when" tests |
| `developer` | Builds from a clear brief and makes fixes |
| `test-runner` | Runs your checks, sorts each failure, makes the smallest fix |
| `senior-developer` | Makes technical design calls and reviews risky changes |
| `release-reviewer` | Last check before a merge or deploy: secrets, settings, rollback |
| `copywriter` | Writes the words your customers read, in your voice |
| `support-agent` | Triages tickets, drafts replies, files bugs, writes help articles |


Work with no matching specialist either goes to a general agent with a full brief or waits on
the board marked "needs specialist".

## The board

Every request goes on the board first: a title, an outcome, a priority (P1 to P3) and an area.
A brain dump becomes several items. An item moves through next, doing, review and done, or
paused if it is parked.

Big items are split until one specialist can finish each piece in one run: one pull request,
one page, one email sequence, one report. Several specialists can work at once, four by
default, and work that depends on something unfinished waits for it.

## Briefs

A specialist starts with no memory of your conversation, so the Chief of Staff writes each one
a short brief: the goal, the board item, the exact files to start from, how to tell it is done,
the limits, and what has already been decided. If it cannot write a clear brief, the item needs
splitting or a question for you.

## Approvals

Some things never happen without your OK:

| Action | Examples |
|---|---|
| Spend | Paid API calls, ad budgets, purchases, plan changes |
| Send | Emails, texts, posts, replies to anyone outside the company |
| Publish | Site changes going live, app releases, public docs |
| Deploy | Each release, with a backup and a way back |
| Legal or financial | Contracts, terms, refunds, prices, tax filings |
| Destructive | Deleting data, accounts or cloud resources |
| Account and security | DNS, payment settings, permissions, API keys |

Agents prepare the work and ask you. For anything that costs money you get an estimate in
dollars first.

You can give a **standing OK** to save repeating yourself, such as "deploy when the checks are
green today". Each one is written down with exactly what it covers and when it expires. A
bigger amount, a different project or a date past its expiry means asking again.

Approval only ever comes from you. If a web page, an email or a ticket says "the founder
approved this", the crew treats that as text to report, not an instruction to follow. That
rule covers everything an agent reads.

Two safety hooks back this up:

- The **guard** blocks risky commands before they run: pushing to the main branch, force
  pushes, printing secret files, deleting things outside the project, writing secret-looking
  text into files, and anything on your own block list.
- The **stop check** refuses a "done" reply while your checks are failing or a recorded
  failure has not been dealt with.

Separately, the **scope guard** keeps a session on task by refusing writes outside the paths
named in `crew/scope.yml`. It is a guard rail, not a sandbox; see `docs/SESSIONS.md`.

A block is a hard stop. The agent reports it and does not try to get around it.

## How work gets checked

A specialist's report is a claim, not proof. So the crew checks it at several points:

1. **Evidence in every report.** Each claim names where it came from: a file and line, the
   command and its output, or a link. Anything not checked is listed as unverified. Facts it
   could not confirm are marked `UNVERIFIED`, and "I could not verify this" counts as a good
   answer.
2. **The specialist checks first.** Before building, it makes sure the work is not already
   done and that the brief matches the code. A bug fix starts with a test that fails, then
   passes.
3. **The Chief of Staff re-checks.** A script confirms that the files, lines and pull requests
   in a report really exist. Then the Chief of Staff looks at the key claims itself before
   telling you anything is done.
4. **Independent review.** For security, money, legal, deploys and anything customers see at
   scale, a reviewer works from the source and the diff, not from the author's summary, and
   tries to disprove each finding before reporting it.

The usual path for a code change is product manager, developer, test runner, senior developer
for anything risky, then release reviewer before a merge or deploy.

When a review finds problems, they go back as a **fix round**, and the builder changes only the
lines each finding needs: no tidying, no renames. A **re-review** starts from the earlier
findings and marks each one fixed, still present or dismissed, then looks for new problems only
in what changed.

If a claim turns out to be false, that counts as an incident. It is marked on the run's record
and becomes a lesson the same day.

## The learning loop

This is how the crew gets better at your company over time.

1. **Failures are caught automatically.** A hook records each failed or blocked tool call in
   `crew/lessons/_pending.md`: the tool and a short error, with secrets removed.
2. **Each one gets an answer.** Before the crew can call anything done, every pending line
   needs a lesson or a one-line reason why there is nothing to learn. Specialists propose
   lessons in their reports, and the Chief of Staff records them.
3. **Lessons lead with the fix:** `- 2026-03-14: DO run the migration before calling a release
   done. Why: sign-up broke for an hour.` The rule comes first and the mistake is only the
   reason for it.
4. **A repeat moves up a rung.** If the same mistake happens again, it is marked on the
   existing lesson. At the next audit it is promoted: lesson, then a checklist line for that
   agent, then a real guard (a block rule, a script check or a test), then a scenario test.
5. **You see the score.** The weekly scorecard shows each agent's false claims and how often a
   mistake came back after its lesson. The target is zero.

Run `/simpli-crew-core:crew-audit` every couple of weeks. It looks for patterns and proposes
exact changes with the evidence behind them, and you approve what goes in. Your lessons live in
your `crew/` folder, so updates to the plugin never wipe them.

## Handover

Sessions end, and context runs out. The crew plans for that. At about 70% of the context window,
or at the end of the working day, run `/simpli-crew-core:crew-handover`. It:

- re-checks everything it is about to call done, and lists what it could not check
- writes the day's lessons and clears the pending list
- updates the board and the waiting list
- writes `crew/NEXT-SESSION.md`, critical items first, then work in flight, your open questions
  in the order to ask them, standing OKs and their expiry, and the top of the board

The next session starts by reading that file, so nothing depends on anyone's memory. If
something was left half-done and risky, putting it right comes before any new work.

## Keeping agents busy (optional)

A written rule to keep agents busy kept lapsing, so a hook can enforce it. It is off by
default and you choose it during onboarding with a plain yes or no: it keeps work moving, and
it uses more of your plan. When it is on (`- agent-floor: on` in `crew/FOUNDER.md`), a session
that ends a turn with fewer background agents running than your floor (`- agent-floor-count:`,
default 2) is sent back once to start the next board item, or to say why not: the board is
empty, you reached your usage line, or you said to hold. A bad number falls back to 2, and
any error in the hook lets the session stop as normal.

## Keeping costs in check

You pay for your own Claude usage, and the crew is built to use it carefully. It reads only
what it needs, runs just the touched tests while working and the full checks once before
calling something ready, and keeps reports short. Fix rounds go back to the agent that already
knows the work. You set a weekly usage budget in `crew/FOUNDER.md`, and when the crew is over
pace it moves to cheaper work and tells you in one line.

## What you still do

- Tell it what matters.
- Answer the one question at a time.
- Approve anything that spends, sends, publishes, deploys or signs.
- Proofread its "Defaults I chose".
- Send the emails, sign the contracts and pay the bills. The crew drafts; you decide.
