# Deploy

Green work can ship without asking, through a script that proves it is safe before it does
anything live. Four things still need the owner.

## Hard stops: the owner decides

1. A migration that deletes data and cannot be undone.
2. A change to prices or how money flows.
3. A new paid vendor or key.
4. Anything a reviewer marks "for the owner".

Waiting items go in a visible queue. An agent's approval is never the owner's. Write your own
list in the file your agents read first; add to it when a new kind of irreversible action
appears. Agents also never change live services, DNS, billing or cloud accounts.

## Steps

1. **Predeploy review.** A reviewer reads the diff for: secrets in tracked files; settings
   defined but never wired in; tenant scoping; hard deletes where soft deletes belong; status
   gates that check the wrong value; swallowed failures; `localhost`, placeholder and
   hard-coded names reaching production; proxy upstreams that name an alias another app could
   also claim; runtime dependencies that only dev packages provide. It ends with **Deploy
   notes**: environment lines to add (names only), migration ids, rollback line, apps that must
   deploy together.
2. **Write the script** from `templates/deploy-script.sh`: both commits as full 40-character
   hashes, read from the server and the repo, never from memory. Diff the real file list between
   them before trusting the change summary.
3. **Preflight only.** Run the script with `PREFLIGHT_ONLY=1`. It checks the hashes, that every
   setting the boot guard needs exists in the server environment (names only, never values),
   and that the new image starts and imports its main module in a one-off container. A
   preflight failure is a stop; report it, do not patch around it.
4. **Approval** where the hard stops or your own rules require it. Record it with the commit.
5. **Live run:** backup, build under a new tag (never move the live tag first), migrate, bring
   up, check. Write a deploy-log row within the hour.
6. **Rollback** is a one-line command named in the script before it starts.

## Check rules learned the hard way

- A `grep` that finds nothing exits 1 and, under `set -e`, ends the script silently. Where no
  match is normal, use `if grep -q`; where no match means the deploy is wrong, print why.
- Roll back only for real failures: a container down, a failing health endpoint, a boot crash.
  A mismatch in a check, or a log line that matches "error", stops for a human read. Names like
  `errors: 0` match error patterns while healthy.
- Read versions (such as the database revision) from the server; never type them by hand.
- Before making a public URL a deploy gate, fetch it against the current live version. If it
  already returns 404 or HTML there, it is not a gate.
- Tag the running image `before-<short>` only if the tag does not exist yet, or a repeated run
  points the rollback at the new image.
- If the database was migrated and the code is rolled back, say so loudly: old code is running
  on a new schema. Confirm it tolerates that or restore the backup.
- Never print environment files, cron files or key files, locally or over ssh. List names with
  `cut -d= -f1`; count with `grep -c`.
- Copy scripts to a server with a file copy, not as inline text inside a quoted remote command.
- Do not leave a script half-run: finish, or roll back, and say which.

## Deploy operator report (at most 12 lines)

Script path, both hashes, preflight result per check, env lines to add (names only), rollback
line, and the plain statement that the live part was or was not run.
