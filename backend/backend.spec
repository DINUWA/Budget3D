# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Budget3D Studio backend.
# Produces:  backend/dist/backend/backend.exe  (one-dir build — faster startup
# than one-file, and Electron can read the directory into extraResources).
#
# Build:
#   cd d:\MyProject\Budget3D
#   backend\.venv\Scripts\pyinstaller.exe backend\backend.spec

import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve()          # …/Budget3D/backend
VENV = ROOT / ".venv-shared"

block_cipher = None

# ── Hidden imports needed by FastAPI / uvicorn / starlette ──────────────────
hidden = [
    # uvicorn
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.http.httptools_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.protocols.websockets.websockets_impl",
    "uvicorn.lifespan",
    "uvicorn.lifespan.off",
    "uvicorn.lifespan.on",
    # starlette / fastapi internals
    "starlette.routing",
    "starlette.middleware.cors",
    "anyio",
    "anyio._backends._asyncio",
    "multipart",
    # numpy / plyfile / open3d
    "numpy",
    "plyfile",
    "open3d",
    "trimesh",
    # local backend modules
    "gpu",
    "pipeline",
    "trellis",
    "direct3d",
    "direct3d_helper",
    "ideogram",
    "model_manager",
    "model_transfer",
    "storage_paths",
    "mesh_export",
    "export_jobs",
    "ply_transform",
]

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=([(str(ROOT / name), "mesh_worker") for name in
            ("mesh_export.py", "splat_render.py", "texture_bake.py")]
           + [(str(ROOT / "direct3d_helper.py"), "backend")]
           + [(str(ROOT / "ideogram_worker.py"), "backend")]
           + [(str(ROOT / "trellis_worker.py"), "backend")]
           + [(str(ROOT.parent / "docs" / "BUDGET3D_RENDERER_LICENSE.txt"), "docs")]),
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # exclude the heavy ML stack — the subprocess (sample.py) uses the
        # project's own venv; we only need the FastAPI/uvicorn plumbing here.
        "torch", "torchvision", "torchaudio",
        "transformers", "diffusers", "accelerate",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,       # one-dir mode
    name="backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                   # UPX can break native extensions
    console=True,                # keep console for debugging; set False for silent
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="backend",              # output: backend/dist/backend/
)
