# Windows installer preview

## Install or repair

Keep Budget3D-Preview.exe and Studio.7z together. Run the EXE as the current
user with the app closed. Setup checks the SHA-256 digest and extracts to
%LOCALAPPDATA%\Programs\Budget3D Studio Preview. Rerun the same installer to
restore packaged files. Windows Settings > Apps lists the uninstaller.
Uninstall removes files listed in the build manifest. Directories, runtime
caches, the installation marker, downloaded models and user outputs remain.
Back up work before testing any new release.

Use Settings > Model Management to install the desired models. Idol and Turbo
install a shared group containing DINOv3, the FLUX.2 VAE and Idol assets.
Turbo includes the LoRA. The first conversion needs network access and free
space for both original and converted weights. Uninstalling a preset keeps
shared files. Removing the shared group makes both presets incomplete.
Mesh engines require separate model downloads.

## Build from a prepared machine

Use PowerShell 7 from the checkout root with Node, npm ci in frontend,
electron-builder's cached NSIS 3.0.4.1 compiler and the local portable
Budget3D Studio/resources/studio tree. Prepare the backend/.venv-trellis
environment, third_party/ComfyUI and a Direct3D-V3 checkout with .runtime
and its compiled CUDA extension. Both venv base interpreters must exist.

    ./scripts/stage_preview.ps1 -Direct 'C:\path\to\ComfyUI-Direct3D-V3'
    ./scripts/test_installer.ps1

Each build writes releases/preview-*. Distribute only the EXE and archive
after release approval. The test uses an isolated miniature archive and
omits registry and shortcut changes. It exercises digest failure, installation,
repair, uninstallation and preservation of an extra file.

## Verification status

On the development RTX 5070 host the staged Python runtimes passed the
Budget3D health check, ComfyUI TRELLIS/Pixal3D worker check and Direct3D
CUDA extension import. ComfyUI warned about optimized operations needing
a newer CUDA build. Offline Turbo generation with local models and
test_images/avocado.webp produced a 262144-splat PLY at budget 0.125
with fast mode disabled. The model dependency test simulates downloads.

Before public release, validate the full installer on clean Windows 11 with
an NVIDIA driver and no developer tools. Check shortcuts, run the app, install
Turbo from the network and generate a PLY. Also generate GLBs with each mesh
engine and test refinement. Close the app, run repair, confirm outputs, then
uninstall via Settings and verify model and output preservation. Check
non-ASCII account names and long paths. Review dependency and model
redistribution rights and sign the installer. This internal build is unsigned.

The full Phase 1 archive also passed extraction and installed backend health
checks in an isolated folder on the build host. The test installer disabled
registry and shortcut writes. Its uninstaller removed the packaged payload
and kept the test user file. The in-place test left the uninstaller itself
and the marker. This test did not use a clean OS.

## Phase 2 storage in new builds

Fresh standalone installations use %LOCALAPPDATA%\Budget3D Studio\Data.
Model Management shows the models directory. The budget3d, mesh and
Direct3D-V3 subfolders separate the engine downloads. Uploads, outputs,
the Hub cache and mesh conversion cache also use the data root.

If an earlier standalone installation already has a model, upload, output
or hub directory, it keeps its original layout. No files are moved or deleted.
Development and older portable launches keep their previous defaults.
BUDGET3D_DATA_DIR can explicitly select a data root before launch. This
changes lookup paths without migrating data. BUDGET3D_DIRECT3D_MODELS
continues to override the Direct3D-V3 model path when set.

Run node --test frontend/tests/storage.test.cjs and the Python unittest
suite in backend/tests before building. The Phase 1 installer is unchanged.
