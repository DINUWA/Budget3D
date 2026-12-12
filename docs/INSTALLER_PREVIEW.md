# Windows installer preview

From the checkout root, use PowerShell 7 with Node, frontend dependencies
installed via npm ci, and electron-builder's cached NSIS 3.0.4.1 compiler.
Run `./scripts/stage_preview.ps1`. Each build creates a new releases/preview-*
directory. It needs the local portable Budget3D Studio/resources/studio tree
with Python, Budget3D and idol-sdk. A Git checkout alone is insufficient.

Keep Budget3D-Preview.exe and Studio.7z together in a fresh folder.
Only run trusted builds. This unsigned internal preview checks the payload
hash and installs for the current user under LocalAppData/Programs.
It refuses to overwrite an existing preview. To remove it, close the app,
save models, uploads and outputs elsewhere, then remove the preview folder
and its shortcuts. The staging app and ui folders are build intermediates.

This build tests app startup and the base Python runtime. It does not install
the separate mesh engines, handle upgrades or provide an uninstaller.
Budget3D still needs managed DINOv3 and FLUX.2 assets for clean-machine
generation. Before distributing, review all bundled code and model licenses,
sign the installer and test installation and removal on a clean Windows VM.
