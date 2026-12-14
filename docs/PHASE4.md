# Phase 4 low-memory trial

The sequential Idol worker releases each image network before starting the
next one. It logs PyTorch peak allocated and reserved memory per stage.
Run with --vram-limit-mib 5120 to reproduce the allocator ceiling. This
option only affects the sampler process and excludes driver memory.

RTX 5070, CUDA 12.8, avocado.webp, Turbo, FP32 compatibility mode, 40%
budget, seed 42. The Y-up PLY contained 262144 finite vertices.

| Stage | Peak allocated MiB | Peak reserved MiB |
| --- | ---: | ---: |
| Background removal | 436.2 | 444 |
| DINOv3 | 3638.1 | 3888 |
| VAE | 2942.6 | 3516 |
| Sampling | 1994.4 | 2338 |
| Decoding | 787.7 | 1030 |

## 4 GB trial and recovery

The experimental Low preset accepts CUDA devices reporting at least
3.5 GiB after the runtime probe. Below 5.5 GiB, DINOv3 and FLUX.2 VAE
run on CPU in FP32, with their feature tensors transferred to the GPU.
This trades system RAM and processing time for lower VRAM consumption.
BiRefNet, sampling and decoding still require GPU acceleration.
Higher quality presets, ROCm eligibility and mesh worker limits are unchanged.

The same Low test with --cpu-encoder --vram-limit-mib 3072 peaked at
1995.2 MiB allocated and 2344 MiB reserved during sampling. CPU encoding
and direct GPU encoding may differ numerically. These tests use an RTX
5070 with an allocator ceiling. No physical 4 GB or 6 GB GTX was available.

After a GPU out-of-memory error, Idol retries once in a new worker with
CPU encoding and fast compilation disabled. If already using CPU encoding,
it halves the token budget down to 6.25% and records requested_budget and
budget in the job settings. At that floor it stops. Cancellation and other
failure types do not restart the worker.

With a 3072 MiB allocator ceiling the initial GPU attempt ran out of memory
at DINOv3. The automatic CPU retry kept the 40% budget and returned the
same SHA-256 as the direct CPU encoding test, with 262144 finite vertices.

## Packaging

Use scripts/package_phase3.ps1 with the unchanged Phase 2 archive and
base manifest as described in PHASE3.md. Run Budget3D-Preview.exe beside
Studio.7z. This unsigned preview does not include a separate legacy CUDA
build. A successful runtime probe and sufficient system RAM are required.
