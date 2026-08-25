import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from labcoat.store import LabcoatStore

FIXTURE_ROOT = Path(__file__).parent.parent / "examples" / "synthetic-repo"
FIXTURE = FIXTURE_ROOT / "notes" / "2026-08-01" / "001-neighbor-search.md"


def write_note(tmp_path: Path, source: str) -> Path:
    notes = tmp_path / "notes" / "2026-08-01"
    notes.mkdir(parents=True)
    (notes / "001.md").write_text(source)
    return tmp_path


def without_snapshot(source: str) -> str:
    return re.sub(r"code_snapshot:\n(  .*\n)+", "", source)


def with_artifact(source: str, block: str) -> str:
    return source.replace("artifacts:\n", f"artifacts:\n{block}", 1)


def test_decision_none_without_executed_evidence_is_allowed(tmp_path: Path):
    source = FIXTURE.read_text().replace("decision: KEEP", "decision: NONE")
    source = without_snapshot(source)
    source = re.sub(r"artifacts:\n(- .*\n|  .*\n)+", "artifacts: []\n", source)

    store = LabcoatStore.load(write_note(tmp_path, source))
    assert store.experiments[0].code_snapshot is None


def test_decision_none_with_executed_evidence_still_requires_snapshot(tmp_path: Path):
    """NONE means nothing to keep or revert, not that provenance is optional."""
    source = FIXTURE.read_text().replace("decision: KEEP", "decision: NONE")
    source = without_snapshot(source)
    source = with_artifact(
        source,
        "- path: notes/artifacts/2026-08-01-001/results.csv\n"
        "  kind: results\n"
        "  description: measured output\n",
    )

    with pytest.raises(Exception, match="executed evidence"):
        LabcoatStore.load(write_note(tmp_path, source))


@pytest.mark.parametrize("kind", ["results", "log", "profile", "trace", "checkpoint", "generated-data"])
def test_every_executed_evidence_kind_requires_a_snapshot(tmp_path: Path, kind: str):
    source = FIXTURE.read_text().replace("decision: KEEP", "decision: NONE")
    source = without_snapshot(source)
    source = with_artifact(
        source, f"- path: s3://bucket/thing\n  kind: {kind}\n  description: x\n  digest: sha256:a\n"
    )

    with pytest.raises(Exception, match="executed evidence"):
        LabcoatStore.load(write_note(tmp_path, source))


@pytest.mark.parametrize("kind", ["plot", "report", "manifest", "patch"])
def test_non_executed_artifact_kinds_do_not_require_a_snapshot(tmp_path: Path, kind: str):
    """A rendered plot or a written report does not by itself assert a run."""
    source = FIXTURE.read_text().replace("decision: KEEP", "decision: NONE")
    source = without_snapshot(source)
    source = re.sub(r"artifacts:\n(- .*\n|  .*\n)+", "artifacts: []\n", source)
    source = with_artifact(
        source, f"- path: notes/artifacts/2026-08-01-001/x\n  kind: {kind}\n  description: x\n"
    )

    store = LabcoatStore.load(write_note(tmp_path, source))
    assert store.experiments[0].code_snapshot is None


def test_external_artifact_without_digest_warns(tmp_path: Path):
    source = with_artifact(
        FIXTURE.read_text(),
        "- path: s3://bucket/checkpoints/model.pt\n"
        "  kind: checkpoint\n"
        "  description: remote checkpoint\n",
    )

    store = LabcoatStore.load(write_note(tmp_path, source))
    assert any("has no digest" in w for w in store.warnings)


def test_external_artifact_with_digest_is_clean(tmp_path: Path):
    source = with_artifact(
        FIXTURE.read_text(),
        "- path: s3://bucket/checkpoints/model.pt\n"
        "  kind: checkpoint\n"
        "  description: remote checkpoint\n"
        "  digest: sha256:9f2c\n",
    )

    store = LabcoatStore.load(write_note(tmp_path, source))
    assert not any("s3://" in w for w in store.warnings)


# --- notes in a separate repository -------------------------------------------


def split_layout(tmp_path: Path) -> tuple[Path, Path]:
    """Production repo with notes/ symlinked at a separate experiments repo.

    This is how experiment history is kept out of a published package while
    remaining committable, which pre-registration requires.
    """
    prod, experiments = tmp_path / "prod", tmp_path / "experiments"
    (prod / "src").mkdir(parents=True)
    (experiments / "notes" / "2026-08-25").mkdir(parents=True)

    for repo in (prod, experiments):
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "t"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "t@t"], cwd=repo, check=True)

    # A trailing slash would not match: a symlink is not a directory to git.
    (prod / ".gitignore").write_text("notes\n")
    (prod / "src" / "a.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "-A"], cwd=prod, check=True)
    subprocess.run(["git", "commit", "-qm", "code"], cwd=prod, check=True)
    (prod / "notes").symlink_to(experiments / "notes")
    return prod, experiments


COMPLETE_NOTE = """---
schema_version: 1
id: x-1
date: '2026-08-25'
state: COMPLETE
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


def run_validate(root: Path, *args: str) -> subprocess.CompletedProcess:
    script = Path(__file__).resolve().parents[1] / "skills" / "labcoat" / "scripts" / "validate.py"
    return subprocess.run(
        [sys.executable, str(script), str(root), *args],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(script.parent)},
    )


def test_preregistration_is_checked_from_the_production_root(tmp_path: Path):
    """Asking the production repo about an ignored, symlinked notes/ returns no
    history, which used to read as 'nothing to check' and pass vacuously."""
    prod, experiments = split_layout(tmp_path)
    (experiments / "notes" / "2026-08-25" / "x.md").write_text(COMPLETE_NOTE)
    subprocess.run(["git", "add", "-A"], cwd=experiments, check=True)
    subprocess.run(["git", "commit", "-qm", "landed complete in one commit"], cwd=experiments, check=True)

    finished = run_validate(prod)
    assert "single commit" in finished.stdout, "must be seen from either root"
    assert finished.returncode == 0, "advisory: nothing can retroactively fix it"


def test_uncommitted_note_is_not_silently_accepted(tmp_path: Path):
    """No history in a repository that has commits means it was never committed,
    which is different from a repository too new to have any."""
    prod, experiments = split_layout(tmp_path)
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "init"], cwd=experiments, check=True)
    (experiments / "notes" / "2026-08-25" / "x.md").write_text(COMPLETE_NOTE)

    finished = run_validate(prod)
    assert "never committed ACTIVE" in finished.stdout
    assert finished.returncode == 0


def test_properly_preregistered_note_passes_from_the_production_root(tmp_path: Path):
    prod, experiments = split_layout(tmp_path)
    note = experiments / "notes" / "2026-08-25" / "x.md"
    note.write_text(COMPLETE_NOTE.replace("state: COMPLETE", "state: ACTIVE"))
    subprocess.run(["git", "add", "-A"], cwd=experiments, check=True)
    subprocess.run(["git", "commit", "-qm", "Pre-register x-1"], cwd=experiments, check=True)
    note.write_text(COMPLETE_NOTE)
    subprocess.run(["git", "commit", "-qam", "Complete x-1"], cwd=experiments, check=True)

    assert run_validate(prod).returncode == 0


def test_ownership_follows_the_notes_repository(tmp_path: Path):
    """--active-only backs the Stop hook. Asking the production repo for modified
    notes returns nothing when they are ignored, so the gate validated nothing."""
    prod, experiments = split_layout(tmp_path)
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "init"], cwd=experiments, check=True)
    (experiments / "notes" / "2026-08-25" / "x.md").write_text(
        COMPLETE_NOTE.replace("outcome: SUPPORTED", "outcome: WRONG")
    )

    finished = run_validate(prod, "--active-only")
    assert finished.returncode == 1, "the hook must see notes it owns through the symlink"
    assert "WRONG" in finished.stdout


def test_notes_symlinked_outside_any_repository_is_reported(tmp_path: Path):
    """Ordering evidence cannot exist there, so silence would be misleading."""
    prod = tmp_path / "prod"
    plain = tmp_path / "plain"
    (prod / "src").mkdir(parents=True)
    (plain / "notes" / "2026-08-25").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=prod, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=prod, check=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=prod, check=True)
    (prod / ".gitignore").write_text("notes\n")
    subprocess.run(["git", "add", "-A"], cwd=prod, check=True)
    subprocess.run(["git", "commit", "-qm", "code"], cwd=prod, check=True)
    (prod / "notes").symlink_to(plain / "notes")
    (plain / "notes" / "2026-08-25" / "x.md").write_text(COMPLETE_NOTE)

    finished = run_validate(prod)
    assert "not a git repository" in finished.stdout
    assert finished.returncode == 0


def test_preregistration_never_fails_the_exit_code(tmp_path: Path):
    """The gate must keep blocking on fixable things and stop blocking on this.

    A turn that cannot end until a past commit ordering changes cannot end at
    all, and the only escape would be rewriting history to manufacture the very
    evidence the check exists to provide.
    """
    prod, experiments = split_layout(tmp_path)
    (experiments / "notes" / "2026-08-25" / "x.md").write_text(COMPLETE_NOTE)
    subprocess.run(["git", "add", "-A"], cwd=experiments, check=True)
    subprocess.run(["git", "commit", "-qm", "one commit"], cwd=experiments, check=True)

    assert run_validate(prod, "--active-only").returncode == 0

    # ...while a fixable defect in the same note still fails.
    (experiments / "notes" / "2026-08-25" / "x.md").write_text(
        COMPLETE_NOTE.replace("outcome: SUPPORTED", "outcome: WRONG")
    )
    assert run_validate(prod).returncode == 1


def test_exploratory_notes_are_not_asked_to_prespecify(tmp_path: Path):
    """Exploration has no prespecified hypothesis to protect, so the advisory
    would only be noise -- and noise is what teaches people to ignore warnings."""
    prod, experiments = split_layout(tmp_path)
    (experiments / "notes" / "2026-08-25" / "x.md").write_text(
        COMPLETE_NOTE.replace("class: CONFIRMATORY", "class: EXPLORATORY")
    )
    subprocess.run(["git", "add", "-A"], cwd=experiments, check=True)
    subprocess.run(["git", "commit", "-qm", "one commit"], cwd=experiments, check=True)

    finished = run_validate(prod)
    assert "pre-registration" not in finished.stdout
    assert finished.returncode == 0
