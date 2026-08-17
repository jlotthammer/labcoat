from pathlib import Path

import pytest

from labcoat.store import LabcoatStore, LabcoatValidationError


FIXTURE_ROOT = Path(__file__).parent.parent / "examples" / "synthetic-repo"


def test_store_loads_synthetic_corpus_and_derives_lineage():
    store = LabcoatStore.load(FIXTURE_ROOT)

    assert len(store.experiments) == 13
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
    _ = store.export(include_warnings=False)
    assert calls == 0
    _ = store.warnings
    assert calls == 1
    _ = store.warnings
    assert calls == 1
