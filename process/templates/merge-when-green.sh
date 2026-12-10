#!/usr/bin/env bash
# merge-when-green.sh <owner/repo> <pr-number>
# Merges a PR only when it is not a draft, every required check on its head commit has finished
# green, and GitHub reports it mergeable. Run by the one coordinator; agents never run it.
# Edit REQUIRED to your own check names. Needs the gh CLI, signed in.
set -u
REQUIRED=("CI" "Security scan")
r=$1; n=$2

[ "$(gh pr view "$n" -R "$r" --json isDraft -q .isDraft)" = true ] && { echo "$r#$n STOP: draft"; exit 1; }
h=$(gh api "repos/$r/pulls/$n" -q .head.sha)

# Warn (do not block) when the body has no "Local gate: <head short sha>" line.
gh pr view "$n" -R "$r" --json body -q .body | grep -qiE "Local gate:.*${h:0:7}" \
  || echo "$r#$n FLAG: no 'Local gate: ${h:0:7}' line in the PR body"

# Wait up to ~40 minutes for the required checks on this exact head to finish.
for _ in $(seq 1 160); do
  pending=0
  for name in "${REQUIRED[@]}"; do
    st=$(gh run list -R "$r" -c "$h" -L 15 --json name,status -q "[.[]|select(.name==\"$name\")]|map(.status)|join(\",\")")
    case "$st" in ""|*queued*|*in_progress*|*waiting*|*pending*) pending=1 ;; esac
  done
  [ "$pending" = 0 ] && break
  sleep 15
done
[ "$pending" = 0 ] || { echo "$r#$n STOP: checks still running"; exit 1; }

for name in "${REQUIRED[@]}"; do
  bad=$(gh run list -R "$r" -c "$h" -L 15 --json name,conclusion -q "[.[]|select(.name==\"$name\" and .conclusion!=\"success\")]|length")
  [ "$bad" = 0 ] || { echo "$r#$n STOP: $name not green on ${h:0:7}"; exit 1; }
done

m=$(gh pr view "$n" -R "$r" --json mergeStateStatus -q .mergeStateStatus)
[ "$m" = CLEAN ] || { echo "$r#$n STOP: merge state $m"; exit 1; }

# Merge commit (not squash) and only the head we checked.
gh pr merge "$n" -R "$r" --merge --match-head-commit "$h"
