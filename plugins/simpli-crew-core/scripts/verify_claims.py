"""Check an agent's hand-back before the Chief of Staff believes it.

Checks that the four headings are there (Claims, Unverified, Defaults I chose, Questions),
that every claim cites evidence, that cited files and line numbers exist, and that cited PR
or issue numbers exist (with the gh CLI, when available). It cannot prove a claim is true;
it finds claims that cannot be true or have nothing behind them.

Usage:
  python verify_claims.py handback.md [--repo-root .] [--no-gh]
  some-command | python verify_claims.py - [--repo-root .]

Exit 0 when nothing is wrong, 1 when there are problems (listed one per line).
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

HEADINGS = ["Claims", "Unverified", "Defaults I chose", "Questions"]
FILE_REF = re.compile(r"(?<![\w/.-])([\w./-]+\.[A-Za-z0-9]{1,8}):(\d+)(?:-(\d+))?")
PR_REF = re.compile(r"(?:\bPR\s*#|\bissue\s*#|\bpull/)(\d+)", re.IGNORECASE)
EVIDENCE = re.compile(r"evidence\s*:", re.IGNORECASE)


def sections(text: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        if m := re.match(r"^#{1,4}\s*(.+?)\s*$", line):
            title = m.group(1).strip()
            current = next((h for h in HEADINGS if title.lower() == h.lower()), None)
            if current:
                found[current] = []
            continue
        if current:
            found[current].append(line)
    return found


def claim_items(lines: list[str]) -> list[str]:
    items: list[str] = []
    for line in lines:
        if re.match(r"^\s*[-*]\s+", line):
            items.append(line.strip())
        elif items and line.strip():
            items[-1] += " " + line.strip()
    return items


def pr_exists(number: str) -> bool | None:
    if shutil.which("gh") is None:
        return None
    proc = subprocess.run(["gh", "pr", "view", number, "--json", "number"],
                          capture_output=True, text=True, timeout=30)
    if proc.returncode == 0:
        return True
    proc = subprocess.run(["gh", "issue", "view", number, "--json", "number"],
                          capture_output=True, text=True, timeout=30)
    return proc.returncode == 0


def check(text: str, root: Path, use_gh: bool) -> tuple[list[str], list[str]]:
    """Return (problems, notes)."""
    problems: list[str] = []
    notes: list[str] = []
    found = sections(text)
    for heading in HEADINGS:
        if heading not in found:
            problems.append(f"missing heading: {heading}")
    claims = claim_items(found.get("Claims", []))
    if "Claims" in found and not claims:
        problems.append("Claims section is empty")
    for claim in claims:
        short = claim[:70]
        if not EVIDENCE.search(claim):
            problems.append(f"claim without evidence: {short}")
            continue
        for path, start, end in FILE_REF.findall(claim):
            target = root / path
            if not target.is_file():
                problems.append(f"cited file not found: {path} (in: {short})")
                continue
            count = len(target.read_text(encoding="utf-8", errors="replace").splitlines())
            if int(end or start) > count:
                problems.append(f"cited line past end of file: {path}:{end or start} "
                                f"(file has {count} lines)")
        for number in PR_REF.findall(claim):
            if not use_gh:
                notes.append(f"PR/issue #{number} not checked (--no-gh)")
                continue
            exists = pr_exists(number)
            if exists is None:
                notes.append(f"PR/issue #{number} not checked (gh not installed)")
            elif not exists:
                problems.append(f"cited PR/issue #{number} not found")
        if re.search(r"https?://", claim):
            notes.append(f"URL not fetched; check it if it matters: {short}")
    return problems, notes


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Check an agent hand-back's claims")
    parser.add_argument("file", help="hand-back file, or - for stdin")
    parser.add_argument("--repo-root", default=".", help="where cited paths are relative to")
    parser.add_argument("--no-gh", action="store_true", help="do not look up PR numbers")
    args = parser.parse_args(argv)
    text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
    problems, notes = check(text, Path(args.repo_root), not args.no_gh)
    for problem in problems:
        print(f"PROBLEM: {problem}")
    for note in notes:
        print(f"note: {note}")
    print("OK: hand-back shape and citations check out." if not problems
          else f"{len(problems)} problem(s): send it back as a fix round.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
