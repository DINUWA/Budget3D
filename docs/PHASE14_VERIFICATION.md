# Budget3D Studio 0.1.0 · Phase 14 verification

**Decision on 2026-12-14**  Internal testing only. Hold public distribution.

This package uses the unchanged Phase 13 binaries from source 965bee6.
Keep Budget3D-Preview.exe and Studio.7z together. The unsigned installer
includes local runtimes. Choose optional weights in Model Management.
Publisher keys, the live update feed and mandatory licensing are disabled.
Uncommitted Ideogram changes are excluded.

## Results

| Check | Evidence |
| --- | --- |
| Distribution files | Installer and 8,430,717,812-byte archive matched the preview SHA-256 values. See SHA256SUMS.txt. |
| Isolated install | Separate NSIS test build with the same archive and desktop payload, private test registration and no production shortcuts. All 91,677 files present, all 24 overlay hashes matched. |
| Launch | Packaged backend and repository health passed. Studio detected RTX 5070, CUDA 12.8 and 11.9 GiB VRAM. Studio and the backend exited. |
| Runtime | 278 Python distributions inventoried. TRELLIS.2, Pixal3D, Pixal3D multiview and Direct3D V3 reported runtime readiness without weights. |
| Model storage | A local sample resumed at byte 2,097,152, matched the source, survived a repair test after intentional corruption and was removed. |
| Removal | The isolated uninstaller removed the test registration and left zero managed files. A separate sample retained its original hash. |
| Automated checks | 78 backend, 12 desktop, 8 signing policy simulations, 16 Windows lifecycle fixtures, 13 GPU trial and review tests, 3 evidence reviewer tests and 2 license inventory tests passed. |

## Unresolved checks

- The isolated installation did not exercise the production shortcuts,
  clean PC registration or full repair on a fresh Windows 11 machine.
  Follow PHASE14.md on a disposable standard-user PC.
- The GTX probe detected an RTX. The Radeon probe fell back to CUDA
  on the RTX despite AMD preference. The Radeon 740M did not supply a
  usable ROCm runtime. Neither target has a verified generation or PLY.
- No active Windows signing certificate with a private key was available.
  Configure the publisher keys, feed and certificate, then verify the
  signed package and exercise upgrade and rollback between signed builds.
- Review REDISTRIBUTION.md and runtime-evidence.json. The bundled
  comfy-aimdo license file declares GPL v3.0. Commercial distribution
  clearance remains open.

The machine-readable probe-evidence.json intentionally reports missing
clean-machine steps. Isolated checks are recorded separately. No installer
was published and no production update or license was issued.
