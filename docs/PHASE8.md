# Phase 8 Ã‚Â· Windows setup

## Install or repair

The Phase 8 preview uses the verified Phase 7 application and runtime.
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

## Troubleshooting

Close Studio before repair or removal. Setup checks the main executable
for conflicting access before modifying managed files. A separate lock
on another file can still interrupt the operation. If removal is incomplete,
release any file locks and run the uninstaller again. The registration and
uninstaller remain available after a failed file deletion.

| Exit code | Action |
| --- | --- |
| 10, 16 | Put the matching Studio.7z beside Setup and verify the download. |
| 11, 12 | Free space or select a drive whose free space can be queried. |
| 13 | Select a new empty directory. Leave unrelated user files in place. |
| 14, 15 | Close Studio and check write permissions. |
| 17, 18, 19 | Check disk space and locks, then rerun Setup in the same folder. |
| 20 | Check the current user's registry access and repair in place. |
| 21, 22 | Verify the managed installation and repair before removing it. |
| 23 | Close processes using the remaining files and retry removal. |

## Verification

Run scripts/test_installer.ps1 from PowerShell 7. The miniature fixture checks
space calculation, missing and corrupt archives, nonempty folders, nested
paths, locked executables, overlay repair and recovery from partial removal.
The wizard test drives the actual NSIS directory control with a Sinhala
folder name containing spaces. It verifies the page appears only on first
installation, repair restores a damaged file and uninstall removes the test
registration. These automated runs suppress shortcuts and isolate registration
under a unique HKCU test key. Production builds omit the automation code.

## Full preview results on the development PC

- Tested the full runtime in a separate custom path with isolated registration.
  Repair ignored a conflicting destination, restored a deliberately damaged
  notice and preserved an extra file. All 23 overlay files matched after repair.
- Backend health, four mesh runtime checks, the local model download, repair
  and removal fixture, and the RTX 5070 probe passed. Generation was outside
  this installer test.
- The initial removal left three deep PyTorch headers. The corrected build
  uses extended Windows paths for manifest deletion. A new full installation
  contained all 91,676 listed files, including 20 paths of at least 260
  characters. After removal, zero listed files remained. The in-place test
  retained its uninstaller, the installation marker and the sample user file.
- The unmodified release archive and the final unsigned preview passed the
  preview integrity checks. The production overlay matched the tested files.
  The wizard test used a small package. Full runtime tests were silent.

The development host did not have a clean Windows 11 VM or Windows Sandbox.
Before public distribution verify a fresh OS, normal shortcuts and the real
Windows Apps entry. Include repair and removal after launching Studio.
The [Phase 6 release checks](PHASE6.md) and physical GTX and Radeon trials
still apply. This build retains the Phase 7 application and model workflow.
