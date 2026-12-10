"""Set up a GitHub Issues board for Simpli Crew: status and priority labels, plus an optional
"Waiting on founder" issue. For founders who use GitHub; everyone else uses crew/BOARD.md.

Dry run by default: prints what it would create. Changes the repo only with --apply, which the
Chief of Staff runs only after the founder's OK. Existing labels and issues are left alone.

Usage:
  python setup_board.py --repo owner/name               # dry run
  python setup_board.py --repo owner/name --apply [--waiting-issue]

Needs the gh CLI, signed in with access to the repo.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys

LABELS = [
    ("status:next", "0e8a16", "Ready to start"),
    ("status:doing", "1d76db", "An agent is working on it"),
    ("status:review", "fbca04", "Waiting for a check or review"),
    ("status:paused", "c5def5", "Parked on purpose"),
    ("P1", "b60205", "Now: broken, blocking or costing money"),
    ("P2", "d93f0b", "Next"),
    ("P3", "fef2c0", "Later"),
    ("waiting-on-founder", "5319e7", "Needs the founder's answer or OK"),
]
WAITING_TITLE = "Waiting on founder"
WAITING_BODY = ("Every open question or approval for the founder, one checkbox each, with the "
                "date, the Chief of Staff's recommendation and what it blocks.\n\n"
                "- [ ] YYYY-MM-DD - question - Recommendation: ... - Blocks: #")


def gh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60)


def existing_labels(repo: str) -> set[str]:
    proc = gh("label", "list", "--repo", repo, "--limit", "200", "--json", "name")
    if proc.returncode != 0:
        raise SystemExit(f"gh label list failed: {proc.stderr.strip()[:200]}")
    return {item["name"] for item in json.loads(proc.stdout or "[]")}


def waiting_issue_exists(repo: str) -> bool:
    proc = gh("issue", "list", "--repo", repo, "--state", "open", "--search",
              f"in:title \"{WAITING_TITLE}\"", "--json", "title")
    return proc.returncode == 0 and any(
        i["title"] == WAITING_TITLE for i in json.loads(proc.stdout or "[]"))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Set up GitHub labels for the crew board")
    parser.add_argument("--repo", required=True, help="owner/name")
    parser.add_argument("--apply", action="store_true", help="make the changes (default: dry run)")
    parser.add_argument("--waiting-issue", action="store_true",
                        help="also open the 'Waiting on founder' issue")
    args = parser.parse_args(argv)
    if shutil.which("gh") is None:
        print("The gh CLI is not installed; use crew/BOARD.md instead.", file=sys.stderr)
        return 1

    have = existing_labels(args.repo)
    todo = [label for label in LABELS if label[0] not in have]
    for name, _, _ in LABELS:
        print(f"{'create' if name not in have else 'keep  '} label {name}")
    want_issue = args.waiting_issue and not waiting_issue_exists(args.repo)
    if args.waiting_issue:
        print(f"{'create' if want_issue else 'keep  '} issue '{WAITING_TITLE}'")
    if not args.apply:
        print("Dry run: nothing changed. Re-run with --apply after the founder's OK.")
        return 0

    failed = 0
    for name, color, description in todo:
        proc = gh("label", "create", name, "--repo", args.repo, "--color", color,
                  "--description", description)
        failed += proc.returncode != 0
    if want_issue:
        proc = gh("issue", "create", "--repo", args.repo, "--title", WAITING_TITLE,
                  "--body", WAITING_BODY, "--label", "waiting-on-founder")
        failed += proc.returncode != 0
        if proc.returncode == 0:
            print(f"Opened {proc.stdout.strip()} - pin it in the GitHub UI if you like.")
    print(f"Done: {len(todo) - failed} of {len(todo)} label(s) created, {failed} failure(s).")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
