# Phase 8 · Windows setup

## First milestone

The first Phase 8 preview uses the verified Phase 7 application and runtime.
Only Setup and the optional GPU kit change. Close Studio, put Studio.7z beside
Budget3D-Preview.exe and run Setup as the current user. Select an empty,
writable local folder on first installation. Prefer a short path because
Python packages contain deeply nested directories.

Setup records InstallLocation under the current user's Budget3DStudioPreview
uninstall entry. A subsequent repair reuses that location if the managed
marker exists. For older default installations it checks the marker and
uninstaller at the default path. Repair skips the directory page and the
fresh-install space check because it overwrites existing files. Leave room
for replacement files. Changing the application folder does not migrate
existing data or change the model directory. Use Settings for model storage.

The Phase 7 runtime and overlay require an estimated 18.24 GiB on first
installation. The build reads unpacked sizes from 7-Zip, includes overlay
files, allows 4 KiB per entry and adds 64 MiB for overhead. The directory
page also accounts for NSIS files. Allocation units, quotas and concurrent
writes can affect actual available space. This estimate excludes the
installer download, optional Radeon runtime, caches, models and outputs.

## Verification

Run scripts/test_installer.ps1 from PowerShell 7. The small silent fixture
checks size calculation, low-space rejection, occupied-folder preservation,
archive corruption, a custom folder with spaces, repair and uninstall.
It uses a simulated free-space value only in the low-space test binary.
Test installers skip shortcut and registry writes.

Still pending are interactive directory selection, registered custom-path
repair, and clean Windows validation of the full preview. The [Phase 6
release checks](PHASE6.md) and physical GTX and Radeon trials still apply.
