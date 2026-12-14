# Phase 6 distribution inventory

This is an engineering review of the Windows preview. The release remains
internal pending the checks below. A model card label alone does not clear
embedded third-party material, derivatives or every commercial use.

## Included files

| Component | Evidence in the installation | Review before shipping |
| --- | --- | --- |
| Electron and Chromium | LICENSE and LICENSES.chromium.html | Retain both files and verify binary provenance. |
| React, React DOM, Scheduler, Three.js, Gaussian Splats 3D, loose-envify and js-tokens | Notices/Frontend-Licenses.txt | Seven MIT texts copied from locked production dependencies. |
| Budget3D and Idol SDK | resources/studio/third_party/Budget3D/LICENSE and third_party/idol-sdk/LICENSE under Budget3D | MIT and Apache 2.0 respectively. Preserve notices and identify any changes. |
| ComfyUI | resources/studio/third_party/ComfyUI/LICENSE | Review [GPLv3 sections 4–6](https://gcc.gnu.org/onlinedocs/libstdc%2B%2B/manual/appendix_gpl.html), modifications, integration boundaries, build instructions and corresponding source for covered binaries. Verify custom nodes separately. |
| Direct3D wrapper | resources/studio/third_party/ComfyUI-Direct3D-V3/LICENSE | MIT for the wrapper. Review native extensions and vendor code separately. |
| Python runtimes | Notices/Runtime-Index.json | Run the audit in PHASE6.md. Check individual licenses, bundled DLLs, CUDA redistributables and packages with missing or ambiguous labels. |

The file index lists manifest paths. Multiple runtimes can contain different
versions of the same package. Metadata can omit standalone executables,
source trees, native libraries and transitive third-party components. Confirm
the application's own licensing and rights to all included branding before
publishing. Keep optional AMD SDK and PyTorch installation terms under review.

## Separate downloads

- [Idol](https://huggingface.co/speridlabs/idol), [Idol Turbo](https://huggingface.co/speridlabs/idol-turbo),
  [Budget3D Idol](https://huggingface.co/BudgetAny/Budget3D-Idol),
  [Budget3D Turbo](https://huggingface.co/BudgetAny/Budget3D-Idol-Turbo)
  and [FLUX.2 Klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B)
  list Apache 2.0. Verify the exact files used, including BiRefNet and the VAE.
- [TRELLIS](https://huggingface.co/microsoft/TRELLIS-image-large),
  [TRELLIS.2](https://huggingface.co/microsoft/TRELLIS.2-4B),
  [Pixal3D](https://huggingface.co/Comfy-Org/Pixal3D) and
  [Direct3D V3 INT8](https://huggingface.co/MostAadTech/Direct3D-V3-int8)
  list MIT. Check upstream licenses for quantized files and encoders.
- [DINOv3 terms](https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md)
  include use restrictions and agreement delivery requirements when distributing
  covered materials. Check converted weights and the in-app acquisition flow.

Record approved revisions and hashes, preserve required notices, and resolve
any missing permissions or exclude the affected components before distribution.
Ideogram changes outside the release branch snapshot are outside this review.

### Python inventory findings

The Phase 6 build contained 278 Python distribution metadata paths. One entry,
comfy-aimdo 0.6.0, lacked a license label. Its installed dist-info/licenses/LICENSE
specifies GPLv3. Review that component alongside plyfile, autocommand, PyInstaller
and its hook package. Check applicable exceptions, source delivery and whether
build tools should be omitted in a future runtime rebuild.

## Phase 14 preview inventory

The installed Phase 13 runtime contains 278 Python metadata entries. Of these,
one lacks a license label. The bundled comfy-aimdo 0.6.0 file under
mesh-python/Lib/site-packages/comfy_aimdo-0.6.0.dist-info/licenses/LICENSE
states GPL v3.0. Its SHA-256 is
330573BAEE6BC748324BBC5F902FB2C754C6D5FC0157B9A44DAFF4F9CCE150C9.
The inventory preserves the original metadata label and records the separate
file path, digest and header match. A match does not establish an exception,
source availability or clearance for this application.

Before a public release, document the exact sources, modifications, notices
and distribution method for covered components. Review the
[ComfyUI license, especially sections 4–6](https://github.com/Comfy-Org/ComfyUI/blob/master/LICENSE)
against the shipped revision. Check the exceptions and inclusion of the
PyInstaller build tools separately. Review the
[DINOv3 agreement](https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md)
for material supplied directly or through conversion and ensure the applicable
agreement accompanies any covered distribution. Keep the optional downloads
separate from the installed package inventory. No commercial clearance has
been recorded for this preview.
