#!/usr/bin/env python3
"""Regenerate notes/README.md from Labcoat experiment frontmatter.

This intentionally reads only simple top-level scalar fields needed by the
index, avoiding a runtime YAML dependency. Experiment notes remain canonical.
"""

from __future__ import annotations

import argparse
from pathlib import Path


FIELDS = ("id", "date", "state", "class", "direction", "outcome", "decision", "headline")


def strip_scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def read_top_level_frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}

    result: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if not line or line[0].isspace() or line.lstrip().startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        if key in FIELDS:
            result[key] = strip_scalar(value)
    return result


def experiment_notes(notes_dir: Path):
    for path in sorted(notes_dir.rglob("*.md")):
        if path == notes_dir / "README.md":
            continue
        data = read_top_level_frontmatter(path)
        if data.get("id"):
            yield path, data


def render_index(repository: Path) -> str:
    notes_dir = repository / "notes"
    rows = []
    for path, data in experiment_notes(notes_dir):
        rel = path.relative_to(notes_dir).as_posix()
        rows.append(
            (
                data.get("date", ""),
                data.get("id", ""),
                data.get("state", ""),
                data.get("class", ""),
                data.get("direction", ""),
                data.get("outcome", ""),
                data.get("decision", ""),
                data.get("headline", ""),
                rel,
            )
        )

    rows.sort(key=lambda row: (row[0], row[1]))
    out = [
        "# Experiment Index",
        "",
        "Generated from Labcoat experiment notes. Do not edit manually.",
        "",
        "| ID | Date | State | Class | Direction | Outcome | Decision | Headline | Note |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for date, exp_id, state, cls, direction, outcome, decision, headline, rel in rows:
        headline = headline.replace("|", "\\|")
        out.append(
            f"| {exp_id} | {date} | {state} | {cls} | {direction} | "
            f"{outcome} | {decision} | {headline} | [{rel}]({rel}) |"
        )
    out.append("")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("repository", nargs="?", default=".")
    parser.add_argument("--stdout", action="store_true")
    args = parser.parse_args()

    repository = Path(args.repository).resolve()
    notes_dir = repository / "notes"
    if not notes_dir.is_dir():
        raise SystemExit(f"notes directory not found: {notes_dir}")

    rendered = render_index(repository)
    if args.stdout:
        print(rendered, end="")
        return

    output = notes_dir / "README.md"
    output.write_text(rendered, encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
