"""Simpli Crew SessionStart hook: a short reminder for projects that use Simpli Crew.

Adds a few lines of context at session start: how to start, when the last handover was
written, open founder questions, standing OKs that have expired, and the handover-at-70% rule.
Silent in projects without crew/FOUNDER.md. Switch off with `- session-start: off` in
crew/FOUNDER.md or CREW_SESSION_START=off. Errors inside the hook print nothing (fail open).
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

from crewlib import find_project, founder_lines, switched_off
from scope_guard import SCOPE_FILE, show


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\s*\n(.*?)\n---", text, re.DOTALL)
    if not match:
        return {}
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip().lower()] = value.strip()
    return fields


def parse_expiry(value: str, given: str, new_session: bool = True) -> datetime | None:
    """Expiry as a datetime. An expiry with no date ('end of session') has already passed when
    a new session starts; on resume or compaction it lasts until the end of the day given."""
    if new_session and not re.match(r"\d{4}-\d{2}-\d{2}", value.strip()):
        return datetime.min
    for text, suffix in ((value, ""), (given, " 23:59")):
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime((text + suffix).strip(), fmt)
            except ValueError:
                continue
            return parsed.replace(hour=23, minute=59) if fmt == "%Y-%m-%d" else parsed
    return None


def expired_oks(project: Path, now: datetime, new_session: bool = True) -> list[str]:
    memory = project / "crew" / "memory"
    found = []
    for note in sorted(memory.glob("*.md")) if memory.is_dir() else []:
        if note.name.startswith("_"):
            continue
        fields = frontmatter(note)
        if fields.get("type") != "standing-ok" or fields.get("status", "active") != "active":
            continue
        expiry = parse_expiry(fields.get("expires", ""), fields.get("date", ""), new_session)
        if expiry and expiry < now:
            found.append(note.name)
    return found


def open_questions(project: Path) -> int:
    waiting = project / "crew" / "WAITING.md"
    if not waiting.exists():
        return 0
    return sum(1 for line in waiting.read_text(encoding="utf-8").splitlines()
               if re.match(r"^\s*-\s*\[ \]\s*\d{4}-\d{2}-\d{2}", line))


def build_context(event: dict, now: datetime | None = None) -> str | None:
    project = find_project(event)
    lines = founder_lines(project)
    if lines is None or switched_off(lines, "session-start", "CREW_SESSION_START"):
        return None
    now = now or datetime.now()
    out = ["Simpli Crew project. The Chief of Staff starts with /simpli-crew-core:crew-start "
           "and reads crew/NEXT-SESSION.md, never memory."]
    handover = project / "crew" / "NEXT-SESSION.md"
    if handover.exists():
        age = now - datetime.fromtimestamp(handover.stat().st_mtime)
        out.append(f"Last handover written {age.days}d {age.seconds // 3600}h ago.")
    if (project / SCOPE_FILE).is_file():
        out.append(show(project))
    questions = open_questions(project)
    if questions:
        out.append(f"{questions} question(s) waiting on the founder in crew/WAITING.md.")
    new_session = event.get("source", "startup") in ("startup", "clear")
    expired = expired_oks(project, now, new_session)
    if expired:
        out.append("EXPIRED standing OKs (ask fresh before acting on them): "
                   + ", ".join(expired))
    out.append("At about 70% context: start no new work and run "
               "/simpli-crew-core:crew-handover instead of letting the session compact.")
    return "\n".join(out)


def main() -> int:
    try:
        raw = sys.stdin.read()
        context = build_context(json.loads(raw) if raw.strip() else {})
    except Exception:  # fail open: never block a session start
        return 0
    if context:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": context}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
