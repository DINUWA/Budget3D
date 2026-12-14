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

## Desktop startup and memory

Electron now waits for an instance-specific response from /api/ready. It
opens the UI as soon as the API is listening. The UI requests health and
GPU details independently. A stalled request is retried and an exited
backend or a three-minute deadline ends the wait. Ship the updated Electron
files and backend together.

Windows adapter discovery runs concurrently with the first runtime probe.
The standalone Windows backend probes PyTorch in a short-lived interpreter
and caches the result. In two standalone gpu_info measurements, the parent
process retained 20.9–21.0 MiB RSS after detection compared with 973.8–973.9
MiB at commit 8a24a4b. This excludes the temporary probe and the desktop UI.

The desktop test used an isolated profile, the packaged base runtime,
the existing Phase 8 renderer and instrumented Electron entry points. It
timed launch to local page load, then completion of health and GPU requests.
The original 20-second retry window expired once during heavy disk activity.
After one updated warm-up (5.70 s to page load, 51.32 s through GPU checks),
the following four launches completed on the development PC.

| Launch | Local page loaded | Health and GPU returned |
| --- | ---: | ---: |
| Previous 1 | 23.66 s | 23.87 s |
| Updated 1 | 3.27 s | 16.83 s |
| Updated 2 | 3.40 s | 9.32 s |
| Previous 2 | 8.14 s | 8.27 s |

The UI opened earlier in both comparisons. GPU readiness varied with
system load. Page load does not imply immediate generation availability.

## Low memory and AMD

Sequential sampling accounts for the testing ceiling when choosing CPU
encoding. It releases sampler and decoder references between stages.
Jobs record the largest reported allocation and reservation separately
as peak_allocated_mib and peak_reserved_mib. These are PyTorch measurements.

Two offline FP32 Turbo runs on an RTX 5070 used existing managed weights,
a local test image, a 40% budget and seed 42. Each produced a PLY with
262,144 vertices and finite attributes. Elapsed time includes loading.

| Allocator ceiling | Image encoders | Peak allocation | Peak reservation | Elapsed |
| --- | --- | ---: | ---: | ---: |
| 3072 MiB | CPU | 1994.1 MiB | 2464 MiB | 440.4 s |
| 5120 MiB | GPU | 3638.1 MiB | 3900 MiB | 294.9 s |

The allocator limits leave room for non-PyTorch memory in 4 GB and 6 GB
trials. They cannot simulate an older card's instruction support or driver.
On hybrid AMD systems, working discrete Radeon adapters take priority over
larger shared-memory adapters. The test ceiling applies to the selected HIP
index. Malformed or incompatible external probes fall through to the next
runtime. Physical GTX and supported Radeon tests are still required. The
Phase 10 strict reviewer pins Phase 8 code and needs a new reviewed hash
set for a future release.

## Worker lifecycle and recovery

Idol and Turbo stage partial files in private subdirectories. Only a
successfully converted PLY is published. A failed conversion now reports
an error. A retry discards its own earlier partial output. Cancellation
during launch or conversion prevents publication. Normal failure and
cancellation clean the staging directory. A forced exit can leave a private
directory, which restart recovery ignores. Existing user files are not swept.

On Windows the backend assigns sampler, TRELLIS, Pixal3D and Direct3D workers
to a kill-on-close job object. This releases workers if the backend crashes.
Hosts that prohibit nested job objects log a warning and retain ordinary
cancellation. Tests cover a real silent child, abrupt parent exit, queued
and late cancellation, failed retries, partial meshes and invalid PLYs.

## Verification

Run the following from the repository root with the backend dependencies
installed. The Phase 11 source snapshot passed 78 backend tests, 13 GPU
trial tests and four Node tests. The development working tree also passed
81 backend tests including separate local changes. No installer was rebuilt.

    python -B -m unittest discover -s backend/tests
    python -B -m unittest discover -s scripts -p "test*gpu_trial*.py"
    node --test frontend/tests/readiness.test.cjs frontend/tests/storage.test.cjs
