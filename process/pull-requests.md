# Pull requests

Every change reaches the main branch through a PR. No direct pushes to main.

## Branches, titles, commits

- Branch: `feat/<topic>`, `fix/<topic>`, `docs/<topic>`, `chore/<topic>`.
- Title: `<area>: <what changes, in plain words>`, at most 72 characters.
- Commits: `<area>: <summary>`, ending with the agent's co-author line if an agent wrote it.
- Small, reviewable commits. Merge main into your branch with a merge commit, never force-push
  a shared branch.

## Draft until green

Open every PR as a draft. Run your tests locally before each push. Mark it ready only when they
pass, and put one line in the body:

`Local gate: <head short sha> <what ran, counts> passed`

Why: every push to a ready PR re-runs CI. Batch fixes into one push, or put the PR back to draft
first. Target one or two CI runs per PR. Never push "to see what CI says".

## What "merge-ready" needs

1. The full local gate for the touched area, with counts: tests passed and skipped, lint,
   format, types, security lint, dependency audit, and for frontends typecheck, lint, test and
   build. Say what was not run.
2. Migrations listed with revision id, parent revision, reversibility and lock timeout.
3. Tenancy impact stated, when the product has tenants.
4. Config and environment changes listed: new variables, defaults, which are secrets.
5. Deploy notes and a rollback line for anything live: downtime, backup, order of steps.
6. A senior review for auth, tenancy, migrations, payments, money display and public endpoints,
   with its findings resolved or recorded.
7. Every changed behaviour has a test that fails without the change.
8. A `Proved on:` line (see below) for every PR that changes behaviour.

Fill every heading of the PR template. Write "None" instead of deleting a heading.

## Proved on the real thing

Every PR that changes behaviour has a line under "Tests and gates":

`Proved on: <where it ran end to end and what was exercised>`

Where means a local stack with test data, staging, a vendor's test mode, or the live site read-only.
Or write `not yet`, with what is missing and who owns that open check. Never write "ready" on unit
tests alone, and never describe a run you did not do.

On a new platform, vendor or integration, the first slice runs on the real target before the
second feature is built. If the target is not available, tell the owner on day one, and stack at
most three PRs on unverified assumptions without the owner's OK. After a production deploy of a
behaviour change, exercise the change on production (read-only or test mode; never a real charge,
message or customer-visible action without the owner's OK) and record what was checked in the
deploy log.

## Scoped fixes

When a PR comes back for corrections (review findings, failed CI, the owner's notes), change
only the lines each correction needs. No refactors, renames, reformatting or "while I am here"
cleanups in code that already passed review. If the fix truly needs another file, say which and
why in a PR comment. Something else worth fixing goes in the report as a separate item.

Why: unrelated edits in a fix round invalidate the earlier review and make the re-check
expensive.

## Re-review

Start from the earlier findings and state each one as fixed, still present, or dismissed. Then
review only the changed code for new problems. Do not raise again what was resolved or answered.

## Lean code

Build what the brief asks, nothing more. Reuse the repo's existing helpers (search first). No
new dependency, file, abstraction or option "for later". Code that replaces other code deletes
the old code, its tests and its imports in the same PR. No commented-out code, debug prints or
stray TODOs.

## Merging

- One coordinator merges, after the gate, the reviews and every required CI check are green.
  Other sessions and agents never merge.
- Use merge commits, not squash, so the reviewed commits stay in history.
- Check the base branch's own last CI run too, not only the PR's. A red base hides under many
  green PRs.
- A merge script (see `templates/merge-when-green.sh`) should refuse drafts, wait for checks,
  and merge only with the head commit it checked.
- Only the owner can override a blocking automated review, with a recorded reason.

## Public repos and identity

Commits use the project's or company's identity, never a personal address. Do not pass a different
`--author`. Before the first push to a public repo, and before a private repo is made public,
check:

`git log --format='%ae %ce' | sort -u`

It should show only the project identity and the code host's own addresses. Then read the whole
diff for personal names, email addresses, internal hostnames, local paths, tokens and internal
notes. Put the result of both checks in the PR body.

## Pin CI actions

Reference every third-party GitHub Action by full commit hash with a version comment. A tag or
branch can be moved by someone else. Private repos should not run untrusted pull-request code on
your own machines; keep public repos on hosted runners.

## Handing a PR back

Report in a few lines: PR link and head, one gate line (counts, failures, anything not re-run),
what you deferred, and questions each with a recommendation. Detail goes in the PR body.
