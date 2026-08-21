#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Search prior experiments. Run this instead of deciding how hard to grep.

    uv run scripts/find.py --direction kernel-fusion
    uv run scripts/find.py --outcome REJECTED
    uv run scripts/find.py --text "neighbor search"
    uv run scripts/find.py --children-of 2026-08-13-002

Filters combine with AND. Every result derives from the notes on disk at the
moment you run it, so there is no index to regenerate and nothing to go stale
mid-batch -- which matters because workers must not touch the shared index.

Vendored with the skill on purpose: a worker cannot be assumed to have the
`labcoat` app installed, so the mandated search must not depend on it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _notes  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search Labcoat experiment notes.")
    parser.add_argument("repository", nargs="?", default=".")
    parser.add_argument("--direction")
    parser.add_argument("--outcome", choices=_notes.OUTCOMES)
    parser.add_argument("--state", choices=_notes.STATES)
    parser.add_argument("--class", dest="experiment_class", choices=_notes.CLASSES)
    parser.add_argument("--text", help="Substring over id, headline, direction, tags, code refs and body")
    parser.add_argument("--children-of", metavar="ID", help="Experiments naming ID as a parent")
    parser.add_argument("--ids-only", action="store_true", help="Print ids alone, for scripting")
    parser.add_argument(
        "--list-directions",
        action="store_true",
        help="List existing directions with counts, so a new note can reuse one",
    )
    args = parser.parse_args(argv)

    try:
        corpus = _notes.load(args.repository)
    except _notes.Unavailable as exc:
        return _notes.fail_unavailable(str(exc))

    if args.list_directions:
        # `direction` is free text with a reuse convention, so the only way to
        # reuse reliably is to see what already exists.
        counts: dict[str, int] = {}
        for note in corpus.notes:
            counts[note.direction] = counts.get(note.direction, 0) + 1
        for direction, count in sorted(counts.items()):
            print(f"{count:4}  {direction}")
        print(f"\n{len(counts)} direction(s) across {len(corpus.notes)} experiments.")
        return _notes.EXIT_OK

    hits = corpus.notes
    if args.children_of:
        hits = corpus.children_of(args.children_of)
    if args.direction:
        hits = [n for n in hits if n.direction == args.direction]
    if args.outcome:
        hits = [n for n in hits if n.outcome == args.outcome]
    if args.state:
        hits = [n for n in hits if n.state == args.state]
    if args.experiment_class:
        hits = [n for n in hits if str(n.frontmatter.get("class", "")) == args.experiment_class]
    if args.text:
        needle = args.text.lower()
        hits = [n for n in hits if needle in n.searchable()]

    hits = sorted(hits, key=lambda n: (str(n.frontmatter.get("date", "")), n.id))

    if args.ids_only:
        for note in hits:
            print(note.id)
    else:
        for note in hits:
            state = note.outcome or note.state
            print(f"{note.id}  {state:<13} {note.direction:<28} {note.headline}")
            print(f"    {note.relative}")
        print(f"\n{len(hits)} of {len(corpus.notes)} experiments matched.")

    # Unreadable notes are reported even on a successful search: a note the
    # search could not read is a note the search cannot rule out.
    if corpus.unreadable:
        print("\nNotes that could not be read (excluded from this search):", file=sys.stderr)
        for relative, reason in corpus.unreadable:
            print(f"  {relative}: {reason}", file=sys.stderr)

    return _notes.EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
