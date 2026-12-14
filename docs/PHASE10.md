# Phase 10 · Windows GPU validation

Extract Budget3D-GPU-Validation.zip into a writable folder. Open Windows
PowerShell 5.1 or later there. The launcher uses the registered Studio
installation or the default per-user location. Add -Installation 'D:\Studio'
to select a specific installed app folder. Use the Phase 8 final preview.
The kit does not install drivers, models or Python.

## Run a trial

Use one target per machine. A probe checks the active device without loading
model weights. A probe alone cannot pass generation review.

    .\windows_gpu_trial.ps1 -Target gtx
    .\windows_gpu_trial.ps1 -Target radeon

Install Turbo and shared weights in Studio Model Management. For Radeon,
configure the supported AMD runtime first. Close Studio. Supply the model
folder shown in Settings (the parent of budget3d) and an image you can use
locally. Replace the sample paths and run the matching command.

    .\windows_gpu_trial.ps1 -Target gtx -Models 'D:\Studio Models' -Image 'D:\Images\sample.png'
    .\windows_gpu_trial.ps1 -Target radeon -Models 'D:\Studio Models' -Image 'D:\Images\sample.png'

Each trial gets a unique subfolder in Results. Use -Destination to change
the parent. The generation trial runs Low Turbo with seed 42. A successful
trial produces gpu.json and outputs\trial.ply. Check the visual quality.
Treat outputs, metadata and source images as private. No automatic uploads
are performed. Keep the two original trial folders separate.

## Review both results

On a trusted local machine with Studio installed, replace the example paths.
Keep each outputs folder next to its gpu.json for full verification.

    .\windows_gpu_trial.ps1 -GTXReport 'D:\GTX\gpu.json' -RadeonReport 'D:\AMD\gpu.json' -VerifyOutputs

The local_ply mode checks reported hashes for Phase 8 gpu.py, pipeline.py
and runtime_policy.py, hashes both PLY files, checks finite vertex attributes
and compares vertex counts. It cannot authenticate hardware or certify the
entire build. Verify the installer separately using the Phase 9 kit.

Omit -VerifyOutputs for reports-only review if the original PLY files cannot
be shared. This mode also accepts older reports without hashes. The summary
records the mode and each result. A failed trial or review throws after saving
available results. No previous trial or summary is overwritten.

| Result | Follow-up |
| --- | --- |
| missing, unreadable, wrong_target | Provide the matching targeted gpu.json |
| expected_gtx, expected_radeon_rocm | Verify the active device and runtime |
| runtime_unavailable, invalid_device, engine_disabled | Inspect Studio GPU settings |
| probe_only, generation_incomplete | Check weights and run the full image trial |
| inconsistent_runtime, invalid_vertices, invalid_duration | Repeat the trial and inspect the report |
| unexpected_backend | Check the build and rerun with this kit |
| missing_ply, ply_mismatch, invalid_ply, vertex_mismatch | Restore the original trial folder or regenerate |
| missing_reader | Check the packaged Python environment |

## Maintainers

The standalone reports-only reviewer requires Python 3.10 or later. Its exit
codes are 0 for both reports passing, 1 for incomplete results and 2 for
argument or output errors. For --verify-outputs use Studio Python with NumPy
and plyfile. From the repository root run the following commands.

    python -B -m unittest discover -s scripts -p "test*gpu_trial*.py"
    python -I -B scripts/review_gpu_trials.py --gtx .\gtx\gpu.json --radeon .\amd\gpu.json --output .\summary.json
    Compress-Archive -LiteralPath scripts\windows_gpu_trial.ps1,scripts\gpu_trial.py,scripts\review_gpu_trials.py,docs\PHASE10.md -DestinationPath Budget3D-GPU-Validation.zip

## Development verification

Probes used the packaged base Python with the Phase 8 backend overlay.
The active RTX 5070 passed auto detection, failed the GTX target and was
detected as CUDA fallback for Radeon. The Radeon 740M was listed as an adapter.
The previous RTX output was rechecked for 262,144 finite vertices. Successful
GTX and Radeon pairs in unit tests are simulated. No new GPU generation was
performed. Physical GTX and supported Radeon generation, clean Windows
acceptance, publisher signing and redistribution approval remain pending.
