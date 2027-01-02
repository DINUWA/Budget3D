# Textured mesh export

The mesh exporter uses only **Multi-View Rendering + TSDF Fusion + Photometric
UV Texture Baking**. SuGaR is not included.

After generating an object, use **Build textured mesh** below the splat viewer.
Choose quality, texture resolution, triangle target and GLB or OBJ. Wait for the
progress indicator, then download. OBJ downloads as a ZIP: extract all files
together before importing `model.obj`. GLB embeds its PNG texture and material.
The triangle target is an upper target, not an instruction to subdivide a sparse mesh.

## Setup

Use the existing CUDA PyTorch environment and install the backend requirements:

```powershell
backend\.venv-shared\Scripts\python.exe -m pip install -r backend\requirements-shared.txt
backend\run_dev.bat
```

No gsplat, SuGaR, COLMAP, CUDA compiler, Blender or WSL installation is required.
The rasterizer is adapted from BudgetAny's MIT implementation (license in
`BUDGET3D_RENDERER_LICENSE.txt`). Mesh computation runs in a separate process
using the same Python interpreter as the development/portable backend. Frozen
builds use the shared `backend/.venv-shared` interpreter, like model generation,
and bundle the three mesh worker scripts via `backend.spec`.

## Pipeline

1. Read activated Gaussian positions, SH DC colors, opacity, scales and unit
   quaternions from PLY. Preserve the final Y-up coordinates; do not rotate again.
2. Render Fibonacci-sphere views, including top and bottom, using anisotropic
   Gaussian covariance projection and front-to-back alpha compositing. RGB,
   expected camera-z depth and depth variance share the same visibility weights.
3. Reject low-alpha, high-variance, silhouette-edge and invalid depth pixels.
   Fuse the remaining depths into a bounded Open3D UniformTSDFVolume. This avoids
   a reproducible empty-output problem in ScalableTSDFVolume on this Windows build.
4. Extract the zero-crossing mesh, remove tiny floating fragments, simplify and
   compute normals. Preserve larger disconnected object parts.
5. Generate an xatlas UV atlas. Project surface texels into RGB views with
   front-facing, Gaussian-depth and mesh-raycast visibility checks.
6. Solve weighted photometric least squares in linear color, then apply a Huber
   reweighting pass. Fill unseen texels within each UV chart and extend gutters.
   Report the actual observed texture coverage and warnings for filled texels.
7. Write textured GLB, or ZIP with relative OBJ/MTL/PNG references. Publish files
   atomically; cache by source bytes, settings and worker source code.

| Quality | Views | Render resolution | TSDF resolution |
|---|---:|---:|---:|
| Draft | 24 | 256 × 256 | 128³ |
| Standard | 48 | 384 × 384 | 192³ |
| High | 72 | 512 × 512 | 256³ |

Texture sizes in the UI: 1024, 2048 and 4096. A larger texture stores more
samples; it does not invent details absent in the source splats. Hair, translucent
parts, thin layers and hidden surfaces remain challenging. Textures contain the
generated appearance, including its lighting; they are not intrinsic albedo or
recovered metallic/roughness maps. Unseen islands receive a neutral color.
Exports fail with an actionable message if no surface or less than 50% reliable
texture coverage is recovered. Quality settings need not improve every input.

Generation and mesh exports share a GPU queue. Cancel stops the mesh subprocess
and clears temporary view files. Completed cached exports survive backend restarts;
requesting the same source/settings reattaches the cached result. In-progress jobs
do not resume after a backend restart. Legacy direct `.glb`/`.obj` download routes
return HTTP 410, preventing reuse of the old vertex-color Poisson cache.

## API

`POST /api/exports` accepts:

```json
{"job_id":"...","format":"glb","quality":"standard","texture_size":2048,"target_faces":50000}
```

Poll `GET /api/exports/{export_id}`. Status is `queued`, `running`, `done`,
`error` or `cancelled`; `stage`, `progress`, `message`, `error` and `info`
provide details. `DELETE /api/exports/{export_id}` cancels work.
Download from `GET /api/exports/{export_id}/download` after `done`.

## CLI and checks

```powershell
backend\.venv\Scripts\python.exe backend\mesh_export.py outputs\avocado_test.ply outputs\textured.glb --quality draft --texture-size 1024 --target-faces 10000
backend\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
backend\.venv\Scripts\python.exe scripts\check_mesh_export.py
```

Source changes require restarting the development backend and rebuilding the
frontend (`cd frontend; npm run build`) for packaged use. Existing installed
portable/release copies are separate artifacts and must be rebuilt or updated;
changing source alone does not update an already running executable.

The workspace's `Budget3D Studio` portable copy has been updated with this
pipeline and rebuilt frontend. Restart that app to load the new code. Its
previous ASAR and backend are backed up under `outputs/portable-backup-tsdf-*`.
