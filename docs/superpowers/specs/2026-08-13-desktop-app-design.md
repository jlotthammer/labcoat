# Labcoat Desktop Application Design

**Date:** 2026-08-13

## Goal

Add a self-contained desktop distribution of Labcoat, optimized for macOS while keeping the existing `labcoat serve` workflow unchanged for remote, SSH, HPC, container, and headless use.

The desktop application must feel like a normal local application: users install or open Labcoat, choose a Labcoat repository, and immediately get the same live lineage/timeline/evidence interface without installing Python, uv, Rust, or managing ports.

## Product requirements

1. Preserve all current Labcoat functionality, including live note ingestion, transactional last-valid-state behavior, lineage navigation, timeline ordering, file/code links, search/filtering, and evidence inspection.
2. Preserve `labcoat serve <repository>` as a first-class supported mode.
3. The desktop distribution is self-contained; end users do not install Python or uv.
4. `uv` is the canonical Python development/build environment and lockfile manager.
5. Tauri provides the desktop shell and native OS integration.
6. The Python Labcoat backend is bundled as a target-specific sidecar executable.
7. The first desktop release keeps the existing HTTP/SSE protocol. Tauri launches the backend on loopback and loads its UI; no IPC rewrite is required.
8. macOS is the primary packaging target. The structure must remain suitable for Windows and Linux packaging later.
9. Local/ad-hoc signed macOS builds must work without Apple Developer Program membership. Developer ID signing/notarization is an optional release path, not a development prerequisite.
10. Opening a repository must be possible through a native folder picker. Users must not type a path or invoke a terminal command in desktop mode.
11. The app should remember a small recent-repositories list locally and allow reopening a recent project.
12. The desktop shell must terminate its private backend when the window/application exits.

## Architecture

Labcoat remains one application core with two adapters rather than forking into separate desktop and server implementations.

```text
                          Labcoat notes + Git
                                  |
                                  v
                         Python Labcoat core
                  parser / validation / store /
                    live watcher / HTTP + SSE
                         /                 \
                        /                   \
                       v                     v
              Desktop adapter           Serve adapter
               Tauri/Rust              Python CLI
                   |                        |
          bundled sidecar             uv / installed pkg
                   |                        |
                   +----------+-------------+
                              |
                         same web UI
```

The existing FastAPI application is retained. `labcoat serve` invokes it directly. Desktop mode launches the same server as a child process bound only to `127.0.0.1` on a dynamically selected port and loads the server URL into the Tauri WebView.

The scientific/provenance semantics remain entirely in Python. Rust owns only desktop lifecycle and OS integration.

## Python package changes

### Backend entry point

Add a desktop/backend entry point that accepts:

- repository path;
- loopback host, always `127.0.0.1` for desktop mode;
- port, including `0`/dynamic allocation support;
- existing live-reload timing options when needed;
- a machine-readable startup handshake destination or stdout protocol.

The sidecar must announce the actual bound URL only after FastAPI/Uvicorn is accepting connections. Tauri must never guess that a chosen port became available.

### Server mode

`labcoat serve` remains backwards compatible. Its CLI arguments and default `127.0.0.1:8765` behavior remain supported.

### Build environment

Add:

- `pyproject.toml` support for the desktop build dependencies;
- `uv.lock` as the canonical dependency lock;
- a deterministic sidecar build script invoked through `uv run`;
- a standalone-binary bundler configuration, initially PyInstaller unless verification shows another bundler materially improves the result.

The packaged sidecar contains the Python interpreter and Labcoat dependencies. The end user does not need uv or Python.

## Desktop shell

### Tauri responsibilities

The Tauri shell owns:

- native application/window lifecycle;
- native folder selection;
- recent repository persistence;
- spawning the target-specific Python sidecar;
- discovering/receiving the sidecar's bound loopback URL;
- loading that URL in the application WebView;
- terminating the sidecar on repository switch or app shutdown;
- macOS application metadata and bundle configuration;
- optional OS-native menu commands.

Tauri does not parse Labcoat notes and does not own Labcoat graph state.

### Initial screen

When no repository is open, the app presents a lightweight launcher rather than an empty Labcoat graph:

```text
Labcoat

[ Open Labcoat Repository ]

Recent
  project-a
  project-b
```

Selecting a repository validates that `<repository>/notes/` exists before launching the backend. Full Labcoat validation remains a backend responsibility.

### Repository switching

Opening another repository must:

1. start and validate the replacement backend;
2. leave the current Labcoat session alive until the replacement is ready;
3. switch the WebView only after the replacement reports healthy;
4. terminate the old private backend after the switch succeeds.

If the replacement cannot start or validate, the current session remains available and the user gets a clear error.

## Backend process protocol

The Tauri shell must have an unambiguous readiness protocol. The initial implementation uses newline-delimited JSON written by the sidecar to stdout, for example:

```json
{"event":"ready","url":"http://127.0.0.1:54321","repository":"/path/to/repo"}
```

Fatal startup errors use the same channel:

```json
{"event":"error","message":"notes directory not found"}
```

Routine Uvicorn access logs must go to stderr or be disabled for desktop mode so they cannot corrupt the stdout control stream.

This handshake is a desktop adapter detail and does not alter the public HTTP API.

## Port and security model

Desktop mode binds only to `127.0.0.1` and requests an ephemeral free port from the OS. It must not listen on `0.0.0.0`.

The sidecar is a local child process, not a general-purpose daemon. Tauri tracks its PID/process handle and terminates it when no longer needed.

Server mode retains explicit host/port control for remote workflows.

## Recent repositories

Store only user-selected repository paths and simple recency metadata in Tauri's local application data/preferences storage.

Requirements:

- bounded list, initially 10 entries;
- most recently opened first;
- nonexistent paths are shown as unavailable or removed when selected;
- no Labcoat experiment data is copied into application preferences;
- no telemetry or cloud synchronization.

## Native file and source navigation

Desktop mode can continue using existing `vscode://` and `cursor://` source links. Tauri may later add explicit native opener commands, but this is not required for the first desktop release.

Repository and artifact paths remain rooted and validated by the Python backend exactly as in server mode.

## Live reload behavior

No new desktop-specific watcher is introduced.

The existing `LiveAtlas` watcher remains authoritative:

```text
notes change
  -> Python transactional reparse
  -> last valid AtlasStore replaced only on success
  -> SSE atlas-updated / atlas-error
  -> existing frontend updates in place
```

The desktop WebView consumes the same SSE stream as browser/server mode.

## macOS packaging

### Local/ad-hoc builds

The build system must support producing a usable `.app` and, where Tauri tooling supports it in the build environment, `.dmg` without requiring Apple Developer Program credentials.

Ad-hoc/unnotarized distribution may trigger macOS Gatekeeper. Documentation should explain the minimal Privacy & Security / Open Anyway workflow for collaborators.

### Signed/notarized releases

The release pipeline must support optional environment/CI credentials for:

- Developer ID Application signing;
- notarization submission;
- notarization ticket stapling.

These credentials are absent by default. Their absence must not prevent local builds.

### Architectures

The project must support target-specific sidecars. Initial macOS targets:

- `aarch64-apple-darwin`;
- `x86_64-apple-darwin`.

A universal macOS artifact may be added later if justified. The first implementation should not require a universal binary to ship a functioning Apple Silicon build.

## Windows/Linux portability

The desktop code should avoid macOS-specific application logic except in packaging/signing configuration.

The Python sidecar build, startup protocol, repository picker abstraction, recent-repository model, and WebView loading behavior must be cross-platform.

Windows/Linux release jobs can be added without redesigning the Python service or frontend.

## Developer workflows

### Python/server development

```bash
uv sync
uv run pytest
uv run labcoat serve examples/synthetic-repo
```

### Desktop development

Desktop development should launch the Python backend from the uv environment rather than requiring a full sidecar rebuild on every frontend/Rust edit.

A development command/script coordinates:

1. uv-managed Python environment;
2. Tauri dev shell;
3. Labcoat backend against the synthetic repository or a selected repository.

### Desktop release build

A top-level build script should perform the reproducible sequence:

```text
uv sync --frozen
-> Python tests
-> sidecar build for target
-> Rust/Tauri tests/checks
-> tauri build
-> optional signing/notarization
```

## Testing strategy

### Existing regression suite

All parser/store/API/live-reload/UI contract tests must continue passing unchanged unless a public contract intentionally changes.

### Python desktop-backend tests

Add tests for:

- ephemeral port selection/binding;
- machine-readable ready handshake;
- invalid repository startup error;
- current FastAPI API served by desktop backend;
- shutdown behavior where directly testable;
- static files included in standalone sidecar build configuration.

### Rust/Tauri unit tests

Keep desktop logic in testable Rust modules where possible. Test:

- recent repository ordering and capacity;
- invalid/missing repository handling;
- sidecar handshake parsing;
- process lifecycle state transitions;
- command construction without shell interpolation.

### Integration/smoke tests

On CI/platform runners:

- build the Python sidecar;
- launch sidecar against the synthetic repository;
- wait for ready handshake;
- query `/api/health`;
- verify live note reload still works;
- build Tauri desktop artifact;
- on macOS, verify the `.app` bundle contains the expected target-specific sidecar.

A full GUI automation suite is not required for the first desktop release.

## Error handling

Desktop errors are surfaced at the shell boundary rather than leaving a blank WebView.

Required states:

- repository missing `notes/`;
- repository Labcoat validation failure;
- sidecar failed to spawn;
- sidecar exited before ready;
- sidecar ready timeout;
- backend dies while app is open;
- recent repository no longer exists.

The launcher or an application-level error screen must preserve enough information for recovery: choose another repository, retry, or reveal a concise technical detail.

Live note parse errors after startup remain handled by the existing Labcoat last-valid-state UI and are not treated as desktop process failures.

## Repository layout

The target layout is:

```text
labcoat/
├── pyproject.toml
├── uv.lock
├── src/labcoat_atlas/
│   ├── app.py
│   ├── cli.py
│   ├── desktop_backend.py
│   ├── live.py
│   ├── parser.py
│   ├── store.py
│   └── static/
├── desktop/
│   ├── package.json                # only if required by Tauri CLI tooling
│   ├── src-tauri/
│   │   ├── Cargo.toml
│   │   ├── tauri.conf.json
│   │   ├── capabilities/
│   │   ├── icons/
│   │   └── src/
│   │       ├── main.rs
│   │       ├── backend.rs
│   │       └── recent.rs
│   └── launcher/
│       ├── index.html
│       ├── styles.css
│       └── app.js
├── scripts/
│   ├── build-sidecar.py
│   ├── build-desktop.sh
│   └── run-desktop-dev.sh
├── tests/
└── .github/workflows/
    └── desktop-build.yml
```

If Tauri can be configured without a Node package manifest for the chosen CLI invocation, omit `desktop/package.json`. Do not introduce Node as an application runtime dependency.

## Non-goals for this milestone

- rewriting Labcoat core in Rust;
- replacing HTTP/SSE with Tauri IPC;
- Mac App Store distribution;
- automatic application updates;
- cloud synchronization;
- telemetry;
- arbitrary background daemon operation;
- universal macOS binary as a prerequisite;
- full Windows/Linux release publishing in the first milestone.

## Success criteria

The desktop milestone is complete when:

1. `labcoat serve` still behaves as before.
2. A macOS build can produce a self-contained Labcoat `.app` with a bundled Python backend and no runtime Python/uv dependency.
3. The app opens with a native repository-selection experience and can open the synthetic Labcoat repository.
4. The embedded Labcoat UI has the same functionality as browser mode.
5. Live note edits appear without restarting the desktop app.
6. Switching repositories does not require relaunching the application.
7. Closing the app terminates its private backend.
8. Ad-hoc builds do not require Apple credentials.
9. Optional signing/notarization can be enabled later through release credentials without changing application architecture.
10. The build structure can target Windows/Linux later without rewriting Labcoat core.
