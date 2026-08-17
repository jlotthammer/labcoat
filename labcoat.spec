# PyInstaller specification for the self-contained Labcoat desktop sidecar.

import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

signing_identity = os.environ.get("APPLE_SIGNING_IDENTITY")
if not signing_identity or signing_identity == "-":
    signing_identity = None

datas = collect_data_files("labcoat", includes=["static/*"])
hiddenimports = (
    collect_submodules("uvicorn.protocols")
    + collect_submodules("uvicorn.lifespan")
    + collect_submodules("uvicorn.loops")
)

a = Analysis(
    ["src/labcoat/desktop_backend.py"],
    pathex=["src"],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="labcoat-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    codesign_identity=signing_identity,
)
