# Changelog

What changed in each release. For why a change was made, read the commit that
made it: `git log -S<symbol>` or `git blame` reaches the reasoning directly.

Versions are in lockstep across the plugin, the Python package and the desktop
app, because they share code and release together. A version can therefore appear
here with no change to one of the three.

## 0.9.2 — 2026-11-02

- Make Labcoat opt-in: its annotation hooks activate with the skill instead of
  affecting unrelated sessions.
- Shorten the core experiment protocol and note template while keeping the
  required provenance, evidence and decision fields.
- Add `note.py` for preregistration and completion, plus bounded brief, JSON,
  code-reference and lineage searches.

## 0.9.1 — 2026-08-26

- SKILL.md gains `Conflicting results are a finding`. It tells an agent to look
  for prior results that the current hypothesis would contradict, to identify
  whether the conflict is in the observations or in the interpretations, and to
  record the outcome with a `challenges` or `resolves` link.

## 0.9.0 — 2026-08-26

Breaking.

- `labcoat validate` now returns 1 for invalid notes. It returned 2, which means
  "could not check". Exit 2 is now reserved for a directory with no notes. A
  script that keys on the exit code needs review.
- `GET /api/source-link` is removed. Use `POST /api/open-in-editor`.
- `run_desktop_backend()` and the single-repository backend mode are removed. The
  backend serves repositories through its control protocol.
- `/api/health` no longer returns `warnings` or `warnings_deferred`. Use
  `GET /api/warnings`.
- `LabcoatStore.export(include_warnings=...)` is now `include_derived=...`.
- The Live Reload setting now takes effect. It previously changed nothing.
- Fixed: three routes checked the repository path boundary separately, and only
  two rejected external URIs. One function now owns the check.
- Fixed: a malformed annotation line reported the wrong line number.

## 0.8.9 — 2026-08-26

- Fixed: the pre-registration mark did not appear until a note changed on disk.
  It now loads when the app opens.

## 0.8.8 — 2026-08-25

- Pre-registration is reported and displayed, and no longer blocks. It cannot be
  repaired after the fact, so a gate on it could not be cleared.
- The app shows "pre-registered" or "not pre-registered" on a CONFIRMATORY or
  REPRODUCTION note. The value comes from git history, not from frontmatter.
- The Stop hook now blocks once and then permits the turn to end.

## 0.8.7 — 2026-08-25

- `validate.py` follows a symlinked `notes/` to the repository that tracks it.
  Notes kept in a separate repository were previously not checked at all.
- SKILL.md documents that layout.

## 0.8.6 — 2026-08-22

- SKILL.md: a performance decision rule gates on the cost of the change, not on
  an invented speedup threshold. A reported speedup must carry its uncertainty.

## 0.8.5 — 2026-08-21

- The installer pins the CLI to the plugin release tag.
- Corrected upgrade advice. `uv tool upgrade` does nothing for a tool installed
  from a git URL. Use `uv tool install --force`.

## 0.8.4 — 2026-08-21

- `labcoat --version` is added.
- A note that uses the old `status:` field now reports the rename to `outcome:`.
- The installer detects a version difference between the CLI and the plugin.

## 0.8.3 — 2026-08-21

- The Stop hook reads annotations through its vendored module. A plugin install
  no longer needs the `labcoat` CLI.

## 0.8.2 — 2026-08-20

- The plugin declares its own hooks, so an install brings the annotation
  injection and the Stop-time validation. No edit to `settings.json` is needed.

## 0.8.1 — 2026-08-20

Breaking.

- The note field `status:` is renamed to `outcome:`. `state:` keeps the
  lifecycle. `schema_version` stays 1.
- Vendored `find.py` and `validate.py` ship with the skill, so they run without
  the application installed.
- Human-in-the-loop annotations: a person can leave guidance on an experiment,
  and the agent must answer it before the turn ends.
- Artifacts render inline. CSV renders as a table, JSON is pretty-printed, images
  render inline, and a directory renders as a listing.
- Note markdown supports tables, nested lists and links.
- Desktop app: application, Edit, Settings and Window menus, recents management,
  and a fix for a panic at startup.

## 0.8.0 — 2026-08-17

- First release. Local-first experiment provenance: a CLI, a desktop app, and an
  agent skill for hypothesis-driven experiment tracking.
