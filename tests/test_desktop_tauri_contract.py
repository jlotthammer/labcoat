from __future__ import annotations

import json
from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parents[1]
TAURI = ROOT / "desktop" / "src-tauri"


def test_tauri_crate_declares_desktop_plugins_and_sidecar():
    cargo = tomllib.loads((TAURI / "Cargo.toml").read_text())
    deps = cargo["dependencies"]
    assert "tauri" in deps
    assert "tauri-plugin-shell" in deps
    assert "tauri-plugin-dialog" in deps
    assert "tauri-plugin-store" in deps

    config = json.loads((TAURI / "tauri.conf.json").read_text())
    assert config["bundle"]["externalBin"] == ["binaries/labcoat-backend"]
    assert config["bundle"]["macOS"]["signingIdentity"] == "-"
    assert config["build"]["frontendDist"] == "../launcher"


def test_rust_backend_uses_sidecar_and_dev_override_without_shell_interpolation():
    source = (TAURI / "src" / "backend.rs").read_text()
    assert 'sidecar("labcoat-backend")' in source
    assert "LABCOAT_DESKTOP_DEV_BACKEND" in source
    assert ".args(" in source
    assert "CommandEvent::Stdout" in source
    assert "BackendEvent::HostReady" in source
    assert "BackendEvent::RepositoryReady" in source
    assert ".write(&bytes)" in source
    assert "sh -c" not in source
    assert "bash -c" not in source


def test_webview_capabilities_do_not_expose_shell_spawn():
    capability = json.loads((TAURI / "capabilities" / "default.json").read_text())
    assert capability["permissions"] == ["core:default"]


def test_macos_adhoc_build_disables_hardened_runtime_and_uses_labcoat_product_name():
    config = json.loads((TAURI / "tauri.conf.json").read_text())
    assert config["productName"] == "Labcoat"
    assert config["identifier"] == "org.labcoat.desktop"
    assert config["app"]["windows"][0]["title"] == "Labcoat"
    assert config["bundle"]["macOS"]["signingIdentity"] == "-"
    assert config["bundle"]["macOS"]["hardenedRuntime"] is False


def test_developer_id_overlay_reenables_hardened_runtime():
    overlay = json.loads((TAURI / "tauri.signed.conf.json").read_text())
    assert overlay["bundle"]["macOS"]["hardenedRuntime"] is True

