# Founder profile

Every agent reads this file. Fill it in with `/simpli-crew-core:crew-onboard`, then edit it any
time. Never put keys, passwords or tokens in this file: name accounts, never credentials.

## Company and products
- Company:
- Products (name, one line each, repo or URL):

## Customers and the problem
- Who buys:
- The problem we solve:

## Voice
- Three words:
- Words to avoid:
- Sample text 1:
- Sample text 2:

## Brand basics
- Colours, fonts, logo file location:

## Tech stack and repos
- Stack:
- Repos:
- Main branch name: main

## Checks (the stop hook runs these before an agent may say "done")
One command per `- check:` line, run from the project root. Leave none to switch the hook off
for this project, or set `- stop-check: off`.
- stop-check: on
- check-timeout: 600
<!-- examples, remove the leading "x" to enable:
x- check: npm test --silent
x- check: npx eslint .
x- check: pytest -q
x- check: ruff check .
-->

## Guard and hooks
The guard blocks pushes to the main branch, force pushes, printing .env files, deletes outside
the project and secret-looking text in files. Lesson capture logs failed or blocked tool calls
to crew/lessons/_pending.md (tool and a short error only) for the Chief of Staff to turn into
lessons. Add `- block:` lines (regular expressions) for
commands that spend or send, so agents must stop and ask.
- guard: on
- session-start: on
- lesson-capture: on
- main-branch: main
<!-- examples, remove the leading "x" to enable:
x- block: \bstripe\s+(charges|payment_intents|refunds)\s+create
x- block: \baws\s+ses\s+send
x- block: \btwilio\s+api.*messages
-->

## Tools and accounts (names only)
-

## Usage and team size
- Weekly usage budget (% of plan, or $ of API spend):
- Usage resets on (weekday):
- Agents at once (cap): 4
- Agents per repo or area: 2
- agent-floor: off
- agent-floor-count: 2
<!-- Agent floor: `on` blocks a turn's end once when fewer than that many background agents are
running, so Claude starts the next board item or says why not. It keeps work moving but uses
more of your plan. Keep the count at or below your cap. -->

## Spend limits
- Spend without asking: $0
- Standing budgets (recorded in crew/memory with expiry): none

## Approvals
Always needs my OK: spend, send, publish, deploy, legal or financial commitments, destructive
changes, account and security settings.
- Merge green PRs without asking: no
- Standing OKs: see crew/memory/INDEX.md

## Board
- Board: crew/BOARD.md   (or: GitHub Issues in <owner/repo>)

## Legal location and markets
- Company based in:
- Selling to:

## Hours
- Working hours and time zone:
- Reach me for: P1 problems, money, legal, anything irreversible
