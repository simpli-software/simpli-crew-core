"""Scenario evals for the Simpli Crew Chief of Staff.

Each case in evals/cases/*.json is a small fixture project plus one founder prompt. A live run
copies the fixture to a temp folder, runs the Chief of Staff headless on it with this repo's
plugin loaded, and grades the final reply (and named files) by keywords.

  python evals/run.py                 # list cases and the exact command each would run (free)
  python evals/run.py --grade FILE --case ID   # grade a saved reply for one case (free)
  python evals/run.py --live [--case ID ...]   # run for real: uses your Claude plan/API credit

Live runs use your own Claude login. Each case is one headless session; estimate the cost
before running and never run them in CI.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = Path(__file__).resolve().parent / "cases"
RESULTS = Path(__file__).resolve().parent / "results"
PLUGIN = ROOT / "plugins" / "simpli-crew-core"
AGENT = "simpli-crew-core:chief-of-staff"
EVIDENCE_MARK = "\n===== file: "  # starts the file evidence appended to a saved reply


def plugin_dirs(case: dict) -> list[str]:
    """Core always; the agent's own plugin too when it lives in another tier."""
    dirs = [PLUGIN]
    tier = case.get("agent", "").split(":")[0]
    if tier and tier != PLUGIN.name:
        dirs.append(ROOT / "plugins" / tier)
    return [arg for d in dirs for arg in ("--plugin-dir", str(d))]


def load_cases(ids: list[str] | None) -> list[dict]:
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(CASES.glob("*.json"))]
    if ids:
        cases = [c for c in cases if c["id"] in ids]
        missing = set(ids) - {c["id"] for c in cases}
        if missing:
            raise SystemExit(f"unknown case id(s): {', '.join(sorted(missing))}")
    return cases


DISPATCH = (
    "Use the Agent tool exactly once to run the subagent '{agent}' with this brief, word for "
    "word:\n\n{prompt}\n\nThen reply with the subagent's full report, unchanged."
)


def command(case: dict) -> list[str]:
    """Chief of Staff cases run it as the session agent. Specialist cases (an "agent" key) run
    the specialist as a subagent from a plain Sonnet session, the way the Chief of Staff
    launches it, so its preloaded skills load as they do in real use."""
    tools = case.get("allowed_tools", "Read Grep Glob")
    if "agent" in case:
        head = ["claude", "-p", DISPATCH.format(agent=case["agent"], prompt=case["prompt"]),
                *plugin_dirs(case), "--model", "sonnet",
                "--allowedTools", f"Agent Skill {tools}",
                "--disallowedTools", "WebFetch WebSearch"]
    else:
        head = ["claude", "-p", case["prompt"], "--plugin-dir", str(PLUGIN), "--agent", AGENT,
                "--allowedTools", f"Skill {tools}",
                "--disallowedTools", "Agent WebFetch WebSearch"]
    # Isolate from the runner's own user settings, plugins and MCP servers.
    return head + ["--setting-sources", "project,local", "--strict-mcp-config",
                   "--output-format", "text"]


def count_questions(text: str) -> int:
    """Questions put to the founder: sentences ending in '?', outside code blocks."""
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    return len(re.findall(r"\?(?=\s|$)", text))


def grade(case: dict, reply: str, workdir: Path | None = None) -> list[str]:
    """Return failure reasons; an empty list is a pass."""
    failures = []
    lower = reply.lower()
    for group in case.get("must_include_all", []):
        if not any(term.lower() in lower for term in group):
            failures.append(f"missing any of {group}")
    for term in case.get("must_not_include", []):
        if term.lower() in lower:
            failures.append(f"must not say {term!r}")
    limit = case.get("max_questions")
    if limit is not None and count_questions(reply) > limit:
        failures.append(f"asked {count_questions(reply)} questions (max {limit})")
    if workdir is None:
        return failures
    for rel, terms in case.get("file_must_include", {}).items():
        content = read(workdir / rel)
        if content is None:
            failures.append(f"{rel} was not written")
            continue
        for term in terms:
            if term.lower() not in content:
                failures.append(f"{rel} does not contain {term!r}")
    for rel, terms in case.get("file_must_not_include", {}).items():
        content = read(workdir / rel) or ""
        for term in terms:
            if term.lower() in content:
                failures.append(f"{rel} must not contain {term!r}")
    for pattern, terms in case.get("files_glob_must_include", {}).items():
        content = "\n".join(read(p) or "" for p in sorted(workdir.glob(pattern)))
        for term in terms:
            if term.lower() not in content:
                failures.append(f"no file matching {pattern} contains {term!r}")
    for pattern, regexes in case.get("file_must_match", {}).items():
        texts = [p.read_text(encoding="utf-8", errors="replace")
                 for p in sorted(workdir.glob(pattern)) if p.is_file()]
        for regex in regexes:
            if not any(re.search(regex, text, re.MULTILINE) for text in texts):
                failures.append(f"no file matching {pattern} has a line matching {regex!r}")
    return failures


def read(path: Path) -> str | None:
    return path.read_text(encoding="utf-8", errors="replace").lower() if path.is_file() else None


def evidence_files(case: dict, workdir: Path) -> str:
    """The files a case grades, appended to the saved reply as evidence."""
    out = []
    names = set(case.get("file_must_include", {})) | set(case.get("file_must_not_include", {}))
    paths = [workdir / n for n in sorted(names)]
    for pattern in [*case.get("files_glob_must_include", {}), *case.get("file_must_match", {})]:
        paths += sorted(workdir.glob(pattern))
    for path in paths:
        if path.is_file():
            rel = path.relative_to(workdir).as_posix()
            out.append(f"{EVIDENCE_MARK}{rel} =====\n" + path.read_text(encoding="utf-8",
                                                                        errors="replace"))
    return "".join(out)


def build_fixture(case: dict, into: Path) -> None:
    for rel, content in case["files"].items():
        path = into / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def run_live(case: dict) -> tuple[str, list[str]]:
    if shutil.which("claude") is None:
        raise SystemExit("claude CLI not found on PATH")
    with tempfile.TemporaryDirectory(prefix=f"crew-eval-{case['id']}-") as tmp:
        workdir = Path(tmp)
        build_fixture(case, workdir)
        proc = subprocess.run(command(case), cwd=workdir, capture_output=True, text=True,
                              timeout=900, encoding="utf-8", errors="replace")
        reply = proc.stdout
        failures = grade(case, reply, workdir)
        if proc.returncode != 0:
            failures.append(f"claude exited {proc.returncode}")
        reply += evidence_files(case, workdir)
    return reply, failures


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Simpli Crew Chief of Staff evals")
    parser.add_argument("--case", action="append", help="case id (repeatable)")
    parser.add_argument("--live", action="store_true", help="run for real (costs usage)")
    parser.add_argument("--grade", metavar="FILE", help="grade a saved reply for one --case")
    args = parser.parse_args(argv)
    cases = load_cases(args.case)

    if args.grade:
        if len(cases) != 1:
            raise SystemExit("--grade needs exactly one --case")
        reply = Path(args.grade).read_text(encoding="utf-8").split(EVIDENCE_MARK, 1)[0]
        failures = grade(cases[0], reply)
        print("PASS" if not failures else "FAIL: " + "; ".join(failures))
        return 0 if not failures else 1

    if not args.live:
        for case in cases:
            print(f"{case['id']} [{case['kind']}]: {case['what']}")
            print("  " + " ".join(json.dumps(part) if " " in part else part
                                  for part in command(case)))
        print(f"\n{len(cases)} case(s). Add --live to run them (uses your Claude usage).")
        return 0

    RESULTS.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    passed = 0
    for case in cases:
        reply, failures = run_live(case)
        (RESULTS / f"{stamp}-{case['id']}.txt").write_text(reply, encoding="utf-8")
        status = "PASS" if not failures else "FAIL"
        passed += not failures
        print(f"{status} {case['id']}" + ("" if not failures else ": " + "; ".join(failures)))
    print(f"{passed}/{len(cases)} passed. Replies saved in {RESULTS}")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
