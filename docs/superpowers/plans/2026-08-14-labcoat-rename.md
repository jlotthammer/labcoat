# Labcoat Package Rename Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Remove the legacy `atlas` terminology from the source package and its runnable references by renaming the package to `labcoat` and its public identifiers to `Labcoat` names.

**Architecture:** Rename `src/labcoat_atlas` to `src/labcoat`, update imports and packaging/launcher paths, and rename event names and Python/JavaScript identifiers without changing behavior or payload shapes.

**Tech Stack:** Python 3.11, FastAPI, Pydantic, pytest, JavaScript, PyInstaller, Tauri.

## Global Constraints

- No compatibility aliases or legacy `atlas` references remain in `src`.
- Preserve API routes, serialized field names, validation behavior, and UI behavior except for internal/event terminology.
- Verify with a source-tree search, Python tests, JavaScript syntax check, and packaging contract tests.

### Task 1: Update contract references and tests

**Files:**
- Modify: `pyproject.toml`, `labcoat.spec`, `README.md`, `scripts/sync-brand-assets.py`, `desktop/src-tauri/src/backend.rs`
- Modify: affected files under `tests/`

- [x] Replace package paths and public names in tests and runnable configuration so they target `labcoat` and `Labcoat` names.
- [x] Run the focused tests and confirm they fail because the renamed package and identifiers do not yet exist.

### Task 2: Rename the source package and identifiers

**Files:**
- Rename: `src/labcoat_atlas/` to `src/labcoat/`
- Modify: all Python and static JavaScript files under the renamed package

- [x] Rename `AtlasStore`, `AtlasValidationError`, `AtlasGraph`, `AtlasExport`, `AtlasEvent`, `LiveAtlas`, and related function names/messages/events to `Labcoat` equivalents.
- [x] Update all internal imports and remove every case-insensitive `atlas` match from `src`.

### Task 3: Verify the complete rename

- [x] Run `rg -n -i 'atlas' src` and confirm no matches.
- [x] Run the full pytest suite and JavaScript syntax check.
- [x] Inspect changed paths and contract checks for accidental behavior changes.
