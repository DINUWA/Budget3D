# Phase 11 · Optimization and stability

## First milestone · PLY orientation

Idol and Turbo convert generated splats to Y-up before publishing results.
The conversion now uses a copy-on-write mapping for eligible binary data.
Quaternion normalization processes up to 32,768 vertices at a time.
Files without rotation attributes can finish successfully. Conversion
retains comments and additional elements. Each write uses its own temporary
file beside the destination, closes it before replacement and removes it
on handled errors. Forced process termination can still leave temporary files.

Run the focused checks from the repository root with the backend environment.

    python -B -m unittest discover -s backend/tests -p test_ply_transform.py
    python -B -m unittest discover -s backend/tests -p test_recovery.py

### Local measurements

Compared commit 2c68397 and this change on independent temporary copies of
the archived Phase 7 Turbo trial.ply. Each measurement used a new Windows
Python process with dependencies loaded before timing make_y_up. Peak
working set includes the Python process and imports. All 17 fields matched
exactly for all 262,144 vertices in both comparisons.

| Run | Previous time | Updated time | Previous peak | Updated peak |
| --- | ---: | ---: | ---: | ---: |
| 1 | 8.315 s | 0.065 s | 78.50 MiB | 49.42 MiB |
| 2 | 5.218 s | 0.042 s | 78.39 MiB | 49.41 MiB |

These figures cover only the CPU conversion step on one model. GPU memory
usage, inference time and application startup require separate measurements.

## Remaining work

- Check cancellation during sampler startup, output processing and retries.
- Verify release of worker handles and partial files after failure or cancellation.
- Profile startup, RAM and VRAM during generation and recovery.
- Validate low-memory settings on physical 4 GB and 6 GB GTX cards and test
  supported Radeon devices with the Phase 10 kit.
