#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Search experiments without opening their complete notes.

Examples:
  uv run find.py --text 'launch overhead' --brief --limit 8
  uv run find.py --code-ref 'src/kernels/*' --brief --limit 6
  uv run find.py --lineage 2026-08-13-a7f2c9d1 --depth 2 --brief
  uv run find.py --direction attention --summary
  uv run find.py --text fusion --json --limit 5
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _notes  # noqa: E402


def _short(s: str, length: int = 200) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= length else s[:length - 1].rstrip() + "…"


def _section(note, name: str) -> str:
    s = note.sections.get(name, "")
    if name == "Interpretation":
        m = re.search(r"^### Plain-language summary\s*\n(.*?)(?=^### |\Z)", s, re.M | re.S)
        if m:
            s = m.group(1)
    return _short(s)


def _record(note) -> dict:
    fm = note.frontmatter
    return {
        "id": note.id, "state": note.state, "outcome": note.outcome or None,
        "decision": note.decision or None, "direction": note.direction,
        "headline": note.headline, "path": note.relative,
        "parents": note.parent_ids,
        "hypothesis": _section(note, "Hypothesis"),
        "interpretation": _section(note, "Interpretation"),
        "metrics": (fm.get("summary_metrics") or [])[:5],
        "artifacts": [a.get("path") for a in fm.get("artifacts") or [] if isinstance(a, dict)],
    }


def _brief(note) -> str:
    r = _record(note)
    status = r["outcome"] or r["state"]
    decision = "/" + r["decision"] if r["decision"] else ""
    lines = [f"{r['id']} [{status}{decision}] {r['direction']}: {_short(r['headline'], 100)}"]
    for key, label in (("hypothesis", "hypothesis"), ("interpretation", "finding")):
        if r[key]:
            lines.append(f"  {label}: {r[key]}")
    if r["metrics"]:
        metrics = [f"{m.get('name', '?')}={m.get('result', '?')} {m.get('unit', '')}".strip()
                   for m in r["metrics"] if isinstance(m, dict)]
        if metrics:
            lines.append("  metrics: " + "; ".join(metrics))
    if r["artifacts"]:
        paths = r["artifacts"]
        lines.append("  evidence: " + ", ".join(paths[:3]) +
                     (f" (+{len(paths) - 3} more)" if len(paths) > 3 else ""))
    return "\n".join(lines)


def _lineage(corpus, experiment_id: str, depth: int) -> set[str]:
    if experiment_id not in corpus.by_id:
        raise ValueError(f"unknown experiment: {experiment_id}")
    children: dict[str, set[str]] = {}
    for note in corpus.notes:
        for parent in note.parent_ids:
            children.setdefault(parent, set()).add(note.id)
    visited = {experiment_id}
    frontier = {experiment_id}
    for _ in range(depth):
        next_ids = set()
        for id_ in frontier:
            next_ids.update(corpus.by_id[id_].parent_ids)
            next_ids.update(children.get(id_, ()))
        frontier = {id_ for id_ in next_ids if id_ in corpus.by_id} - visited
        visited.update(frontier)
        if not frontier:
            break
    return visited


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("repository", nargs="?", default=".")
    p.add_argument("--direction")
    p.add_argument("--outcome", choices=_notes.OUTCOMES)
    p.add_argument("--state", choices=_notes.STATES)
    p.add_argument("--class", dest="experiment_class", choices=_notes.CLASSES)
    p.add_argument("--text")
    p.add_argument("--code-ref", help="Glob pattern for code_refs.path")
    p.add_argument("--children-of", metavar="ID")
    p.add_argument("--lineage", metavar="ID", help="Find the node and nearby ancestors/descendants")
    p.add_argument("--depth", type=int, default=1)
    p.add_argument("--limit", type=int, help="Bound result count, latest date first; IDs break same-day ties")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--brief", action="store_true", help="Compact evidence digest (8 results by default)")
    group.add_argument("--json", action="store_true", help="Compact JSON records (8 by default)")
    group.add_argument("--summary", action="store_true")
    group.add_argument("--ids-only", action="store_true")
    group.add_argument("--list-directions", action="store_true")
    args = p.parse_args(argv)
    if args.depth < 0 or (args.limit is not None and args.limit < 1):
        p.error("--depth must be >= 0 and --limit must be >= 1")
    if args.lineage and args.children_of:
        p.error("--lineage and --children-of cannot be combined")

    try:
        corpus = _notes.load(args.repository)
    except _notes.Unavailable as exc:
        return _notes.fail_unavailable(str(exc))
    if args.list_directions:
        counts = Counter(n.direction for n in corpus.notes)
        for direction, count in sorted(counts.items()):
            print(f"{count:4}  {direction}")
        print(f"\n{len(counts)} direction(s) across {len(corpus.notes)} experiments.")
        return _notes.EXIT_OK

    hits = corpus.notes
    if args.children_of:
        hits = corpus.children_of(args.children_of)
    if args.lineage:
        try:
            related = _lineage(corpus, args.lineage, args.depth)
        except ValueError as exc:
            p.error(str(exc))
        hits = [n for n in hits if n.id in related]
    if args.direction:
        hits = [n for n in hits if n.direction == args.direction]
    if args.outcome:
        hits = [n for n in hits if n.outcome == args.outcome]
    if args.state:
        hits = [n for n in hits if n.state == args.state]
    if args.experiment_class:
        hits = [n for n in hits if n.frontmatter.get("class") == args.experiment_class]
    if args.text:
        hits = [n for n in hits if args.text.lower() in n.searchable()]
    if args.code_ref:
        hits = [n for n in hits if any(
            isinstance(ref, dict) and fnmatch.fnmatchcase(str(ref.get("path", "")), args.code_ref)
            for ref in n.frontmatter.get("code_refs") or [])]
    hits = sorted(hits, key=lambda n: (str(n.frontmatter.get("date", "")), n.id))
    count = len(hits)
    limit = args.limit if args.limit is not None else (8 if args.brief or args.json else None)
    if limit is not None:
        hits = hits[-limit:][::-1]

    if args.ids_only:
        for n in hits:
            print(n.id)
    elif args.json:
        print(json.dumps({"matched": count, "returned": len(hits), "experiments": [_record(n) for n in hits]}))
    elif args.summary:
        grouped: dict[str, list] = {}
        for n in hits:
            grouped.setdefault(n.direction, []).append(n)
        print(f"{len(hits)} of {count} experiments across {len(grouped)} directions")
        for direction, notes in sorted(grouped.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            tally = Counter(n.outcome or n.state for n in notes)
            print(f"{direction}: {len(notes)} (" + ", ".join(f"{k}={v}" for k, v in sorted(tally.items())) + ")")
    elif args.brief:
        print("\n\n".join(_brief(n) for n in hits))
        print(f"\n{len(hits)} of {count} experiments shown.")
    else:
        for n in hits:
            print(f"{n.id}  {(n.outcome or n.state):<13} {n.direction:<28} {n.headline}")
            print(f"    {n.relative}")
        print(f"\n{len(hits)} of {count} experiments matched.")
    if corpus.unreadable:
        print("\nNotes that could not be read (excluded from this search):", file=sys.stderr)
        for path, reason in corpus.unreadable:
            print(f"  {path}: {reason}", file=sys.stderr)
    return _notes.EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
