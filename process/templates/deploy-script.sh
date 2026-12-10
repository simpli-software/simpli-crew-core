#!/usr/bin/env bash
# Deploy script skeleton. Copy it to the server as <app>-deploy-<short sha>.sh and fill every
# placeholder. Do not edit a live script. Preflight is the only part an agent may run.
#
# grep rule: grep exits 1 on "no match", also inside a pipeline (pipefail) or $(...), and under
# set -e that ends the script with no message. Where no match is normal use `if grep -q ...`
# or `|| true`. Where no match means the deploy is wrong, say so:
#   grep -q ... || { echo "missing X in Y" >&2; exit 1; }
# Never leave a bare grep.
set -Eeuo pipefail
trap 'echo "ERROR: line $LINENO exit $?: $BASH_COMMAND" >&2' ERR

APP="<app>"
FROM_SHA="<40-char commit that is live now>"
TO_SHA="<40-char commit to deploy>"
SUMMARY="<PRs, migration ids, risk>"
ROLLBACK="<one-line command back to FROM_SHA / the previous image>"
ENV_FILE="<production env file path>"
COMPOSE="<production compose file>"
API_SVC="<api service name>"
IMAGE="<image name>"          # preflight builds ${IMAGE}:to-<short>; :latest moves only after the backup
SHORT="${TO_SHA:0:7}"
MIGRATED=0                    # set to 1 the moment the migrate step has run

# Preflight: proves the new image boots BEFORE anything live is recreated.
preflight() {
  [[ "$TO_SHA" =~ ^[0-9a-f]{40}$ && "$FROM_SHA" =~ ^[0-9a-f]{40}$ ]] \
    || { echo "SHAs must be 40 hex"; return 1; }
  # Build under a to-<short> tag, never :latest, so a stop after the build leaves the live tag alone.
  # <docker build -t "${IMAGE}:to-${SHORT}" ...>
  # Boot guard and runtime imports with the production env in a one-off container (prints no secrets).
  docker compose --env-file "$ENV_FILE" -f "$COMPOSE" run --rm --no-deps "$API_SVC" \
    python -c "import <your_main_module>" || { echo "import / boot guard failed"; return 1; }
  echo "preflight ok; rollback: $ROLLBACK"
}

# expect_eq <label> <expected> <actual>: a mismatch is a wording or id problem in the check, not
# proof the app is broken. It returns 1 and the caller STOPS for a human read. It never rolls back.
expect_eq() {
  if [ "$2" = "$3" ]; then echo "check ok: $1"; return 0; fi
  echo "CHECK MISMATCH: $1"; echo "  expected: $2"; echo "  actual:   $3"
  return 1
}

# Rollback applies ONLY to a real app or health failure, never to expect_eq mismatches or log matches.
rollback_code() {
  echo "ROLLBACK: $ROLLBACK"
  if [ "$MIGRATED" = "1" ]; then
    echo "!! DATABASE IS MIGRATED BUT CODE IS ROLLED BACK. Old code runs on the new schema."
    echo "!! Confirm it tolerates that, or restore the backup, and tell the owner."
  fi
}

if [ "${PREFLIGHT_ONLY:-}" = "1" ]; then preflight; exit $?; fi

# Approval gate: before ANY backup, pull, build, migrate or up. Replace with your own check that
# a recorded approval exists for this exact TO_SHA. Never add a skip flag.
# <approval check>
preflight || exit 1

# 1. Backup (encrypted)
# <backup step>

# 2. Pull and build. Fast-forward only. After backup + merge succeed, retag to :latest.
#    Tag the running image before-<short> first, only if that tag does not exist yet.
# <fetch and build step>

# 3. Migrate. Set MIGRATED=1 right after it succeeds.
# <migrate step>
# MIGRATED=1

# 4. Up (production compose file and env file)
# <up -d step>

# 5. Checks
#  a) Real failures (container not running, health failing, boot crash) -> rollback_code; exit 1.
#  b) Read real versions from the server; compare with expect_eq; on mismatch STOP, no rollback.
#  c) A public URL is a gate only if it already passes against the CURRENT live version.
#  d) Log scan: save matching lines (truncated, redacted) to a file, STOP for a human read when
#     any match. Never roll back on a log match alone.
#       docker compose --env-file "$ENV_FILE" -f "$COMPOSE" logs --since 10m "$API_SVC" \
#         | grep -iE 'error|exception|traceback' > "$APP-deploy-$SHORT.loglines" || true
#       if [ -s "$APP-deploy-$SHORT.loglines" ]; then echo "read the saved lines; no rollback"; exit 1; fi
# <checks>

echo "deploy done: $APP $SHORT. Add the deploy-log row within the hour."
