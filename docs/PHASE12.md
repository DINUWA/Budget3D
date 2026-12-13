# Phase 12 · Desktop setup and installer experience

## First milestone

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
The first milestone changes the desktop renderer only. Installer revisions,
live model transfer checks, settings reset and final packaging are pending.
