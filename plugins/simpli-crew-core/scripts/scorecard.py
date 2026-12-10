"""Weekly scorecard: cost per item and per agent, fix-round share, items shipped, false-claim
rate, lesson repeat rate per agent (target 0) and time waiting on the founder.

Reads crew/ops/agent-runs.csv, crew/LESSONS.md, crew/lessons/<agent>.md and crew/WAITING.md
(found from the current folder upward). A repeat is a ` Repeat: YYYY-MM-DD` mark dated after
its lesson.

Usage:
  python scorecard.py [--date YYYY-MM-DD] [--out crew/ops/scorecard-YYYY-MM-DD.md]
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

FALSE_CLAIM_AUDIT = 0.05


def find_crew(start: Path) -> Path:
    for folder in [start, *start.parents]:
        if (folder / "crew").is_dir():
            return folder / "crew"
    return start / "crew"


def num(value: str | None) -> int:
    try:
        return int(float(value or 0))
    except ValueError:
        return 0


def week_rows(ledger: Path, start: date, end: date) -> list[dict]:
    if not ledger.exists():
        return []
    rows = []
    with ledger.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                day = date.fromisoformat((row.get("date") or "").strip())
            except ValueError:
                continue
            if start <= day <= end:
                rows.append(row)
    return rows


def waiting(path: Path, today: date) -> list[tuple[int, str]]:
    """(days open, question) for every unticked waiting item."""
    if not path.exists():
        return []
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if m := re.match(r"^\s*-\s*\[ \]\s*(\d{4}-\d{2}-\d{2})\s*-?\s*(.*)", line):
            try:
                opened = date.fromisoformat(m.group(1))
            except ValueError:
                continue
            items.append(((today - opened).days, m.group(2)[:80]))
    return sorted(items, reverse=True)


LESSON = re.compile(r"^\s*-\s*(\d{4}-\d{2}-\d{2}):\s*DO\b")
REPEAT = re.compile(r"\bRepeat:\s*(\d{4}-\d{2}-\d{2})")


def lessons(path: Path) -> list[tuple[date, list[date]]]:
    """(lesson date, repeat dates after it) for each `- YYYY-MM-DD: DO ...` lesson; indented
    lines continue the lesson above."""
    entries: list[list[str]] = []
    current: list[str] | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if match := LESSON.match(line):
            current = [match.group(1), line]
            entries.append(current)
        elif current and line[:1] in (" ", "\t") and line.strip():
            current[1] += " " + line.strip()
        else:
            current = None
    found = []
    for day, text in entries:
        try:
            when = date.fromisoformat(day)
            repeats = [date.fromisoformat(d) for d in REPEAT.findall(text)]
        except ValueError:
            continue
        found.append((when, [d for d in repeats if d > when]))
    return found


def repeat_rows(crew: Path, start: date, end: date) -> list[str]:
    """Per agent: lessons, repeats after the lesson date, repeats this week, and the share of
    lessons that repeated. The target is 0."""
    files = [("house", crew / "LESSONS.md")] + [
        (p.stem, p) for p in sorted((crew / "lessons").glob("*.md")) if not p.stem.startswith("_")]
    rows = []
    for agent, path in files:
        found = lessons(path) if path.exists() else []
        if not found:
            continue
        repeats = [d for _, ds in found for d in ds]
        repeated = sum(1 for _, ds in found if ds)
        week = sum(1 for d in repeats if start <= d <= end)
        rows.append(f"| {agent} | {len(found)} | {len(repeats)} | {week} | "
                    f"{repeated / len(found):.0%}{' REPEATS' if repeated else ''} |")
    return rows


def build(crew: Path, day: date) -> str:
    start = day - timedelta(days=day.weekday())
    end = start + timedelta(days=6)
    rows = week_rows(crew / "ops" / "agent-runs.csv", start, end)
    out = [f"# Scorecard, week {start.isoformat()} to {end.isoformat()}", ""]
    if not rows:
        out.append("No agent runs logged this week.")
    else:
        per_item: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        per_agent: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for row in rows:
            for bucket in (per_item[row.get("item") or "?"], per_agent[row.get("agent") or "?"]):
                bucket["runs"] += 1
                bucket["tokens"] += num(row.get("tokens"))
                bucket["minutes"] += num(row.get("minutes"))
                bucket["fix"] += num(row.get("round")) > 1
                bucket["false"] += num(row.get("false_claim"))
                bucket["done"] += (row.get("result") or "").strip() == "done"
        runs = len(rows)
        shipped = sum(1 for t in per_item.values() if t["done"])
        fixes = sum(t["fix"] for t in per_agent.values())
        falses = sum(t["false"] for t in per_agent.values())
        tokens = sum(t["tokens"] for t in per_agent.values())
        out += [
            f"- Runs: {runs}. Items with a finished run: {shipped}. Tokens: {tokens:,}.",
            f"- Fix-round share: {fixes / runs:.0%}. False claims: {falses} ({falses / runs:.0%}).",
            "", "## Per agent", "",
            "| Agent | Runs | Tokens | Avg tokens | Fix % | False % |", "|---|---|---|---|---|---|",
        ]
        for agent, t in sorted(per_agent.items(), key=lambda kv: -kv[1]["tokens"]):
            rate = t["false"] / t["runs"]
            flag = " AUDIT" if rate > FALSE_CLAIM_AUDIT else ""
            out.append(f"| {agent} | {t['runs']} | {t['tokens']:,} | {t['tokens'] // t['runs']:,}"
                       f" | {t['fix'] / t['runs']:.0%} | {rate:.0%}{flag} |")
        out += ["", "## Per item (top 10 by tokens)", "",
                "| Item | Runs | Tokens | Minutes | Fix rounds |", "|---|---|---|---|---|"]
        top = sorted(per_item.items(), key=lambda kv: -kv[1]["tokens"])[:10]
        for item, t in top:
            out.append(f"| {item} | {t['runs']} | {t['tokens']:,} | {t['minutes']} | {t['fix']} |")
    out += ["", "## Lesson repeats (target 0)", ""]
    if repeat := repeat_rows(crew, start, end):
        out += ["| Agent | Lessons | Repeats after the lesson | This week | Repeat rate |",
                "|---|---|---|---|---|", *repeat]
    else:
        out.append("No lessons recorded yet.")
    items = waiting(crew / "WAITING.md", day)
    out += ["", "## Waiting on the founder", ""]
    if items:
        out.append(f"{len(items)} open; oldest {items[0][0]} days.")
        out += [f"- {age}d: {text}" for age, text in items[:5]]
    else:
        out.append("Nothing waiting.")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # Windows pipes default to cp1252
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Simpli Crew weekly scorecard")
    parser.add_argument("--date", help="any day in the week (default: today, UTC)")
    parser.add_argument("--out", help="also write the scorecard to this file")
    args = parser.parse_args(argv)
    day = date.fromisoformat(args.date) if args.date else datetime.now(timezone.utc).date()
    text = build(find_crew(Path.cwd()), day)
    print(text, end="")
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
