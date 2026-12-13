# Phase 5 · Experimental Radeon support for Windows 11

## Install or repair

Keep Budget3D-Preview.exe beside Studio.7z. Close Studio and run Setup
interactively. On eligible adapters, accept the optional Radeon download.
Silent installs skip it. The installer leaves GPU drivers alone. Use the
[AMD Windows instructions](https://rocm.docs.amd.com/projects/radeon-ryzen/en/docs-7.2.1/docs/install/installrad/windows/install-pytorch.html)
for the required 26.2.2 driver. The download needs internet access to AMD and
PyPI, several GB of temporary space and additional space for the installed stack.
Model weights remain separate in Settings > Model Management.

The prompt uses the discrete cards in the [AMD 7.2.1 Windows matrix](https://rocm.docs.amd.com/projects/radeon-ryzen/en/docs-7.2.1/docs/compatibility/compatibilityrad/windows/windows_compatibility.html).
Setup checks Windows build and display adapter names. It cannot verify
the driver package version from the display name. The Radeon 740M is
outside the installer list.

The bundled Python 3.12 standard library is copied into a separate per-user
folder under `%LOCALAPPDATA%\Budget3D Studio\runtimes`. Setup installs ROCm
7.2.1 and AMD's PyTorch 2.9.1 and torchvision 0.24.1 builds there. It publishes
`rocm-7.2.1.txt` only after a successful probe. A repair reuses a passing
environment. Failed setup preserves any earlier selection. App removal leaves
this folder in place. To reclaim the space after uninstalling Studio, remove
only the AMD runtime folders you no longer need and their matching marker.

## Choose a GPU

CUDA takes priority by default. In Settings, enable **Prefer AMD after restart**
and fully restart Studio to try Radeon first. A failed startup probe falls
back to CUDA when available. Jobs already in progress never migrate.
An explicit `BUDGET3D_ROCM_PYTHON` absolute interpreter path overrides the
managed path. `BUDGET3D_PREFER_ROCM=1` forces AMD-first probing.

Studio tests matrix multiplication, attention and half-precision convolution.
It chooses the largest passing HIP device reporting at least 7.5 GiB and
passes its index to the sampler. Start with Low (Turbo). Idol and Turbo use
sequential FP32 sampling, PyTorch SDPA, CPU DINOv3 and VAE encoding, and GPU
background removal and decoding. TRELLIS.2, Pixal3D and Direct3D V3 require
the bundled CUDA stack. Disable the preference and restart to use those
tools on a compatible NVIDIA card.

## Release validation

Before promoting Radeon support beyond preview, use a listed Windows 11
card to verify a fresh install and repair, check the selected adapter in
Settings, download weights in the app, then generate and inspect PLY outputs
from both Turbo and Idol. On a dual-GPU system also switch back to CUDA
and verify the mesh tools. Automated routing tests use simulated HIP devices.
