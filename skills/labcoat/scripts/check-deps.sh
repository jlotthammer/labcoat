#!/usr/bin/env bash
# Dependency gate for skill invocation.
#
# Exits >= 2 on failure, never 1. A failed injected command aborts a skill
# invocation, but exit code 1 from search-and-compare commands is treated as a
# normal result and injected instead -- so a check that exits 1 silently becomes
# advisory. Exiting 2 is unambiguous across that carveout.
set -uo pipefail

if command -v uv >/dev/null 2>&1; then
  exit 0
fi

if python3 -c 'import yaml' >/dev/null 2>&1; then
  exit 0
fi

cat >&2 <<'MESSAGE'
Labcoat's scripts need either uv or PyYAML, and neither is available.

  Preferred (resolves and caches automatically):
    curl -LsSf https://astral.sh/uv/install.sh | sh

  Or install the one dependency directly:
    python3 -m pip install pyyaml

Offline with no cached wheel: install PyYAML from your system package manager,
or run these scripts where it is already present.
MESSAGE
exit 2
