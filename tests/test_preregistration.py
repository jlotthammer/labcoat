"""Pre-registration is derived from git, and is a mark rather than a gate.

The property these tests protect: the answer comes from commit ordering and
nothing else. A field in frontmatter saying "yes I did" would be worth exactly
as much as the honesty of whoever wrote it, which is nothing at all for the one
property the record exists to make independently checkable.
"""

import subprocess
from pathlib import Path

from labcoat.preregistration import derive
from labcoat.store import LabcoatStore

NOTE = """---
schema_version: 1
id: x-1
date: '2026-08-25'
state: {state}
class: CONFIRMATORY
domain: d
direction: d
headline: h
outcome: SUPPORTED
decision: NONE
repository:
  branch: main
---

## Hypothesis

h
"""


def repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=path, check=True)
    return path


def commit(path: Path, message: str) -> None:
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-qm", message], cwd=path, check=True)


def note_of(root: Path) -> Path:
    target = root / "notes" / "2026-08-25" / "x.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def ask(root: Path) -> bool | None:
    return derive(root / "notes", {"x-1": note_of(root)})["x-1"]


def test_active_then_complete_is_preregistered(tmp_path: Path):
    root = repo(tmp_path)
    note = note_of(root)
    note.write_text(NOTE.format(state="ACTIVE"))
    commit(root, "Pre-register x-1")
    note.write_text(NOTE.format(state="COMPLETE"))
    commit(root, "Complete x-1")

    assert ask(root) is True


def test_a_single_commit_is_not(tmp_path: Path):
    root = repo(tmp_path)
    note_of(root).write_text(NOTE.format(state="COMPLETE"))
    commit(root, "landed together")

    assert ask(root) is False


def test_a_first_commit_that_is_not_active_is_not(tmp_path: Path):
    """Two commits alone prove nothing: the note may have been created COMPLETE
    and then merely edited."""
    root = repo(tmp_path)
    note = note_of(root)
    note.write_text(NOTE.format(state="COMPLETE"))
    commit(root, "landed complete")
    note.write_text(NOTE.format(state="COMPLETE") + "\nlater edit\n")
    commit(root, "typo")

    assert ask(root) is False


def test_uncommitted_is_not(tmp_path: Path):
    root = repo(tmp_path)
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "init"], cwd=root, check=True)
    note_of(root).write_text(NOTE.format(state="COMPLETE"))

    assert ask(root) is False


def test_a_repository_with_no_commits_is_unknowable(tmp_path: Path):
    """A first experiment in a fresh repository cannot answer a question about
    its own past, and 'unknowable' is not the same claim as 'no'."""
    root = repo(tmp_path)
    note_of(root).write_text(NOTE.format(state="COMPLETE"))

    assert ask(root) is None


def test_no_git_at_all_is_unknowable(tmp_path: Path):
    note_of(tmp_path).write_text(NOTE.format(state="COMPLETE"))

    assert ask(tmp_path) is None


def test_the_answer_comes_from_the_repository_that_tracks_the_notes(tmp_path: Path):
    """The split layout: notes symlinked at their own repository so experiment
    history stays out of a published package. The production repository ignores
    the path and would answer for nothing."""
    prod = repo(tmp_path / "prod")
    experiments = repo(tmp_path / "experiments")
    (prod / ".gitignore").write_text("notes\n")
    commit(prod, "code")

    note = note_of(experiments)
    note.write_text(NOTE.format(state="ACTIVE"))
    commit(experiments, "Pre-register x-1")
    note.write_text(NOTE.format(state="COMPLETE"))
    commit(experiments, "Complete x-1")

    (prod / "notes").symlink_to(experiments / "notes")

    assert derive(prod / "notes", {"x-1": prod / "notes" / "2026-08-25" / "x.md"})["x-1"] is True


def test_the_store_exposes_it_keyed_by_experiment_id(tmp_path: Path):
    root = repo(tmp_path)
    note = note_of(root)
    note.write_text(NOTE.format(state="ACTIVE"))
    commit(root, "Pre-register x-1")
    note.write_text(NOTE.format(state="COMPLETE"))
    commit(root, "Complete x-1")

    store = LabcoatStore.load(root)
    assert store.preregistration == {"x-1": True}
    assert store.export().preregistration == {"x-1": True}
    # The UI bootstrap must not pay for a git walk.
    assert store.export(include_derived=False).preregistration == {}
