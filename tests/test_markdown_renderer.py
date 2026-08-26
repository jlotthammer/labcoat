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


def test_evaluated_slice_contains_only_declarations():
    """The renderer self-check evaluates from `function esc(` to `function lineageCard(`.

    Executable top-level statements in that range reference DOM globals that do
    not exist under node, so the check fails for a reason unrelated to rendering.
    """
    source = APP_JS.read_text()
    start = source.index("function esc(value) {")
    end = source.index("function lineageCard(")
    sliced = source[start:end]
    for offender in ("document.", "location.search", "window."):
        for line in sliced.splitlines():
            stripped = line.strip()
            if stripped.startswith(("//", "*", "/*")):
                continue
            if offender in stripped and not line.startswith((" ", "\t")):
                raise AssertionError(
                    f"top-level statement touching {offender} inside the evaluated slice: {stripped}"
                )


def test_static_assets_contain_no_control_bytes():
    """A literal NUL makes git treat the file as binary, which silently kills
    diffs and `git grep` on the largest source file in the project."""
    for asset in (APP_JS, STYLES):
        raw = asset.read_bytes()
        assert b"\x00" not in raw, f"{asset.name} contains a literal NUL; use an escape"


def test_preregistration_is_loaded_on_both_entry_points():
    """It shipped wired only into the live-reload path, so the badge appeared
    only after a note changed on disk -- never on a freshly opened app."""
    source = APP_JS.read_text()
    for entry in ("async function init()", "async function refreshLabcoat()"):
        start = source.index(entry)
        body = source[start:source.index("\n}", start)]
        assert "loadPreregistration()" in body, f"{entry} never loads it"
