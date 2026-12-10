"""Simpli Crew stop check: blocks "done" while the founder's checks are red.

Runs as a Claude Code Stop hook. It does nothing unless ALL of these hold:
  - crew/FOUNDER.md exists in the project and lists at least one `- check: <command>` line
  - the hook is not switched off (`- stop-check: off` in FOUNDER.md, or CREW_STOP_CHECK=off)
  - the last assistant message claims the work is done

Then it runs each check command from the project root. If one fails, it blocks the stop and
tells Claude which check failed. Claude either fixes it, or ends with "NOT DONE" and says the
checks are red, which this hook lets through. Any error inside the hook itself lets the stop
through (fail open), so a broken hook can never trap a session.

Pending lessons: before the checks, a reply that claims done or says NOT DONE is blocked while
crew/lessons/_pending.md has items with neither a lesson nor a 'no lesson: <reason>' mark
(needs no `- check:` lines; off with `- stop-check: off` or `- lesson-capture: off`).

Agent floor (optional, off by default): with `- agent-floor: on` in FOUNDER.md, a stop with fewer
than `- agent-floor-count: N` (default 2) background agents running is blocked once, telling
Claude to start the next board item or say why not. Counted from the session transcript.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from crewlib import PENDING, find_project, founder_lines, open_pending, setting, switched_off

DONE_CLAIM = re.compile(
    r"\b(done|complete|completed|finished|ready for review|ready to merge|all tests pass\w*|"
    r"tests pass\w*|fixed|shipped|works now|implemented)\b",
    re.IGNORECASE,
)
ADMITS_RED = re.compile(r"\bNOT DONE\b")
TAIL_LINES = 15
PENDING_SHOWN = 5


def run_check(command: str, cwd: Path, timeout: int) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            command, shell=True, cwd=cwd, capture_output=True, text=True,
            timeout=timeout, errors="replace",
        )
    except subprocess.TimeoutExpired:
        return False, f"timed out after {timeout}s"
    output = (proc.stdout or "") + (proc.stderr or "")
    tail = "\n".join(output.strip().splitlines()[-TAIL_LINES:])
    return proc.returncode == 0, f"exit {proc.returncode}\n{tail}"


def pending_reason(pending: list[str]) -> str:
    shown = "\n".join(pending[:PENDING_SHOWN])
    if len(pending) > PENDING_SHOWN:
        shown += f"\n(and {len(pending) - PENDING_SHOWN} more)"
    return (
        f"Lesson check: {len(pending)} failed or blocked tool call(s) in {PENDING.as_posix()} "
        f"have no lesson yet:\n{shown}\n\n"
        "For each line, either write the lesson, solution first, in crew/lessons/<agent>.md "
        "(or crew/LESSONS.md if it applies to everyone) as `- YYYY-MM-DD: DO <fix>. Why: "
        "<what broke> (<link>)` and end the pending line with ` | lesson: <that file>`; or, "
        "when it was not a mistake (an expected red test, a typo fixed at once), end the "
        "pending line with ` | no lesson: <reason>`. If the same lesson already exists, add "
        "` Repeat: YYYY-MM-DD` to it instead of writing a new one. Then finish. (Founder: "
        "switch this off with '- lesson-capture: off' in crew/FOUNDER.md.)"
    )


LAUNCHED = re.compile(r"Async agent launched successfully.*?agentId: (a[0-9a-f]{8,})", re.S)
RESUMED = re.compile(r'resumedAgentId\\?":\s*\\?"(a[0-9a-f]{8,})')
NOTICE = re.compile(r"<task-id>(a[0-9a-f]{8,})</task-id>")
FLOOR_DEFAULT = 2
FLOOR_MAX = 20


def agents_running(transcript: Path) -> int:
    """Background agents still running, counted from the session transcript: launched or
    resumed ones, minus any with a task notification."""
    running: set[str] = set()
    with transcript.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if "<task-notification>" in line:
                running.difference_update(NOTICE.findall(line))
                continue
            if "tool_result" not in line:
                continue
            try:
                content = json.loads(line).get("message", {}).get("content")
            except ValueError:
                continue
            if not isinstance(content, list):
                continue
            for part in content:
                if not (isinstance(part, dict) and part.get("type") == "tool_result"):
                    continue
                inner = part.get("content")
                texts = ([i.get("text", "") for i in inner if isinstance(i, dict)]
                         if isinstance(inner, list) else [str(inner)])
                for text in texts:
                    if text.startswith("Async agent launched successfully"):
                        found = LAUNCHED.search(text)
                    elif text.startswith('{"success"') and "resumedAgentId" in text:
                        found = RESUMED.search(text)
                    else:
                        continue
                    if found:
                        running.add(found.group(1))
    return len(running)


def floor_size(lines: list[str]) -> int | None:
    """The agent floor, or None when it is off (the default). A bad number uses the default."""
    values = setting(lines, "agent-floor")
    if not values or values[-1].split()[0].lower() not in ("on", "yes", "true", "1"):
        return None
    counts = setting(lines, "agent-floor-count")
    count = counts[-1] if counts else ""
    return int(count) if count.isdigit() and 1 <= int(count) <= FLOOR_MAX else FLOOR_DEFAULT


def floor_decision(event: dict, lines: list[str]) -> dict | None:
    floor = floor_size(lines)
    transcript = event.get("transcript_path")
    if floor is None or not isinstance(transcript, str) or not Path(transcript).is_file():
        return None
    running = agents_running(Path(transcript))
    if running >= floor:
        return None
    return {"decision": "block", "reason": (
        f"Agent floor: {running} background agent(s) running, your floor is {floor}. Start the "
        "next board item now. Stay below the floor only if the board has nothing ready, your "
        "usage line is reached, or you said to hold, and say which in your reply. (Switch this "
        "off with '- agent-floor: off' in crew/FOUNDER.md.)")}


def decide(event: dict) -> dict | None:
    """Return a block decision, or None to let the stop through."""
    if event.get("stop_hook_active"):
        return None  # already continuing after a block: let Claude Code's loop guard end it
    result = done_decision(event)
    if result:
        return result
    lines = founder_lines(find_project(event))
    return floor_decision(event, lines) if lines is not None else None


def done_decision(event: dict) -> dict | None:
    message = event.get("last_assistant_message")
    if not isinstance(message, str):
        return None  # no message to judge (older Claude Code): fail open
    admits_red = bool(ADMITS_RED.search(message))
    if not admits_red and not DONE_CLAIM.search(message):
        return None
    project = find_project(event)
    lines = founder_lines(project)
    if lines is None or switched_off(lines, "stop-check", "CREW_STOP_CHECK"):
        return None
    capture_on = not switched_off(lines, "lesson-capture", "CREW_LESSON_CAPTURE")
    if capture_on and (pending := open_pending(project)):
        return {"decision": "block", "reason": pending_reason(pending)}
    if admits_red:
        return None
    checks = setting(lines, "check")
    if not checks:
        return None
    timeouts = setting(lines, "check-timeout")
    timeout = int(timeouts[-1]) if timeouts and timeouts[-1].isdigit() else 600
    for command in checks:
        ok, detail = run_check(command, project, timeout)
        if not ok:
            reason = (
                f"Stop check failed: `{command}` is red ({detail.splitlines()[0]}).\n"
                f"{detail}\n\n"
                "Do not report this as done. Fix it and re-run the check, or end your reply "
                "with 'NOT DONE: checks are red' and say which check fails and why. "
                "(Switch this hook off with '- stop-check: off' in crew/FOUNDER.md.)"
            )
            return {"decision": "block", "reason": reason}
    return None


def main() -> int:
    try:
        raw = sys.stdin.read()
        event = json.loads(raw) if raw.strip() else {}
        result = decide(event)
    except Exception as exc:  # fail open: a broken hook must never trap a session
        print(f"simpli-crew stop check skipped: {type(exc).__name__}", file=sys.stderr)
        return 0
    if result:
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
