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

CUDA cards reporting at least 5.5 GiB are eligible for experimental Low
generation after a successful runtime probe. Larger presets keep their
existing thresholds. ROCm eligibility is unchanged. The Phase 3 installer
predates these changes. Validate on physical 6 GB hardware before release.
The 4 GB tier remains blocked pending additional encoder memory reductions.
