"""Whether a note's hypothesis provably predates its result.

Derived from git history, never read from frontmatter. A self-declared flag is
worth exactly as much as the honesty of whoever wrote it, and this is the one
property the record exists to make independently checkable -- so it is the one
property that must not be self-declared.

This is reported, not enforced. By the time it can be evaluated the answer is
already fixed: nothing can retroactively commit a hypothesis ahead of a result
it already has. A gate here would block on a fact no one can act on, so the
finding belongs on the note as a permanent mark instead.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

_TIMEOUT = 20


def _git(cwd: Path, *args: str) -> str | None:
    """Stdout of a git command, or None if it could not run or failed."""
    try:
        done = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=_TIMEOUT
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def derive(notes_dir: Path, notes: dict[str, Path]) -> dict[str, bool | None]:
    """Map experiment id to whether it was committed ACTIVE before completion.

    `None` means unknowable rather than either answer: no git, or a repository
    too new to have recorded anything. Silence and "no" are different claims.

    Asking git from inside `notes/` rather than from the repository root is what
    makes the split layout work: when notes are symlinked at a separate
    repository, that is the repository holding the ordering evidence, and the
    production one -- which ignores the path -- would answer for nothing.
    """
    notes_dir = notes_dir.resolve()
    top = _git(notes_dir, "rev-parse", "--show-toplevel")
    if top is None:
        return dict.fromkeys(notes)
    root = Path(top.strip())

    # One walk of the history for every note, rather than one call per note.
    # NUL prefixes the hash because a filename cannot contain one.
    log = _git(notes_dir, "log", "--reverse", "--format=%x00%H", "--name-only", "--", ".")
    if log is None:
        return dict.fromkeys(notes)

    history: dict[str, list[str]] = {}
    commit = ""
    for line in log.splitlines():
        if line.startswith("\0"):
            commit = line[1:]
        elif line.strip():
            history.setdefault(line, []).append(commit)

    any_commits = _git(notes_dir, "rev-parse", "HEAD") is not None

    status: dict[str, bool | None] = {}
    for key, path in notes.items():
        try:
            relative = str(path.resolve().relative_to(root))
        except ValueError:
            status[key] = None  # outside the repository that tracks the notes
            continue

        commits = history.get(relative, [])
        if not commits:
            status[key] = False if any_commits else None
            continue
        if len(commits) < 2:
            # Hypothesis and result landed together. Squash-merge does this too,
            # which is why the count alone is not evidence of bad faith.
            status[key] = False
            continue

        first = _git(notes_dir, "show", f"{commits[0]}:{relative}")
        status[key] = first is not None and "state: ACTIVE" in first
    return status
