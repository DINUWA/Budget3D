# Phase 7 · Windows GPU testing

## First milestone

Extract the test kit to a writable folder and close Studio. With the default
Phase 6 preview installation, double-click Check-GPU.cmd to run an offline
probe. Open gpu.json in the newly created folder. No model download is needed.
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
