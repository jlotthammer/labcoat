"""The vendored skill scripts duplicate two things from the app on purpose.

They are vendored because a worker cannot be assumed to have `labcoat`
installed, which means the field vocabularies and the exit-code contract exist
in two places. Duplication is acceptable when it is mechanically checked; these
tests are that check, and they fail the moment the two drift.
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "labcoat" / "scripts"
VALIDATE = SCRIPTS / "validate.py"
FIND = SCRIPTS / "find.py"
CHECK_DEPS = SCRIPTS / "check-deps.sh"

sys.path.insert(0, str(SCRIPTS))
import _notes  # noqa: E402

from labcoat import models  # noqa: E402


@pytest.mark.parametrize(
    ("vendored", "canonical"),
    [
        (_notes.STATES, models.ExperimentState),
        (_notes.CLASSES, models.ExperimentClass),
        (_notes.OUTCOMES, models.ExperimentOutcome),
        (_notes.DECISIONS, models.RepositoryDecision),
        (_notes.RELATIONS, models.ParentRelation),
        (_notes.ROLES, models.CodeRole),
    ],
)
def test_vendored_vocabularies_match_the_models(vendored, canonical):
    """models.py is the source of truth; the vendored copy must not drift from it."""
    assert set(vendored) == set(canonical.__args__)


def test_executed_evidence_kinds_match():
    assert _notes.EXECUTED_EVIDENCE_KINDS == models.EXECUTED_EVIDENCE_KINDS


def test_exit_code_contract_is_explicit():
    """Callers distinguish invalid from unrunnable by code alone, so pin the values."""
    assert (_notes.EXIT_OK, _notes.EXIT_INVALID, _notes.EXIT_UNAVAILABLE) == (0, 1, 2)


@pytest.mark.parametrize(
    "path",
    [
        "s3://bucket/model.pt",
        "gs://bucket/x",
        "mlflow://run/abc",
        "https://example.org/r.html",
        "S3://Caps/x",
        "notes/artifacts/a/results.csv",
        "results.csv",
        "weird_name_with://in_the_middle.txt",
        "2fast://not-a-scheme",
    ],
)
def test_uri_detection_matches_the_app(path):
    """Behavioural parity, not string equality: a heuristic copy already got this
    wrong once, reporting an s3:// artifact as a missing local file."""
    assert _notes.is_uri(path) == models.is_uri(path)


def run(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(SCRIPTS)},
    )


def write_note(root: Path, body: str, name: str = "x.md") -> Path:
    target = root / "notes" / "2026-08-01"
    target.mkdir(parents=True, exist_ok=True)
    path = target / name
    path.write_text(body)
    return path


VALID = """---
schema_version: 1
id: x-1
date: 2026-08-01
state: COMPLETE
class: CONFIRMATORY
direction: d
headline: h
outcome: SUPPORTED
decision: NONE
---

## Hypothesis

h
"""


def test_validate_returns_zero_for_a_valid_note(tmp_path: Path):
    write_note(tmp_path, VALID)
    assert run(VALIDATE, str(tmp_path), "--skip-preregistration").returncode == 0


def test_validate_returns_one_for_a_bad_vocabulary(tmp_path: Path):
    write_note(tmp_path, VALID.replace("outcome: SUPPORTED", "outcome: MAYBE"))
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert finished.returncode == 1
    assert "MAYBE" in finished.stdout


def test_validate_returns_two_when_it_cannot_check(tmp_path: Path):
    finished = run(VALIDATE, str(tmp_path))
    assert finished.returncode == 2, "no notes/ is unrunnable, not invalid"
    assert "UNAVAILABLE" in finished.stdout


def test_validate_rejects_unresolvable_parent(tmp_path: Path):
    write_note(
        tmp_path,
        VALID.replace(
            "decision: NONE\n",
            "decision: NONE\nparents:\n  - id: ghost\n    relation: extends\n    reason: r\n",
        ),
    )
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert finished.returncode == 1
    assert "ghost" in finished.stdout


def test_validate_requires_digest_on_external_artifacts(tmp_path: Path):
    write_note(
        tmp_path,
        VALID.replace(
            "decision: NONE\n",
            "decision: NONE\nartifacts:\n  - path: s3://b/k\n    kind: checkpoint\n    description: d\n",
        ),
    )
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert finished.returncode == 1
    assert "digest" in finished.stdout


def test_unreadable_note_fails_rather_than_being_skipped(tmp_path: Path):
    write_note(tmp_path, VALID)
    write_note(tmp_path, "no frontmatter here\n", name="broken.md")
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert finished.returncode == 1
    assert "broken.md" in finished.stdout


def test_find_filters_and_reports_ids(tmp_path: Path):
    write_note(tmp_path, VALID)
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-2").replace("direction: d", "direction: other"), name="y.md")
    finished = run(FIND, str(tmp_path), "--direction", "other", "--ids-only")
    assert finished.returncode == 0
    assert finished.stdout.split() == ["x-2"]


def test_find_derives_children_without_an_index(tmp_path: Path):
    write_note(tmp_path, VALID)
    write_note(
        tmp_path,
        VALID.replace("id: x-1", "id: x-2").replace(
            "decision: NONE\n",
            "decision: NONE\nparents:\n  - id: x-1\n    relation: extends\n    reason: r\n",
        ),
        name="y.md",
    )
    finished = run(FIND, str(tmp_path), "--children-of", "x-1", "--ids-only")
    assert finished.stdout.split() == ["x-2"]


def test_scripts_declare_their_dependency_inline():
    """PEP 723 metadata is what lets `uv run` provision without a setup step."""
    for script in (VALIDATE, FIND):
        text = script.read_text()
        assert "# /// script" in text, f"{script.name} lacks PEP 723 metadata"
        assert 'dependencies = ["pyyaml"]' in text


def test_scripts_do_not_import_the_app():
    """Vendored means vendored; importing labcoat defeats the reason they exist."""
    for script in (VALIDATE, FIND, SCRIPTS / "_notes.py"):
        tree = ast.parse(script.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("labcoat"):
                raise AssertionError(f"{script.name} imports labcoat")
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("labcoat"), f"{script.name} imports labcoat"


def test_dependency_gate_exits_two_not_one():
    """Exit 1 from an injected command is treated as a normal result and injected;
    only >= 2 aborts the skill invocation, so the gate must never exit 1."""
    text = CHECK_DEPS.read_text()
    assert "exit 2" in text
    assert "exit 1" not in text
    assert os.access(CHECK_DEPS, os.X_OK), "gate must be executable"


def test_find_lists_directions_with_counts(tmp_path: Path):
    """`direction` is free text with a reuse convention, so authors need to see
    what already exists in order to reuse it."""
    write_note(tmp_path, VALID)
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-2"), name="b.md")
    write_note(tmp_path, VALID.replace("id: x-3", "id: x-3").replace("direction: d", "direction: other"), name="c.md")
    finished = run(FIND, str(tmp_path), "--list-directions")
    assert finished.returncode == 0
    assert "direction(s) across" in finished.stdout
    assert "other" in finished.stdout


def test_validate_warns_on_a_near_duplicate_direction(tmp_path: Path):
    """A typo silently creates a one-note cluster that --direction never returns."""
    write_note(tmp_path, VALID.replace("direction: d", "direction: kernel-fusion"))
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-2").replace("direction: d", "direction: kernel-fusion"), name="b.md")
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-3").replace("direction: d", "direction: kernel-fussion"), name="c.md")
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert "kernel-fussion" in finished.stdout
    assert finished.returncode == 0, "a suspected typo warns; it must not block"


def test_validate_does_not_warn_on_a_genuinely_new_direction(tmp_path: Path):
    write_note(tmp_path, VALID.replace("direction: d", "direction: kernel-fusion"))
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-2").replace("direction: d", "direction: kernel-fusion"), name="b.md")
    write_note(tmp_path, VALID.replace("id: x-1", "id: x-3").replace("direction: d", "direction: numerical-stability"), name="c.md")
    finished = run(VALIDATE, str(tmp_path), "--skip-preregistration")
    assert "warning:" not in finished.stdout
