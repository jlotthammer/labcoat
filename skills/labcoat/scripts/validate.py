#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Validate Labcoat notes without needing the app installed.

    uv run scripts/validate.py                 # whole repository
    uv run scripts/validate.py --note <path>   # one note
    uv run scripts/validate.py --active-only   # notes modified in the working tree

Exit-code contract, so a caller can distinguish "invalid" from "could not check":

    0  checked, valid
    1  checked, invalid   -> block
    2  could not check    -> warn, do not block

This checks structure: field vocabularies, parent ids resolve, artifact paths
exist, a decision implies a code snapshot, and pre-registration ordering in git.
It cannot check the Execution or Integrity gates, which are claims about what
actually ran.
"""

from __future__ import annotations

import argparse
import difflib
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _notes  # noqa: E402


def check_note(note: _notes.Note, corpus: _notes.Corpus, root: Path) -> list[str]:
    problems: list[str] = []
    fm = note.frontmatter

    def bad(field: str, value, allowed) -> None:
        if value is not None and str(value) not in allowed:
            problems.append(f"{field}: {value!r} is not one of {', '.join(allowed)}")

    for required in ("schema_version", "id", "date", "state", "class", "direction", "headline"):
        if required not in fm:
            problems.append(f"missing required field: {required}")

    bad("state", fm.get("state"), _notes.STATES)
    bad("class", fm.get("class"), _notes.CLASSES)
    bad("outcome", fm.get("outcome"), _notes.OUTCOMES)
    bad("decision", fm.get("decision"), _notes.DECISIONS)

    for link in fm.get("parents") or []:
        if not isinstance(link, dict):
            problems.append("parents entries must be mappings")
            continue
        bad("parents.relation", link.get("relation"), _notes.RELATIONS)
        target = str(link.get("id", ""))
        if target and target not in corpus.by_id:
            problems.append(f"parent {target} does not resolve to a known experiment")

    for ref in fm.get("code_refs") or []:
        if isinstance(ref, dict):
            bad("code_refs.role", ref.get("role"), _notes.ROLES)

    for artifact in fm.get("artifacts") or []:
        if not isinstance(artifact, dict):
            continue
        path = str(artifact.get("path", ""))
        if _notes.is_uri(path):
            # External evidence cannot be existence-checked, so it must carry its
            # own immutable identity instead.
            if not artifact.get("digest"):
                problems.append(f"external artifact {path} has no digest")
        elif path and not (root / path).exists():
            problems.append(f"missing artifact {path}")

    state = str(fm.get("state", ""))
    if state in {"COMPLETE", "ABANDONED"}:
        if not fm.get("outcome"):
            problems.append(f"{state} note requires outcome")
        if not fm.get("decision"):
            problems.append(f"{state} note requires decision")
        decision = str(fm.get("decision") or "")
        if decision and decision != "NONE" and not fm.get("code_snapshot"):
            problems.append(f"decision {decision} requires code_snapshot")
        if not fm.get("code_snapshot") and fm.get("code_refs"):
            kinds = {
                str(a.get("kind"))
                for a in (fm.get("artifacts") or [])
                if isinstance(a, dict)
            }
            executed = sorted(kinds & _notes.EXECUTED_EVIDENCE_KINDS)
            if executed:
                problems.append(
                    "code_snapshot is required when the note names code_refs and holds "
                    f"executed evidence ({', '.join(executed)})"
                )
    return problems


def notes_git_root(root: Path) -> tuple[Path, str]:
    """The repository that actually tracks the notes, and how it was found.

    A production repository commonly keeps experiment history out of the
    published package by symlinking `notes/` at a separate repository and
    ignoring the name locally. Ordering and ownership must then be asked of that
    repository: asking the production one returns nothing, which is
    indistinguishable from "no history to check" and would pass vacuously.
    """
    notes = root / "notes"
    if not notes.exists():
        return root, "same"
    resolved = notes.resolve()
    try:
        resolved.relative_to(root.resolve())
        inside = True
    except ValueError:
        inside = False
    if inside:
        return root, "same"
    try:
        found = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=resolved,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return root, "same"
    if found.returncode != 0 or not found.stdout.strip():
        # Symlinked somewhere that is not a repository at all: the ordering proof
        # cannot exist, and saying so beats passing silently.
        return root, "unversioned"
    return Path(found.stdout.strip()), "linked"


def has_commits(root: Path) -> bool:
    try:
        found = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=20
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return found.returncode == 0


def check_preregistration(note: _notes.Note, root: Path) -> list[str]:
    """Was the note committed ACTIVE before it was completed?

    Advisory, never a failure. By the time this can be evaluated the answer is
    already fixed -- nothing can retroactively commit a hypothesis ahead of a
    result it already has -- so failing here would block on a fact no one can
    act on, and the only way out would be rewriting history to manufacture the
    very evidence the check exists to provide. It is reported and displayed on
    the note instead, permanently.

    The anchor is the note's own commit pair, not an artifacts directory: the
    schema supports external-only evidence, so an artifacts commit may never
    exist. Absent history is a warning, not a failure -- a first experiment in a
    fresh repository cannot satisfy a rule about its own past.
    """
    if str(note.frontmatter.get("state", "")) not in {"COMPLETE", "ABANDONED"}:
        return []
    if str(note.frontmatter.get("class", "")) not in _notes.PREREGISTERED_CLASSES:
        return []

    git_root, layout = notes_git_root(root)
    if layout == "unversioned":
        return [
            "pre-registration cannot be checked: notes/ points outside this repository "
            "at something that is not a git repository, so no ordering evidence exists"
        ]
    # Paths are relative to whichever repository tracks the notes.
    relative = str(note.path.resolve().relative_to(git_root.resolve()))

    try:
        revisions = subprocess.run(
            ["git", "log", "--format=%H", "--reverse", "--", relative],
            cwd=git_root,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if revisions.returncode != 0:
        return []  # not a git repository at all
    if not revisions.stdout.strip():
        if not has_commits(git_root):
            return []  # a repository with no commits yet cannot evidence anything
        return [
            f"pre-registration unproven: {relative} has no commit history in "
            f"{git_root}, so it was never committed ACTIVE before completion"
        ]
    commits = revisions.stdout.split()
    if len(commits) < 2:
        return [
            "pre-registration unproven: the note has a single commit, so its "
            "hypothesis and its result landed together (squash-merge also does this)"
        ]
    first = subprocess.run(
        ["git", "show", f"{commits[0]}:{relative}"],
        cwd=git_root,
        capture_output=True,
        text=True,
    )
    if first.returncode == 0 and "state: ACTIVE" not in first.stdout:
        return ["pre-registration unproven: the note's first commit is not state: ACTIVE"]
    return []


def suspect_directions(corpus: _notes.Corpus) -> list[str]:
    """Warn when a lone direction closely resembles an established one.

    `direction` is free text with a "reuse an existing one" convention that
    nothing enforces, so a typo silently creates a one-note cluster that
    `find.py --direction` will never return. Reported as a warning, not a
    failure: a genuinely new line of inquiry also starts with one note.
    """
    counts: dict[str, int] = {}
    for note in corpus.notes:
        counts[note.direction] = counts.get(note.direction, 0) + 1
    established = [d for d, n in counts.items() if n > 1]
    warnings = []
    for direction, count in sorted(counts.items()):
        if count != 1 or not direction:
            continue
        close = difflib.get_close_matches(direction, established, n=1, cutoff=0.85)
        if close:
            warnings.append(
                f"direction {direction!r} has one experiment and closely resembles "
                f"{close[0]!r} ({counts[close[0]]} experiments) - typo, or a genuinely new direction?"
            )
    return warnings


def modified_notes(root: Path) -> set[str] | None:
    """Notes changed in the working tree. Ownership follows worktree isolation."""
    try:
        git_root, _ = notes_git_root(root)
        status = subprocess.run(
            # --untracked-files=all matters: plain porcelain collapses an
            # untracked directory to "?? notes/", so a brand-new note would be
            # invisible here and silently skip validation.
            ["git", "status", "--porcelain", "--untracked-files=all", "--", "notes"],
            cwd=git_root,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if status.returncode != 0:
        return None
    paths = set()
    for line in status.stdout.splitlines():
        candidate = line[3:].strip().strip('"')
        # Renames render as "old -> new"; the current path is what we validate.
        if " -> " in candidate:
            candidate = candidate.split(" -> ")[-1].strip().strip('"')
        if candidate.endswith(".md"):
            paths.add(candidate)
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Labcoat notes.")
    parser.add_argument("repository", nargs="?", default=".")
    parser.add_argument("--note", help="Validate a single note path")
    parser.add_argument(
        "--active-only",
        action="store_true",
        help="Only notes modified in the working tree (the ones this worker owns)",
    )
    parser.add_argument(
        "--skip-preregistration",
        action="store_true",
        help="Suppress the pre-registration advisory (it never affects the exit code)",
    )
    args = parser.parse_args(argv)

    root = Path(args.repository).resolve()
    try:
        corpus = _notes.load(root)
    except _notes.Unavailable as exc:
        return _notes.fail_unavailable(str(exc))

    # An unreadable note is a failure, not an omission: it may be the note that
    # would have failed validation.
    problems: list[str] = [f"{rel}: {reason}" for rel, reason in corpus.unreadable]

    targets = corpus.notes
    if args.note:
        wanted = Path(args.note).resolve()
        targets = [n for n in corpus.notes if n.path == wanted]
        if not targets:
            return _notes.fail_unavailable(f"{args.note} is not a note under notes/")
    elif args.active_only:
        owned = modified_notes(root)
        if owned is None:
            return _notes.fail_unavailable("git is unavailable, so ownership cannot be determined")
        targets = [n for n in corpus.notes if n.relative in owned]

    advisories: list[str] = []
    for note in targets:
        problems += [f"{note.relative}: {p}" for p in check_note(note, corpus, root)]
        if not args.skip_preregistration:
            advisories += [
                f"{note.relative}: {a}" for a in check_preregistration(note, root)
            ]

    # Warnings never change the exit code: the contract reserves 1 for invalid.
    for warning in advisories + suspect_directions(corpus):
        print(f"warning: {warning}")

    if problems:
        print(f"{len(problems)} problem(s) found:")
        for problem in problems:
            print(f"  {problem}")
        return _notes.EXIT_INVALID

    print(f"Validated {len(targets)} note(s).")
    return _notes.EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
