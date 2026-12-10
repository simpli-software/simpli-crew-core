"""Usage pacing: is this week's Claude usage on pace with the founder's weekly budget?

Reads the weekly budget and reset day from crew/FOUNDER.md:
  - Weekly usage budget (% of plan, or $ of API spend): 60%
  - Usage resets on (weekday): Monday

Usage:
  python pace.py --used 35           # 35% of the plan used so far this week (from /usage)
  python pace.py --used 35 --budget 80 --reset-day thursday --now 2026-11-06T14:00

Prints today's allowance (budget left / days left to the reset) and whether you are over
pace. Over pace means: slow to cheap work. It never means stop.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def find_founder(start: Path) -> Path | None:
    for folder in [start, *start.parents]:
        candidate = folder / "crew" / "FOUNDER.md"
        if candidate.exists():
            return candidate
    return None


def read_founder(path: Path | None) -> tuple[float | None, str | None]:
    if path is None:
        return None, None
    budget = reset = None
    for line in path.read_text(encoding="utf-8").splitlines():
        low = line.lower()
        if "weekly usage budget" in low and ":" in line:
            if m := re.search(r"(\d+(?:\.\d+)?)", line.split(":", 1)[1]):
                budget = float(m.group(1))
        elif "usage resets on" in low and ":" in line:
            value = line.split(":", 1)[1].strip().lower()
            reset = next((d for d in DAYS if value.startswith(d[:3])), None)
    return budget, reset


def pace(budget: float, used: float, reset_day: str, now: datetime) -> dict:
    reset_idx = DAYS.index(reset_day)
    days_since_reset = (now.weekday() - reset_idx) % 7
    week_start = (now - timedelta(days=days_since_reset)).replace(
        hour=0, minute=0, second=0, microsecond=0)
    elapsed = (now - week_start).total_seconds() / 86400
    days_left = max(7 - elapsed, 1 / 24)
    expected = budget * elapsed / 7
    left = budget - used
    return {
        "elapsed_days": elapsed,
        "days_left": days_left,
        "expected_used": expected,
        "left": left,
        "per_day": left / days_left,
        "over_pace": used > expected,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Simpli Crew usage pacing")
    parser.add_argument("--used", type=float, required=True,
                        help="usage so far this week, same unit as the budget (%% or $)")
    parser.add_argument("--budget", type=float, help="weekly budget (default: FOUNDER.md)")
    parser.add_argument("--reset-day", help="weekday usage resets (default: FOUNDER.md)")
    parser.add_argument("--now", help="ISO date-time to compute for (default: now, local)")
    args = parser.parse_args(argv)

    budget, reset = read_founder(find_founder(Path.cwd()))
    budget = args.budget if args.budget is not None else budget
    reset = (args.reset_day or reset or "").lower()
    if budget is None or reset not in DAYS:
        print("Set 'Weekly usage budget' and 'Usage resets on' in crew/FOUNDER.md, "
              "or pass --budget and --reset-day.", file=sys.stderr)
        return 1
    now = datetime.fromisoformat(args.now) if args.now else datetime.now()
    p = pace(budget, args.used, reset, now)
    print(f"Budget {budget:g}, used {args.used:g}, left {p['left']:g}; "
          f"{p['days_left']:.1f} days to the {reset.title()} reset.")
    print(f"Allowance today: {p['per_day']:.1f} per day. "
          f"On pace would be {p['expected_used']:.1f} used by now.")
    if p["left"] <= 0:
        print("Status: BUDGET USED. Only critical work; tell the founder.")
    elif p["over_pace"]:
        print("Status: OVER PACE. Slow to cheap work: Sonnet, small items, fewer parallel runs.")
    else:
        print("Status: on pace.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
