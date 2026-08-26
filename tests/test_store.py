import re
from pathlib import Path

import pytest

from labcoat.store import LabcoatStore, LabcoatValidationError


FIXTURE_ROOT = Path(__file__).parent.parent / "examples" / "synthetic-repo"


def test_store_loads_synthetic_corpus_and_derives_lineage():
    store = LabcoatStore.load(FIXTURE_ROOT)

    assert len(store.experiments) == 14
    assert store.by_id["2026-08-02-006"].parents[0].id == "2026-08-02-005"
    assert "2026-08-02-006" in store.children["2026-08-02-005"]
    assert store.depth["2026-08-01-001"] == 0
    assert store.depth["2026-08-03-012"] >= 1


def test_store_builds_direction_and_file_indexes():
    store = LabcoatStore.load(FIXTURE_ROOT)

    assert "neighbor-search" in store.directions
    assert "src/neighbor_search.py" in store.files
    ids = [item.experiment_id for item in store.files["src/neighbor_search.py"]]
    assert "2026-08-01-002" in ids


def test_store_rejects_unknown_parent(tmp_path: Path):
    notes = tmp_path / "notes" / "2026-08-01"
    notes.mkdir(parents=True)
    source = (FIXTURE_ROOT / "notes" / "2026-08-01" / "001-neighbor-search.md").read_text()
    source = source.replace("parents: []", "parents:\n  - id: 1999-01-01-999\n    relation: motivated-by\n    reason: missing")
    (notes / "001.md").write_text(source)

    with pytest.raises(LabcoatValidationError, match="unknown parent"):
        LabcoatStore.load(tmp_path)


def test_external_artifact_uris_skip_existence_warning(tmp_path: Path):
    notes = tmp_path / "notes" / "2026-08-01"
    notes.mkdir(parents=True)
    source = (FIXTURE_ROOT / "notes" / "2026-08-01" / "001-neighbor-search.md").read_text()
    source = source.replace(
        "artifacts:\n",
        "artifacts:\n"
        "- path: s3://bucket/checkpoints/model.pt\n"
        "  kind: checkpoint\n"
        "  description: remote checkpoint\n"
        "- path: notes/artifacts/2026-08-01-001/missing.csv\n"
        "  kind: results\n"
        "  description: local file that does not exist\n",
    )
    (notes / "001.md").write_text(source)

    store = LabcoatStore.load(tmp_path)
    # External URIs skip the *existence* check; the digest-less external
    # reference still draws its own integrity warning.
    assert not any("missing artifact" in w and "s3://" in w for w in store.warnings)
    assert any("missing.csv" in w for w in store.warnings)


def test_observational_note_allows_decision_none_without_snapshot(tmp_path: Path):
    notes = tmp_path / "notes" / "2026-08-01"
    notes.mkdir(parents=True)
    source = (FIXTURE_ROOT / "notes" / "2026-08-01" / "001-neighbor-search.md").read_text()
    source = source.replace("decision: KEEP", "decision: NONE")
    source = re.sub(r"code_snapshot:\n(  .*\n)+", "", source)
    # A genuinely observational note names no repository code; with code_refs
    # retained alongside executed evidence, omitting the snapshot is an error.
    source = re.sub(r"code_refs:\n(- .*\n|  .*\n)+", "code_refs: []\n", source)
    (notes / "001.md").write_text(source)

    store = LabcoatStore.load(tmp_path)
    note = store.experiments[0]
    assert note.decision == "NONE"
    assert note.code_snapshot is None


def test_repository_decision_requires_code_snapshot(tmp_path: Path):
    notes = tmp_path / "notes" / "2026-08-01"
    notes.mkdir(parents=True)
    source = (FIXTURE_ROOT / "notes" / "2026-08-01" / "001-neighbor-search.md").read_text()
    source = re.sub(r"code_snapshot:\n(  .*\n)+", "", source)
    (notes / "001.md").write_text(source)

    with pytest.raises(Exception, match="requires code_snapshot"):
        LabcoatStore.load(tmp_path)


def test_missing_file_warnings_are_lazy(monkeypatch):
    calls = 0
    original = LabcoatStore._build_warnings

    def counted(self):
        nonlocal calls
        calls += 1
        return original(self)

    monkeypatch.setattr(LabcoatStore, "_build_warnings", counted)
    store = LabcoatStore.load(FIXTURE_ROOT)
    assert calls == 0
    _ = store.graph()
    assert calls == 0
    _ = store.export(include_derived=False)
    assert calls == 0
    _ = store.warnings
    assert calls == 1
    _ = store.warnings
    assert calls == 1


# --- the exit-code contract ---------------------------------------------------


def test_invalid_notes_and_no_notes_are_different_failures(tmp_path: Path):
    """Notes read and found wrong are EXIT_INVALID; an absent corpus is
    EXIT_UNAVAILABLE. The vendored validate.py answers identically, and a caller
    keying on the documented contract must not have to know which it ran.
    """
    from labcoat.cli import main
    from labcoat.models import EXIT_INVALID, EXIT_UNAVAILABLE

    notes = tmp_path / "notes" / "2026-08-26"
    notes.mkdir(parents=True)
    (notes / "bad.md").write_text(
        "---\nschema_version: 1\nid: bad-1\ndate: '2026-08-26'\nstate: COMPLETE\n"
        "class: CONFIRMATORY\ndomain: d\ndirection: d\nheadline: h\n"
        "outcome: NOT_AN_OUTCOME\ndecision: KEEP\nrepository:\n  branch: main\n---\n\n"
        "## Hypothesis\n\nh\n"
    )
    assert main(["validate", str(tmp_path)]) == EXIT_INVALID

    assert main(["validate", str(tmp_path / "nowhere")]) == EXIT_UNAVAILABLE


def test_valid_repository_validates(tmp_path: Path):
    from labcoat.cli import main
    from labcoat.models import EXIT_OK

    assert main(["validate", str(FIXTURE_ROOT)]) == EXIT_OK
