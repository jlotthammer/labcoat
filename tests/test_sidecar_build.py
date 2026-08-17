from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build-sidecar.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("build_sidecar", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sidecar_filename_uses_tauri_target_suffix():
    module = _load_module()
    assert module.sidecar_filename("aarch64-apple-darwin") == "labcoat-backend-aarch64-apple-darwin"
    assert module.sidecar_filename("x86_64-pc-windows-msvc") == "labcoat-backend-x86_64-pc-windows-msvc.exe"


def test_build_command_uses_project_spec_and_clean_output(tmp_path: Path):
    module = _load_module()
    command = module.pyinstaller_command(ROOT, tmp_path)
    assert command[:3] == ["pyinstaller", "--noconfirm", "--clean"]
    assert str(ROOT / "labcoat.spec") in command
    assert "--distpath" in command
    assert str(tmp_path) in command


def test_pyinstaller_spec_collects_labcoat_static_assets():
    text = (ROOT / "labcoat.spec").read_text()
    assert "collect_data_files" in text
    assert '"labcoat"' in text
    assert "desktop_backend.py" in text


def test_pyinstaller_spec_uses_real_developer_id_only_when_present():
    spec = (ROOT / "labcoat.spec").read_text()
    assert "APPLE_SIGNING_IDENTITY" in spec
    assert "codesign_identity" in spec
    assert 'signing_identity == "-"' in spec
