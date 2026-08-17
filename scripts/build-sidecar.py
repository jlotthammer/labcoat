#!/usr/bin/env python3
"""Build and stage the target-specific Labcoat Tauri sidecar."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys


def sidecar_filename(target: str) -> str:
    extension = ".exe" if "windows" in target else ""
    return f"labcoat-backend-{target}{extension}"


def detect_target() -> str:
    try:
        return subprocess.check_output(
            ["rustc", "--print", "host-tuple"], text=True
        ).strip()
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(
            "could not detect Rust target; install Rust or pass --target explicitly"
        ) from exc


def pyinstaller_command(project_root: Path, distpath: Path) -> list[str]:
    workpath = project_root / "build" / "pyinstaller-work"
    return [
        "pyinstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(distpath),
        "--workpath",
        str(workpath),
        str(project_root / "labcoat.spec"),
    ]


def build(project_root: Path, target: str) -> Path:
    distpath = project_root / "build" / "sidecar" / target
    distpath.mkdir(parents=True, exist_ok=True)
    subprocess.run(pyinstaller_command(project_root, distpath), cwd=project_root, check=True)

    source_name = "labcoat-backend.exe" if "windows" in target else "labcoat-backend"
    source = distpath / source_name
    if not source.is_file():
        raise RuntimeError(f"PyInstaller did not produce expected binary: {source}")

    binary_dir = project_root / "desktop" / "src-tauri" / "binaries"
    binary_dir.mkdir(parents=True, exist_ok=True)
    destination = binary_dir / sidecar_filename(target)
    shutil.copy2(source, destination)
    if "windows" not in target:
        destination.chmod(destination.stat().st_mode | 0o111)
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", help="Rust target triple; defaults to rustc host tuple")
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parents[1]
    target = args.target or detect_target()
    destination = build(root, target)
    print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
