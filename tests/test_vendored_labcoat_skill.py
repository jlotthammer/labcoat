from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "labcoat"


def test_vendored_labcoat_skill_is_complete():
    required = [
        "SKILL.md",
        "references/note-schema.md",
        "references/footguns.md",
        "references/visualization-contract.md",
        "references/orchestration.md",
        "templates/experiment-note.md",
        "templates/worker-brief.md",
        "scripts/new-experiment-id.py",
        "scripts/rebuild-index.py",
        "integrations/CLAUDE.md",
        "integrations/AGENTS.md",
    ]
    for rel in required:
        assert (SKILL / rel).is_file(), rel


def test_readme_explains_repo_and_user_level_skill_install():
    text = (ROOT / "README.md").read_text()
    assert "skills/labcoat" in text
    assert ".agents/skills/labcoat" in text
    assert "~/.agents/skills/labcoat" in text
    assert ".claude/skills/labcoat" in text
    assert "~/.claude/skills/labcoat" in text
