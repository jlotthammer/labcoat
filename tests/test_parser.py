from pathlib import Path

import pytest

from labcoat.parser import NoteParseError, parse_note


VALID_NOTE = """---
schema_version: 1
id: 2026-08-01-001
date: 2026-08-01
state: COMPLETE
class: EXPLORATORY
domain: algorithm
direction: neighbor-search
outcome: SUPPORTED
decision: KEEP
headline: \"Grid binning reduces candidate pairs.\"
tags: [algorithm]
parents: []
repository:
  branch: main
  dirty_before: false
  pre_existing_changes: []
code_snapshot:
  commit: abc123
  patch: null
code_refs:
  - path: src/search.py
    symbol: neighbors
    role: implementation
artifacts: []
summary_metrics:
  - name: runtime
    baseline: 10.0
    result: 4.0
    unit: ms
    direction: lower
---
# Experiment 001 — Grid binning

## Hypothesis

Grid binning lowers runtime.

## Results

Runtime fell from 10 ms to 4 ms.
"""


def test_parse_note_reads_frontmatter_and_body(tmp_path: Path):
    note_path = tmp_path / "001.md"
    note_path.write_text(VALID_NOTE)

    note = parse_note(note_path)

    assert note.id == "2026-08-01-001"
    assert note.direction == "neighbor-search"
    assert note.code_refs[0].symbol == "neighbors"
    assert note.summary_metrics[0].result == 4.0
    assert note.sections["Hypothesis"] == "Grid binning lowers runtime."


def test_parse_note_rejects_complete_note_without_outcome(tmp_path: Path):
    note_path = tmp_path / "bad.md"
    note_path.write_text(VALID_NOTE.replace("outcome: SUPPORTED\n", ""))

    with pytest.raises(NoteParseError, match="outcome"):
        parse_note(note_path)


def test_parse_note_rejects_frontmatter_without_schema_marker(tmp_path: Path):
    note_path = tmp_path / "bad.md"
    note_path.write_text("# not a labcoat note\n")

    with pytest.raises(NoteParseError, match="frontmatter"):
        parse_note(note_path)
