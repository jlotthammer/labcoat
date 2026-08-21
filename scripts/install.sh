#!/usr/bin/env bash
# Install Labcoat on a new host.
#
#   curl -fsSL https://raw.githubusercontent.com/jlotthammer/labcoat/main/scripts/install.sh | bash
#   ./scripts/install.sh --with-cli        # also install the `labcoat` CLI (web UI, export)
#   ./scripts/install.sh --check           # verify an existing install, change nothing
#
# What this installs, and what it deliberately does not:
#
#   * The Claude Code plugin. This carries the skill, the vendored find/validate
#     scripts, AND the hooks that enforce them, so nothing needs adding to
#     settings.json by hand.
#   * uv, only if absent and only with your consent. Note validation reads YAML
#     frontmatter, so it needs uv (which resolves that dependency per-script) or
#     a system PyYAML. Annotations need neither.
#   * Nothing else. The `labcoat` CLI is optional and only wanted for `labcoat
#     serve` or `labcoat export`; the hooks do not use it.
set -euo pipefail

MARKETPLACE="jlotthammer/skills"
MARKETPLACE_NAME="skills-marketplace"
PLUGIN="labcoat@${MARKETPLACE_NAME}"
REPO_URL="https://github.com/jlotthammer/labcoat"

WITH_CLI=0
CHECK_ONLY=0
ASSUME_YES=0
for arg in "$@"; do
  case "$arg" in
    --with-cli) WITH_CLI=1 ;;
    --check) CHECK_ONLY=1 ;;
    -y|--yes) ASSUME_YES=1 ;;
    -h|--help) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

say()  { printf '\n\033[1m%s\033[0m\n' "$1"; }
ok()   { printf '  \033[32m✔\033[0m %s\n' "$1"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$1"; }
die()  { printf '  \033[31m✗\033[0m %s\n' "$1" >&2; exit 1; }

# --- prerequisites -----------------------------------------------------------

say "Checking prerequisites"

command -v claude >/dev/null 2>&1 || die "claude is not on PATH. Install Claude Code first."
ok "claude $(claude --version 2>/dev/null | head -1)"

if command -v uv >/dev/null 2>&1; then
  ok "uv $(uv --version 2>/dev/null | awk '{print $2}')"
elif python3 -c 'import yaml' >/dev/null 2>&1; then
  ok "PyYAML present (uv not needed)"
elif [ "$CHECK_ONLY" = 1 ]; then
  warn "neither uv nor PyYAML — note validation will report itself unavailable"
else
  # Fetching and running an installer is a real side effect, so it is asked for
  # rather than assumed. Offline hosts get the manual alternatives instead.
  warn "Note validation needs uv or PyYAML, and neither is present."
  echo "     uv resolves it per-script and caches it; PyYAML alone also works."
  if [ "$ASSUME_YES" = 1 ]; then
    reply=y
  else
    printf '     Install uv now via https://astral.sh/uv/install.sh? [y/N] '
    read -r reply </dev/tty || reply=n
  fi
  case "$reply" in
    [yY]*)
      curl -LsSf https://astral.sh/uv/install.sh | sh
      # The installer puts uv in ~/.local/bin, which may not be on PATH yet.
      export PATH="$HOME/.local/bin:$PATH"
      command -v uv >/dev/null 2>&1 && ok "uv installed" || die "uv install did not put uv on PATH"
      ;;
    *)
      warn "Skipped. Install one of these later, or validation stays unavailable:"
      echo "       curl -LsSf https://astral.sh/uv/install.sh | sh"
      echo "       python3 -m pip install pyyaml"
      ;;
  esac
fi

# --- plugin ------------------------------------------------------------------

if [ "$CHECK_ONLY" = 0 ]; then
  say "Installing the plugin"

  # Both commands are idempotent; an existing marketplace or plugin is not an error.
  if claude plugin marketplace list 2>/dev/null | grep -q "$MARKETPLACE_NAME"; then
    claude plugin marketplace update "$MARKETPLACE_NAME" >/dev/null && ok "marketplace refreshed"
  else
    claude plugin marketplace add "$MARKETPLACE" >/dev/null && ok "marketplace added"
  fi

  if claude plugin list 2>/dev/null | grep -q "labcoat"; then
    claude plugin update "$PLUGIN" 2>&1 | tail -1 | sed 's/^/  /'
  else
    claude plugin install "$PLUGIN" --yes 2>&1 | tail -1 | sed 's/^/  /'
  fi
fi

# --- optional CLI ------------------------------------------------------------

if [ "$WITH_CLI" = 1 ] && [ "$CHECK_ONLY" = 0 ]; then
  say "Installing the labcoat CLI (optional)"
  command -v uv >/dev/null 2>&1 || die "uv is required to install the CLI"
  # Pinned to the same tag as the plugin: a branch-tracking CLI drifts out of
  # step with the skill, which is the skew this script now warns about.
  plugin_pin=$(find "$HOME/.claude/plugins/cache" -maxdepth 4 -type d -path '*labcoat*' -name '0.*' 2>/dev/null | sort -V | tail -1)
  plugin_pin="${plugin_pin##*/}"
  target="git+${REPO_URL}"
  [ -n "$plugin_pin" ] && target="${target}@labcoat--v${plugin_pin}"
  uv tool install --force "$target" >/dev/null 2>&1 \
    && ok "labcoat CLI $(labcoat --version 2>/dev/null | awk '{print $2}') installed from ${target##*@}" \
    || die "CLI install failed"
fi

# --- verify ------------------------------------------------------------------
#
# Verifying by running the thing, rather than trusting that installation implies
# working. Every check below failed at least once during development.

say "Verifying"

root=$(claude plugin list 2>/dev/null | grep -o '/.*labcoat/[0-9.]*' | head -1 || true)
[ -n "$root" ] || root=$(find "$HOME/.claude/plugins/cache" -maxdepth 4 -type d -name '0.*' -path '*labcoat*' 2>/dev/null | sort -V | tail -1)
[ -n "$root" ] && [ -d "$root" ] || die "could not locate the installed plugin"
ok "installed at ${root/#$HOME/~}"

for f in SKILL.md scripts/find.py scripts/validate.py scripts/labcoat-stop-hook.py scripts/_notes.py; do
  [ -f "$root/skills/labcoat/$f" ] || die "missing from the install: skills/labcoat/$f"
done
ok "skill and vendored scripts present"

[ -f "$root/hooks/labcoat-hooks.json" ] || die "hooks file missing — the enforcement would not be installed"
python3 - "$root" <<'PY'
import json, sys
spec = json.load(open(f"{sys.argv[1]}/hooks/labcoat-hooks.json"))["hooks"]
modes = {
    event: hook["command"].rsplit("--mode ", 1)[1]
    for event, entries in spec.items()
    for entry in entries
    for hook in entry["hooks"]
}
assert modes.get("Stop") == "gate", f"Stop must gate, got {modes.get('Stop')!r}"
assert modes.get("UserPromptSubmit") == "inject", "mid-run guidance needs UserPromptSubmit"
print("  \033[32m✔\033[0m hooks declared: " + ", ".join(f"{k}={v}" for k, v in sorted(modes.items())))
PY

# The hook must work with no labcoat CLI and no LABCOAT_BIN, which is exactly
# how it runs from a plugin install.
if env -i HOME="$HOME" PATH="/usr/bin:/bin" CLAUDE_PROJECT_DIR="$PWD" \
     python3 "$root/skills/labcoat/scripts/labcoat-stop-hook.py" --mode inject >/dev/null 2>&1; then
  ok "hook runs on a bare PATH (no CLI required)"
else
  die "hook failed on a bare PATH"
fi

# --- CLI skew ----------------------------------------------------------------
#
# The plugin and the CLI are separate artifacts with separate distribution, so a
# host can carry a current skill and a stale `labcoat`. That combination reports
# a perfectly good note as malformed, and this script used to say nothing about
# it -- all green, then a failure from a component it deliberately skipped.

say "Checking for a stale CLI"

plugin_version="${root##*/}"
if ! command -v labcoat >/dev/null 2>&1; then
  ok "no labcoat CLI installed (optional; --with-cli adds it)"
else
  cli_version=$(labcoat --version 2>/dev/null | awk '{print $2}')
  if [ -z "$cli_version" ]; then
    # No --version at all means older than 0.8.4.
    cli_version="pre-0.8.4"
  fi
  if [ "$cli_version" = "$plugin_version" ]; then
    ok "labcoat CLI $cli_version matches the plugin"
  else
    # Which side is behind changes both the symptom and the fix.
    older=$(printf '%s\n%s\n' "$cli_version" "$plugin_version" | sort -V | head -1)
    warn "labcoat CLI is $cli_version but the plugin is $plugin_version."
    if [ "$older" != "$cli_version" ]; then
      # Plugin behind: reinstalling the CLI would widen the gap, not close it.
      echo "     The plugin is behind, not the CLI. The skill may not document what"
      echo "     this CLI expects. Close it with:"
      echo "       claude plugin update labcoat@$MARKETPLACE_NAME"
    else
      echo "     The CLI is behind: it reports current notes as malformed"
      echo "     ('requires status'), because the skill writes the newer field names."
      fix="uv tool install --force git+${REPO_URL}@labcoat--v${plugin_version}"
      if [ "$CHECK_ONLY" = 1 ]; then
        echo "     Fix with:  $fix"
        echo "     (uv tool upgrade is a no-op for a git-installed tool.)"
      else
        if [ "$ASSUME_YES" = 1 ]; then reply=y; else
          printf '     Reinstall the CLI at the plugin version now? [y/N] '
          read -r reply </dev/tty || reply=n
        fi
        case "$reply" in
          [yY]*)
            command -v uv >/dev/null 2>&1 || die "uv is required to reinstall the CLI"
            uv tool install --force "git+${REPO_URL}@labcoat--v${plugin_version}" >/dev/null 2>&1 \
              && ok "labcoat CLI now $(labcoat --version 2>/dev/null | awk '{print $2}')" \
              || die "CLI reinstall failed"
            ;;
          *) warn "Skipped. 'labcoat serve' misreads current notes until you run:"
             echo "       $fix" ;;
        esac
      fi
    fi
  fi
fi

say "Done"
cat <<'EOF'
  Restart Claude Code, or run /reload-plugins, to load the hooks.

  Then, in a repository with a notes/ directory:
    uv run <plugin>/skills/labcoat/scripts/find.py --list-directions
    uv run <plugin>/skills/labcoat/scripts/validate.py

  The skill reports its own absolute path when it loads, so the agent can find
  these without you supplying the path.
EOF
