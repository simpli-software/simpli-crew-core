"""Shared helpers for the Simpli Crew hooks: find the project, read crew/FOUNDER.md, redact
secrets and record pending lessons."""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path

OFF_VALUES = ("off", "no", "false", "0")

SECRET_PATTERNS = {
    "AWS access key": r"\bAKIA[0-9A-Z]{16}\b",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "Stripe live key": r"\b[sr]k_live_[0-9A-Za-z]{10,}",
    "GitHub token": r"\b(ghp|gho|ghs|ghu)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}",
    "Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "Anthropic key": r"\bsk-ant-[A-Za-z0-9_-]{20,}",
    "Google API key": r"\bAIza[0-9A-Za-z_-]{35}\b",
    "OpenAI key": r"\bsk-(proj-)?[A-Za-z0-9]{32,}",
}
# After the named keys: `name=value` secrets, bearer tokens, credentials in URLs, emails and
# long random-looking strings.
REDACTIONS = [
    (r"(?i)\b([\w-]*(?:key|token|secret|passw(?:or)?d|pwd|auth|credential)s?)\s*[=:]\s*\S+",
     r"\1=[redacted]"),
    (r"(?i)\bbearer\s+\S+", "Bearer [redacted]"),
    (r"://[^/\s:@]+:[^/\s@]+@", "://[redacted]@"),
    (r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "[email]"),
    (r"[A-Za-z0-9+_=-]{32,}", "[redacted]"),
]
PENDING = Path("crew") / "lessons" / "_pending.md"
PENDING_HEADER = """# Pending lessons

Failed or blocked tool calls, written by the lesson-capture hook (tool and a short error only).
Before saying done, resolve each line: write the lesson
(`- YYYY-MM-DD: DO <fix>. Why: <what broke> (<link>)`) and end the line with
` | lesson: <file>`, or end it with ` | no lesson: <reason>`. crew-handover deletes resolved
lines.

"""
RESOLVED = re.compile(r"\|\s*(no lesson|lesson):\s*\S")
SUMMARY_CAP = 160


def find_project(event: dict) -> Path:
    """The project root: the first of CLAUDE_PROJECT_DIR, the event cwd, the process cwd that
    has crew/FOUNDER.md; else the first one that is set."""
    candidates = [os.environ.get("CLAUDE_PROJECT_DIR"), event.get("cwd"), os.getcwd()]
    for candidate in candidates:
        if candidate and (Path(candidate) / "crew" / "FOUNDER.md").exists():
            return Path(candidate)
    return Path(next(c for c in candidates if c))


def founder_lines(project: Path) -> list[str] | None:
    """Lines of crew/FOUNDER.md with HTML comments removed, or None when there is no file."""
    founder = project / "crew" / "FOUNDER.md"
    if not founder.exists():
        return None
    text = re.sub(r"<!--.*?-->", "", founder.read_text(encoding="utf-8"), flags=re.DOTALL)
    return text.splitlines()


def setting(lines: list[str], key: str) -> list[str]:
    """Every value of a `- key: value` line, in order."""
    pattern = re.compile(rf"^\s*-\s*{re.escape(key)}:\s*(.+?)\s*$", re.IGNORECASE)
    return [m.group(1) for line in lines if (m := pattern.match(line))]


def switched_off(lines: list[str], key: str, env_var: str) -> bool:
    if os.environ.get(env_var, "").lower() in OFF_VALUES:
        return True
    values = setting(lines, key)
    return bool(values) and values[-1].split()[0].lower() in OFF_VALUES


def redact(text: str) -> str:
    """One line with secret-looking values, emails and long tokens replaced."""
    for pattern in SECRET_PATTERNS.values():
        text = re.sub(pattern, "[redacted]", text)
    for pattern, replacement in REDACTIONS:
        text = re.sub(pattern, replacement, text)
    return " ".join(text.replace("|", "/").split())


def open_pending(project: Path) -> list[str]:
    """Items in crew/lessons/_pending.md with neither a lesson nor a 'no lesson' mark."""
    path = project / PENDING
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.startswith("- ") and not RESOLVED.search(line)]


def add_pending(project: Path, session: str, tool: str, summary: str) -> bool:
    """Append one pending item, redacted and capped, unless this session already logged the
    same failure. Returns True when a line was written."""
    item = f"[s:{redact(session[:8]) or '-'}] {redact(tool)[:40]}: {redact(summary)[:SUMMARY_CAP]}"
    path = project / PENDING
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if any(line.split(" | ")[0].endswith(item) for line in existing.splitlines()):
        return False
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Append, so parallel agents failing at once do not overwrite each other's lines.
    lead = PENDING_HEADER if not existing else "" if existing.endswith("\n") else "\n"
    with path.open("a", encoding="utf-8") as fh:
        fh.write(f"{lead}- {stamp} {item}\n")
    return True
