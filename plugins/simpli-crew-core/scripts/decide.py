"""Decisions log and founder memory: recall what was decided, or record a new decision.

Usage:
  python decide.py recall <topic words>     # matching decisions and memory notes
  python decide.py list                     # every decision title, newest first
  python decide.py add --title "Refund window" --decision "30 days" --why "..." \
      --how "Support drafts quote 30 days" [--replaces "2026-10-01 - Refund window"]

Decisions live in crew/DECISIONS.md (newest first), memory notes in crew/memory/.
Only the Chief of Staff records decisions; agents run `recall` before a choice.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HEADING = re.compile(r"^## (\d{4}-\d{2}-\d{2}) - (.+)$")


def find_crew(start: Path) -> Path:
    for folder in [start, *start.parents]:
        if (folder / "crew").is_dir():
            return folder / "crew"
    return start / "crew"


def entries(text: str) -> list[tuple[str, str]]:
    """(heading, body) for each dated `## YYYY-MM-DD - title` entry; placeholders skipped."""
    found: list[tuple[str, str]] = []
    heading, body = None, []
    for line in text.splitlines():
        if HEADING.match(line):
            if heading:
                found.append((heading, "\n".join(body).strip()))
            heading, body = line[3:], []
        elif heading:
            body.append(line)
    if heading:
        found.append((heading, "\n".join(body).strip()))
    return found


def recall(crew: Path, words: list[str]) -> int:
    terms = [w.lower() for w in words]
    hits = 0
    decisions = crew / "DECISIONS.md"
    if decisions.exists():
        for heading, body in entries(decisions.read_text(encoding="utf-8")):
            if all(t in (heading + body).lower() for t in terms):
                print(f"DECISION {heading}\n{body}\n")
                hits += 1
    memory = crew / "memory"
    for note in sorted(memory.glob("*.md")) if memory.is_dir() else []:
        if note.name.startswith("_") or note.name == "INDEX.md":
            continue
        text = note.read_text(encoding="utf-8")
        if all(t in text.lower() for t in terms):
            status = "EXPIRED " if re.search(r"^status:\s*expired", text, re.M) else ""
            title = next((ln[2:] for ln in text.splitlines() if ln.startswith("# ")), note.name)
            print(f"MEMORY {status}{note.name}: {title}")
            hits += 1
    if not hits:
        print(f"No decision or memory note matches: {' '.join(words)}")
    return 0


def list_titles(crew: Path) -> int:
    decisions = crew / "DECISIONS.md"
    items = entries(decisions.read_text(encoding="utf-8")) if decisions.exists() else []
    for heading, _ in items:
        print(heading)
    if not items:
        print("No decisions recorded yet.")
    return 0


def add(crew: Path, args: argparse.Namespace) -> int:
    path = crew / "DECISIONS.md"
    text = path.read_text(encoding="utf-8") if path.exists() else "# Decisions\n"
    day = args.date or datetime.now(timezone.utc).date().isoformat()
    entry = (f"## {day} - {args.title}\n- Decision: {args.decision}\n- Why: {args.why}\n"
             f"- How to apply: {args.how}\n- Replaces: {args.replaces or 'none'}\n\n")
    match = re.search(r"^## ", text, re.M)
    text = text[:match.start()] + entry + text[match.start():] if match else \
        text.rstrip("\n") + "\n\n" + entry
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"recorded: {day} - {args.title} -> {path}")
    return 0


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # Windows pipes default to cp1252
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Simpli Crew decisions")
    sub = parser.add_subparsers(dest="command", required=True)
    p_recall = sub.add_parser("recall")
    p_recall.add_argument("topic", nargs="+")
    sub.add_parser("list")
    p_add = sub.add_parser("add")
    for flag in ("--title", "--decision", "--why", "--how"):
        p_add.add_argument(flag, required=True)
    p_add.add_argument("--replaces")
    p_add.add_argument("--date", help="YYYY-MM-DD (default: today, UTC)")
    args = parser.parse_args(argv)
    crew = find_crew(Path.cwd())
    if args.command == "recall":
        return recall(crew, args.topic)
    if args.command == "list":
        return list_titles(crew)
    return add(crew, args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
