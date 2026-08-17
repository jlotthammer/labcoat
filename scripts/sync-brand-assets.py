#!/usr/bin/env python3
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "labcoat-mark.svg"
TARGETS = [
    ROOT / "src" / "labcoat" / "static" / "labcoat-mark.svg",
    ROOT / "desktop" / "launcher" / "labcoat-mark.svg",
    ROOT / "desktop" / "app-icon.svg",
]

def main() -> int:
    if not SOURCE.is_file():
        raise SystemExit(f"missing canonical brand asset: {SOURCE}")
    for target in TARGETS:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE, target)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
