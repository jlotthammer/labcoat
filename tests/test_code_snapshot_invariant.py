import re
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
