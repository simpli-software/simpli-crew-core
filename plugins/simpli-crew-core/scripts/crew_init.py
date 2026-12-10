"""Copy the Simpli Crew operating-system templates into <project>/crew/.

Never overwrites an existing file, so it is safe to re-run after an update.

Usage: python crew_init.py [project_dir]
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"


def init(project: Path) -> tuple[list[Path], list[Path]]:
    target = project / "crew"
    created: list[Path] = []
    skipped: list[Path] = []
    for src in sorted(TEMPLATES.rglob("*")):
        if not src.is_file():
            continue
        dest = target / src.relative_to(TEMPLATES)
        if dest.exists():
            skipped.append(dest)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        created.append(dest)
    return created, skipped


def main(argv: list[str]) -> int:
    project = Path(argv[1] if len(argv) > 1 else ".").resolve()
    if not project.is_dir():
        print(f"Not a folder: {project}", file=sys.stderr)
        return 1
    created, skipped = init(project)
    for path in created:
        print(f"created  {path.relative_to(project)}")
    for path in skipped:
        print(f"kept     {path.relative_to(project)} (already exists)")
    print(f"{len(created)} created, {len(skipped)} kept, in {project / 'crew'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
