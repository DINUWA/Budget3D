# Phase 3 GPU selection

Keep Budget3D-Preview.exe beside the original Phase 2 Studio.7z. The new EXE
checks the archive hash and installs the updated UI and Python files over the
base payload. Run with Studio closed. The build remains an unsigned preview.

## How to read Settings

Windows reports all display adapters and driver versions. The runtime entry
shows the GPU that executed a PyTorch matrix multiplication. Detection runs
once per backend launch. Restart after changing drivers or runtimes.

The bundled runtime gets first priority. If its device fails the probe,
Studio tries BUDGET3D_CUDA_PYTHON then BUDGET3D_ROCM_PYTHON. Each variable
must be the absolute path of a trusted python.exe with a hardware-compatible
PyTorch build and the Budget3D sampler dependencies installed. Studio runs
the external interpreter with a dependency and matrix probe before selecting
it. This build does not distribute ROCm or a second legacy CUDA stack.

- Standard NVIDIA path uses native BF16 blocks after an actual BF16 probe.
- Idol runs preprocessing, sampling and decoding separately on smaller
  cards (under 8.5 GiB) and optional runtimes. Fast compilation is disabled.
- Without native BF16, Idol defaults to Low and uses FP32 for the DINO
  encoder, VAE computation and denoiser blocks. BiRefNet still uses FP16.
  This experimental route requires at least 7.5 GiB reported VRAM.
- Current TRELLIS, Pixal3D and Direct3D workers are restricted to the
  bundled CUDA route with native BF16. Below 10.5 GiB TRELLIS and Pixal3D
  request host memory offload. Direct3D uses its own worker.
- GPU eligibility and model installation are independent checks. Available
  VRAM during a job, driver versions and worker extensions can still prevent
  a particular request from running.

## Verification and limits

The RTX 5070 host also reported a Radeon 740M. A forced FP32 sequential
Turbo run on the NVIDIA device used avocado.webp at budget 0.125 and
produced a PLY with 262144 finite vertices. Peak PyTorch allocation was
6680 MiB. This is one measurement, not an upper bound or a speed benchmark.
The legacy and ROCm routing tests simulate devices. Physical GTX and AMD
generation, clean Windows testing and release signing remain outstanding.

## Build

On the prepared build machine place the verified Phase 2 Studio.7z and
its files.txt (renamed base-files.txt) in a new staging folder. With the
frontend dependencies and cached NSIS compiler available, run
`./scripts/package_phase3.ps1 -Stage <staging-folder>`. Ship only the
new EXE and Studio.7z for internal testing. The -TestInstall switch omits
shortcut and registry writes.
