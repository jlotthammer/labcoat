from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "labcoat" / "static"


def test_brand_mark_is_labcoat_and_synchronized_everywhere():
    canonical = ROOT / "assets" / "labcoat-mark.svg"
    web = STATIC / "labcoat-mark.svg"
    launcher = ROOT / "desktop" / "launcher" / "labcoat-mark.svg"
    app_icon = ROOT / "desktop" / "app-icon.svg"

    for path in [canonical, web, launcher, app_icon]:
        assert path.is_file(), path

    canonical_text = canonical.read_text()
    assert "labcoat-mark" in canonical_text
    assert "flask" not in canonical_text.lower()
    assert "beaker" not in canonical_text.lower()
    assert canonical_text == web.read_text() == launcher.read_text() == app_icon.read_text()

    launcher_html = (ROOT / "desktop" / "launcher" / "index.html").read_text()
    web_html = (STATIC / "index.html").read_text()
    assert 'src="labcoat-mark.svg"' in launcher_html
    assert 'src="/static/labcoat-mark.svg"' in web_html

