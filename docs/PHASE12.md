# Phase 12 · Desktop setup and installer experience

## First launch

The desktop shows a two-step setup dialog the first time a profile opens this
version. Existing profiles without a setup flag will see it once as well.
Skip setup or Escape dismisses it. Reopen it from Settings > General >
Studio setup. The language and completion flag are saved locally. Model
selection applies to the current session.

1. Choose English or Sinhala. The dialog uses the existing runtime check,
   reports GPU and memory, and shows the recommended 3DGS quality when
   available. An unavailable runtime leads to General settings.
2. Select a supported workflow. TRELLIS.2 needs its mesh runtime. Low 3DGS
   uses Idol-Turbo and higher presets use Idol. The dialog shows the model
   manager's download estimate and available space when reported. Conversion
   and temporary files may require additional space.

Installed models open the workspace. Other selections lead to Model
Management with the chosen entry first. Users explicitly start downloads.
Setup never requests a model installation, removal or repair.

## Verification

From frontend, build the renderer and run the hidden Electron test.

    npm run build
    .\node_modules\.bin\electron.cmd tests\first_run.cjs

The test uses a temporary profile and simulated HTTP responses. It checks
language persistence, navigation, a low-space warning, a missing runtime,
an installed model, a mesh selection and the absence of mutation requests.
It also checks the diagnostics export, cancellation and reset. Run
`tests/gpu_check.cjs` with Electron for the separate GPU check report.

## Windows preview setup

Keep Budget3D-Preview.exe and Studio.7z in the same folder. Close Studio
before running setup or repair. The installer checks free space, verifies
the runtime archive, extracts the app and runtimes, installs the desktop
update and checks Radeon compatibility. Eligible systems can opt in to
the experimental ROCm download. The Windows Apps entry shows the preview
version and a size estimate including the setup allowance. Optional
downloads and user files are outside that estimate.

The splash screen indicates startup activity and respects reduced motion.
In Settings > General, Save diagnostics saves a JSON snapshot of backend
availability, GPU and driver details, model IDs, status and free space.
No support upload occurs. Reset preferences asks for confirmation before
switching to English and reopening setup. The packaged app also clears
the preferred AMD flag for the next launch. Model storage and work files
are preserved. After a folder change, restart before installing, resuming,
repairing or removing models.

## Verification on the development machine

- 78 backend tests, 13 GPU trial tests and 4 desktop readiness/storage tests passed.
- Both renderer tests passed using simulated responses in Electron.
- `scripts/test_installer.ps1` passed the wizard, repair, Apps metadata,
  insufficient space, damaged or missing archive, occupied folder, locked
  files, long paths, partial uninstall and preservation checks.
- `scripts/check_model_storage.py` serves a generated safetensors sample
  over loopback. It pauses a real transfer, checks a nonzero HTTP range on
  resume, compares the complete bytes, corrupts a byte, repairs and removes
  the test file. No production model or account is required.

The full archive and desktop update were installed in a separate directory
using a test build with an isolated registry key and no shortcuts. The
installed app.asar matched the payload. The first-run test also passed
against the renderer extracted from the final preview installer. The
bundled Python runtime passed the inventory, backend and model storage
checks. The sample resumed at byte 2097152. The test waits for client
progress before pausing because server writes can finish before the first
chunk reaches disk.

The installed app opened and detected an RTX 5070 with CUDA and 11.9 GiB.
A 30-second health probe timed out during concurrent checks. A separate
launch with a 180-second probe limit passed and the backend closed on exit.
No generation with real weights was exercised. The inventory includes 278
Python distributions. The metadata for comfy-aimdo 0.6.0 has no license
label and needs review before distribution.

## Preview artifacts

Build with `scripts/package_phase3.ps1` using the pinned runtime and base
manifest. Check the two files with `scripts/check_release.ps1 -Preview`.
The Phase 12 preview passed the local integrity check with SHA-256 values

    Budget3D-Preview.exe  2E221E1499221131AE7C797BE9244070DA0E44C8AD8962E155408DB671AD0412
    Studio.7z             73CAD29DDFBB9D63C4ADDA008E4D99B252B84940C4D082719DF32F35A81F34BC

This build is unsigned and for internal evaluation. Clean Windows testing,
physical GTX and supported Radeon generation trials, signing and commercial
distribution clearance remain outstanding.
