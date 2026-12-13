# Phase 7 · Windows GPU testing

## First milestone

Extract the test kit to a writable folder and close Studio.
Double-click Check-GPU.cmd to run an offline probe. The Phase 8 kit checks
the registered installation folder first, then uses the default when no
location is registered. Open gpu.json in the newly created folder.
No model download is needed.
The probe uses CUDA first regardless of the preference saved in the desktop UI.

## Hardware-specific checks

From PowerShell in the extracted kit, set the path to the installed runtime.
Use a fresh output directory for each run. The tool refuses to overwrite a run.

    $studio = "$env:LOCALAPPDATA\Programs\Budget3D Studio Preview\resources\studio"
    $python = "$studio\python\python.exe"
    & $python -I -B ./gpu_trial.py --studio $studio --target gtx --output ./gtx-check
    & $python -I -B ./gpu_trial.py --studio $studio --target radeon --output ./amd-check

The GTX check requires a CUDA device whose active name contains GTX.
The Radeon check prefers ROCm for this process only. NVIDIA fallback produces
expected_rocm and a nonzero exit. The tool checks the device selected by
Studio's runtime policy. It does not force a secondary NVIDIA device.

## Optional Low generation

Install Turbo and its shared models in Model Management first. Pass the
models directory shown in Settings, the parent of budget3d. Use an image
you can process locally. Replace the example paths and target as needed.

    & $python -I -B ./gpu_trial.py --studio $studio --target radeon --output ./amd-generation --models "D:\Studio Models" --image "D:\Images\sample.png"

This runs one Low Turbo job with seed 42, fast mode off and the selected
device's precision and memory policy. It uses the installed backend directly
and writes a PLY and companion metadata under the report folder on success.
Close Studio to avoid competing GPU jobs. No result is uploaded automatically.

- ready means the device probe passed. Generation is recorded as not_run.
- passed requires a completed job and a nonempty PLY with finite vertex
  attributes. Inspect the model visually before accepting output quality.
- Other statuses indicate a mismatch or failure. Check the target, driver,
  runtime, image and model installation. Share only gpu.json after reviewing
  its hardware and driver details. Keep model outputs and console logs private.

The first development check used the extracted Phase 6 backend and the
development Python environment on an RTX 5070. Physical GTX, supported
Radeon and clean Windows runs still need separate evidence.

## Phase 7 desktop preview

Open Settings > General > GPU diagnostics. Choose Current preference to
probe using the backend's startup preference, GeForce GTX for a GTX-only
result or Radeon ROCm for an AMD-first trial. Run check starts a separate
process and leaves the active engine and saved preference unchanged.
Restart Studio after changing the AMD preference. A CUDA fallback is
identified explicitly. Save JSON report downloads the probe result locally.
A runtime check never starts generation. Use the kit above for a PLY trial.

The diagnostic POST /api/gpu/check accepts current, gtx and radeon. It
rejects simultaneous GPU work with HTTP 409 and bounds the subprocess
duration. The packaged helper is resources/studio/scripts/gpu_trial.py.
The CLI also supports --target current and --stdout for probe-only JSON.

### Memory handling

The sequential sampler checks available VRAM before preprocessing. When
less than 4096 MiB is available for FP32 or 2560 MiB for native BF16, the
image encoders move to CPU. These thresholds are heuristics. The FP32
threshold includes headroom above the Phase 4 DINO measurement. If the
driver cannot report free memory, the existing device plan remains in use.
If GPU memory is exhausted after automatic CPU selection, the one allowed
retry reduces the token budget. Check cpu_encoder, memory_retry and budget
in the generation report. CPU encoding can increase system RAM and time.

### Verification

Run the backend unit suite, scripts/test_gpu_trial.py, and the frontend
storage test. After npm run build in frontend, run the hidden Electron
test with node_modules/electron/dist/electron.exe tests/gpu_check.cjs.
It uses a simulated Radeon fallback and verifies the downloaded JSON.
Real API probes were tested separately against the available devices.

### Development results, 2026-12-13

- 59 backend tests, six trial tests, the storage test and the Electron
  Settings simulation passed. The RTX 5070 returned ready for current,
  expected_gtx for GTX and expected_rocm with CUDA fallback for Radeon.
- The full isolated NSIS test used the test flag to suppress registry and
  shortcut changes. After a dropdown color adjustment, the final app.asar
  was copied into that installation. All 23 overlay files matched the final
  EXE. Empty-model health and loopback model install, repair and removal passed.
- The packaged trial used cached weights in a temporary Model Management
  layout, avocado.webp, an RTX 5070 and the Low Turbo 40% budget. After
  correcting a broken link in the test fixture, generation produced a Y-up
  PLY with 262144 finite vertices and no memory retry. The free-memory switch
  and retry were tested with simulated low memory, not a physical GTX.
- Pending external verification includes physical GTX and supported Radeon
  generation, clean Windows 11 installation and the Phase 6 release approvals.
  This preview is unsigned. No uncommitted Ideogram changes were packaged.
