# Labcoat Desktop Application Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a self-contained Tauri desktop distribution of Labcoat, macOS-first, while preserving the existing `labcoat serve` workflow for headless/remote use.

**Architecture:** Keep the Python Labcoat core and FastAPI/SSE UI authoritative. Add a Python desktop-sidecar entry point with a newline-delimited JSON readiness protocol and ephemeral loopback binding. Add a Tauri 2 shell that owns native folder selection, recent repositories, sidecar lifecycle, safe repository switching, and navigation of the main WebView to the sidecar URL.

**Tech Stack:** Python 3.11+, FastAPI/Uvicorn, PyInstaller, uv, Rust, Tauri 2.11.x, tauri-plugin-shell, tauri-plugin-dialog, tauri-plugin-store, vanilla HTML/CSS/JS launcher, GitHub Actions macOS runners.

## Global Constraints

- End users of the desktop app must not need Python, uv, Rust, Node, or a terminal.
- `labcoat serve <repository>` remains backwards compatible.
- Desktop backend binds only to `127.0.0.1` and uses an OS-selected ephemeral port.
- Sidecar readiness is newline-delimited JSON on stdout; routine logs go to stderr.
- Existing HTTP/SSE frontend and `LiveAtlas` watcher are reused unchanged.
- The desktop app must keep the current repository alive until a replacement backend is ready.
- Ad-hoc signing is the default macOS build path; Developer ID/notarization is optional.
- No Node runtime dependency is introduced; invoke Tauri through the Rust CLI (`cargo tauri`).
- No IPC rewrite, updater, telemetry, cloud sync, Mac App Store, or universal binary requirement in this milestone.

---

### Task 1: Python desktop backend contract

**Files:**
- Create: `src/labcoat_atlas/desktop_backend.py`
- Create: `tests/test_desktop_backend.py`

**Interfaces:**
- Produces: `run_desktop_backend(repository, host="127.0.0.1", port=0, ...) -> int`
- Produces stdout events of shape `{"event":"ready","url":"http://127.0.0.1:<port>","repository":"..."}` or `{"event":"error","message":"..."}`.

- [ ] Write failing tests for invalid repository, ephemeral-port readiness handshake, and health endpoint availability.
- [ ] Run `pytest tests/test_desktop_backend.py -q` and verify failure is due to missing module/behavior.
- [ ] Implement a socket-bound Uvicorn server so port `0` resolves atomically without guessing a free port.
- [ ] Route Uvicorn/logging output to stderr and reserve stdout for JSON control events.
- [ ] Run the focused tests and full Python test suite.

### Task 2: Python packaging and uv lock

**Files:**
- Modify: `pyproject.toml`
- Create: `labcoat.spec`
- Create: `scripts/build-sidecar.py`
- Create: `tests/test_sidecar_build.py`
- Create/update: `uv.lock`

**Interfaces:**
- Produces: standalone binary `desktop/src-tauri/binaries/labcoat-backend-$TARGET_TRIPLE[.exe]`.

- [ ] Write failing structural tests for package-data collection, target-triple naming, and build command construction.
- [ ] Add a `desktop-build` dependency group containing PyInstaller.
- [ ] Add PyInstaller spec collecting `labcoat_atlas/static` and the desktop backend entry point.
- [ ] Implement target-triple detection with `rustc --print host-tuple` when no explicit `--target` is provided.
- [ ] Generate/check `uv.lock` and smoke-test `uv run --locked pytest`.

### Task 3: Tauri pure logic

**Files:**
- Create: `desktop/src-tauri/Cargo.toml`
- Create: `desktop/src-tauri/build.rs`
- Create: `desktop/src-tauri/src/recent.rs`
- Create: `desktop/src-tauri/src/backend.rs`

**Interfaces:**
- `BackendEvent::{Ready { url, repository }, Error { message }}` parsed from one JSON line.
- `RecentRepository { path, name, last_opened_unix_ms }`.
- `normalize_recents(entries, capacity)` preserves MRU order and uniqueness.

- [ ] Write Rust unit tests for handshake parsing and MRU ordering/capacity.
- [ ] Implement pure Rust logic and command construction without shell interpolation.

### Task 4: Tauri application lifecycle and repository switching

**Files:**
- Create: `desktop/src-tauri/src/lib.rs`
- Create: `desktop/src-tauri/src/main.rs`
- Create: `desktop/src-tauri/tauri.conf.json`
- Create: `desktop/src-tauri/capabilities/default.json`

**Interfaces:**
- Commands: `desktop_state`, `choose_repository`, `open_repository`, `show_launcher`.
- Backend manager owns one active child and may stage one replacement during switching.

- [ ] Add Tauri/plugin dependencies pinned to current compatible releases.
- [ ] Implement native folder selection with `tauri-plugin-dialog`.
- [ ] Validate `<repository>/notes` before spawning.
- [ ] Spawn bundled sidecar via `tauri-plugin-shell`, parse stdout handshake, and enforce readiness timeout.
- [ ] Navigate the existing main WebView only after replacement readiness.
- [ ] Terminate old child after successful handoff and active child on exit.
- [ ] Persist at most 10 recent repositories via `tauri-plugin-store`.

### Task 5: Desktop launcher UI

**Files:**
- Create: `desktop/launcher/index.html`
- Create: `desktop/launcher/styles.css`
- Create: `desktop/launcher/app.js`
- Create: `tests/test_desktop_launcher.py`

**Interfaces:**
- Uses `window.__TAURI__.core.invoke`; no Node runtime.

- [ ] Write failing launcher contract test.
- [ ] Implement Open Repository, recents, unavailable paths, busy state, and concise errors.
- [ ] Keep launcher minimal; successful backend launch navigates to the existing Labcoat UI.

### Task 6: Development/release scripts and docs

**Files:**
- Create: `scripts/run-desktop-dev.sh`
- Create: `scripts/build-desktop.sh`
- Modify: `README.md`

- [ ] Add dev backend override so Tauri can run `uv run python -m labcoat_atlas.desktop_backend` without sidecar rebuild.
- [ ] Implement tool-checked dev and release scripts.
- [ ] Document desktop use, ad-hoc macOS Gatekeeper workflow, and unchanged `serve` mode.

### Task 7: macOS CI

**Files:**
- Create: `.github/workflows/desktop-build.yml`

- [ ] Build target-specific Python sidecar on macOS.
- [ ] Run Python/Rust tests and Tauri checks.
- [ ] Build `.app` and `.dmg` using ad-hoc signing by default.
- [ ] Verify bundle contains sidecar and upload artifacts.
- [ ] Leave optional Apple signing/notarization credentials non-required.

### Task 8: Final verification and package

- [ ] Run full Python suite and JS syntax checks.
- [ ] Parse JSON/TOML configuration.
- [ ] Launch desktop backend against synthetic repo, read ready handshake, query `/api/health`.
- [ ] Verify ordinary `labcoat serve` still starts.
- [ ] Run Cargo tests/checks if Rust exists on the host; otherwise rely on included macOS CI for compile validation and state the limitation.
- [ ] Package complete repository into one zip.
