#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Generate compact Labcoat notes from structured facts, not repeated prose.

  uv run note.py start /path/to/project --spec experiment.json
  # Commit the new ACTIVE note in the notes Git repository before running.
  uv run note.py finish /path/to/project --note notes/DATE/ID-title.md --result result.json

Does not commit, create branches, or modify application source. The finish
command requires the ACTIVE note to have been committed first.
"""
from __future__ import annotations

import argparse
import json
import re
import secrets
import subprocess
import sys
import tempfile
import os
from datetime import date
from pathlib import Path

import yaml

STATES = {"EXPLORATORY", "CONFIRMATORY", "REPRODUCTION"}
OUTCOMES = {"SUPPORTED", "REJECTED", "INCONCLUSIVE", "BLOCKED"}
DECISIONS = {"KEEP", "REVERT", "PARTIAL", "NONE"}
FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.S)


def _json(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path}: expected JSON object")
    return payload


def _required(data: dict, *keys: str) -> None:
    for key in keys:
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError(f"missing nonempty string: {key}")


def _text(s: str) -> str:
    return s.strip().replace("\r\n", "\n")


def _encode(fm: dict, body: str) -> str:
    return "---\n" + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False) + "---\n\n" + body.rstrip() + "\n"


def _atomic_write(path: Path, contents: str) -> None:
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".labcoat-", delete=False) as file:
        name = Path(file.name)
        file.write(contents)
    try:
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def _notes_root(root: Path) -> Path:
    notes = root / "notes"
    if not notes.is_dir():
        raise ValueError(f"{notes} does not exist; initialize the separate Labcoat notes repository first")
    return notes


def start(root: Path, spec_path: Path) -> Path:
    spec = _json(spec_path)
    _required(spec, "direction", "headline", "hypothesis", "expected", "intervention", "controls", "decision_rule", "prior_work")
    klass = spec.get("class", "EXPLORATORY")
    if klass not in STATES:
        raise ValueError(f"invalid experiment class: {klass}")
    today = date.today().isoformat()
    identifier = spec.get("id") or f"{today}-{secrets.token_hex(4)}"
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-(?:\d+|[0-9a-f]{8})", identifier):
        raise ValueError(f"invalid experiment ID: {identifier}")
    slug = re.sub(r"[^a-z0-9]+", "-", spec["headline"].lower()).strip("-")[:48].strip("-") or "experiment"
    path = _notes_root(root) / today / f"{identifier}-{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"experiment already exists: {path}")
    fm = {
        "schema_version": 1, "id": identifier, "date": today, "state": "ACTIVE",
        "class": klass, "domain": spec.get("domain", "algorithm"),
        "direction": spec["direction"], "headline": spec["headline"],
        "tags": spec.get("tags", []), "parents": spec.get("parents", []),
        "repository": spec.get("repository", {"branch": None, "dirty_before": False, "pre_existing_changes": []}),
        "code_snapshot": spec.get("code_snapshot"), "code_refs": spec.get("code_refs", []),
        "artifacts": [], "summary_metrics": [],
    }
    body = (
        f"# Experiment — {_text(spec['headline'])}\n\n"
        f"## Prior work considered\n\n{_text(spec['prior_work'])}\n\n"
        f"## Hypothesis\n\n{_text(spec['hypothesis'])}\n\n"
        f"Expected: {_text(spec['expected'])}\n\n"
        f"## Experiment\n\n{_text(spec['intervention'])}\n\n"
        f"Controls: {_text(spec['controls'])}\n\n"
        f"Decision rule: {_text(spec['decision_rule'])}\n\n"
        f"## Results\n\n"
        f"## Interpretation\n\n### Plain-language summary\n"
    )
    # Exclusive creation; never overwrite an existing ID or another worker's note.
    with path.open("x", encoding="utf-8") as file:
        file.write(_encode(fm, body))
    return path


def _committed_active(path: Path) -> None:
    resolved = path.resolve()
    git_root = subprocess.run(["git", "-C", str(resolved.parent), "rev-parse", "--show-toplevel"],
                              capture_output=True, text=True)
    if git_root.returncode != 0:
        raise ValueError("notes must be tracked in a Git repository before completion")
    base = Path(git_root.stdout.strip()).resolve()
    rel = resolved.relative_to(base).as_posix()
    status = subprocess.run(["git", "-C", str(base), "status", "--porcelain", "--", rel],
                            capture_output=True, text=True, check=True)
    if status.stdout.strip():
        raise ValueError("commit the ACTIVE note before completing it; uncommitted changes found")
    recorded = subprocess.run(["git", "-C", str(base), "show", f"HEAD:{rel}"],
                              capture_output=True, text=True)
    if recorded.returncode or not re.search(r"^state: ACTIVE$", recorded.stdout, re.M):
        raise ValueError("preregistration missing: Git HEAD must contain this note with state ACTIVE")


def finish(root: Path, note_name: Path, result_path: Path) -> Path:
    notes = _notes_root(root).resolve()
    path = (root / note_name).resolve() if not note_name.is_absolute() else note_name.resolve()
    if not path.is_relative_to(notes):
        raise ValueError("note must reside inside the project's notes directory")
    result = _json(result_path)
    _required(result, "observation", "interpretation")
    state = result.get("state", "COMPLETE")
    if state not in {"COMPLETE", "ABANDONED"}:
        raise ValueError("invalid final state")
    if state == "ABANDONED":
        _required(result, "abandonment_reason")
    if result.get("outcome") not in OUTCOMES:
        raise ValueError("invalid outcome")
    if result.get("decision") not in DECISIONS:
        raise ValueError("invalid decision")
    _committed_active(path)
    match = FRONTMATTER.match(path.read_text(encoding="utf-8"))
    if match is None:
        raise ValueError("invalid note frontmatter")
    fm = yaml.safe_load(match.group(1))
    if not isinstance(fm, dict) or fm.get("state") != "ACTIVE":
        raise ValueError("expected an ACTIVE note")
    body = match.group(2)
    if "## Results\n" not in body or "## Interpretation\n" not in body:
        raise ValueError("expected compact note sections")
    before, after = body.split("## Results\n", 1)
    existing_results, existing_interpretation = after.split("## Interpretation\n", 1)
    if existing_results.strip() or existing_interpretation.strip() != "### Plain-language summary":
        raise ValueError("note has manually edited results; refusing to overwrite")
    fm["state"] = state
    fm["outcome"] = result["outcome"]
    fm["decision"] = result["decision"]
    for field in ("artifacts", "summary_metrics", "code_refs", "code_snapshot"):
        if field in result:
            fm[field] = result[field]
    if fm["decision"] != "NONE" and not fm.get("code_snapshot"):
        raise ValueError("non-NONE decision requires a reconstructible code_snapshot")
    body = (before + "## Results\n\n" + _text(result["observation"]) +
            "\n\n## Interpretation\n\n### Plain-language summary\n\n" +
            _text(result["interpretation"]) + "\n")
    if state == "ABANDONED":
        body += "\n## Abandonment reason\n\n" + _text(result["abandonment_reason"]) + "\n"
    _atomic_write(path, _encode(fm, body))
    return path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    create = sub.add_parser("start")
    create.add_argument("repository", type=Path)
    create.add_argument("--spec", type=Path, required=True)
    complete = sub.add_parser("finish")
    complete.add_argument("repository", type=Path)
    complete.add_argument("--note", type=Path, required=True)
    complete.add_argument("--result", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        path = start(a.repository.resolve(), a.spec) if a.command == "start" else finish(
            a.repository.resolve(), a.note, a.result)
    except (ValueError, FileNotFoundError, FileExistsError, json.JSONDecodeError, yaml.YAMLError) as exc:
        p.error(str(exc))
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
