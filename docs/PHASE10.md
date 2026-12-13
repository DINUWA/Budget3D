# Phase 10 · GTX and Radeon generation reports

## First milestone

Review one targeted Turbo generation report per GPU family. Follow the
[GPU testing guide](PHASE7.md) on the two test systems. Use the same preview
build on both and record its identity separately. Select gtx or radeon
explicitly and supply both the image and models folder. Check-GPU.cmd runs
a probe only. Install weights through Model Management as usual.

From the repository root, run the reviewer with Python 3.10 or later.
It uses only the standard library. Choose a new output file in an existing
directory or omit --output to print the summary only.

    python -I -B scripts/review_gpu_trials.py --gtx .\gtx-generation\gpu.json --radeon .\amd-generation\gpu.json --output .\gpu-review.json

Exit code 0 means both reports describe successful generation. Code 1 means
one or both results need attention. Code 2 indicates a command or output
error. The reviewer never overwrites an existing report. It reads the two
local JSON files without loading models, starting Studio or uploading data.

| Result | Follow-up |
| --- | --- |
| missing, unreadable, wrong_target | Provide the correct targeted gpu.json for each run |
| expected_gtx, expected_radeon_rocm | Check the active GPU and runtime on the test PC |
| runtime_unavailable, invalid_device, engine_disabled | Inspect the local GPU probe and engine availability |
| probe_only, generation_incomplete | Check Turbo weights and run the full image trial |
| inconsistent_runtime, invalid_vertices, invalid_duration | Inspect the original report and repeat the trial |

The reviewer checks the reported device name and runtime, engine availability,
fallback flag, generation status, elapsed time and vertex count. It cannot
authenticate hardware, verify the build or reopen the PLY from a JSON report.
Keep original reports and inspect output quality separately.

## Development checks

    python -B -m unittest discover -s scripts -p "test*gpu_trial*.py"

The archived RTX 5070 probes correctly failed the GTX and Radeon checks.
The successful automatic RTX Turbo report also failed the explicit GTX target
check. Passing GTX and Radeon fixtures are simulated. Physical results, the
[clean Windows trial](PHASE9.md) and [release approvals](PHASE6.md) are pending.
