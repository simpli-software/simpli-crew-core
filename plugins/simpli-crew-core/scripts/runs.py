"""Run ledger for Simpli Crew: add one row per agent run, and print weekly totals.

The ledger is crew/ops/agent-runs.csv in the project (found from the current folder upward).

Usage:
  python runs.py add --item "Sign-up spec" --agent developer --round 1 --model sonnet \
      --tokens 84000 --tool-uses 31 --minutes 12 --result done [--false-claim] [--date YYYY-MM-DD]
  python runs.py week [--date YYYY-MM-DD] [--ledger PATH]

`week` reports the ISO week (Monday to Sunday) that contains --date (default: today, UTC).
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

FIELDS = [
    "date", "item", "agent", "round", "model",
    "tokens", "tool_uses", "minutes", "result", "false_claim",
]
RESULTS = ("done", "fix", "failed", "paused")


def find_ledger(start: Path) -> Path:
    for folder in [start, *start.parents]:
        candidate = folder / "crew" / "ops" / "agent-runs.csv"
        if candidate.exists():
            return candidate
    return start / "crew" / "ops" / "agent-runs.csv"


def today() -> date:
    return datetime.now(timezone.utc).date()


def add(args: argparse.Namespace, ledger: Path) -> int:
    ledger.parent.mkdir(parents=True, exist_ok=True)
    new_file = not ledger.exists() or ledger.stat().st_size == 0
    row = {
        "date": args.date or today().isoformat(),
        "item": args.item,
        "agent": args.agent,
        "round": args.round,
        "model": args.model,
        "tokens": args.tokens,
        "tool_uses": args.tool_uses,
        "minutes": args.minutes,
        "result": args.result,
        "false_claim": 1 if args.false_claim else 0,
    }
    with ledger.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(row)
    print(f"added: {row['date']} {row['agent']} round {row['round']} -> {ledger}")
    return 0


def _int(value: str | None) -> int:
    try:
        return int(float(value or 0))
    except ValueError:
        return 0


def week(args: argparse.Namespace, ledger: Path) -> int:
    day = date.fromisoformat(args.date) if args.date else today()
    start = day - timedelta(days=day.weekday())
    end = start + timedelta(days=6)
    if not ledger.exists():
        print(f"No ledger yet at {ledger}")
        return 0

    totals = defaultdict(int)
    per_agent: dict[str, defaultdict[str, int]] = defaultdict(lambda: defaultdict(int))
    skipped = 0
    with ledger.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                row_day = date.fromisoformat((row.get("date") or "").strip())
            except ValueError:
                skipped += 1
                continue
            if not start <= row_day <= end:
                continue
            agent = (row.get("agent") or "unknown").strip()
            values = {
                "runs": 1,
                "tokens": _int(row.get("tokens")),
                "tool_uses": _int(row.get("tool_uses")),
                "minutes": _int(row.get("minutes")),
                "fix_rounds": 1 if _int(row.get("round")) > 1 else 0,
                "false_claims": _int(row.get("false_claim")),
                "done": 1 if (row.get("result") or "").strip() == "done" else 0,
            }
            for key, value in values.items():
                totals[key] += value
                per_agent[agent][key] += value

    print(f"Week {start.isoformat()} to {end.isoformat()}  (ledger: {ledger})")
    if not totals["runs"]:
        print("No runs this week.")
        return 0
    runs = totals["runs"]
    print(
        f"runs {runs}  done {totals['done']}  tokens {totals['tokens']:,}  "
        f"tool uses {totals['tool_uses']}  minutes {totals['minutes']}  "
        f"fix-round share {totals['fix_rounds'] / runs:.0%}  "
        f"false claims {totals['false_claims']} ({totals['false_claims'] / runs:.0%})"
    )
    print(f"{'agent':<22}{'runs':>6}{'tokens':>12}{'avg tok':>10}{'fix %':>8}{'false %':>9}")
    for agent, t in sorted(per_agent.items(), key=lambda kv: -kv[1]["tokens"]):
        n = t["runs"]
        flag = "  <- audit (false claims over 5%)" if t["false_claims"] / n > 0.05 else ""
        print(
            f"{agent:<22}{n:>6}{t['tokens']:>12,}{t['tokens'] // n:>10,}"
            f"{t['fix_rounds'] / n:>8.0%}{t['false_claims'] / n:>9.0%}{flag}"
        )
    if skipped:
        print(f"({skipped} rows skipped: bad or missing date)")
    return 0


def parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simpli Crew run ledger")
    parser.add_argument("--ledger", help="path to agent-runs.csv (default: found from cwd)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="append one run")
    p_add.add_argument("--item", required=True)
    p_add.add_argument("--agent", required=True)
    p_add.add_argument("--round", type=int, default=1)
    p_add.add_argument("--model", default="")
    p_add.add_argument("--tokens", type=int, default=0)
    p_add.add_argument("--tool-uses", type=int, default=0)
    p_add.add_argument("--minutes", type=int, default=0)
    p_add.add_argument("--result", choices=RESULTS, default="done")
    p_add.add_argument("--false-claim", action="store_true")
    p_add.add_argument("--date", help="YYYY-MM-DD (default: today, UTC)")

    p_week = sub.add_parser("week", help="totals for one ISO week")
    p_week.add_argument("--date", help="any day in the week, YYYY-MM-DD (default: today, UTC)")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # Windows pipes default to cp1252
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse(argv)
    ledger = Path(args.ledger) if args.ledger else find_ledger(Path.cwd())
    if args.command == "add":
        return add(args, ledger)
    return week(args, ledger)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
