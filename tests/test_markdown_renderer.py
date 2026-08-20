import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "scripts" / "check-markdown-renderer.mjs"
APP_JS = ROOT / "src" / "labcoat" / "static" / "app.js"
STYLES = ROOT / "src" / "labcoat" / "static" / "styles.css"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is required to exercise the renderer")
def test_markdown_renderer_self_check():
    result = subprocess.run(
        ["node", str(CHECK)], capture_output=True, text=True, cwd=ROOT, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_renderer_handles_tables_and_links():
    """Guards the contract even where node is unavailable (packaging/CI images)."""
    source = APP_JS.read_text()
    assert "tableAlignments" in source
    assert "splitTableRow" in source
    assert "safeHref" in source
    assert "#{1,6}" in source, "headings must accept h1/h2"


def test_table_and_link_styles_exist():
    styles = STYLES.read_text()
    for selector in (
        ".markdown-body table",
        ".markdown-body thead th",
        ".markdown-body a",
        ".markdown-body h2",
    ):
        assert selector in styles, f"missing style for {selector}"
