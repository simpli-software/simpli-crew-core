"""Simpli Crew lesson capture: logs every failed tool call to crew/lessons/_pending.md.

Runs as a Claude Code PostToolUseFailure hook (Claude Code sends failed calls there, not to
PostToolUse); the guard calls `record` for the calls it blocks. Each item is one line: UTC
time, a short session tag, the tool name and the first error line, redacted and capped at
160 characters. It never writes the command, file contents, environment values or anything
secret-looking. The same failure is logged once per session. The stop check then refuses a
"done" reply until each item has a lesson or a 'no lesson: <reason>' mark.

Does nothing without crew/FOUNDER.md, for interrupts, or when switched off
(`- lesson-capture: off` in FOUNDER.md, or CREW_LESSON_CAPTURE=off). Any error inside the hook
lets the session carry on.
"""

from __future__ import annotations

import json
import re
import sys

from crewlib import add_pending, find_project, founder_lines, switched_off

ERROR_WORDS = re.compile(r"error|fail|denied|not found|no such|refused|cannot|can't|invalid|"
                         r"exception|fatal|rejected|timed out|blocked", re.IGNORECASE)
NOTHING_TO_LEARN = re.compile(r"^exit code 1$", re.IGNORECASE)  # grep with no match, etc.
GUARD_BLOCK = "Simpli Crew guard blocked"  # the guard records its own blocks


def summary(error: str) -> str:
    """The first line that reads like an error, else the first non-empty line. A bare
    'Exit code N' line is kept only as a prefix to the line that explains it."""
    lines = [line.strip() for line in error.splitlines() if line.strip()]
    if not lines:
        return ""
    exit_line = lines[0] if re.match(r"^exit code \d+$", lines[0], re.IGNORECASE) else ""
    rest = lines[1:] if exit_line else lines
    detail = next((line for line in rest if ERROR_WORDS.search(line)), rest[0] if rest else "")
    return f"{exit_line}: {detail}" if exit_line and detail else exit_line or detail


def record(event: dict, text: str) -> bool:
    """Log one failure for the project of this event. Returns True when a line was written."""
    project = find_project(event)
    lines = founder_lines(project)
    if lines is None or switched_off(lines, "lesson-capture", "CREW_LESSON_CAPTURE"):
        return False
    return add_pending(project, str(event.get("session_id") or ""),
                       str(event.get("tool_name") or "?"), text)


def capture(event: dict) -> bool:
    if event.get("is_interrupt"):
        return False  # the founder pressed Esc: not a mistake
    error = str(event.get("error") or "")
    if GUARD_BLOCK in error:
        return False
    text = summary(error)
    if not text or NOTHING_TO_LEARN.match(text):
        return False
    return record(event, text)


def main() -> int:
    try:
        raw = sys.stdin.read()
        capture(json.loads(raw) if raw.strip() else {})
    except Exception as exc:  # fail open: a broken hook must never trap a session
        print(f"simpli-crew lesson capture skipped: {type(exc).__name__}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
