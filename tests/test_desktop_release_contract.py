from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_desktop_dev_config_does_not_require_frozen_external_sidecar():
    import json

    config_path = ROOT / "desktop" / "src-tauri" / "tauri.dev.conf.json"
    assert config_path.is_file()
    config = json.loads(config_path.read_text())
    assert config["bundle"]["externalBin"] == []

    dev = (ROOT / "scripts" / "run-desktop-dev.sh").read_text()
    assert "--config tauri.dev.conf.json" in dev


def test_codesign_hardened_detection_reads_flags_not_runtime_version():
    import importlib.util

    script = ROOT / "scripts" / "smoke-desktop-bundle.py"
    spec = importlib.util.spec_from_file_location("smoke_desktop_bundle", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    adhoc = """CodeDirectory v=20500 size=123 flags=0x2(adhoc) hashes=3+2 location=embedded\nRuntime Version=15.1.0\n"""
    hardened = """CodeDirectory v=20500 size=123 flags=0x10002(adhoc,runtime) hashes=3+2 location=embedded\nRuntime Version=15.1.0\n"""
    assert module.has_hardened_runtime(adhoc) is False
    assert module.has_hardened_runtime(hardened) is True

