# Windows installer preview

## Install or repair

Keep Budget3D-Preview.exe and Studio.7z together. Run the EXE as the current
user with the app closed. On a first install, choose an empty local folder
or keep %LOCALAPPDATA%\Programs\Budget3D Studio Preview. Setup checks disk
space before extracting the SHA-256 verified archive. Rerun the same installer
to repair the registered installation in place. Windows Settings > Apps lists
the uninstaller. See [Phase 8](PHASE8.md) for sizing and repair behavior.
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
Budget3D Studio/resources/studio tree. Prepare the shared backend/.venv-shared
environment, third_party/ComfyUI and a Direct3D-V3 checkout with .runtime
and its compiled CUDA extension. The shared runtime is staged once as
studio/python for the API and every built-in worker.

    ./scripts/stage_preview.ps1 -Direct 'C:\path\to\ComfyUI-Direct3D-V3'
    ./scripts/test_installer.ps1

Each build writes releases/preview-*. Distribute only the EXE and archive
after release approval. The miniature test uses a dedicated registry key
and skips shortcuts. It exercises digest failure, installation,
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

## Phase 2 Model Management

In Settings > Model Management, choose a model folder and restart Studio.
Use default restores the original storage choice after restart. Changing the
folder never moves or deletes existing models. Select the previous folder
to use them again. Outputs and uploads stay in their existing location.
The app stores this preference in model-folder.txt in Electron userData.
BUDGET3D_DIRECT3D_MODELS remains an explicit per-engine override.

Download estimates include missing shared groups. They use approximate
whole-group sizes, so a partially installed model can need less bandwidth.
The free-space figure refers to the target volume. Allow additional room
for cached source files, DINOv3 conversion and temporary repair files.

Pause applies to direct HTTP file transfers, including mesh source files.
Resume requests a byte range with a strong ETag. If the server ignores
ranges, changes the validator or provides none, the file starts over.
Retry an interrupted installation using Download or Complete Install.
Conversion and repacking are cancellable and restart that step from scratch.

Verify & repair checks JSON and safetensors structure, compares SHA-256
records and reinstalls damaged files including shared dependencies. A file
without a record gets a local baseline after format validation. An upstream
SHA-256 is checked when supplied in the final X-Linked-Etag response header.
Local hashes detect later changes but do not authenticate the publisher.
Remove dependent models before uninstalling shared groups. Model removal
does not clear shared source caches.

For an isolated test from the installed resources/studio directory, invoke
python/python.exe -I -B with the absolute path to scripts/check_model_storage.py.
It uses a temporary custom directory and loopback HTTP fixture to install,
damage, repair and remove a small safetensors file.
