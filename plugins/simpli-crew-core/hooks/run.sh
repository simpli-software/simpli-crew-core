#!/bin/sh
# Simpli Crew hook launcher: runs a hook script with python3, else python (3.9 or later).
# Passes stdin and the exit code through, so exit 2 still blocks. With no usable Python the
# hook does nothing (exit 0), so a missing interpreter never traps a session.
for py in python3 python; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c "import sys; sys.exit(sys.version_info < (3, 9))" >/dev/null 2>&1; then
    exec "$py" "$@"
  fi
done
echo "simpli-crew: no python3 or python 3.9+ found; hook skipped" >&2
exit 0
