# Labcoat

Labcoat is a local-first experimental provenance workspace. It turns structured Labcoat experiment notes into a live reasoning graph: what was believed, what was tested, what evidence appeared, which code changed, what was kept or rejected, and why the next experiment existed.

Labcoat has two first-class ways to run:

- **Desktop app** — the recommended local experience. Open a repository with a native folder picker; the packaged app bundles its Python backend and requires no Python, uv, Rust, Node, or terminal on the user's machine.
- **Serve mode** — the same interface through the `labcoat` CLI for browsers, SSH forwarding, remote workstations, containers, and headless/HPC systems.

Both modes use the same parser, validation, live watcher, HTTP/SSE service, and browser UI. `notes/` and Git remain canonical; the application is a disposable projection of that history.

## What Labcoat shows

- **Lineage** — explicit typed `parents` relationships between experiments.
- **Timeline** — chronological history, toggleable oldest/newest first.
- **Directions** — human-authored lines of inquiry.
- **Files** — experiment history inverted by `code_refs`.
- **Evidence inspector** — Overview / Lineage / Code & replay views with rendered Markdown.
- **Map-like lineage navigation** — `−`, `+`, Fit, explicit **Pan** mode, `⌘/Ctrl + drag` pan shortcut, pointer-anchored pinch or `⌘/Ctrl + wheel` zoom, hover previews, and click-to-select navigation.
- **Live ingestion** — edits and new notes appear without a restart; malformed in-progress writes never replace the last valid graph.

## Install on another host

```bash
curl -fsSL https://raw.githubusercontent.com/jlotthammer/labcoat/main/scripts/install.sh | bash
```

Adds the marketplace, installs the plugin at its pinned tag, and verifies the
result by running it. The plugin carries the skill and vendored scripts. Labcoat is **opt-in**:
installing the plugin does not register global annotation hooks. Explicitly
invoking `/labcoat` registers skill-scoped validation and annotation hooks for
the rest of that Claude Code session. No manual `settings.json` edit is needed
for the plugin installation.

Note validation reads YAML frontmatter, so it needs `uv` or a system PyYAML; the
script offers to install `uv` rather than doing it silently, and annotations need
neither. `--with-cli` additionally installs the `labcoat` command for `serve` and
`export`, which the hooks do not use. `--check` verifies an existing install
without changing anything.

The bootstrap URL points at `main` on purpose: the script is fetched from the
branch, but the plugin it installs comes from the pinned release tag.

## Included Labcoat skill

The canonical agent skill ships with the repository at:

```text
skills/labcoat/
```

To use labcoat with your coding agent, copy it directly into the skill location used by your coding agent.

Repository-local installation:

```bash
# Codex / agentskills-compatible runtimes
mkdir -p .agents/skills
cp -R skills/labcoat .agents/skills/labcoat

# Claude Code
mkdir -p .claude/skills
cp -R skills/labcoat .claude/skills/labcoat
```

User-level installation:

```bash
mkdir -p ~/.agents/skills
cp -R skills/labcoat ~/.agents/skills/labcoat

mkdir -p ~/.claude/skills
cp -R skills/labcoat ~/.claude/skills/labcoat
```

The snippets under `skills/labcoat/integrations/` can be copied into a repository's `AGENTS.md` or `CLAUDE.md` to document the optional Labcoat workflow, without enabling it for every empirical task.

## Desktop app

1. Open **Labcoat**.
2. Click **Open Labcoat Repository** or press `⌘O` on macOS.
3. Choose a project folder containing `notes/`.
4. Labcoat validates the repository and opens the live provenance interface.
5. Recent repositories are remembered locally.

## macOS ad-hoc builds

The product is **Labcoat.app**.

Users who download the build may need **System Settings → Privacy & Security → Open Anyway** the first time they launch it.

### Build on macOS

Developer/build-machine requirements:

- Rust + Cargo
- `uv`
- Tauri CLI 2.11.4
- Xcode command-line tools

Install the Tauri CLI once:

```bash
cargo install tauri-cli --version 2.11.4 --locked
```

Then build:

```bash
./scripts/build-desktop.sh
```

The script:

1. resolves Python dependencies with `uv`;
2. runs the full Python/contract test suite;
3. synchronizes the canonical labcoat brand asset;
4. freezes the persistent backend host with PyInstaller;
5. stages the target-specific Tauri sidecar;
6. generates application icons;
7. runs Rust tests/checks;
8. builds the app/installer;
9. on macOS, launches the **actual backend executable inside the finished `.app`** against the synthetic repository and checks its health before the build is considered successful.


### Desktop development

```bash
./scripts/run-desktop-dev.sh
```

Development mode runs the backend through `uv run --no-sync python -m labcoat.desktop_backend` instead of freezing a new PyInstaller binary after every edit. Production always uses the bundled sidecar.

### Test the backend directly


```bash
uv run python -m labcoat.desktop_backend \
  "$HOME/Documents/project" --host 127.0.0.1 --port 0
```

## CLI / remote / headless use

Install for development:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

Validate a repository:

```bash
labcoat validate examples/synthetic-repo
```

Run the local web interface:

```bash
labcoat serve examples/synthetic-repo
```

Open `http://127.0.0.1:8765`.

For a remote/HPC repository:

```bash
# remote host
labcoat serve /scratch/project --port 8765

# laptop
ssh -L 8765:127.0.0.1:8765 cluster.example.org
```

Then open `http://127.0.0.1:8765` locally.

Tune live polling when needed:

```bash
labcoat serve /path/to/repo --poll-interval 0.5 --reload-debounce 0.2
```

## Human-in-the-loop annotations

Leave guidance on an experiment from the app (Overview → Guidance) or by hand,
and the agent cannot finish a turn having ignored it.

```text
notes/annotations/<experiment-id>.jsonl          human-owned, append-only
notes/annotations/<experiment-id>.replies.jsonl  agent-owned, append-only
```

Resolution is derived — an annotation is open until a reply cites its id — so
there is no status field to get out of sync, and `declined` resolves an
annotation without pretending it was applied.

Inspect outstanding guidance without the app running:

```bash
labcoat annotations .                 # human-readable
labcoat annotations . --format json   # machine-readable
labcoat annotations . --open          # exit 1 when anything is unanswered
```

### Agent hooks

When opted in via `/labcoat`, skill-scoped hooks deliver guidance at subsequent prompt and stop events. Standalone skill copies and other runtimes must run equivalent checks explicitly.

Labcoat hooks are **not globally registered**. Invoke `/labcoat` to enable them
for that Claude Code session. A parent skill such as `/prof-tools` can explicitly
use the Labcoat protocol without a second user request, but if it only reads
Labcoat instructions and does not invoke `/labcoat`, it must run annotation and
validation checks itself. Skill-scoped hooks last for the rest of the session
after invocation (they do not end automatically when the experiment finishes).

| Event | Mode | Why |
| --- | --- | --- |
| `UserPromptSubmit` | `inject` | catches an annotation written mid-run |
| `Stop` | `gate` | blocks completion while anything is unanswered |

Configure it by hand only when running from a checkout rather than an install —
for developing the hook itself, where you want your working tree instead of the
published copy. In that case add the following and note that it will run in addition to any skill-scoped hooks already active in the session:

| Event | Mode | Why |
| --- | --- | --- |
| `UserPromptSubmit` | `inject` | catches an annotation written mid-run |
| `Stop` | `gate` | blocks completion while anything is unanswered |

```json
{
  "hooks": {
    "UserPromptSubmit": [
      { "hooks": [{ "type": "command",
                    "command": "python3 /path/to/labcoat/skills/labcoat/scripts/labcoat-stop-hook.py --mode inject" }] }
    ],
    "Stop": [
      { "hooks": [{ "type": "command",
                    "command": "python3 /path/to/labcoat/skills/labcoat/scripts/labcoat-stop-hook.py --mode gate" }] }
    ]
  }
}
```

The hook needs no `labcoat` install: annotations are read by the vendored
module beside it. Note validation needs either `uv` (which resolves its one
dependency automatically) or PyYAML, and says so loudly on stdout if neither
is present rather than silently reporting no problems.

## Serving a repository on a remote host

Labcoat has **no authentication**. Its API serves any file under the repository
root, writes annotations, and can spawn an editor process, so the port must never
be reachable by anything you would not hand a shell to. `--host` therefore
defaults to loopback, and binding it elsewhere prints a warning naming what gets
exposed.

Forward the port instead of opening it. On the remote host:

```bash
labcoat serve /path/to/repository          # 127.0.0.1:8765, the default
```

Locally:

```bash
ssh -N -L 8765:127.0.0.1:8765 <host>       # -N: forward only, no shell
open http://127.0.0.1:8765
```

Live reload works over the tunnel: note changes stream as server-sent events.

Notes:

- `uv tool upgrade` is a no-op for a git-installed tool; reinstall with
  `--force` and the release tag to move it.
- The remote host needs the CLI, which the plugin does not install:
  `./scripts/install.sh --with-cli`, or `uv tool install --force git+https://github.com/jlotthammer/labcoat@labcoat--vX.Y.Z`.
- Pick a distinct local port per host (`-L 8766:127.0.0.1:8765`) when tunnelling
  more than one repository at a time.
- The desktop app cannot open a remote repository: it spawns its own local
  backend. Use the browser and a tunnel.
- "Open in VS Code" acts on the **server**, so on a remote host it tries to launch
  an editor there. Expect it to fail on a headless machine; the note content and
  artifact previews work normally.
- Add `-o ExitOnForwardFailure=yes` if you script the tunnel, so a port collision
  fails loudly instead of silently connecting without the forward.

## Live demo

```bash
labcoat serve examples/synthetic-repo
```

With Labcoat open, edit:

```text
examples/synthetic-repo/notes/2026-08-03/013-cross-architecture-portability.md
```

Change the active experiment to a valid completed result or add a new valid child note. The lineage graph and selected inspector update without restarting the server or refreshing the page.

## Export normalized data

```bash
labcoat export /path/to/repository -o labcoat.json
```

## Releasing

Installs resolve the marketplace entry's pinned tag, not the default branch, so
pushing to `main` does not ship anything. That is deliberate: an unpinned entry
means a half-finished push reaches every user, which is a worse failure than a
forgotten release.

```bash
# 1. bump every version string together (a test enforces they agree)
#    .claude-plugin/plugin.json  .codex-plugin/plugin.json  pyproject.toml  uv.lock
#    desktop/src-tauri/Cargo.toml  desktop/src-tauri/Cargo.lock
#    desktop/src-tauri/tauri.conf.json  src/labcoat/app.py
# 2. commit, then tag and push the tag
claude plugin tag --push          # validates plugin.json against the marketplace entry
# 3. point the marketplace at the new tag and push that repo
#    jlotthammer/skills → .claude-plugin/marketplace.json:
#      "source": { "source": "github", "repo": "jlotthammer/labcoat", "ref": "labcoat--vX.Y.Z" }
#      "version": "X.Y.Z"
```

Versions are kept in lockstep across all eight package and lock files rather
than tracked per artifact: the desktop app bundles the Python package and the plugin ships the
skill that documents both, so they share code and release together. A no-op bump
on an unaffected artifact is cheaper than a way to ship a mismatch.

## Development

```bash
pip install -e '.[dev]'
pytest -q
node --check src/labcoat/static/app.js
node --check desktop/launcher/app.js
```

With `uv`:

```bash
uv sync --extra dev
uv run --no-sync pytest -q
```

## Architecture

```text
                         Labcoat notes + Git
                                 │
                                 ▼
                          Labcoat Python core
                  parser / validation / graph / watcher
                                 │
                         FastAPI + HTTP/SSE
                          ┌──────┴──────┐
                          │             │
                          ▼             ▼
                    Desktop app       labcoat serve
                    Tauri shell       remote/headless
                    persistent        CLI process
                    bundled host
                          │             │
                          └──────┬──────┘
                                 ▼
                        same Labcoat interface
```

