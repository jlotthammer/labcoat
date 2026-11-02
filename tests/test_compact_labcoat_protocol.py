"""Protect the compact authoring contract without changing the note schema."""
from pathlib import Path

from labcoat.parser import parse_note

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/labcoat/SKILL.md"
TEMPLATE = ROOT / "skills/labcoat/templates/experiment-note.md"
SCHEMA = ROOT / "skills/labcoat/references/note-schema.md"


def instantiate(tmp_path: Path, *, complete: bool):
    source = TEMPLATE.read_text()
    source = (
        source.replace("YYYY-MM-DD-8hexid", "2026-10-30-a2b3c4d5")
        .replace("YYYY-MM-DD", "2026-10-30")
        .replace("short-direction-slug", "fast-windows")
        .replace("Short question or result", "Reduce neighborhood scans")
    )
    if complete:
        source = source.replace(
            "state: ACTIVE\n", "state: COMPLETE\noutcome: SUPPORTED\ndecision: NONE\n"
        )
        source = source.replace(
            "## Results\n", "## Results\n\nVerified all reference outputs; see immutable results artifact.\n"
        )
        source += "\nThe new method removes duplicate scans and improves the representative workload.\n"
    path = tmp_path / "note.md"
    path.write_text(source)
    return parse_note(path)


def test_compact_note_preserves_application_contract(tmp_path):
    active = instantiate(tmp_path, complete=False)
    assert active.state == "ACTIVE"
    assert not active.sections["Results"].strip()
    assert "Interpretation" in active.sections
    assert "### Plain-language summary" in active.sections["Interpretation"]
    completed = instantiate(tmp_path, complete=True)
    assert completed.outcome == "SUPPORTED"
    assert completed.decision == "NONE"
    assert completed.sections["Results"].startswith("Verified")


def test_original_schema_and_reference_paths_remain():
    schema = SCHEMA.read_text()
    assert "schema_version" in schema
    assert "code_snapshot" in schema
    assert "## Domain-specific provenance" in schema
    assert "### Plain-language summary" in schema
    skill = SKILL.read_text()
    for relative in ("references/note-schema.md", "references/footguns.md",
                     "references/orchestration.md", "references/visualization-contract.md",
                     "templates/experiment-note.md"):
        assert relative in skill


def test_normal_path_has_small_context_cost():
    # Loose regression guards, not word limits on legitimate experiment evidence.
    assert len(SKILL.read_text().split()) < 1350
    assert len(TEMPLATE.read_text().split()) < 260
    assert "Store measurements in artifacts" in SKILL.read_text()
